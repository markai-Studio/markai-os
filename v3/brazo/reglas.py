# SPDX-License-Identifier: GPL-3.0-or-later
"""reglas · lo que el brazo acepta y lo que no, sin tocar el sistema (se prueba en el Mac).

Aquí solo hay comprobaciones puras: nombres de paquete, argumentos de cada verbo, paquetes que nunca se quitan y
cómo leer la salida de apt, isenkram, lspci, nmcli… Lo que ejecuta algo está en `verbos.py` (con un «sistema»
que en las pruebas es falso) y en `sistema.py` (el de verdad).
"""
import json
import re
import unicodedata

import canal
import fuentes_oficiales

# ---------- nombres ----------
# Debian: minúsculas, números, «+», «-» y «.»; empieza por letra o número (política de Debian, 5.6.1).
NOMBRE_APT = re.compile(r"^[a-z0-9][a-z0-9.+-]{1,100}$")
# Flathub: nombre al revés como un dominio (org.videolan.VLC). Como en v2: con alguna mayúscula es de Flathub.
NOMBRE_FLATPAK = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$")

# Lo que NUNCA se quita, ni con el botón: arranque, núcleo, permisos, gestor de paquetes, escritorio mínimo, red y el
# propio Markai. Sin esto el equipo no arranca o Markai ya no podría arreglarlo.
NUNCA = re.compile(
    r"^(linux-(image|modules|base)|grub|shim|systemd|udev|libsystemd|dbus|polkit|libpolkit|pkexec|sudo|apt$|apt-|"
    r"libapt|dpkg|debconf|libc6|libc-bin|base-files|base-passwd|bash|dash|coreutils|login|passwd|util-linux|mount|"
    r"init|cryptsetup|lvm2|btrfs-progs|e2fsprogs|network-manager|wpasupplicant|sddm|kwin|plasma-workspace|"
    r"plasma-desktop|markai|intel-microcode|amd64-microcode|python3$|python3\.|python3-gi$|python3-apt$|python3-dbus|"
    r"mokutil|secureboot|efibootmgr|ca-certificates|openssl|gnupg|gpgv|debian-archive-keyring)")

# Lo que viene con el sistema y es importante, pero se puede quitar con el botón en pantalla (regla de JC: quitar
# lo que trae el sistema, solo con el botón; nunca por voz). También cuenta todo lo de `sistema.base()`.
PROTEGIDOS = re.compile(
    r"^(linux-headers|plasma-|kde-plasma|kde-standard|task-|firmware-|dosfstools|isenkram|flatpak$|pipewire|"
    r"wireplumber|xdg-desktop-portal|tzdata|locales)")

PRIORIDADES_DEL_SISTEMA = {"required", "important"}

# Paquetes que se compilan al instalarse (DKMS): con arranque seguro hace falta registrar una llave al reiniciar.
CON_LLAVE = re.compile(r"(-dkms$|^nvidia-(driver|kernel|tesla)|^broadcom-sta)")


# Los ids de Flathub que son todo minúsculas (revisión 25/11: Telegram y VS Code se trataban como paquetes del sistema).
# Lista cerrada: sin mayúsculas, un nombre solo es de Flathub si está aquí (si no, puede ser un paquete del sistema).
FLATHUB_MINUSCULAS = frozenset({"org.telegram.desktop", "com.visualstudio.code"})


def es_flatpak(nombre):
    return isinstance(nombre, str) and bool(NOMBRE_FLATPAK.fullmatch(nombre)) and (
        any(c.isupper() for c in nombre) or nombre in FLATHUB_MINUSCULAS)


def id_flathub(nombre):
    """«org.Telegram.Desktop» → «org.telegram.desktop»: los de la lista, con su id de verdad (Flathub distingue
    mayúsculas). Lo demás se queda como venía."""
    if isinstance(nombre, str) and nombre.lower() in FLATHUB_MINUSCULAS and NOMBRE_FLATPAK.fullmatch(nombre):
        return nombre.lower()
    return nombre


# JC 02/12: lo que dice flatpak cuando el programa de verdad no está en el remoto (no un fallo al leerlo: disco de solo
# lectura, sin red, la caché rota…). Solo esto es «no_esta»
_FLATPAK_NO_ESTA = re.compile(r"nothing matches|no such ref|no entry for|not found in remote|couldn.t find ref"
                              r"|no remote refs found|is not available", re.I)


def flatpak_no_esta(salida):
    return bool(_FLATPAK_NO_ESTA.search(str(salida or "")))


def nombre_valido(nombre):
    return isinstance(nombre, str) and (bool(NOMBRE_APT.fullmatch(nombre)) or es_flatpak(nombre))


def nunca(nombre):
    """Pieza básica: no se quita nunca, ni con el botón."""
    return bool(NUNCA.match(nombre))


def protegido(nombre):
    """Viene con el sistema o es importante: solo se quita con el botón en pantalla (y nunca si es de NUNCA)."""
    return nunca(nombre) or bool(PROTEGIDOS.match(nombre))


# ---------- argumentos de cada verbo ----------
class ArgumentosMalos(ValueError):
    """Los argumentos no son los que el verbo admite. El texto es para el registro, no para personas."""


def _solo(args, permitidas):
    if not isinstance(args, dict):
        raise ArgumentosMalos("los argumentos no son un objeto")
    sobran = set(args) - set(permitidas)
    if sobran:
        raise ArgumentosMalos(f"sobran argumentos: {sorted(sobran)}")


def _nada(args):
    _solo(args, ())
    return {}


def _paquete(args):
    _solo(args, ("nombre",))
    nombre = id_flathub(args.get("nombre"))
    if not nombre_valido(nombre):
        raise ArgumentosMalos("nombre de paquete no válido")
    return {"nombre": nombre}


