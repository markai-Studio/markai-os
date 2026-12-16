#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paso «markai» del instalador: deja Markai configurado y aplica lo elegido en «Tu equipo» y «Para qué lo usarás».
v3: además deja lista a la persona (su IA, su llave para el llavero, su correo) y limpia lo que la sesión en vivo
pudiera dejar en la pantalla de entrada («invitado»).

Va al final (con las fuentes de Debian ya puestas). Nada de esto puede tumbar la instalación: si falta internet o
algo falla, se apunta, se sigue, y Markai lo ofrece al arrancar (pendientes.json).
"""
import email.utils
import importlib.util
import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import time
import urllib.request

import libcalamares

# Programas de cada uso: solo de Debian (main), gratuitos. Revisar aquí, no en las páginas.
# El reproductor (Haruna) ya viene en la ISO (JC 30/11), por eso aquí no va VLC.
USOS = {
    "casa": ["libreoffice-writer", "libreoffice-calc", "libreoffice-impress", "libreoffice-kf6"],
    # Oficina por piezas: el paquete «libreoffice» entero arrastra Java, un compilador y 330 MB de letras (05/11).
    # Las letras crosextra y liberation miden igual que Calibri, Cambria y Arial: los documentos de Office no se descuadran
    "trabajo": ["libreoffice-writer", "libreoffice-calc", "libreoffice-impress", "libreoffice-draw", "libreoffice-kf6",
                "fonts-crosextra-carlito", "fonts-crosextra-caladea", "fonts-liberation", "thunderbird", "print-manager", "cups", "skanlite", "cifs-utils",
                "network-manager-openvpn", "remmina"],
    "creatividad": ["gimp", "inkscape", "krita", "kdenlive"],
    "ocio": ["foliate", "kpat", "kmines"],
    "tecnico": ["virt-manager", "git", "nmap", "wireshark"],
}
IDIOMA_PAQUETES = {"es": ["libreoffice-l10n-es", "thunderbird-l10n-es-es"], "it": ["libreoffice-l10n-it", "thunderbird-l10n-it"]}
# Markai OS 1 va sobre Ubuntu: ahí Thunderbird es un snap (y snap no entra), así que viene de Flathub, ya traducido.
# El nombre va en minúsculas (Flathub lo cambió) y solo existe para PC (x86_64): en ARM queda pendiente
DE_FLATHUB_EN_UBUNTU = {"thunderbird": "org.mozilla.thunderbird"}


def poner_hora():
    """Pone el reloj en hora con la de los servidores de Debian. Con el reloj atrasado (la sesión en vivo no lo
    sincroniza; pasa en equipos con la pila gastada) apt rechaza las firmas por «creadas en el futuro» y no se instala
    nada (visto el 31/10). La hora llega sin cifrar, pero solo mueve el reloj: apt sigue comprobando las firmas."""
    try:
        with urllib.request.urlopen(urllib.request.Request("http://deb.debian.org/debian/", method="HEAD"), timeout=10) as r:
            hora = email.utils.parsedate_to_datetime(r.headers["Date"]).timestamp()
        desfase = int(hora - time.time())
        if abs(desfase) > 60:
            subprocess.run(["date", "-u", "-s", "@%d" % hora], check=False, capture_output=True)
            libcalamares.utils.debug(f"markai: reloj corregido {desfase} s")
    except (OSError, ValueError, TypeError, KeyError):
        pass


def _idioma():
    """Idioma de la sesión: «es», «en» o «it». Por el «locales=» del menú de arranque (/proc/cmdline); sin él, por LANG. Español si no."""
    try:
        m = re.search(r"(?:^|\s)locales=(\S+)", open("/proc/cmdline").read())
    except OSError:
        m = None
    codigo = (m.group(1) if m else os.environ.get("LANG", "")).lower()
    return "en" if codigo.startswith("en") else ("it" if codigo.startswith("it") else "es")


def _ingles():
    """¿Sesión en inglés?"""
    return _idioma() == "en"


def pretty_name():
    return {"en": "Getting Markai ready for you", "it": "Preparo Markai per te"}.get(_idioma(), "Dejando Markai listo para ti")


def hay_internet():
    try:
        socket.create_connection(("deb.debian.org", 80), timeout=8).close()
        return True
    except OSError:
        return False


def sobre_ubuntu(raiz):
    return "ubuntu" in (raiz / "etc/os-release").read_text(errors="replace").lower().split("id_like=", 1)[-1][:40]


class NombresEnDestino:
    """Durante la instalación, el sistema instalado no resuelve nombres en Ubuntu: su /etc/resolv.conf apunta a
    /run/systemd/resolve, que ahí dentro está vacío (04/11: «Temporary failure resolving» y sin programas). Se pone
    una copia del de la sesión en vivo mientras dura el paso y se deja el enlace como estaba."""
    def __init__(self, raiz):
        self.ruta = raiz / "etc/resolv.conf"
        self.enlace = None

    def __enter__(self):
        try:
            if self.ruta.is_symlink():
                self.enlace = os.readlink(self.ruta)
                self.ruta.unlink()
            if not self.ruta.exists():
                self.ruta.write_text(pathlib.Path("/etc/resolv.conf").read_text())
        except OSError as e:
            libcalamares.utils.debug(f"markai: sin copiar resolv.conf ({type(e).__name__})")
        return self

    def __exit__(self, *error):
        if self.enlace is not None:
            try:
                self.ruta.unlink(missing_ok=True)
                os.symlink(self.enlace, self.ruta)
            except OSError:
                pass
        return False


def en_destino(*orden):
    entorno = ["env", "DEBIAN_FRONTEND=noninteractive"]
    return libcalamares.utils.target_env_call(entorno + list(orden)) == 0


def leer_json(ruta):
    try:
        return json.loads(pathlib.Path(ruta).read_text())
    except (OSError, ValueError):
        return {}


def escribir_privado(ruta, texto):
    """Archivo solo para su dueño (0600), en una carpeta solo suya (0700)."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(ruta.parent, 0o700)
    descriptor = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as f:
        f.write(texto)
    os.chmod(ruta, 0o600)