def _programa_oficial(args):
    """JC 30/11: un programa de la lista cerrada de fuentes_oficiales (AnyDesk, Chrome…). Solo su nombre: de dónde viene,
    su llave y su paquete salen de la copia del brazo, nunca de quien llama."""
    _solo(args, ("nombre",))
    nombre = args.get("nombre")
    if not isinstance(nombre, str) or nombre not in fuentes_oficiales.RECETAS:
        raise ArgumentosMalos("programa no válido")
    return {"nombre": nombre}


def _con_boton(args, limpio):
    """`boton: true` cuando la persona tocó el botón «Sí» de la pantalla (no la voz). Lo pone el núcleo, nunca la IA."""
    if "boton" in args:
        if args["boton"] is not True:
            raise ArgumentosMalos("boton solo puede ser true")
        limpio["boton"] = True
    return limpio


def _paquete_quitar(args):
    """Como _paquete, y además `boton: true` (ver _con_boton)."""
    _solo(args, ("nombre", "boton"))
    return _con_boton(args, _paquete({"nombre": args.get("nombre")}))


def _controladores(args):
    _solo(args, ("paquetes",))
    lista = args.get("paquetes")
    if not isinstance(lista, list) or not 1 <= len(lista) <= 20 or len(set(lista)) != len(lista):
        raise ArgumentosMalos("hace falta una lista de 1 a 20 paquetes sin repetir")
    if not all(isinstance(p, str) and NOMBRE_APT.fullmatch(p) for p in lista):
        raise ArgumentosMalos("algún paquete no tiene nombre de Debian")
    return {"paquetes": sorted(lista)}


# El nombre de una IA de la lista cerrada (equipo.DESCARGAS): «Qwen3.6-35B-A3B-UD-IQ4_XS». Aquí solo su forma; la
# lista la comprueba el propio «ia mejorar», que no baja nada que no esté en ella.
NOMBRE_IA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,99}$")


def _markai(args):
    """markai.actualizar (beta pública, 25/11): la versión que vio la persona en la pregunta. El brazo vuelve a bajar
    el manifiesto firmado y solo pone esa versión (si cambió, no hace nada)."""
    _solo(args, ("version",))
    if not canal.version(args.get("version")):
        raise ArgumentosMalos("no es una versión de Markai")
    return {"version": args["version"]}


# Solo la versión nueva de cada nivel (la primera de equipo.VERSIONES[nivel]; una prueba comprueba que son las mismas).
# Revisión pre-ISO 17/11: aceptaba cualquier IA de la lista, también una versión vieja.
IAS_ACTUALES = {"Qwen3.6-35B-A3B-UD-IQ4_XS", "Qwen3.5-9B-Q4_K_M", "Qwen3.5-4B-Q4_K_M", "Qwen3.5-2B-Q4_K_M"}


def _ia(args):
    _solo(args, ("archivo",))
    archivo = args.get("archivo")
    if not isinstance(archivo, str) or not NOMBRE_IA.fullmatch(archivo):
        raise ArgumentosMalos("no es el nombre de una IA")
    if archivo not in IAS_ACTUALES:
        raise ArgumentosMalos("no es una IA que se pueda bajar")
    return {"archivo": archivo}


def red_valida(red):
    """Nombre de una red wifi: de 1 a 32 bytes, sin caracteres de control."""
    return (isinstance(red, str) and 1 <= len(red.encode()) <= 32
            and not any(unicodedata.category(c) == "Cc" for c in red))


def _red(args):
    _solo(args, ("red",))
    if not red_valida(args.get("red")):
        raise ArgumentosMalos("no es un nombre de red wifi")
    return {"red": args["red"]}


# ---------- el celular (KDE Connect, revisión 24/11) ----------
# Sus puertos se abren solo para la subred de la conexión de ahora (la que vio la persona en la pregunta, con su
# nombre) y solo con el botón. Una subred privada IPv4, de /16 a /30: nunca «desde cualquier sitio».
def subred_valida(texto):
    import ipaddress
    if not isinstance(texto, str) or len(texto) > 18:
        return None
    try:
        red = ipaddress.IPv4Network(texto, strict=True)
    except ValueError:
        return None
    if not (red.is_private and not red.is_loopback and not red.is_link_local and 16 <= red.prefixlen <= 30):
        return None
    return str(red)


def _red_celular(args):
    _solo(args, ("conexion", "subred", "boton"))
    conexion = args.get("conexion")
    if not isinstance(conexion, str) or not 1 <= len(conexion) <= 100 or \
            any(unicodedata.category(c) in ("Cc", "Cf") for c in conexion):
        raise ArgumentosMalos("no es el nombre de una conexión")
    subred = subred_valida(args.get("subred"))
    if subred is None or subred != args.get("subred"):
        raise ArgumentosMalos("no es una subred privada")
    return _con_boton(args, {"conexion": conexion, "subred": subred})


# ---------- la foto del sistema (JC 24/11) ----------
# Antes de un cambio grande (controladores, actualizar el sistema, una actualización de Markai) el brazo guarda una
# «foto»: la lista de paquetes con sus versiones, los marcados a mano y una copia de /etc. «Vuelve como estaba» calcula
# aquí, sin tocar nada, qué habría que quitar, volver a poner o bajar de versión; el brazo lo vuelve a calcular justo
# antes de hacerlo y solo sigue si sale exactamente lo que la persona vio (su huella).
ID_FOTO = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")
TIPOS_FOTO = ("controladores", "actualizar", "markai", "manual", "volver")
HUELLA_PLAN = re.compile(r"^[0-9a-f]{16}$")
VERSION_APT = re.compile(r"^[A-Za-z0-9.+~:-]{1,100}$")
ARQ = re.compile(r"^[a-z0-9-]{2,20}$")
MAX_CAMBIOS_VOLVER = 300   # más que esto ya no es «volver»: es otro sistema (se dice y no se hace)


def _texto_corto(valor, tope):
    if not isinstance(valor, str) or not 1 <= len(valor.strip()) <= tope:
        raise ArgumentosMalos("texto vacío o largo")
    if any(unicodedata.category(c) in ("Cc", "Cf") for c in valor):
        raise ArgumentosMalos("caracteres de control")
    return valor.strip()


def _foto_ver(args):
    _solo(args, ("tipo",))
    tipo = args.get("tipo", "")
    if tipo not in ("", *TIPOS_FOTO):
        raise ArgumentosMalos("tipo de foto desconocido")
    return {"tipo": tipo} if tipo else {}


def _foto_tomar(args):
    _solo(args, ("motivo",))
    return {"motivo": _texto_corto(args.get("motivo"), 80)}


def _foto_volver(args):
    _solo(args, ("foto", "plan", "boton"))
    foto, plan = args.get("foto"), args.get("plan")
    if not isinstance(foto, str) or not ID_FOTO.fullmatch(foto):
        raise ArgumentosMalos("no es una foto")
    if not isinstance(plan, str) or not HUELLA_PLAN.fullmatch(plan):
        raise ArgumentosMalos("no es la huella de un plan")
    return _con_boton(args, {"foto": foto, "plan": plan})


def paquete_valido(nombre):
    """«libfoo» o «libfoo:i386» (lo que da ${binary:Package})."""
    if not isinstance(nombre, str):
        return False
    base, _, arq = nombre.partition(":")
    return bool(NOMBRE_APT.fullmatch(base)) and (not arq or bool(ARQ.fullmatch(arq)))


def base_paquete(nombre):
    return nombre.split(":")[0]


# Lo que «vuelve como estaba» nunca quita ni baja de versión, ni con el botón (revisión 24/11): el cortafuegos, ssh,
# AppArmor, los parches automáticos y lo del arranque. Una foto vieja no puede deshacer un parche de seguridad.
SE_QUEDAN = re.compile(
    r"^(ufw|gufw|openssh|ssh$|apparmor|libapparmor|unattended-upgrades|needrestart|initramfs-tools|dracut|"
    r"systemd-boot|os-prober|grub|shim|mokutil|efibootmgr|linux-(image|modules|base|firmware|generic|signed))")


def se_queda(nombre):
    """Lo que volver a una foto no toca nunca: lo de NUNCA y lo de SE_QUEDAN."""
    return nunca(nombre) or bool(SE_QUEDAN.match(nombre))


def plan_volver(antes, ahora, disponible, base=()):
    """De la foto (`antes`: {paquete: versión}) a lo de ahora. `disponible(paquete, versión)`: ¿se puede bajar esa
    versión de las fuentes? Lo básico (NUNCA) y la seguridad (SE_QUEDAN: cortafuegos, ssh, AppArmor, parches, arranque)
    ni se quitan ni se bajan de versión: se quedan. `base`: lo que trae el sistema (sistema.base()).
    Devuelve {"quitar": [...], "poner": [[p, v]], "bajar": [[p, v]], "se_quedan": [...], "sin_vuelta": [...],
    "boton": bool}. «boton»: quita algo protegido o de lo que trae el sistema, o baja algo de versión (un parche
    que se pierde): solo con el botón de la pantalla, nunca con un «sí» hablado (regla de JC)."""
    plan = {"quitar": [], "poner": [], "bajar": [], "se_quedan": [], "sin_vuelta": []}
    for p in sorted(set(ahora) - set(antes)):
        (plan["se_quedan"] if se_queda(base_paquete(p)) else plan["quitar"]).append(p)
    for p in sorted(antes):
        v = antes[p]
        if p in ahora and ahora[p] == v:
            continue
        if p in ahora and se_queda(base_paquete(p)):
            plan["se_quedan"].append(p)   # bajar el núcleo, systemd, libc o el cortafuegos es peor que dejarlos nuevos
            continue
        if disponible(p, v):
            plan["poner" if p not in ahora else "bajar"].append([p, v])
        else:
            plan["sin_vuelta"].append(p)
    plan["boton"] = bool(plan["bajar"]) or any(protegido(base_paquete(p)) or p in base or base_paquete(p) in base
                                               for p in plan["quitar"])
    return plan


def plan_con_ademas(plan, instala, quita):
    """Lo que apt pondría o quitaría DE MÁS al hacer el plan (su simulación): se enseña en la pregunta y entra en la
    huella. Lo que quitaría de más que ya estaba en la foto hace que no se haga (ver verbos._foto_volver)."""
    nombres = {base_paquete(p) for p, _ in plan["poner"] + plan["bajar"]}
    plan = dict(plan)
    plan["ademas"] = sorted({p for p in instala if p not in nombres})[:50]
    permitidos = {base_paquete(p) for p in plan["quitar"]}
    plan["quitaria"] = sorted({p for p in quita if p not in permitidos})[:50]
    if any(protegido(p) for p in plan["ademas"]):
        plan["boton"] = True
    return plan


def plan_vacio(plan):
    return not (plan["quitar"] or plan["poner"] or plan["bajar"])


def plan_grande(plan):
    return len(plan["quitar"]) + len(plan["poner"]) + len(plan["bajar"]) > MAX_CAMBIOS_VOLVER


def huella_plan(plan):
    import hashlib
    return hashlib.sha256(canonico(plan).encode()).hexdigest()[:16]