def proveedores_de_serie(raiz):
    """La lista de serie del puente del sistema instalado (así no se copia aquí y no se queda vieja en el código)."""
    # El puente importa a sus vecinos (capacidades, gasto): su carpeta va en sys.path solo mientras se carga
    # (26/11: sin esto fallaba con ModuleNotFoundError y la persona se quedaba sin la IA que eligió en «Tu IA»)
    carpeta = str(raiz / "usr/lib/markai/v3/nucleo")
    sys.path.insert(0, carpeta)
    try:
        spec = importlib.util.spec_from_file_location("puente_markai", raiz / "usr/lib/markai/v3/nucleo/puente.py")
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        return [dict(p) for p in modulo.POR_DEFECTO]
    except Exception as e:  # sin la lista, el núcleo usa la suya
        libcalamares.utils.debug(f"markai: sin lista de proveedores ({type(e).__name__})")
        return None
    finally:
        try:
            sys.path.remove(carpeta)
        except ValueError:
            pass


def preparar_persona(raiz, usuario, nombre, eleccion):
    """La IA, la llave y el correo elegidos en «Tu IA», en la casa de la persona (v3). La llave no se puede meter
    en su llavero desde aquí (aún no existe): queda en un archivo solo suyo y markai-llavero.service la pasa al
    llavero al entrar por primera vez y lo borra."""
    if not usuario:
        return
    config = raiz / "home" / usuario / ".config/markai"
    ia = eleccion.get("ia") or {}
    llaves = leer_json("/run/markai-llaves.json")
    cuenta = {"nombre": nombre}
    if eleccion.get("correo"):
        cuenta["correo"] = eleccion["correo"]  # para enlazar más tarde su correo y su calendario (lo hace Markai)
    if ia.get("modo") == "propia" and "tope_mes" in ia:
        cuenta["tope_mes"] = ia["tope_mes"]  # tope de gasto al mes de su llave de pago
    config.mkdir(parents=True, exist_ok=True)
    (config / "cuenta.json").write_text(json.dumps(cuenta, ensure_ascii=False, indent=1) + "\n")
    lista = proveedores_de_serie(raiz)
    if lista is not None and ia.get("modo") in ("gratis", "propia"):
        # Orden: su llave de pago (si la hay) → el gratis que eligió → los demás de serie → la IA del equipo
        if ia.get("modo") == "gratis":
            lista.sort(key=lambda p: (p.get("local", False), p.get("nombre") != ia.get("proveedor")))
        else:
            lista.insert(0, {"nombre": "propia", "url": ia.get("url", ""), "llave": "propia",
                             "modelos": ia.get("modelos") or []})
        (config / "proveedores.json").write_text(json.dumps(lista, ensure_ascii=False, indent=1) + "\n")
    if ia.get("modo") == "gratis" and ia.get("proveedor") == "gemini":
        # Vio en «Tu IA» que Gemini gratis aprende con lo que recibe: el núcleo no se lo vuelve a callar (puente,
        # auditoría 22/11: hasta el aviso, Gemini no recibe nada)
        (config / "privacidad.json").write_text(json.dumps({"aviso_entrena": True}) + "\n")
    pendientes = [{"proveedor": k, "llave": v} for k, v in llaves.items() if isinstance(v, str) and v]
    if pendientes:
        escribir_privado(config / "llaves-pendientes.json", json.dumps({"llaves": pendientes}))
    pathlib.Path("/run/markai-llaves.json").unlink(missing_ok=True)  # en vivo ya no hace falta
    os.chmod(config, 0o700)
    en_destino("chown", "-R", f"{usuario}:", f"/home/{usuario}/.config")