def ordenes_plan(plan):
    """Lo que se le pasa a «apt-get install»: «p=versión» para poner o bajar y «p-» para quitar (todo en una vez).
    Solo nombres y versiones con forma de Debian (vienen de la foto, que es del brazo, pero igual se miran)."""
    ordenes = []
    for p, v in plan["poner"] + plan["bajar"]:
        if not paquete_valido(p) or not VERSION_APT.fullmatch(v):
            raise ArgumentosMalos("paquete o versión raros en la foto")
        ordenes.append(f"{p}={v}")
    for p in plan["quitar"]:
        if not paquete_valido(p):
            raise ArgumentosMalos("paquete raro en la foto")
        ordenes.append(f"{p}-")
    return ordenes


def _nombres(lista, tope=4):
    lista = [base_paquete(p if isinstance(p, str) else p[0]) for p in lista]
    return ", ".join(lista[:tope]) + (f" y {len(lista) - tope} más" if len(lista) > tope else "")


def resumen_plan(plan):
    """El plan en palabras, para la pregunta: «quito 3 programas (a, b, c) y vuelvo a poner 1 (d)»."""
    partes = []
    if plan["quitar"]:
        n = len(plan["quitar"])
        partes.append(f"quito {n} programa{'s' if n != 1 else ''} ({_nombres(plan['quitar'])})")
    if plan["poner"]:
        n = len(plan["poner"])
        partes.append(f"vuelvo a poner {n} ({_nombres(plan['poner'])})")
    if plan["bajar"]:
        n = len(plan["bajar"])
        partes.append(f"devuelvo {n} a su versión de antes ({_nombres(plan['bajar'])})")
    texto = (", ".join(partes[:-1]) + " y " + partes[-1]) if len(partes) > 1 else (partes[0] if partes else "")
    if plan.get("ademas"):
        n = len(plan["ademas"])
        texto += f"; para eso apt pone además {n} ({_nombres(plan['ademas'])})"
    if plan["sin_vuelta"]:
        n = len(plan["sin_vuelta"])
        texto += (f". {n} programa{'s' if n != 1 else ''} no {'pueden' if n != 1 else 'puede'} volver a la versión de "
                  "antes (ya no está en las fuentes) y se queda{} como está{}".format("n" if n != 1 else "",
                                                                                     "n" if n != 1 else ""))
    seguridad = [p for p in plan["se_quedan"] if SE_QUEDAN.match(base_paquete(p)) and not nunca(base_paquete(p))]
    if seguridad:
        texto += f". Lo de seguridad y arranque ({_nombres(seguridad)}) se queda como está"
    return texto


# verbo → (necesita ficha, cambia el sistema, validador). Lista cerrada: lo que no está aquí no existe.
# A propósito NO hay verbos para: pagar, contraseñas (salvo la del wifi que escribe la persona), crear cuentas,
# borrar para siempre ni tocar el arranque seguro.
# ---------- la terminal con permiso (JC 27/11) ----------
# El núcleo enseña la orden y un código que cambia cada vez («R45»); la persona lo repite. Antes de preguntar, el núcleo
# deja aquí el código de ESA orden («terminal.reto»); el permiso de «terminal.root» solo sale si llega la misma orden
# con el mismo código (verbos.Brazo). Además, aquí se vuelve a mirar lo que nunca se hace, ni con código: tocar lo de
# Markai (sus frenos, su lista de acciones, su llave), borrar el sistema o un disco, contraseñas.
ORDEN_MAX = 500
CODIGO_TERMINAL = re.compile(r"^[DFHJKMNPRTX][1-9][0-9]{2}$")   # B2: una letra y tres cifras
_DISCO = r"/dev/(?:sd|hd|vd|xvd|nvme|mmcblk|md|dm-|mapper/|disk/|loop|sr)"
_NUNCA_TERMINAL = [
    re.compile(r"(?:^|[\s;&|(])(?:mkfs(?:\.\w+)?|wipefs|blkdiscard|mkswap|mke2fs|mkdosfs|mkntfs)(?=\s|$)"),
    re.compile(r"(?:^|[\s;&|(])dd\s[^;&|]*\bof=\s*" + _DISCO),
    re.compile(r">\s*" + _DISCO),
    re.compile(r"cryptsetup\s+(?:\S+\s+)*(?:luksFormat|erase|luksErase|reencrypt)"),
    re.compile(r":\s*\(\s*\)\s*\{"),
    re.compile(r"--no-preserve-root"),
]
_RAICES = {"/", "/bin", "/boot", "/dev", "/etc", "/home", "/lib", "/lib32", "/lib64", "/opt", "/proc", "/root", "/run",
           "/sbin", "/srv", "/sys", "/usr", "/var", "/snap", "/efi", "/boot/efi", "/usr/bin", "/usr/lib", "/usr/sbin",
           "/usr/share", "/usr/local", "/var/lib", "/etc/apt"}
_CLAVES_TERMINAL = {"passwd", "chpasswd", "gpasswd", "chage", "su", "pkexec", "doas", "run0", "sudo", "sudoedit",
                    "sshpass", "smbpasswd", "htpasswd"}


def _carpeta_markai_fuera(orden):
    """La orden sin las rutas de la carpeta de trabajo de la persona (~/Markai, /home/ana/Markai), que no es Markai."""
    return re.sub(r"""(?:(?<=[\s="'])|^)(?:~|\$HOME|/home/[^/\s"']+)/Markai(?=/|\s|$|["'])""", " ", orden)


_MARKAI_COMODIN = re.compile(r"m[\\*?\[\]{},]*a[\\*?\[\]{},a-z]*r[\\*?\[\]{},]*k|mark[*?\[{\\]|m[*?]rk|ma[*?]k",
                             re.IGNORECASE)