def sin_entrada_automatica(texto):
    """El texto de un archivo de SDDM sin entrada automática: fuera el «User=» (y «Relogin=») de cada [Autologin]
    (JC 19/11: «al reiniciar entra sin pedir contraseña», un error de seguridad). Sin «User=», SDDM pide la
    contraseña. Lo demás (el tema, la sesión) se queda igual. Y fuera, en cualquier sitio, el invitado de la sesión
    en vivo."""
    fuera, seccion = [], ""
    for linea in texto.splitlines():
        s = linea.strip()
        if s.startswith("[") and s.endswith("]"):
            seccion = s[1:-1].strip().lower()
        elif seccion == "autologin" and re.match(r"(?i)(?:user|relogin)\s*=", s):
            continue
        elif s in ("User=invitado", "User=markai"):
            continue
        fuera.append(linea)
    return "\n".join(fuera)


def limpiar_entrada(raiz, usuario):
    """La pantalla de entrada: la persona recién creada, nunca «invitado» (JC, 01/11), y siempre con su contraseña
    (JC 19/11). Aunque se marque «entrar sin contraseña» en el instalador (el paso displaymanager la escribe en
    /etc/sddm.conf), aquí se quita: Markai OS siempre pide la contraseña al entrar. SDDM recuerda a la persona nueva
    como «la última que entró» (solo hay que escribir la contraseña). Con la contraseña, además, la cartera de KDE se
    abre sola al entrar (pam_kwallet5) y las llaves de IA pasan al llavero."""
    sddm = raiz / "etc/sddm.conf"
    for archivo in [sddm, *sorted((raiz / "etc/sddm.conf.d").glob("*.conf"))]:
        try:
            texto = archivo.read_text()
        except OSError:
            continue
        limpio = sin_entrada_automatica(texto)
        if limpio.strip() != texto.strip():
            archivo.write_text(limpio + "\n")
    # Los grupos de «entrar sin contraseña» (el instalador mete ahí a quien marca la casilla; nopasswdlogin deja
    # entrar con la contraseña vacía en la pantalla de entrada de Debian y Ubuntu)
    try:
        grupos = (raiz / "etc/group").read_text().splitlines()
    except OSError:
        grupos = []
    for linea in grupos:
        partes = linea.split(":")
        if len(partes) == 4 and partes[0] in ("autologin", "nopasswdlogin") and usuario in partes[3].split(","):
            en_destino("gpasswd", "-d", usuario, partes[0])
    estado = raiz / "var/lib/sddm/state.conf"
    if usuario and estado.parent.is_dir():
        estado.write_text(f"[Last]\nUser={usuario}\nSession=/usr/share/wayland-sessions/plasma.desktop\n")
        en_destino("chown", "sddm:sddm", "/var/lib/sddm/state.conf")
    # Marca de «Markai OS instalado aquí»: el menú del USB la busca para arrancar el disco por defecto
    (raiz / "etc/markai").mkdir(parents=True, exist_ok=True)
    (raiz / "etc/markai/instalado").write_text("3\n")


def espanol_del_pais(raiz, conf):
    """Calamares solo tiene un «español» (el de España) y con él escribe LANG=es_ES aunque la persona esté en
    Colombia. Si el idioma es español y el país también habla español (los formatos ya son de allí, es_CO),
    el idioma del sistema pasa a ser el de su país (05/11). Ese idioma ya está generado: lo usan los formatos."""
    pais = conf.get("LC_TIME") or conf.get("LC_NUMERIC") or ""
    if not (conf.get("LANG", "").startswith("es_") and pais.startswith("es_")) or conf["LANG"] == pais:
        return
    archivo = raiz / "etc/default/locale"
    try:
        texto = archivo.read_text()
    except OSError:
        return
    archivo.write_text(re.sub(r'(?m)^LANG=.*$', f"LANG={pais}", texto))


# JC 15/12 (una ISO, dos idiomas): la ISO trae las carpetas de cada persona en español (carpetas-es.sh, en /etc/skel).
# Si el sistema queda en inglés, pasan a sus nombres en inglés: las de la persona del instalador y las de las nuevas.
# Solo se renombra una carpeta vacía y si no existe ya la inglesa; la que no se pueda, se queda con su nombre.
CARPETAS_EN = (("DESKTOP", "Escritorio", "Desktop"), ("DOWNLOAD", "Descargas", "Downloads"),
               ("TEMPLATES", "Plantillas", "Templates"), ("PUBLICSHARE", "Público", "Public"),
               ("DOCUMENTS", "Documentos", "Documents"), ("MUSIC", "Música", "Music"),
               ("PICTURES", "Imágenes", "Pictures"), ("VIDEOS", "Vídeos", "Videos"))
# JC 15/12: y en italiano (los nombres de la traducción oficial de xdg-user-dirs)
CARPETAS_IT = (("DESKTOP", "Escritorio", "Scrivania"), ("DOWNLOAD", "Descargas", "Scaricati"),
               ("TEMPLATES", "Plantillas", "Modelli"), ("PUBLICSHARE", "Público", "Pubblici"),
               ("DOCUMENTS", "Documentos", "Documenti"), ("MUSIC", "Música", "Musica"),
               ("PICTURES", "Imágenes", "Immagini"), ("VIDEOS", "Vídeos", "Video"))


def carpetas_en_ingles(raiz, usuario, conf):
    idioma = (conf.get("LANG") or "").lower()
    if idioma.startswith("it"):
        tabla, locale, nombre_idioma = CARPETAS_IT, "it_IT", "italiano"
    elif idioma.startswith("en") or (not idioma and _ingles()):
        tabla, locale, nombre_idioma = CARPETAS_EN, "en_US", "inglés"
    else:
        return
    lineas = ["# Markai OS: las carpetas de siempre de esta persona (las lee xdg-user-dir y cada programa)"]
    for clave, es, en in tabla:
        lineas.append(f"{clave}={en}")
    defaults = raiz / "etc/xdg/user-dirs.defaults"
    if defaults.parent.is_dir():
        defaults.write_text(f"# Markai OS: las carpetas de cada persona nueva, en {nombre_idioma}\n"
                            + "\n".join(lineas[1:]) + "\n")
    casas = [raiz / "etc/skel"] + ([raiz / "home" / usuario] if usuario else [])
    for casa in casas:
        if not casa.is_dir() or casa.is_symlink():
            continue
        dirs = [lineas[0]]
        for clave, es, en in tabla:
            vieja, nueva = casa / es, casa / en
            nombre = es
            if nueva.is_dir() and not nueva.is_symlink():
                nombre = en
            elif vieja.is_dir() and not vieja.is_symlink() and not any(vieja.iterdir()) and not nueva.exists():
                vieja.rename(nueva)
                nombre = en
            elif not vieja.exists() and not nueva.exists():
                nueva.mkdir()
                nombre = en
            dirs.append(f'XDG_{clave}_DIR="$HOME/{nombre}"')
        config = casa / ".config"
        if config.is_dir() and not config.is_symlink():
            (config / "user-dirs.dirs").write_text("\n".join(dirs) + "\n")
            (config / "user-dirs.locale").write_text(locale + "\n")
    if usuario and (raiz / "home" / usuario).is_dir():
        en_destino("chown", "-R", f"{usuario}:", f"/home/{usuario}")


# Un valor de formatos de otro idioma: xx_YY… (nunca C, POSIX ni un español)
_FORMATOS_OTRO = re.compile(r'^(LC_[A-Z_]+)=["\']?((?!es_)[a-z]{2,3}_[A-Z]{2}[^"\'\s]*)["\']?[ \t]*$', re.M)