def terminal_prohibida(orden):
    """El motivo (para el registro) si la orden no se hace nunca, ni con código; si no, "". Sobre el texto y sobre los
    trozos ya sin comillas (revisión 28/11, A3: «mark''ai», «mk''fs»); un comodín dentro de «mark…» también cuenta."""
    try:
        import shlex
        lex = shlex.shlex(orden, posix=True, punctuation_chars=";&|<>()")
        lex.whitespace_split, lex.commenters = True, ""
        trozos = list(lex)
    except ValueError:
        return "comillas"
    for texto in (orden, " ".join(trozos)):
        sin_carpeta = _carpeta_markai_fuera(texto)
        if re.search(r"markai", sin_carpeta, re.IGNORECASE) or _MARKAI_COMODIN.search(sin_carpeta):
            return "markai"
        plano = " " + texto + " "
        if any(p.search(plano) for p in _NUNCA_TERMINAL):
            return "disco"
    segmento = []
    for tk in trozos + [";"]:
        if tk and set(tk) <= set(";&|()"):
            if segmento:
                motivo = _segmento_prohibido(segmento)
                if motivo:
                    return motivo
            segmento = []
        else:
            segmento.append(tk)
    return ""


def _segmento_prohibido(palabras):
    cmd, args = palabras[0].rsplit("/", 1)[-1], palabras[1:]
    if cmd in _CLAVES_TERMINAL:
        return "claves"
    if cmd in ("fdisk", "sfdisk", "cfdisk", "gdisk", "sgdisk", "parted", "gparted") and not (
            set(args) & {"-l", "--list", "print"} and not set(args) & {"mklabel", "rm", "mkpart", "--delete", "-d",
                                                                      "--zap-all", "-Z", "-o"}):
        return "disco"
    if cmd == "shred" and any(a.startswith("/dev/") for a in args):
        return "disco"
    objetivos = [(a[:-2] if a.endswith("/*") else a).rstrip("/") or "/" for a in args if not a.startswith("-")]
    recursivo = any(re.fullmatch(r"-[a-zA-Z]*[rR][a-zA-Z]*", a) for a in args) or "--recursive" in args
    if cmd in ("rm", "chmod", "chown", "chgrp") and recursivo and any(
            o in _RAICES or o in ("*", ".") or re.fullmatch(r"/home/[^/]+", o) for o in objetivos):
        return "sistema"
    if cmd == "mv" and any(o in _RAICES or re.fullmatch(r"/home/[^/]+", o) for o in objetivos[:-1]):
        return "sistema"
    if cmd == "find" and "-delete" in args and objetivos and objetivos[0] in _RAICES:
        return "sistema"
    if (cmd in ("apt", "apt-get", "aptitude") and args and args[0] in ("remove", "purge", "autoremove")) or (
            cmd == "dpkg" and set(args) & {"-r", "-P", "--remove", "--purge"}):
        if any("*" in a or "markai" in a or nunca(a) for a in args if not a.startswith("-")
               and a not in ("remove", "purge", "autoremove")):
            return "quitar"
    return ""


def orden_terminal(orden):
    """Una orden de terminal que se puede enseñar entera: texto de una línea, sin caracteres invisibles."""
    return isinstance(orden, str) and 0 < len(orden) <= ORDEN_MAX and orden == orden.strip() and not any(
        ord(c) < 32 or ord(c) == 127 or unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs", "Cn", "Zl", "Zp")
        for c in orden)


def _terminal(args):
    _solo(args, ("orden", "codigo"))
    orden, codigo = args.get("orden"), args.get("codigo")
    if not orden_terminal(orden):
        raise ArgumentosMalos("orden de terminal no válida")
    if not isinstance(codigo, str) or not CODIGO_TERMINAL.fullmatch(codigo):
        raise ArgumentosMalos("código de terminal no válido")
    return {"orden": orden, "codigo": codigo}


# ---------- el nivel de las cuentas estándar (JC 29/11) ----------
LOGIN = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
NIVELES_CUENTA = ("trabajo", "verificados")   # «admin» no se da: es estar en markai-brazo o sudo
CUENTAS_MAX = 500


def _cuenta(args):
    _solo(args, ("cuenta", "nivel", "codigo"))
    cuenta, nivel, codigo = args.get("cuenta"), args.get("nivel"), args.get("codigo")
    if not isinstance(cuenta, str) or not LOGIN.fullmatch(cuenta):
        raise ArgumentosMalos("cuenta no válida")
    if nivel not in NIVELES_CUENTA:
        raise ArgumentosMalos("nivel no válido")
    if not isinstance(codigo, str) or not CODIGO_TERMINAL.fullmatch(codigo):
        raise ArgumentosMalos("código no válido")
    return {"cuenta": cuenta, "nivel": nivel, "codigo": codigo}


def niveles_cuentas(datos):
    """El archivo de niveles ya leído → {cuenta: nivel} si es exactamente eso (y no muy grande); si no, None."""
    if not isinstance(datos, dict) or len(datos) > CUENTAS_MAX:
        return None
    if not all(isinstance(k, str) and LOGIN.fullmatch(k) and v in NIVELES_CUENTA for k, v in datos.items()):
        return None
    return dict(datos)