def formatos_del_idioma(raiz):
    """JC 22/11 (Asus con teclado italiano): el bloqueo salía en italiano («domenica 22 novembre 2026») con el sistema
    en español. Calamares pone los formatos (LC_TIME, LC_NUMERIC…) del país de la zona horaria o de la ubicación; con
    el sistema en español y formatos de OTRO idioma, los formatos pasan a ser los del idioma (LANG). Solo ese caso
    (lo mismo hace sistema/formatos-del-idioma.sh en los equipos ya instalados, por la actualización)."""
    for nombre in ("etc/default/locale", "etc/locale.conf"):
        archivo = raiz / nombre
        if archivo.is_symlink() or not archivo.is_file():
            continue
        try:
            texto = archivo.read_text()
        except OSError:
            continue
        idioma = re.search(r'(?m)^LANG=["\']?(es_[A-Z]{2}[^"\'\s]*)', texto)
        if not idioma:
            continue
        nuevo = _FORMATOS_OTRO.sub(lambda m: f"{m.group(1)}={idioma.group(1)}", texto)
        if nuevo != texto:
            archivo.write_text(nuevo)


def arrancar_el_disco():
    """El próximo arranque, desde el disco recién instalado aunque la memoria USB siga puesta (BootNext de UEFI).
    Antes se pedía quitar la memoria antes de «Reiniciar», pero la sesión en vivo corre desde ella y, sin ella, el
    apagado se quedaba colgado (Asus, 04/11)."""
    if not os.path.isdir("/sys/firmware/efi"):
        return
    try:
        lista = subprocess.run(["efibootmgr"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return
    for linea in lista.splitlines():
        if linea.startswith("Boot") and "Markai OS" in linea and linea[4:8].isalnum():
            subprocess.run(["efibootmgr", "-q", "-n", linea[4:8]], timeout=20, check=False)
            return


def run():
    gs = libcalamares.globalstorage
    raiz = pathlib.Path(gs.value("rootMountPoint"))
    # Lo elegido en «Tu equipo» y «Para qué» (lo guarda eleccion-instalador.py; Calamares 3.3 no deja guardarlo en
    # el almacén común desde las páginas). Los controladores que hacen falta, los que vio equipo-instalador.py.
    try:
        eleccion = json.loads(pathlib.Path("/run/markai-eleccion.json").read_text())
    except (OSError, ValueError):
        eleccion = {}
    equipo = dict(eleccion.get("equipo") or {"terceros": True})
    try:
        visto = json.loads(pathlib.Path("/etc/calamares/branding/markai/equipo.js").read_text().split("var datos = ", 1)[1].rstrip().rstrip(";"))
    except (OSError, ValueError, IndexError):
        visto = {}
    equipo["controladores"] = visto.get("controladores", [])
    # Efectos: solo cuenta como elección si la persona cambió lo que venía marcado (lo que propuso
    # equipo-instalador.py); si no, «auto» y el sistema decide en cada arranque (no se congela la decisión)
    if equipo.get("efectos") not in ("completos", "ligeros") or equipo.get("efectos") == visto.get("efectos"):
        equipo["efectos"] = "auto"
    usos = eleccion.get("uso", ["casa"])
    pendientes = {}

    # 1 · Markai sabe quién eres: el nombre del instalador; nada de configuración aparte al arrancar
    nombre = (gs.value("fullname") or gs.value("username") or "").strip().split(" ")[0]
    config_markai = raiz / "var/lib/markai/config.json"
    try:
        config = json.loads(config_markai.read_text())
    except (OSError, ValueError):
        config = {}
    config.update({"nombre": nombre, "listo": True})
    # La IA la elige el equipo (sistema/ia); la más lista y NVIDIA las ofrece Markai al arrancar (JC, 28/10)
    # Efectos elegidos en «Tu equipo»: valen para todas las personas del equipo (cada una puede cambiarlos)
    efectos = equipo.get("efectos")
    if efectos in ("completos", "ligeros", "auto"):
        (raiz / "etc/markai").mkdir(parents=True, exist_ok=True)
        (raiz / "etc/markai/efectos").write_text(efectos + "\n")
    # El primer arranque, la entrada enseña el logo con la esfera en la i (una sola vez; JC, 31/10)
    tema = raiz / "usr/share/sddm/themes/markai"
    if tema.is_dir():
        (tema / "theme.conf.user").write_text("[General]\nprimerArranque=true\n")
        en_destino("systemctl", "enable", "markai-primer-arranque.service")
    # v3 · la persona: su IA, su llave y su correo; y la entrada sin rastro del invitado
    usuario = (gs.value("username") or "").strip()
    try:
        preparar_persona(raiz, usuario, nombre, eleccion)
    except OSError as e:  # nunca tumba la instalación: Markai lo ofrece al arrancar
        libcalamares.utils.debug(f"markai: persona sin preparar ({type(e).__name__})")
        pendientes["ia"] = True
    limpiar_entrada(raiz, usuario)
    espanol_del_pais(raiz, gs.value("localeConf") or {})
    try:
        carpetas_en_ingles(raiz, usuario, gs.value("localeConf") or {})
    except OSError as e:  # nunca tumba la instalación: se quedan en español
        libcalamares.utils.debug(f"markai: carpetas sin pasar al inglés ({type(e).__name__})")
    formatos_del_idioma(raiz)   # después: con LANG ya puesto (es_CO si el país habla español)
    libcalamares.job.setprogress(0.05)

    # 2 · Lo de terceros y los programas por uso, si hay internet
    paquetes = []
    if equipo.get("terceros"):
        controladores = [p for p in equipo.get("controladores", []) if p]
        paquetes += [p for p in controladores if not p.startswith("nvidia-")]  # NVIDIA: al arrancar, con Markai
    for uso in usos:
        paquetes += USOS.get(uso, [])
    if any(u in usos for u in ("casa", "trabajo")):
        paquetes += IDIOMA_PAQUETES.get((gs.value("localeConf") or {}).get("LANG", "es")[:2], [])
    paquetes = list(dict.fromkeys(paquetes))
    de_flathub = []
    if sobre_ubuntu(raiz):
        de_flathub = [DE_FLATHUB_EN_UBUNTU[p] for p in paquetes if p in DE_FLATHUB_EN_UBUNTU]
        paquetes = [p for p in paquetes if p not in DE_FLATHUB_EN_UBUNTU and not p.startswith("thunderbird-l10n-")]

    if paquetes or de_flathub or equipo.get("terceros"):
        if hay_internet():
            poner_hora()
            with NombresEnDestino(raiz):
                en_destino("apt-get", "update", "-q")
                libcalamares.job.setprogress(0.2)
                if paquetes and not en_destino("apt-get", "install", "-y", "-q", *paquetes):
                    # Uno a uno: que un paquete raro no deje sin los demás
                    fallidos = [p for p in paquetes if not en_destino("apt-get", "install", "-y", "-q", p)]
                    if fallidos:
                        pendientes["paquetes"] = fallidos
                if equipo.get("terceros") or de_flathub:
                    en_destino("flatpak", "remote-add", "--if-not-exists", "flathub",
                               "https://dl.flathub.org/repo/flathub.flatpakrepo")
                fallidos = [a for a in de_flathub
                            if not en_destino("flatpak", "install", "-y", "--noninteractive", "flathub", a)]
                if fallidos:
                    pendientes["flathub_apps"] = fallidos
        else:
            pendientes["paquetes"] = paquetes
            if de_flathub:
                pendientes["flathub_apps"] = de_flathub
            pendientes["flathub"] = bool(equipo.get("terceros"))
    libcalamares.job.setprogress(0.9)

    # 3 · Se guarda todo para Markai (lo que no se pudo hacer, lo ofrece al arrancar)
    config_markai.parent.mkdir(parents=True, exist_ok=True)
    config_markai.write_text(json.dumps(config, ensure_ascii=False, indent=2))
    if pendientes:
        (config_markai.parent / "pendientes.json").write_text(json.dumps(pendientes, ensure_ascii=False, indent=2))
    en_destino("chown", "-R", "markai:markai", "/var/lib/markai/config.json")
    if pendientes:
        en_destino("chown", "markai:markai", "/var/lib/markai/pendientes.json")
    arrancar_el_disco()
    libcalamares.utils.debug(f"markai: nombre={nombre!r} paquetes={len(paquetes)} pendientes={list(pendientes)}")
    libcalamares.job.setprogress(1.0)
    return None