VERBOS = {
    "paquete.instalar": (True, True, _paquete),
    "paquete.quitar": (True, True, _paquete_quitar),
    # JC 30/11: lo que no está en la tienda, desde la web oficial de su fabricante (lista cerrada: fuentes_oficiales)
    "programa.oficial": (True, True, _programa_oficial),
    "controladores.revisar": (False, False, _nada),
    "controladores.instalar": (True, True, _controladores),
    "sistema.actualizar": (True, True, _nada),
    "red.conectar": (True, True, _red),
    "red.diagnosticar": (False, False, _nada),
    "equipo.info": (False, False, _nada),
    # JC 17/11: bajar una IA más lista (descarga grande: con el «sí» de la persona) y cancelarla (sin ficha)
    "ia.mejorar": (True, True, _ia),
    "ia.cancelar": (False, True, _nada),
    # JC 20/11: la HP LaserJet M1120 MFP no imprimía (hpcups: «Plugin version is not matching»). El complemento de HP,
    # de su web oficial, con su firma comprobada y con el «sí» de la persona (que es aceptar la licencia de HP)
    "impresora.complemento_hp": (True, True, _nada),
    # JC 24/11: la foto del sistema antes de un cambio grande, mirarla y volver a ella (con el «sí» al plan exacto)
    "foto.ver": (False, False, _foto_ver),
    "foto.tomar": (True, True, _foto_tomar),
    "foto.volver": (True, True, _foto_volver),
    # JC 24/11: el celular (KDE Connect). Si el cortafuegos (ufw) está activo, abre solo 1714-1764 y solo para la subred
    # de la conexión de ahora, con el botón (revisión 24/11); cerrarlos no necesita permiso (solo quita reglas suyas)
    "red.celular": (True, True, _red_celular),
    "red.celular_cerrar": (False, True, _nada),
    # JC 25/11: lo mismo para «mis cosas en todos mis equipos» (Syncthing): 22000-22099 tcp/udp y 21027/udp (anuncios
    # en la red de casa), solo para la subred de ahora y con el botón; cerrar solo quita reglas suyas
    "red.equipos": (True, True, _red_celular),
    "red.equipos_cerrar": (False, True, _nada),
    # Beta pública (25/11): la actualización de Markai por internet, firmada (canal.py), con el «sí» de la persona
    "markai.actualizar": (True, True, _markai),
    # JC 27/11: la terminal con permiso. «reto»: el núcleo deja el código de esa orden antes de preguntar (no cambia
    # nada). «root»: la orden exacta, como root, solo con el mismo código (verbos) y su ficha. «parar»: «para» la corta.
    "terminal.reto": (False, False, _terminal),
    "terminal.root": (True, True, _terminal),
    "terminal.parar": (False, False, _nada),
    # JC 29/11: el nivel de una cuenta estándar. «reto»: el núcleo del administrador deja el código antes de preguntar;
    # «nivel»: solo con el mismo código, si quien pide es administrador y la cuenta destino es estándar
    "cuentas.reto": (False, False, _cuenta),
    "cuentas.nivel": (True, True, _cuenta),
}

MAX_ARGS = 4096  # bytes del JSON de argumentos


def leer_args(verbo, args_json):
    """JSON de fuera → argumentos limpios del verbo. Lanza ArgumentosMalos si algo no cuadra."""
    if verbo not in VERBOS:
        raise ArgumentosMalos("verbo desconocido")
    if not isinstance(args_json, str) or len(args_json.encode()) > MAX_ARGS:
        raise ArgumentosMalos("argumentos demasiado largos")
    try:
        args = json.loads(args_json or "{}")
    except ValueError:
        raise ArgumentosMalos("argumentos que no son JSON") from None
    return VERBOS[verbo][2](args)


def canonico(args):
    """La forma única de unos argumentos, para atar la ficha a ellos."""
    return json.dumps(args, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


# ---------- leer lo que dicen los programas (siempre con LC_ALL=C) ----------
def apt_simulacion(salida):
    """Salida de `apt-get -s install|remove …` → (instala, quita)."""
    instala, quita = [], []
    for linea in salida.splitlines():
        m = re.match(r"^(Inst|Remv|Purg) (\S+)", linea)
        if m:
            (instala if m.group(1) == "Inst" else quita).append(m.group(2).split(":")[0])  # sin «:arm64»
    return instala, quita


def apt_estado(linea):
    """Una línea de APT::Status-Fd → (texto para personas, fracción 0-1) o None."""
    partes = linea.strip().split(":", 3)
    if len(partes) < 4 or partes[0] not in ("dlstatus", "pmstatus"):
        return None
    try:
        fraccion = max(0.0, min(float(partes[2]) / 100, 1.0))
    except ValueError:
        return None
    return ("Descargando…" if partes[0] == "dlstatus" else "Instalando…"), fraccion


def dpkg_estado(salida):
    """`dpkg-query -W -f '${db:Status-Abbrev}|${Essential}|${Priority}'` → dict."""
    estado, _, resto = salida.strip().partition("|")
    esencial, _, prioridad = resto.partition("|")
    return {"instalado": estado.startswith("ii"), "esencial": esencial.strip() == "yes",
            "prioridad": prioridad.strip()}


def isenkram(salida):
    """`isenkram-lookup` → lista de paquetes (uno por línea)."""
    return sorted({l.strip() for l in salida.splitlines() if NOMBRE_APT.fullmatch(l.strip())})


def ubuntu_drivers(salida):
    """`ubuntu-drivers list` → lista de paquetes («nvidia-driver-570, (kernel modules provided by …)» → el primero)."""
    nombres = set()
    for linea in salida.splitlines():
        n = linea.split(",")[0].strip()
        if NOMBRE_APT.fullmatch(n):
            nombres.add(n)
    return sorted(nombres)


def firmware_que_falta(salida):
    """Mensajes del núcleo → nombres de firmware que no se pudo cargar."""
    nombres = set()
    for linea in salida.splitlines():
        m = (re.search(r"Direct firmware load for (\S+) failed", linea)
             or re.search(r"firmware: failed to load (\S+)", linea))
        if m:
            nombres.add(m.group(1).strip("()"))
    return sorted(nombres)


def lspci(salida):
    """`lspci -nnk` → dispositivos [{clase, nombre, id, controlador}]."""
    dispositivos, actual = [], None
    for linea in salida.splitlines():
        if linea and not linea[0].isspace():
            m = re.match(r"^\S+ (.+?) \[([0-9a-f]{4})\]: (.+?) \[([0-9a-f]{4}:[0-9a-f]{4})\]", linea)
            actual = None
            if m:
                actual = {"clase": m.group(2), "tipo": m.group(1), "nombre": m.group(3), "id": m.group(4),
                          "controlador": ""}
                dispositivos.append(actual)
        elif actual is not None and "Kernel driver in use:" in linea:
            actual["controlador"] = linea.split(":", 1)[1].strip()
    return dispositivos


# JC 25/11 (Asus, GF117M): Fermi, Kepler y las de antes ya no tienen controlador de NVIDIA para el sistema de hoy;
# funcionan con el libre. El mismo patrón está en v3/nucleo/herramientas.py (NVIDIA_VIEJA).
NVIDIA_VIEJA = re.compile(r"\b(G8\d|G9\d|GT2\d\d|GF1\d\d|GK[12]\d\d)[A-Z]?\b")
_ANIO_NVIDIA = (("G8", 2007), ("G9", 2008), ("GT2", 2009), ("GF117", 2012), ("GF11", 2011), ("GF10", 2010),
                ("GK", 2012))


def anio_nvidia_vieja(dispositivos):
    """El año de la NVIDIA del equipo si ya no tiene controlador (Fermi, Kepler o antes), o None."""
    for x in dispositivos:
        if x["id"].startswith("10de:") and x["clase"][:2] == "03":
            m = NVIDIA_VIEJA.search(x["nombre"])
            if m:
                return next((a for p, a in _ANIO_NVIDIA if m.group(1).startswith(p)), 2012)
    return None


# Clases PCI que a una persona le importan: red, gráfica, sonido, wifi.
CLASES = {"02": "red", "03": "gráfica", "04": "sonido", "0d": "inalámbrico"}


def clasificar(paquetes_isenkram, instalados, de_debian, dispositivos, firmware, arranque_seguro):
    """Los cuatro grupos del flujo de controladores (cuentas-controladores-inicio.md §2.4).
    A) ya funciona · B) se puede instalar ya (Debian, sin compilar) · C) se compila y pide llave con arranque seguro
    · D) no se puede (no está en Debian)."""
    faltan = [p for p in paquetes_isenkram if p not in instalados]
    b = [p for p in faltan if p in de_debian and not CON_LLAVE.search(p)]
    c = [p for p in faltan if p in de_debian and CON_LLAVE.search(p)]
    d = [p for p in faltan if p not in de_debian]
    sin_controlador = [f"{x['nombre']} ({CLASES[x['clase'][:2]]})" for x in dispositivos
                       if x["clase"][:2] in CLASES and not x["controlador"]]
    nvidia = any(x["id"].startswith("10de:") and x["clase"][:2] == "03" for x in dispositivos)
    vieja = anio_nvidia_vieja(dispositivos)
    if vieja:   # JC 25/11: para ella no hay nada que instalar (ni ofrecerlo): lo de NVIDIA sale de las listas
        b = [p for p in b if not p.startswith(("nvidia-", "libnvidia-"))]
        c = [p for p in c if not p.startswith(("nvidia-", "libnvidia-"))]
        d = [p for p in d if not p.startswith(("nvidia-", "libnvidia-"))]
    return {"instalables": b, "con_llave": c, "no_disponibles": d, "sin_controlador": sin_controlador,
            "firmware_que_falta": firmware, "nvidia": nvidia, "nvidia_vieja": vieja, "arranque_seguro": arranque_seguro}


def resumen_controladores(r):
    """Una o dos frases sencillas sobre la revisión."""
    frases = []
    if r["instalables"]:
        frases.append(f"Puedo instalar {len(r['instalables'])} controlador{'es' if len(r['instalables']) > 1 else ''}"
                      f": {', '.join(r['instalables'])}.")
    if r["con_llave"]:
        if r["arranque_seguro"]:
            frases.append("Hay un controlador más que se tiene que compilar; con el arranque seguro activo, al "
                          "reiniciar habría que confirmar una pantalla azul. Eso todavía no lo hago yo.")
        else:
            frases.append(f"También puedo instalar {', '.join(r['con_llave'])}; tarda un poco porque se compila.")
    if r.get("nvidia_vieja"):
        frases.append(f"Tu tarjeta NVIDIA es de {r['nvidia_vieja']}: ya no tiene controlador propio y funciona con el "
                      "del sistema. " + ("No hay nada que instalar." if not (r["instalables"] or r["con_llave"])
                                         else "Para ella no hay nada que instalar."))
    elif r["nvidia"] and not r["con_llave"]:
        frases.append("Tu tarjeta NVIDIA funciona con el controlador libre del sistema (el de NVIDIA no está "
                      "instalado; para las de 2010-2013 NVIDIA ya no lo hace).")
    if r["sin_controlador"]:
        frases.append(f"Sin controlador: {', '.join(r['sin_controlador'][:3])}.")
    if r["firmware_que_falta"] and not r["instalables"]:
        frases.append("Al arrancar faltó algún firmware que el sistema no trae.")
    return " ".join(frases) or "Todo tu equipo funciona con lo que ya trae el sistema."


def nmcli_campos(linea):
    """Una línea de `nmcli -t` → campos (respeta los «\\:» escapados)."""
    return [c.replace("\\:", ":") for c in re.split(r"(?<!\\):", linea)]


def diagnostico_red(general, dispositivos, rfkill, dns_ok):
    """nmcli general + dispositivos + rfkill + si se resuelven nombres → (frase, datos)."""
    estado, conectividad = (nmcli_campos(general.strip()) + ["", ""])[:2]
    devs = []
    for linea in dispositivos.splitlines():
        campos = nmcli_campos(linea)
        if len(campos) >= 4 and campos[1] in ("ethernet", "wifi"):
            devs.append({"dispositivo": campos[0], "tipo": campos[1], "estado": campos[2], "conexion": campos[3]})
    # `rfkill list`: «0: phy0: Wireless LAN» y debajo, con sangría, «Soft blocked: yes|no» y «Hard blocked: …».
    wifi_bloqueado = any("blocked: yes" in bloque for bloque in
                         re.findall(r"Wireless LAN\s*\n((?:[ \t]+.*\n?)*)", rfkill))
    activo = next((d for d in devs if d["estado"] == "connected"), None)
    datos = {"estado": estado, "conectividad": conectividad, "dispositivos": devs, "wifi_bloqueado": wifi_bloqueado,
             "dns": dns_ok}
    if not devs:
        return "No encuentro ninguna tarjeta de red en el equipo.", datos
    if activo is None:
        if wifi_bloqueado:
            return "El wifi está apagado con un botón o una tecla del equipo. Actívalo y lo vuelvo a mirar.", datos
        if any(d["tipo"] == "wifi" for d in devs):
            return "No estás conectado. Puedo buscar redes wifi y conectarte a una.", datos
        return "No estás conectado: revisa que el cable de red esté bien puesto.", datos
    como = f"por wifi a «{activo['conexion']}»" if activo["tipo"] == "wifi" else "por cable"
    if conectividad == "full" and dns_ok:
        return f"Tienes internet {como}. Todo bien.", datos
    if conectividad in ("portal",):
        return f"Estás conectado {como}, pero la red pide entrar en una página antes de dar internet.", datos
    if not dns_ok and conectividad != "none":
        return f"Estás conectado {como}, pero no consigue encontrar las páginas. Puede ser el router.", datos
    return f"Estás conectado {como}, pero sin internet. Prueba a reiniciar el router.", datos


# ---------- el complemento de HP para impresoras (JC 20/11) ----------
VERSION_HPLIP = re.compile(r"^\d{1,2}\.\d{1,2}\.\d{1,2}[a-z]?$")


def _ini(texto, seccion):
    """{clave: valor} de una sección de un .ini sencillo (hplip.conf, hplip.state)."""
    valores, dentro = {}, False
    for linea in str(texto or "").splitlines():
        linea = linea.strip()
        if linea.startswith("[") and linea.endswith("]"):
            dentro = linea[1:-1].strip().lower() == seccion
        elif dentro and "=" in linea and not linea.startswith(("#", ";")):
            k, v = linea.split("=", 1)
            valores[k.strip().lower()] = v.strip()
    return valores


def version_hplip(conf):
    """La versión de HPLIP instalada (/etc/hp/hplip.conf, [hplip] version=3.25.2) si tiene forma de versión; o None."""
    v = _ini(conf, "hplip").get("version", "")
    return v if VERSION_HPLIP.fullmatch(v) else None


def complemento_hp_puesto(estado, version):
    """¿/var/lib/hp/hplip.state dice que el complemento de esta versión está puesto?"""
    p = _ini(estado, "plugin")
    return p.get("installed") == "1" and bool(version) and p.get("version") == version


def desarmar(texto):
    """Llaves PGP en texto (ASCII armor) → los bytes que entiende gpgv como anillo (todas las del texto, seguidas)."""
    import base64
    salida = b""
    for bloque in re.findall(r"-----BEGIN PGP PUBLIC KEY BLOCK-----(.*?)-----END PGP PUBLIC KEY BLOCK-----",
                             str(texto), re.S):
        cuerpo = bloque.strip().split("\n\n", 1)[-1] if "\n\n" in bloque.strip() else bloque
        lineas = [l.strip() for l in cuerpo.strip().splitlines() if l.strip() and not l.strip().startswith("=")
                  and ":" not in l]
        salida += base64.b64decode("".join(lineas))
    return salida


def firma_buena(estado_gpgv, huellas):
    """La salida de «gpgv --status-fd 1»: ¿firma buena (GOODSIG) y válida (VALIDSIG) de una de estas llaves (la huella
    de la subllave que firmó o la de su llave principal, completas, nunca un id corto)?"""
    huellas = {h.upper() for h in huellas}
    bueno = re.search(r"^\[GNUPG:\] GOODSIG ", estado_gpgv or "", re.M)
    for m in re.finditer(r"^\[GNUPG:\] VALIDSIG ([0-9A-F]{40})\b(.*)$", estado_gpgv or "", re.M):
        principal = m.group(2).split()[-1] if m.group(2).split() else ""
        if bueno and (m.group(1) in huellas or principal.upper() in huellas):
            return True
    return False


MAKESELF_LINEAS = re.compile(rb'^[ \t]*offset=`head -n (\d{1,5}) "\$[01]" \| wc -c \| tr -d " "`$', re.M)
MAKESELF_TAMANOS = re.compile(rb'^filesizes="(\d{1,10})"$', re.M)


def makeself(cabecera, total):
    """El complemento de HP es un archivo makeself: un guion de shell y detrás un tar.gz. → (dónde empieza el tar.gz,
    cuánto mide) leyendo la cabecera (sin ejecutarla), o None si no tiene esa forma exacta (un solo trozo, sin
    cifrar, que cabe en el archivo). Asus 23/11: así no se ejecuta el guion de HP como root."""
    cabecera = bytes(cabecera or b"")
    if not cabecera.startswith(b"#!/bin/sh\n") or b"# This script was generated using Makeself" not in cabecera[:400]:
        return None
    lineas = set(MAKESELF_LINEAS.findall(cabecera))
    tamanos = MAKESELF_TAMANOS.findall(cabecera)
    if len(lineas) != 1 or len(tamanos) != 1:
        return None
    n = int(lineas.pop())
    corte = 0
    for _ in range(n):
        corte = cabecera.find(b"\n", corte) + 1
        if corte == 0:
            return None   # la cabecera leída no llega a esas líneas
    tam = int(tamanos[0])
    if tam <= 0 or corte + tam > total or cabecera[corte:corte + 2] != b"\x1f\x8b":
        return None
    return corte, tam
