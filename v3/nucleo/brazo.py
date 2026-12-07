# SPDX-License-Identifier: GPL-3.0-or-later
"""brazo · el cliente de las manos del sistema.

El núcleo nunca toca el sistema directamente: pide «verbos» cerrados al brazo («apps.abrir», «paquetes.instalar»…).
La versión de verdad será `markai-brazo` por D-Bus (root, polkit, permiso de un solo uso firmado, pantalla bloqueada
→ no). Mientras tanto:
  - `BrazoSesion`: lo poco que se puede hacer ya desde la sesión de la persona (abrir programas, volumen, brillo,
    wifi). Lo demás responde «no disponible» con una frase humana.
  - En las pruebas, un brazo falso que apunta cada llamada (prueba_nucleo.py / dobles.py).

Contrato del brazo:
  await permiso(verbo, args)            → ficha de un solo uso para ESA acción con ESOS argumentos (o None)
  await hacer(verbo, args, ficha=None)  → {"ok": bool, "texto": "frase para personas", "deshacer": {...} opcional}
"""
import asyncio
import datetime
import logging
import os
import pathlib
import platform
import re
import secrets
import shlex
import shutil
import signal
import socket
import time
import unicodedata
import urllib.error
import urllib.parse

import catalogo
import fuentes_oficiales   # JC 30/11: lo que no está en la tienda, de la web oficial de su fabricante
import frenos
import herramientas
import impresion
import rutas
from idioma import frase

registro = logging.getLogger("markai.nucleo")


class Brazo:
    async def permiso(self, verbo, args):
        raise NotImplementedError

    async def hacer(self, verbo, args, ficha=None):
        raise NotImplementedError

    async def esta_instalado(self, tipo, paquete):
        """JC 02/12: ¿está instalado de verdad? Solo mira el sistema (instalado.comprobar): True · False · None."""
        import instalado
        return await asyncio.to_thread(instalado.comprobar, tipo, paquete)


# Un temporizador de systemd que salta a su hora (ver _sistema_suspender)
_AL_SEGUNDO = "--timer-property=AccuracySec=100ms"


async def _orden(*argv, espera=10, lanzar=False):
    """Ejecuta una orden (lista de argumentos, nunca un texto para la shell). Devuelve (código, salida).
    lanzar=True: abre un programa. El programa abierto hereda la salida de la orden y no la cierra hasta que
    lo cierran, así que no se lee: solo se espera a que la orden que lo lanza termine."""
    if not shutil.which(argv[0]):
        return None, ""
    try:
        if lanzar:
            proceso = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.DEVNULL,
                                                           stdout=asyncio.subprocess.DEVNULL,
                                                           stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
            return await asyncio.wait_for(proceso.wait(), espera), ""
        proceso = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE,
                                                       stderr=asyncio.subprocess.STDOUT)
        salida, _ = await asyncio.wait_for(proceso.communicate(), espera)
        return proceso.returncode, salida.decode(errors="replace").strip()
    except (OSError, asyncio.TimeoutError) as e:
        registro.warning("orden %s falló: %r", argv[0], e)
        return -1, ""


ENVOLTORIOS = {"python", "python3", "sh", "bash", "dash", "zsh", "perl", "node", "java", "electron", "wine", "gjs",
               "env", "flatpak", "snap", "sudo", "pkexec", "systemd-run", "dbus-launch", "kioclient", "kioclient5",
               "xdg-open", "gtk-launch",
               # revisión 14/11: más intérpretes y lanzadores genéricos (cerrarlos por nombre mataría otras cosas)
               "ruby", "mono", "bwrap", "nice", "ionice", "nohup", "setsid", "stdbuf", "taskset", "kdesu", "kstart",
               "kstart5", "kstart6", "uwsm", "app2unit", "xdg-su", "su", "doas", "busybox", "lua", "php", "tclsh",
               "wish", "qemu"}
INTERPRETE = re.compile(r"^(?:python|pypy|perl|ruby|node|java|lua|php)[0-9.]*$")
# lo que nunca se cierra por nombre, lo diga el lanzador que lo diga: es el propio escritorio
NUNCA_CERRAR = {"plasmashell", "kwin_wayland", "kwin_x11", "ksmserver", "kded6", "kded5", "xwayland", "systemd",
                "pipewire", "wireplumber", "dbus-daemon", "sddm", "polkitd", "networkmanager", "krunner", "init"}
# el lanzador arranca un guion y el programa de verdad se llama distinto (revisión 11/11)
PROCESO_REAL = {"libreoffice": "soffice.bin", "soffice": "soffice.bin", "google-chrome": "chrome",
                "google-chrome-stable": "chrome", "chromium": "chromium", "chromium-browser": "chromium",
                "thunderbird": "thunderbird",
                # Asus 14/11: el Firefox de Mozilla arranca «firefox», que se convierte en «firefox-bin» (comprobado
                # en el sistema de la ISO): «cierra YouTube» decía «no veo el navegador» con él abierto
                "firefox": "firefox-bin"}
# varios lanzadores, un solo proceso: cerrar «Calc» cierra también Writer (revisión 14/11)
PROCESO_COMPARTIDO = {"soffice.bin": "LibreOffice"}
ID_FLATPAK = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+){2,}$")
EJECUTABLES = {".desktop", ".appimage", ".sh", ".run", ".bin", ".exe", ".msi", ".bat", ".jar", ".py", ".pl"}


# lo que se abre como documento desde una memoria USB (allí el permiso de ejecución no dice nada)
SCRIPTS = {".sh", ".bash", ".py", ".pl", ".rb", ".js", ".vbs", ".ps1", ".cmd", ".com", ".scr", ".lnk", ".command",
           ".csh", ".zsh", ".fish", ".php", ".x86_64", ".elf", ".so", ".deb", ".rpm", ".snap", ".flatpakref"}


def _programa_en_memoria(ruta):
    """¿Es un programa (por su tipo o por cómo empieza)? Sin extensión, también se trata como programa."""
    if not ruta.suffix or ruta.suffix.lower() in SCRIPTS:
        return True
    try:
        with open(ruta, "rb") as f:
            inicio = f.read(4)
    except OSError:
        return True
    return inicio.startswith((b"#!", b"\x7fELF", b"MZ"))


def _sin_tildes(texto):
    return "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")


def _no(motivo="no_disponible"):
    return {"ok": False, "motivo": motivo, "texto": frase(motivo)}


ES_PAPELERA = re.compile(r"(?:la |mi )?(?:papelera(?: de reciclaje)?|trash:?|caneca(?: de basura)?)")
CARPETAS_XDG = {"documentos": "DOCUMENTS", "descargas": "DOWNLOAD", "escritorio": "DESKTOP", "imagenes": "PICTURES",
                "fotos": "PICTURES", "musica": "MUSIC", "videos": "VIDEOS"}


IMAGENES_FONDO = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".jxl", ".bmp", ".svg"}


def fondo_actual(config=None):
    """La imagen de fondo de escritorio que hay ahora (la primera de Plasma), o None. Para el «deshacer»."""
    config = pathlib.Path(config or pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config")
                          / "plasma-org.kde.plasma.desktop-appletsrc")
    try:
        texto = config.read_text(errors="ignore")
    except OSError:
        return None
    m = re.search(r"^Image=(?:file://)?(/[^\n]+)$", texto, re.M)
    return pathlib.Path(urllib.parse.unquote(m.group(1).strip()).rstrip("/") or "/") if m else None


class BrazoSesion(Brazo):
    """Lo que ya se puede hacer en la sesión de la persona, sin root. Sin D-Bus todavía."""
    tiene_root = False   # JC 27/11: sin markai-brazo, la terminal no hace nada como administrador

    async def terminal_reto(self, orden, codigo):
        return False

    async def terminal_root(self, orden, codigo):
        return {"ok": False, "motivo": "sin_brazo", "texto": ""}

    async def terminal_parar(self):
        return {"ok": True, "texto": ""}

    async def cuenta_reto(self, cuenta, nivel, codigo):   # JC 29/11: sin el brazo de root no se cambia ninguna cuenta
        return False

    async def cuenta_nivel(self, cuenta, nivel, codigo):
        return {"ok": False, "motivo": "sin_brazo", "texto": ""}

    def __init__(self):
        self._fichas = {}

    async def permiso(self, verbo, args):
        # Provisional: la ficha de verdad la firmará markai-brazo con una clave que el núcleo no tiene.
        ficha = secrets.token_hex(16)
        self._fichas[ficha] = (verbo, dict(args))
        return ficha

    async def hacer(self, verbo, args, ficha=None):
        if ficha is not None and self._fichas.pop(ficha, None) != (verbo, dict(args)):
            return _no("algo_fallo")
        metodo = getattr(self, "_" + verbo.replace(".", "_"), None)
        if metodo is None:
            return _no()
        return await metodo(**args)

    async def _apps_abrir(self, nombre="", **_):
        app = frenos.programa_instalado(nombre)
        if not app:
            return {"ok": False, "texto": f"No encuentro ningún programa que se llame «{nombre}»."}
        if platform.system() == "Darwin":
            codigo, _ = await _orden("open", "-a", app, lanzar=True)
        else:
            codigo, _ = await _orden("gtk-launch", app.removesuffix(".desktop"), lanzar=True)
        if codigo is None:
            return _no()
        if codigo != 0:
            return {"ok": False, "texto": f"No he podido abrir {nombre}."}
        # Comprobar que de verdad abrió (auditoría 11/11: decía «listo» aunque el programa muriera al instante)
        flatpak, procesos = self._proceso(app) if platform.system() != "Darwin" else (None, [])
        if flatpak or procesos:
            for espera in (0.3, 0.7, 1, 1, 1, 1, 1):   # hasta ~6 s: en el Asus la calculadora tardó en salir
                await asyncio.sleep(espera)
                if await self._vivo(flatpak, procesos):
                    break
            else:
                return {"ok": True, "texto": f"Le pedí al sistema que abra {nombre}; está tardando en aparecer."}
        return {"ok": True, "texto": f"Listo, ya puedes usar {nombre}."}

    @staticmethod
    def _campos(lanzador):
        """Los campos de [Desktop Entry] del lanzador (el primero que haya en las carpetas de programas)."""
        for carpeta in frenos.CARPETAS_PROGRAMAS:
            try:
                texto = (carpeta / lanzador).read_text(errors="ignore")
            except OSError:
                continue
            return frenos.campos_lanzador(texto)
        return None

    @staticmethod
    def _orden_del_lanzador(exec_):
        """«Exec=env A=1 "/opt/Mi App/app" --x %U» → ["/opt/Mi App/app", "--x"] (sin variables ni %códigos)."""
        try:
            partes = shlex.split(exec_)
        except ValueError:
            partes = exec_.split()
        partes = [p for p in partes if not re.fullmatch(r"%[a-zA-Z%]", p)]
        while partes and os.path.basename(partes[0]) == "env":   # Audacity y otros: «env VAR=valor programa»
            partes.pop(0)
            while partes and (partes[0].startswith("-") or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", partes[0])):
                if partes.pop(0) in ("-u", "--unset", "-C", "--chdir", "-S") and partes:
                    partes.pop(0)
        return partes

    @staticmethod
    def _de_guion(programa):
        """Si el programa es un guion («#!/bin/sh … exec /usr/lib/x/x-bin»), los programas a los que salta."""
        ruta = programa if os.path.isabs(programa) else shutil.which(programa)
        if not ruta:
            return []
        try:
            with open(ruta, "rb") as f:
                if f.read(2) != b"#!":   # un programa de verdad: no se lee más (listar lee unos 150 lanzadores)
                    return []
                texto = f.read(65536)
        except OSError:
            return []
        saltos = []
        for m in re.finditer(rb"(?m)^\s*exec\s+(?:-\S+\s+)*(\"[^\"]+\"|'[^']+'|\S+)", texto):
            nombre = os.path.basename(m.group(1).decode(errors="ignore").strip("\"'"))
            if nombre and "$" not in nombre and nombre not in saltos:
                saltos.append(nombre)
        return saltos

    @classmethod
    def _proceso(cls, lanzador):
        """Cómo se llama de verdad lo que arranca un lanzador: (id de flatpak o None, [nombres de proceso]).
        Revisión 14/11 (la familia de «firefox» → «firefox-bin»): guiones que saltan a otro programa, «env VAR=…»,
        rutas entre comillas y las apps de Flathub («flatpak run org.x.Y»), que antes no se podían cerrar."""
        campos = cls._campos(lanzador)
        if not campos or not campos.get("Exec"):
            return None, []
        partes = cls._orden_del_lanzador(campos["Exec"])
        if not partes:
            return None, []
        programa = os.path.basename(partes[0])
        if campos.get("X-Flatpak") or programa == "flatpak":
            app_id = campos.get("X-Flatpak", "")
            if not app_id and "run" in partes:
                app_id = next((p for p in partes[partes.index("run") + 1:] if not p.startswith("-")), "")
            return (app_id, []) if ID_FLATPAK.match(app_id) else (None, [])
        nombres = []
        # Firefox: «firefox-bin» y también «firefox» (el de snap o de otra fuente se llama así)
        for candidato in ([PROCESO_REAL.get(programa, programa), programa]
                          + [PROCESO_REAL.get(x, x) for x in cls._de_guion(partes[0])]):
            # intérpretes y envoltorios: «pkill python3» mataría al propio Markai (auditoría 11/11)
            if (candidato in ENVOLTORIOS or INTERPRETE.match(candidato) or candidato.startswith("markai")
                    or candidato.lower() in NUNCA_CERRAR):
                if candidato == programa:
                    return None, []
                continue
            if candidato not in nombres:
                nombres.append(candidato)
        return None, nombres

    @classmethod
    def _ejecutable(cls, lanzador):
        """El programa que arranca un .desktop («Exec=kcalc %u» → kcalc), para poder cerrarlo."""
        _, nombres = cls._proceso(lanzador)
        return nombres[0] if nombres else None

    async def _vivo(self, flatpak, procesos):
        if flatpak:
            return bool(await self._flatpak_abiertos(flatpak))
        for programa in procesos:
            codigo, _ = await _orden("pgrep", "-u", str(os.getuid()), "-x", programa[:15])
            if codigo == 0:
                return True
        return False

    async def _flatpak_abiertos(self, app_id=None):
        """Las apps de Flathub abiertas por esta persona: {id: [pid del arranque del sandbox]}."""
        codigo, salida = await _orden("flatpak", "ps", "--columns=child-pid,application")
        abiertas = {}
        for linea in (salida or "").splitlines() if codigo == 0 else []:
            partes = linea.split()
            if len(partes) >= 2 and partes[0].isdigit() and ID_FLATPAK.match(partes[1]):
                abiertas.setdefault(partes[1], []).append(int(partes[0]))
        return abiertas.get(app_id, []) if app_id else abiertas

    @staticmethod
    def _proceso_mio(pid):
        """El nombre del proceso si es de esta persona; None si no existe o es de otra."""
        try:
            if os.stat(f"/proc/{pid}").st_uid != os.getuid():
                return None
            return pathlib.Path(f"/proc/{pid}/comm").read_text().strip()
        except OSError:
            return None

    async def _cerrar_flatpak(self, app_id, nombre):
        pids = await self._flatpak_abiertos(app_id)
        if not pids:
            return {"ok": True, "texto": f"No veo abierta la ventana de {nombre}."}
        for pid in pids:
            comm = self._proceso_mio(pid)
            if comm is None:
                continue
            if comm == "bwrap":
                # el primer proceso del sandbox es su «init»: la señal educada va a lo que arrancó dentro
                await _orden("pkill", "-TERM", "-u", str(os.getuid()), "-P", str(pid))
            else:
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
        return await self._cerrado(app_id, [], nombre)

    async def _cerrado(self, flatpak, procesos, nombre):
        """Tras la señal: ¿se cerró de verdad? (nada de «Listo, cerré…» si sigue abierto)."""
        for espera in (0.3, 0.7, 1):
            await asyncio.sleep(espera)
            if not await self._vivo(flatpak, procesos):
                return {"ok": True, "texto": f"Listo, cerré {nombre}."}
        return {"ok": True, "texto": f"Le pedí a {nombre} que se cierre, pero sigue abierto: quizá te está preguntando "
                                     "algo en su ventana."}

    async def _apps_cerrar(self, nombre="", **_):
        """Asus 11/11: «cierra la calculadora» decía «no disponible» (cerrar no existía). Se cierra con educación
        (SIGTERM), solo los programas de esta persona."""
        nombre = frenos.a_cerrar(nombre)   # «cierra YouTube» → el navegador; «cierra documentos» → las carpetas
        app = frenos.programa_instalado(nombre)
        if not app:
            return {"ok": False, "texto": f"No encuentro ningún programa que se llame «{nombre}»."}
        nombre = {"navegador": "el navegador", "calculadora": "la calculadora",
                  "dolphin": "las ventanas de carpetas"}.get(nombre, nombre)
        if platform.system() == "Darwin":
            codigo, _ = await _orden("osascript", "-e", f'quit app "{app}"')
            return {"ok": codigo == 0, "texto": f"Listo, cerré {nombre}." if codigo == 0 else f"No he podido cerrar {nombre}."}
        flatpak, procesos = self._proceso(app)
        if flatpak:
            return await self._cerrar_flatpak(flatpak, nombre)
        if not procesos:
            return {"ok": False, "texto": f"No sé cerrar {nombre} desde aquí; ciérralo con la ✕ de su ventana."}
        if procesos[0] in PROCESO_COMPARTIDO:   # «cierra Calc» cierra todo LibreOffice: que se sepa
            nombre = f"{PROCESO_COMPARTIDO[procesos[0]]} (con todos sus documentos abiertos)"
        senal = False
        for programa in procesos:
            codigo, _ = await _orden("pkill", "-TERM", "-u", str(os.getuid()), "-x", programa[:15])
            if codigo is None:
                return _no()
            if codigo == 0:
                senal = True
            elif codigo != 1:
                return {"ok": False, "texto": f"No he podido cerrar {nombre}."}
        if not senal:
            return {"ok": True, "texto": f"No veo abierta la ventana de {nombre}."}
        return await self._cerrado(None, procesos, nombre)

    async def _apps_cerrar_ventanas(self, nombre="", ids=None, nombres=None, **_):
        """JC 20/11: cierra esas ventanas como su ✕ (cada programa pregunta si guardar) y cuenta solo las que de verdad
        se cerraron: las que siguen abiertas al rato están preguntando si guardar."""
        import ventanas
        ids = [str(i) for i in (ids or []) if ventanas.ID_VENTANA.fullmatch(str(i))]
        if not ids:
            return {"ok": True, "texto": frase("ventanas_ninguna")}
        if not await asyncio.to_thread(ventanas.cerrar, ids):
            return {"ok": False, "texto": frase("ventanas_no_pude")}
        quedan = ids
        for espera in (0.4, 0.6, 1.0):
            await asyncio.sleep(espera)
            ahora = await asyncio.to_thread(ventanas.lista)
            if ahora is None:
                return {"ok": True, "texto": frase("ventanas_pedido", n=len(ids))}   # no se puede comprobar
            vivas = {v["id"] for v in ahora}
            quedan = [i for i in ids if i in vivas]
            if not quedan:
                break
        cerradas = len(ids) - len(quedan)
        if not quedan:
            return {"ok": True, "texto": frase("ventanas_cerradas", n=cerradas) if cerradas > 1 else
                    frase("ventana_cerrada")}
        if not cerradas:
            return {"ok": False, "texto": frase("ventanas_preguntan", n=len(quedan))}
        return {"ok": True, "texto": frase("ventanas_algunas", n=cerradas, m=len(quedan))}

    async def _apps_listar(self, **_):
        """Qué programas tiene abiertos la persona (los que tienen lanzador), sin root."""
        codigo, salida = await _orden("ps", "-u", str(os.getuid()), "-o", "comm=")
        if codigo is None:
            return _no()
        vivos = {linea.strip() for linea in salida.splitlines() if linea.strip()}   # «Isolated Web Co» lleva espacios
        flatpaks = set(await self._flatpak_abiertos())
        abiertos = await asyncio.to_thread(self._abiertos, vivos, flatpaks)   # leer los lanzadores no frena al núcleo
        if not abiertos:
            return {"ok": True, "texto": "No veo programas abiertos."}
        return {"ok": True, "texto": "Tienes abiertos: " + ", ".join(abiertos[:12]) + "."}

    def _abiertos(self, vivos, flatpaks=frozenset()):
        """Programas visibles (con lanzador que se ve en el menú) cuyo proceso está vivo, con su nombre en español.
        Un proceso, un nombre: LibreOffice no sale cinco veces ni las Preferencias dos (revisión 14/11)."""
        abiertos, vistos = [], set()
        for carpeta in frenos.CARPETAS_PROGRAMAS:
            for lanzador in sorted(carpeta.glob("*.desktop")) if carpeta.is_dir() else []:
                try:
                    campos = frenos.campos_lanzador(lanzador.read_text(errors="ignore"))
                except OSError:
                    continue
                if (campos.get("Type") != "Application" or campos.get("NoDisplay") == "true"
                        or campos.get("Hidden") == "true" or not frenos.se_ve_aqui(campos)):
                    continue
                flatpak, procesos = self._proceso(lanzador.name)
                vivo = [p for p in procesos if p[:15] in vivos]
                if flatpak and flatpak in flatpaks:
                    clave = flatpak
                elif vivo:
                    clave = vivo[0]
                else:
                    continue
                if clave in vistos:
                    continue
                vistos.add(clave)
                nombre = PROCESO_COMPARTIDO.get(clave) or campos.get("Name[es]") or campos.get("Name") or clave
                if nombre not in abiertos and not nombre.lower().startswith("markai"):
                    abiertos.append(nombre)
        return abiertos

    async def _red_listar(self, **_):
        """Las redes wifi que se ven, de más a menos señal."""
        # sin volver a escanear: en tarjetas viejas un escaneo tarda 5-10 s (revisión 11/11)
        codigo, salida = await _orden("nmcli", "-t", "-f", "SSID,SIGNAL,IN-USE", "dev", "wifi", "list", "--rescan", "no",
                                      espera=15)
        if codigo is None:
            return _no()
        redes = {}
        for linea in salida.splitlines():
            partes = linea.replace("\\:", "\0").split(":")
            if len(partes) >= 2 and partes[0].strip():
                nombre = partes[0].replace("\0", ":")
                senal = int(partes[1]) if partes[1].isdigit() else 0
                redes[nombre] = max(redes.get(nombre, 0), senal)
        if not redes:
            return {"ok": True, "texto": "No veo redes wifi cerca."}
        orden = sorted(redes, key=redes.get, reverse=True)[:8]
        return {"ok": True, "texto": "Redes que veo: " + ", ".join(f"{r} ({redes[r]} %)" for r in orden) + "."}

    async def _equipo_mejorar_ia(self, **_):
        # Bajar una IA y cambiar la del equipo es cosa de root: lo hace el brazo del sistema (BrazoDBus → ia.mejorar).
        # Sin él (fuera de Markai OS), se dice claro.
        return {"ok": False, "texto": frase("mejorar_ia_sin_sistema")}

    async def _paquetes_buscar(self, nombre="", **_):
        """«Busca un programa para editar fotos»: la lista curada y, si no hay nada, el catálogo del sistema."""
        opciones = catalogo.buscar(nombre)
        oficial = fuentes_oficiales.de_nombre(nombre)
        if not opciones and oficial and not fuentes_oficiales.RECETAS[oficial].get("tienda"):
            # JC 30/11 (Asus 2912): «busca AnyDesk» ofrecía el de Flathub «sin verificar». Ese programa, de la web
            # oficial de su fabricante (instalarlo sigue con su «sí» y la orden a la vista)
            r = fuentes_oficiales.RECETAS[oficial]
            opciones = [(r["nombre"], oficial, f"de su web oficial ({r['web']})")]
        if not opciones and 0 < len(str(nombre or "").split()) <= 3:
            # JC 30/11 (Asus): «quiero AnyDesk» ofrecía Remmina. Si nombra un programa que existe (Ubuntu o Flathub),
            # se ofrece ESE, no otro parecido
            hallado = await asyncio.to_thread(catalogo.resolver, nombre)
            if hallado:
                opciones = [(hallado["nombre"], hallado["paquete"], "el programa que pediste")]
        if not opciones and platform.system() == "Linux":
            palabras = [p for p in rutas.normal(nombre).split() if len(p) > 3][:3]
            if palabras:
                _, salida = await _orden("appstreamcli", "search", *palabras, espera=15)
                opciones = catalogo.appstream(salida)
        # JC 19/11: una lista para tocar o nombrar (instalar sigue con su «sí»); si no hay nada, qué tipos hay
        return catalogo.elegir(nombre, opciones) if opciones else {"ok": True, "texto": catalogo.texto(opciones)}

    async def _archivos_abrir(self, archivo="", **_):
        if ES_PAPELERA.fullmatch(rutas.normal(str(archivo)).strip(" /")):
            return await self._abrir_papelera()
        ruta = frenos.dentro_de(herramientas.TRABAJO, archivo) or frenos.en_memoria(archivo)   # o la memoria USB
        clave = CARPETAS_XDG.get(rutas.normal(str(archivo)).strip(" /").lower())
        if clave and (ruta is None or not ruta.exists()):  # «Documentos» en cualquier idioma del sistema
            codigo, salida = await _orden("xdg-user-dir", clave)
            if codigo == 0 and salida.strip():
                ruta = frenos.dentro_de(herramientas.TRABAJO, salida.strip())
        # Asus 10/11: «abre documentos» no encontraba nada (solo se abrían archivos, no carpetas)
        if ruta is None or not (ruta.is_file() or ruta.is_dir()):
            return {"ok": False, "texto": f"No encuentro «{archivo}»."}
        # Lo que al abrirse ejecuta algo (un .desktop o un programa descargado de un adjunto): no se abre
        # (auditoría 11/11)
        # En una memoria USB (exFAT, NTFS) todo sale con permiso de ejecución: ahí se mira qué es de verdad (revisión
        # 16/11: no se abría ningún documento de la memoria)
        en_usb = frenos.memoria_de(ruta) is not None
        if ruta.is_file() and (ruta.suffix.lower() in EJECUTABLES | frenos.LANZADORES or (
                _programa_en_memoria(ruta) if en_usb else os.access(ruta, os.X_OK))):
            return {"ok": False, "texto": f"«{ruta.name}» es un programa, no un documento: por seguridad no lo abro yo."}
        codigo, _ = await _orden("open" if platform.system() == "Darwin" else "xdg-open", str(ruta), lanzar=True)
        if codigo is None:
            return _no()
        nombre = "tu carpeta personal" if ruta == herramientas.TRABAJO.resolve() else \
            frenos.nombre_memoria(ruta) if frenos.memoria_de(ruta) == ruta else ruta.name
        return {"ok": codigo == 0, "texto": f"Listo, ya tienes {nombre} en pantalla." if codigo == 0 else "No he podido abrirlo."}

    async def _abrir_papelera(self):
        """«Abre la papelera» (Asus 19/11: no funcionaba): la de verdad, trash:/, en Dolphin (lo que abra trash:/)."""
        # lanzadores que vuelven enseguida (dolphin a secas se quedaría abierto y la orden no acabaría)
        for argv in (("kioclient", "exec", "trash:/"), ("kioclient6", "exec", "trash:/"), ("xdg-open", "trash:/"),
                     ("gio", "open", "trash:///")):
            if shutil.which(argv[0]):
                codigo, _ = await _orden(*argv, lanzar=True)
                if codigo == 0:
                    n = frenos.en_papelera(herramientas.TRABAJO)
                    return {"ok": True, "texto": "Te abrí la papelera." + (
                        " Está vacía." if n == 0 else f" Tiene {n} cosa{'s' if n != 1 else ''}.")}
        return {"ok": False, "texto": "No he podido abrir la papelera."}

    async def _sistema_volumen(self, modo="subir", nivel="", **_):
        """Lupa 30/11: subir o poner con el sonido silenciado decía «Volumen más alto» y no sonaba nada. Al subir o
        poner se quita el silencio; nunca pasa del 100 % (más distorsiona) y se dice el nivel que quedó."""
        destino = "@DEFAULT_AUDIO_SINK@"
        orden = {"subir": ("set-volume", "-l", "1.0", destino, "5%+"), "bajar": ("set-volume", destino, "5%-"),
                 "silenciar": ("set-mute", destino, "1"), "activar": ("set-mute", destino, "0"),
                 "poner": ("set-volume", "-l", "1.0", destino, f"{min(max(int(nivel or 50), 0), 100)}%")}.get(modo)
        if orden is None or (modo == "poner" and not str(nivel).isdigit()):
            return {"ok": False, "texto": "Dime si lo subo, lo bajo o a cuánto lo pongo."}
        antes = await self._volumen_ahora() if modo in ("subir", "bajar", "poner") else None
        callado = bool(antes and antes[1])
        if callado and modo in ("subir", "poner"):
            await _orden("wpctl", "set-mute", destino, "0")
        codigo, _ = await _orden("wpctl", *orden)
        if codigo is None:
            return _no()
        if codigo != 0:
            return {"ok": False, "texto": "No he podido cambiar el volumen."}
        textos = {"subir": "Volumen más alto.", "bajar": "Volumen más bajo.", "silenciar": "Sonido silenciado.",
                  "activar": "Sonido activado.", "poner": f"Volumen al {nivel} %."}
        texto = textos[modo]
        despues = await self._volumen_ahora() if modo in ("subir", "bajar", "poner") else None
        if despues:
            texto = f"Volumen al {despues[0]} %."
            if despues[1]:   # sigue callado (al bajar, o no se pudo quitar el silencio): se dice, no se calla
                texto += " El sonido está silenciado: dime «activa el sonido» para oírlo."
            elif callado:
                texto = "Quité el silencio. " + texto
        return {"ok": True, "texto": texto}

    @staticmethod
    async def _volumen_ahora():
        """(nivel en %, silenciado) de la salida de sonido, o None si no se puede leer («Volume: 0.45 [MUTED]»)."""
        codigo, salida = await _orden("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
        m = re.search(r"Volume:\s*([\d.]+)", salida or "") if codigo == 0 else None
        if not m:
            return None
        return round(float(m.group(1)) * 100), "MUTED" in salida

    async def _sistema_bloquear(self, **_):
        codigo, _ = await _orden("loginctl", "lock-session")
        return _no() if codigo is None else {"ok": codigo == 0, "texto": "Pantalla bloqueada." if codigo == 0
                                              else "No he podido bloquear la pantalla."}

    async def _sistema_suspender(self, **_):
        # Asus 17/11 (registro): el temporizador de «apaga el equipo» se pidió a las 10:40:03 y saltó a las 10:40:21.
        # Los temporizadores de systemd se agrupan dentro de un minuto (AccuracySec=1min) para ahorrar: apagar podía
        # tardar hasta un minuto y parecía que no hacía caso. Con _AL_SEGUNDO salta a su hora.
        # con un respiro (temporizador de systemd) para que se vea la respuesta antes
        codigo, _ = await _orden("systemd-run", "--user", "--on-active=2", _AL_SEGUNDO, "systemctl", "suspend")
        return _no() if codigo is None else {"ok": codigo == 0, "texto": "Lo pongo a dormir. Toca una tecla para volver."}

    async def _sistema_apagar(self, **_):
        codigo, _ = await _orden("systemd-run", "--user", "--on-active=3", _AL_SEGUNDO, "systemctl", "poweroff")
        return _no() if codigo is None else {"ok": codigo == 0, "texto": "Apagando el equipo. Hasta luego."}

    async def _sistema_reiniciar(self, **_):
        codigo, _ = await _orden("systemd-run", "--user", "--on-active=3", _AL_SEGUNDO, "systemctl", "reboot")
        return _no() if codigo is None else {"ok": codigo == 0, "texto": "Reiniciando el equipo. Vuelvo enseguida."}

    async def _sistema_quitar_zoom(self, **_):
        # el atajo «tamaño real» del efecto Zoom de KWin (lo mismo que Meta+0)
        codigo, _ = await _orden("gdbus", "call", "--session", "--dest", "org.kde.kglobalaccel", "--object-path",
                                 "/component/kwin", "--method", "org.kde.kglobalaccel.Component.invokeShortcut",
                                 "view_actual_size")
        return _no() if codigo is None else {"ok": codigo == 0, "texto": "Listo, la pantalla vuelve a su tamaño." if codigo == 0
                                              else "No he podido quitar el zoom. Prueba con la tecla Windows y el 0."}

    async def _sistema_captura(self, **_):
        """Toda la pantalla, sin ventanas de por medio, a Imágenes/Capturas (el nombre lleva la hora). Imágenes es la
        de verdad de la persona (Pictures en un sistema en inglés: Asus 17/11)."""
        imagenes = herramientas.carpeta_de("PICTURES")
        carpeta = imagenes / "Capturas"
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / time.strftime("Captura %Y-%m-%d %H.%M.%S.png")
        await asyncio.sleep(0.6)  # que la barra se esconda antes de la foto
        codigo, _ = await _orden("spectacle", "-b", "-n", "-f", "-o", str(ruta), espera=15)
        if codigo is None:
            return _no()
        if codigo != 0 or not ruta.exists():
            return {"ok": False, "texto": "No he podido hacer la captura."}
        return {"ok": True, "texto": f"Captura guardada en {imagenes.name}/Capturas ({ruta.name}).",
                "datos": {"archivo": str(ruta)}}

    @staticmethod
    def _duracion(n):
        """1500 → «25 min»; 3690 → «1 h 1 min 30 s»."""
        n = max(0, int(n))
        partes = ([f"{n // 3600} h"] if n >= 3600 else []) + ([f"{n % 3600 // 60} min"] if n % 3600 >= 60 else []) \
            + ([f"{n % 60} s"] if n % 60 or n < 60 else [])
        return " ".join(partes)

    async def _sistema_temporizador(self, segundos="", **_):
        """Un aviso dentro de N segundos, aunque se cierre la barra (temporizador de systemd).
        Lupa 30/11: sonaba 3 pitidos y un aviso que se iba solo. Ahora es la alarma de los recordatorios
        (v3/sistema/alarma: abre la barra y suena hasta que se atiende). El nombre lleva cuándo acaba y cuánto era
        (markai-temporizador-<fin>-<segundos>): así se puede ver, preguntar «¿cuánto falta?» y quitar."""
        if not str(segundos).isdigit() or not 0 < int(segundos) <= 86400:
            return {"ok": False, "texto": "Dime cuánto tiempo: por ejemplo, 5 minutos."}
        n = int(segundos)
        cuanto = self._duracion(n)
        fin = int(time.time()) + n
        codigo, _ = await _orden("systemd-run", "--user", "--collect", f"--unit=markai-temporizador-{fin}-{n}",
                                 f"--description=Markai · temporizador de {cuanto}", f"--on-active={n}",
                                 "--timer-property=AccuracySec=1s", "/usr/bin/python3",
                                 "/usr/lib/markai/v3/sistema/alarma", "", f"Se acabó el tiempo ({cuanto}).")
        if codigo is None:
            return _no()
        return {"ok": codigo == 0, "texto": f"Listo, te aviso en {cuanto}." if codigo == 0
                else "No he podido poner el temporizador."}

    async def _temporizadores(self):
        """[(unidad, fin, segundos)] de los temporizadores que aún no han sonado, el que acaba antes primero."""
        codigo, salida = await _orden("systemctl", "--user", "list-units", "--plain", "--no-legend",
                                      "markai-temporizador-*.timer")
        if codigo is None:
            return None
        ahora = time.time()
        vistos = {}
        for m in re.finditer(r"\b(markai-temporizador-(\d+)-(\d+))\.timer\b", salida or ""):
            if int(m.group(2)) > ahora:   # el que ya sonó no cuenta
                vistos[m.group(1)] = (m.group(1), int(m.group(2)), int(m.group(3)))
        return sorted(vistos.values(), key=lambda t: t[1])

    async def _sistema_temporizadores(self, **_):
        """«¿Cuánto falta?», «¿qué temporizadores tengo?»."""
        lista = await self._temporizadores()
        if lista is None:
            return _no()
        if not lista:
            return {"ok": True, "texto": "No tienes ningún temporizador puesto."}
        ahora = time.time()
        if len(lista) == 1:
            _, fin, n = lista[0]
            return {"ok": True, "texto": f"Faltan {self._duracion(round(fin - ahora))} (el temporizador de "
                                         f"{self._duracion(n)})."}
        return {"ok": True, "texto": f"Tienes {len(lista)} temporizadores: " + "; ".join(
            f"el de {self._duracion(n)}, faltan {self._duracion(round(fin - ahora))}" for _, fin, n in lista) + "."}

    async def _sistema_quitar_temporizador(self, que="", **_):
        """«Quita el temporizador» (o «el de 10 minutos», «todos»). Con «deshacer»: lo vuelve a poner con lo que
        le faltaba."""
        lista = await self._temporizadores()
        if lista is None:
            return _no()
        if not lista:
            return {"ok": False, "texto": "No tienes ningún temporizador puesto."}
        dicho = _sin_tildes(que)
        if re.search(r"\btod[oa]s\b", dicho):
            elegidos = lista
        elif len(lista) == 1:
            elegidos = lista
        else:
            numero = re.search(r"(\d+)\s*(h|hora|min|minuto|s|seg)", dicho)
            elegidos = []
            if numero:
                unidad = {"h": 3600, "hora": 3600, "min": 60, "minuto": 60}.get(numero.group(2), 1)
                elegidos = [t for t in lista if t[2] == int(numero.group(1)) * unidad]
            if len(elegidos) != 1:
                return {"ok": False, "texto": "Tienes varios: " + "; ".join(
                    f"el de {self._duracion(n)}" for _, _, n in lista) + ". ¿Cuál quito? (o dime «todos»)."}
        ahora = time.time()
        for unidad, _, _ in elegidos:
            await _orden("systemctl", "--user", "stop", f"{unidad}.timer")
        if len(elegidos) > 1:
            return {"ok": True, "texto": f"Quitados los {len(elegidos)} temporizadores."}
        _, fin, n = elegidos[0]
        falta = max(1, round(fin - ahora))
        return {"ok": True, "texto": f"Quitado el temporizador de {self._duracion(n)}. Si fue sin querer, dime «deshaz».",
                "deshacer": {"herramienta": "sistema", "accion": "temporizador", "args": {"segundos": str(falta)}}}

    async def _sistema_tema(self, que="", modo="", **_):
        """Lupa 30/11: «pon el tema oscuro» ponía música en YouTube. Lo mismo que los botones «Claro» y «Oscuro» de
        Preferencias → Apariencia: el aspecto de Markai (org.markai.os u org.markai.os.claro) y luego el vidrio
        (efectos --reponer-vidrio, como hace el servicio markai-vidrio al cambiarlo a mano). Con «deshacer»."""
        modo = "claro" if re.search(r"clar|dia|luz|blanc", _sin_tildes(f"{que} {modo}")) else "oscuro"
        aspecto = {"claro": "org.markai.os.claro", "oscuro": "org.markai.os"}[modo]
        aspectos = pathlib.Path(os.environ.get("MARKAI_ASPECTOS", "/usr/share/plasma/look-and-feel"))
        if not (aspectos / aspecto).is_dir():
            return {"ok": False, "texto": f"Este equipo no tiene el tema {modo} de Markai."}
        kdeglobals = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "kdeglobals"
        try:
            m = re.search(r"^LookAndFeelPackage=(.+)$", kdeglobals.read_text(), re.M)
        except OSError:
            m = None
        antes = m.group(1).strip() if m else ""
        if antes == aspecto:
            return {"ok": True, "texto": f"Ya tienes el tema {modo}."}
        codigo, _ = await _orden("plasma-apply-lookandfeel", "-a", aspecto, espera=30)
        if codigo is None:
            return _no()
        if codigo != 0:
            return {"ok": False, "texto": f"No he podido poner el tema {modo}. Prueba en Preferencias → Apariencia."}
        efectos = os.environ.get("MARKAI_EFECTOS", "/usr/lib/markai/efectos")
        if os.access(efectos, os.X_OK):
            await _orden(efectos, "--reponer-vidrio", espera=30)
        otro = "oscuro" if modo == "claro" else "claro"
        return {"ok": True, "texto": f"Listo, tema {modo}.",
                "deshacer": {"herramienta": "sistema", "accion": "tema", "args": {"que": otro}}}

    async def _sistema_fondo_escritorio(self, archivo="", **_):
        """JC 05/12: «descarga una imagen de Spider-Man y ponla de fondo» → «no puedo». Lo mismo que el clic derecho
        «Poner como fondo de escritorio» (plasma-apply-wallpaperimage), con «deshacer» (vuelve el de antes, que puede
        ser uno de los que trae el sistema). Sin archivo («cambia el fondo»): abre la ventana de los fondos."""
        if not str(archivo or "").strip():
            # JC 07/12 (beta 0512): «te muestro para escoger» y no salía nada: markai-fondo es «poner ESTA imagen de
            # fondo» y sin imagen no hace nada. La ventana de elegir es la página «Fondo de pantalla» de Plasma
            codigo, _ = await _orden("kcmshell6", "kcm_wallpaper", lanzar=True)
            if codigo is None:
                return _no()
            return ({"ok": True, "texto": "Te abro los fondos: elige el que quieras."} if codigo == 0 else
                    {"ok": False, "texto": "No he podido abrir los fondos. Clic derecho en el escritorio → "
                                           "«Configurar escritorio y fondo»."})
        del_sistema = frenos.fondo_del_sistema(archivo)
        ruta = del_sistema or frenos.dentro_de(herramientas.TRABAJO, archivo)
        if ruta is None or not (ruta.is_file() or del_sistema):
            return {"ok": False, "texto": f"No encuentro «{archivo}»."}
        if not del_sistema and ruta.suffix.lower() not in IMAGENES_FONDO:
            return {"ok": False, "texto": f"«{ruta.name}» no es una imagen: el fondo tiene que ser una foto o imagen."}
        antes = fondo_actual()
        codigo, _ = await _orden("plasma-apply-wallpaperimage", str(ruta), espera=30)
        if codigo is None:
            return _no()
        if codigo != 0:
            return {"ok": False, "texto": "No he podido ponerla de fondo. Prueba con clic derecho en la imagen → "
                                          "«Poner como fondo de escritorio»."}
        hecho = {"ok": True, "texto": f"Listo, «{ruta.name}» de fondo de escritorio."}
        # el de antes: una imagen tuya o uno de serie (imagen o carpeta de fondo, como el de Markai)
        if antes and antes != ruta and (frenos.fondo_del_sistema(antes) or antes.is_file()):
            hecho["deshacer"] = {"herramienta": "sistema", "accion": "fondo_escritorio", "args": {"archivo": str(antes)}}
        return hecho

    async def _web_abrir(self, url="", **_):
        codigo, _ = await _orden("xdg-open", str(url), lanzar=True)
        if codigo is None:
            return _no()
        sitio = (urllib.parse.urlsplit(str(url)).hostname or "la web").removeprefix("www.")
        return {"ok": codigo == 0, "texto": f"Te abro {sitio}." if codigo == 0 else "No he podido abrir el navegador."}

    # ---------- recordatorios: un temporizador de systemd de la persona, que sobrevive a reiniciar ----------
    RECORDATORIOS = pathlib.Path.home() / ".config" / "systemd" / "user"

    @staticmethod
    def _escapar(texto):
        """Para una línea ExecStart entre comillas: sin saltos ni controles; \\, \", % y $ escapados."""
        texto = "".join(c for c in str(texto) if c.isprintable())[:200]
        return texto.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$")

    async def _sistema_recordatorio(self, cuando="", que="", **_):
        momento = None
        for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):  # con segundos: «en 1 minuto» (fechas.momento)
            try:
                momento = datetime.datetime.strptime(str(cuando).strip(), formato).replace(microsecond=0)
                break
            except ValueError:
                pass
        if momento is None:
            return {"ok": False, "texto": "Dime cuándo: por ejemplo, «mañana a las 9»."}
        ahora = datetime.datetime.now()
        if ahora - datetime.timedelta(minutes=3) < momento <= ahora + datetime.timedelta(seconds=5):
            # se pasó mientras se pensaba o se confirmaba: suena enseguida en vez de perderse
            momento = (ahora + datetime.timedelta(seconds=5)).replace(microsecond=0)
        if momento <= ahora or not str(que).strip():
            return {"ok": False, "texto": "Dime qué te recuerdo y para cuándo (más tarde que ahora)."}
        nombre = f"markai-recordatorio-{int(time.time() * 1000)}-{secrets.token_hex(2)}"   # dos seguidos (una cita)
        texto = self._escapar(que)
        descripcion = "".join(c for c in str(que) if c.isprintable())[:200].replace("%", "%%")  # aquí solo cuenta el %
        self.RECORDATORIOS.mkdir(parents=True, exist_ok=True)
        (self.RECORDATORIOS / f"{nombre}.service").write_text(
            f"[Unit]\nDescription=Markai · recordatorio: {descripcion}\n\n[Service]\nType=oneshot\n"
            # la alarma (v3/sistema/alarma): abre la barra con el recordatorio y suena hasta que se atiende
            f'ExecStart=/usr/bin/python3 /usr/lib/markai/v3/sistema/alarma "{momento:%Y-%m-%d %H:%M}" "{texto}"\n'
            f"ExecStartPost=-/usr/bin/systemctl --user disable {nombre}.timer\n"
            f"ExecStartPost=-/usr/bin/rm -f %h/.config/systemd/user/{nombre}.timer %h/.config/systemd/user/{nombre}.service\n")
        (self.RECORDATORIOS / f"{nombre}.timer").write_text(
            f"[Unit]\nDescription=Markai · recordatorio: {descripcion}\n\n[Timer]\nOnCalendar={momento:%Y-%m-%d %H:%M:%S}\n"
            "Persistent=true\nAccuracySec=1s\n\n[Install]\nWantedBy=timers.target\n")
        await _orden("systemctl", "--user", "daemon-reload")
        codigo, _ = await _orden("systemctl", "--user", "enable", "--now", f"{nombre}.timer")
        if codigo is None:
            return _no()
        if codigo != 0:
            return {"ok": False, "texto": "No he podido poner el recordatorio."}
        dias = (momento.date() - datetime.date.today()).days
        dia = {0: "hoy", 1: "mañana", 2: "pasado mañana"}.get(dias, f"el {momento:%d/%m}")
        hora = f"{momento.hour % 12 or 12}:{momento:%M} {'a. m.' if momento.hour < 12 else 'p. m.'}"
        return {"ok": True, "texto": f"Listo: {dia} a las {hora} te recuerdo «{que}».", "datos": {"unidad": nombre}}

    async def _sistema_quitar_aviso(self, unidad="", **_):
        """Quita un recordatorio por su nombre (los avisos de una cita que se quita o se mueve: secretaria). Solo los
        de Markai de una vez; nada más."""
        if not re.fullmatch(r"markai-recordatorio-\d+(?:-[0-9a-f]{4})?", str(unidad)):
            return {"ok": False, "texto": "Ese aviso no es de Markai."}
        await _orden("systemctl", "--user", "disable", "--now", f"{unidad}.timer")
        for f in (f"{unidad}.timer", f"{unidad}.service"):
            (self.RECORDATORIOS / f).unlink(missing_ok=True)
        await _orden("systemctl", "--user", "daemon-reload")
        return {"ok": True, "texto": ""}

    async def _sistema_resumen(self, hora="08:00", que="", **_):
        """El resumen de cada mañana (v3/sistema/resumen, lo compone manana.py) a esa hora; «no» lo quita. `que`: lo
        dicho junto («con el clima de Cali»): el clima solo entra si lo pidió."""
        import manana
        nombre = "markai-resumen"
        if str(hora).strip().lower() in ("no", "quitar", "nunca"):
            await _orden("systemctl", "--user", "disable", "--now", f"{nombre}.timer")
            for f in (f"{nombre}.timer", f"{nombre}.service"):
                (self.RECORDATORIOS / f).unlink(missing_ok=True)
            await _orden("systemctl", "--user", "daemon-reload")
            return {"ok": True, "texto": "Quitado: ya no te doy el resumen de la mañana."}
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(hora).strip())
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            return {"ok": False, "texto": "Dime a qué hora: por ejemplo, «cada mañana a las 8»."}
        h, mi = int(m.group(1)), int(m.group(2))
        clima, lugar = manana.con_clima(que)
        try:
            manana.guardar_ajustes(clima=clima, lugar=lugar if clima else "")
        except OSError:
            clima = False
        self.RECORDATORIOS.mkdir(parents=True, exist_ok=True)
        (self.RECORDATORIOS / f"{nombre}.service").write_text(
            "[Unit]\nDescription=Markai · resumen de la mañana\nAfter=markai-nucleo.service\n\n[Service]\n"
            "Type=oneshot\nExecStart=/usr/bin/python3 /usr/lib/markai/v3/sistema/resumen\n")
        (self.RECORDATORIOS / f"{nombre}.timer").write_text(
            f"[Unit]\nDescription=Markai · resumen de la mañana\n\n[Timer]\nOnCalendar=*-*-* {h:02d}:{mi:02d}:00\n"
            "Persistent=true\n\n[Install]\nWantedBy=timers.target\n")
        await _orden("systemctl", "--user", "daemon-reload")
        codigo, _ = await _orden("systemctl", "--user", "enable", "--now", f"{nombre}.timer")
        if codigo is None:
            return _no()
        texto = f"{h % 12 or 12}:{mi:02d} {'a. m.' if h < 12 else 'p. m.'}"
        extra = ", el clima" if clima else ""
        return {"ok": codigo == 0, "texto": f"Listo: cada día a las {texto} te doy un resumen corto: tu agenda, correo nuevo, "
                f"recordatorios, listas, gastos de ayer{extra} y, solo si algo va mal, el equipo. Para quitarlo, dime "
                "«quita el resumen de la mañana»."
                if codigo == 0 else "No he podido programar el resumen."}

    async def _sistema_recordatorios(self, **_):
        pendientes = []
        for f in sorted(self.RECORDATORIOS.glob("markai-recordatorio-*.timer")):
            t = f.read_text()
            cuando = re.search(r"OnCalendar=(\S+ \d\d:\d\d)", t)
            que = re.search(r"recordatorio: (.*)", t)
            if cuando and que:
                pendientes.append(f"{cuando.group(1)}: {que.group(1).replace('%%', '%')}")
        repetidos = [f"{r['frase']}: {r['que']}" for r in self._repetidos()]   # Fase 1: los que se repiten
        temporizadores = await self._temporizadores() or []   # lupa 30/11: también salen los temporizadores
        if not pendientes and not repetidos and not temporizadores:
            return {"ok": True, "texto": "No tienes recordatorios pendientes."}
        texto = ("Tus recordatorios: " + "; ".join(pendientes) + ".") if pendientes else ""
        if repetidos:
            texto += (" " if texto else "") + "Se repiten: " + "; ".join(repetidos) + "."
        if temporizadores:
            ahora = time.time()
            texto += (" " if texto else "") + "Temporizadores: " + "; ".join(
                f"el de {self._duracion(n)} (faltan {self._duracion(round(fin - ahora))})"
                for _, fin, n in temporizadores) + "."
        return {"ok": True, "texto": texto}

    # ---------- recordatorios que se repiten (Fase 1, JC 16/11; ver repetir.py) ----------
    def _repetidos(self):
        """[{nombre, frase, que, datos}] de los temporizadores «markai-repite-*» de la persona."""
        import json
        salida = []
        for f in sorted(self.RECORDATORIOS.glob("markai-repite-*.timer")):
            try:
                t = f.read_text()
            except OSError:
                continue
            m = re.search(r"se repite \((.*?)\): (.*)", t)
            datos = re.search(r"^# markai: (\{.*\})$", t, re.M)
            try:
                datos = json.loads(datos.group(1)) if datos else {}
            except ValueError:
                datos = {}
            if m:
                salida.append({"nombre": f.stem, "frase": m.group(1).replace("%%", "%"),
                               "que": m.group(2).replace("%%", "%"), "datos": datos if isinstance(datos, dict) else {}})
        return salida

    async def _sistema_repetir(self, cada="", hora="", que="", **_):
        import json
        import repetir
        calendario, frase_cada = repetir.calendario(cada, hora)
        if not calendario:
            return {"ok": False, "texto": frase_cada}
        que = "".join(c for c in str(que) if c.isprintable()).strip()[:200]
        if not que:
            return {"ok": False, "texto": "Dime qué te recuerdo."}
        nombre = f"markai-repite-{int(time.time() * 1000)}-{secrets.token_hex(3)}"   # dos en el mismo milisegundo
        descripcion = que.replace("%", "%%")
        # lo que hace falta para volver a ponerlo («deshaz» tras quitarlo): en un comentario que systemd no lee
        datos = json.dumps({"cada": str(cada)[:80], "hora": str(hora)[:10], "que": que}, ensure_ascii=True)
        self.RECORDATORIOS.mkdir(parents=True, exist_ok=True)
        (self.RECORDATORIOS / f"{nombre}.service").write_text(
            f"[Unit]\nDescription=Markai · se repite: {descripcion}\n\n[Service]\nType=oneshot\n"
            f'ExecStart=/usr/bin/python3 /usr/lib/markai/v3/sistema/alarma "" "{self._escapar(que)}"\n')
        (self.RECORDATORIOS / f"{nombre}.timer").write_text(
            f"[Unit]\nDescription=Markai · se repite ({frase_cada.replace('%', '%%')}): {descripcion}\n"
            f"# markai: {datos}\n\n[Timer]\nOnCalendar={calendario}\nPersistent=true\nAccuracySec=1s\n\n"
            "[Install]\nWantedBy=timers.target\n")
        await _orden("systemctl", "--user", "daemon-reload")
        codigo, _ = await _orden("systemctl", "--user", "enable", "--now", f"{nombre}.timer")
        if codigo is None:
            return _no()
        if codigo != 0:
            for f in (f"{nombre}.timer", f"{nombre}.service"):
                (self.RECORDATORIOS / f).unlink(missing_ok=True)
            return {"ok": False, "texto": "No he podido poner el recordatorio."}
        return {"ok": True, "texto": f"Listo: {frase_cada} te recuerdo «{que}». Para quitarlo, dime «ya no me "
                                     f"recuerdes {que}»."}

    async def _sistema_quitar_recordatorio(self, que="", **_):
        """El recordatorio (de los que se repiten o de una vez) que más se parece a lo dicho; con «deshacer»."""
        import json
        import repetir
        if re.search(r"temporizador|cronometro", _sin_tildes(que)):   # lupa 30/11: «quita el temporizador»
            return await self._sistema_quitar_temporizador(que=que)
        buscadas = {p for p in re.findall(r"[a-zñ0-9]{3,}", repetir._sin_tildes(que))} - {
            "que", "los", "las", "del", "recordatorio", "recordatorios", "alarma", "aviso", "cada", "todos", "dias"}
        candidatos = [{**r, "tipo": "repite"} for r in self._repetidos()]
        for f in sorted(self.RECORDATORIOS.glob("markai-recordatorio-*.timer")):
            try:
                t = f.read_text()
            except OSError:
                continue
            cuando = re.search(r"OnCalendar=(\S+ \d\d:\d\d)", t)
            texto = re.search(r"recordatorio: (.*)", t)
            if cuando and texto:
                candidatos.append({"nombre": f.stem, "que": texto.group(1).replace("%%", "%"), "tipo": "vez",
                                   "frase": cuando.group(1), "cuando": cuando.group(1)})
        if not candidatos:
            return {"ok": False, "texto": "No tienes recordatorios puestos."}
        puntos = [(len(buscadas & set(re.findall(r"[a-zñ0-9]{3,}", repetir._sin_tildes(c["que"])))), c)
                  for c in candidatos]
        mejor = max(p for p, _ in puntos)
        elegidos = [c for p, c in puntos if p == mejor and p > 0]
        if not elegidos:
            return {"ok": False, "texto": "No encuentro ese recordatorio. Tienes: " + "; ".join(
                f"{c['que']} ({c['frase']})" for c in candidatos[:8]) + "."}
        if len(elegidos) > 1:
            return {"ok": False, "texto": "Tengo varios parecidos: " + "; ".join(
                f"«{c['que']}» ({c['frase']})" for c in elegidos[:6]) + ". Dime cuál quito."}
        c = elegidos[0]
        await _orden("systemctl", "--user", "disable", "--now", f"{c['nombre']}.timer")
        for f in (f"{c['nombre']}.timer", f"{c['nombre']}.service"):
            unidad = self.RECORDATORIOS / f
            if unidad.is_file() and not unidad.is_symlink():   # nunca se borra para siempre: una copia a la papelera
                try:
                    shutil.copy2(unidad, herramientas._sitio_en_papelera(herramientas.TRABAJO, f))
                except OSError:
                    pass
            unidad.unlink(missing_ok=True)
        await _orden("systemctl", "--user", "daemon-reload")
        r = {"ok": True, "texto": f"Quitado: «{c['que']}» ({c['frase']}). Si fue sin querer, dime «deshaz»."}
        if c["tipo"] == "repite" and c.get("datos", {}).get("cada"):
            d = c["datos"]
            r["deshacer"] = {"herramienta": "sistema", "accion": "repetir",
                             "args": {"cada": str(d.get("cada", "")), "hora": str(d.get("hora", "")),
                                      "que": str(d.get("que") or c["que"])}}
        elif c["tipo"] == "vez":
            r["deshacer"] = {"herramienta": "sistema", "accion": "recordatorio",
                             "args": {"cuando": c["cuando"], "que": c["que"]}}
        return r

    # ---------- música y vídeo ----------
    async def _medios_reproducir(self, que="", **_):
        que = str(que).strip()
        if not que:
            return {"ok": False, "texto": "¿Qué te pongo? Dime una canción, un artista o un vídeo."}
        try:
            video, titulo = await asyncio.to_thread(herramientas.video_de_youtube, que)
        except urllib.error.HTTPError:  # YouTube contestó (429, consentimiento…): hay internet, se abre la búsqueda
            video, titulo = None, None
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.gaierror, ConnectionRefusedError)) or getattr(e.reason, "errno", None) in (
                    101, 113):  # sin internet: decirlo, no «no encontré» (Asus 08/11)
                return {"ok": False, "texto": f"Ahora no tengo internet, así que no puedo ponerte «{que}». Revisa el "
                        "wifi (arriba a la derecha) y pídemelo otra vez."}
            video, titulo = None, None
        except OSError:
            video, titulo = None, None
        url = (f"https://www.youtube.com/watch?v={video}" if video
               else "https://www.youtube.com/results?search_query=" + urllib.parse.quote(que))
        await self._medios("Pause")  # lo que estuviera sonando se calla
        codigo, _ = await _orden("xdg-open", url, lanzar=True)
        if codigo is None:
            return _no()
        if codigo != 0:
            return {"ok": False, "texto": "No he podido abrir YouTube."}
        return {"ok": True, "texto": f"Te pongo «{titulo}» en YouTube." if titulo else
                f"No encontré un vídeo exacto: te abro YouTube con «{que}»."}

    async def _medios(self, metodo):
        """Manda Play/Pause/Next/Previous al reproductor que suena (MPRIS: Firefox, VLC, Elisa, Spotify…).
        Devuelve cuántos lo recibieron."""
        codigo, nombres = await _orden("gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path",
                                       "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.ListNames")
        if codigo is None:
            return None
        lista = re.findall(r"'(org\.mpris\.MediaPlayer2\.[^']+)'", nombres)
        estados = {}
        for nombre in lista:
            _, estado = await _orden("gdbus", "call", "--session", "--dest", nombre, "--object-path",
                                     "/org/mpris/MediaPlayer2", "--method", "org.freedesktop.DBus.Properties.Get",
                                     "org.mpris.MediaPlayer2.Player", "PlaybackStatus")
            estados[nombre] = "Playing" if "Playing" in estado else "Paused" if "Paused" in estado else "Stopped"
        # «siguiente», «pausa»: al que suena; «sigue»: al último que se pausó
        quiere = "Paused" if metodo == "Play" else "Playing"
        elegidos = [n for n, e in estados.items() if e == quiere] or ([] if metodo == "Pause" else list(estados)[-1:])
        for nombre in elegidos:
            await _orden("gdbus", "call", "--session", "--dest", nombre, "--object-path", "/org/mpris/MediaPlayer2",
                         "--method", f"org.mpris.MediaPlayer2.Player.{metodo}")
        return len(elegidos)

    async def _medios_control(self, metodo, hecho, nada):
        n = await self._medios(metodo)
        if n is None:
            return _no()
        return {"ok": bool(n), "texto": hecho if n else nada}

    async def _medios_pausar(self, **_):
        return await self._medios_control("Pause", "En pausa.", "No está sonando nada.")

    async def _medios_seguir(self, **_):
        return await self._medios_control("Play", "Sigo.", "No hay nada en pausa.")

    async def _medios_siguiente(self, **_):
        return await self._medios_control("Next", "La siguiente.", "No está sonando nada.")

    async def _medios_anterior(self, **_):
        return await self._medios_control("Previous", "La anterior.", "No está sonando nada.")

    @staticmethod
    async def _brillo(propiedad):
        """Brightness o MaxBrightness de la pantalla (org.kde.ScreenBrightness), o None si no se puede leer."""
        codigo, salida = await _orden("gdbus", "call", "--session", "--dest", "org.kde.ScreenBrightness",
                                      "--object-path", "/org/kde/ScreenBrightness/display0", "--method",
                                      "org.freedesktop.DBus.Properties.Get", "org.kde.ScreenBrightness.Display",
                                      propiedad)
        m = re.search(r"(\d+)\s*>", salida or "") if codigo == 0 else None   # «(<uint32 1234>,)» o «(<1234>,)»
        return int(m.group(1)) if m else None

    async def _sistema_brillo(self, modo="subir", nivel="", **_):
        """Asus 14/11: «baja el brillo» → «no puedo» (brightnessctl no viene en la ISO y sin permisos no sirve).
        Ahora lo hace Plasma (PowerDevil): subir/bajar como las teclas Fn (sale su aviso en pantalla), poner un
        número por org.kde.ScreenBrightness. brightnessctl queda de reserva."""
        if modo not in ("subir", "bajar", "poner") or (modo == "poner" and not str(nivel).isdigit()):
            return {"ok": False, "texto": "Dime si lo subo, lo bajo o a cuánto lo pongo."}
        if modo in ("subir", "bajar"):
            atajo = "Increase Screen Brightness" if modo == "subir" else "Decrease Screen Brightness"
            antes, maximo = await self._brillo("Brightness"), await self._brillo("MaxBrightness")
            codigos = []
            # Revisión 14/11: el atajo contesta «bien» aunque no cambie nada. Lupa 30/11: sin brillo que leer (un PC
            # de mesa con monitor, sin control desde el equipo) decía «Listo, lo subí un poco» y no pasaba nada: sin
            # poder leerlo no se da por hecho (abajo, brightnessctl o «usa los botones del monitor»)
            for _vez in range(2 if antes is not None else 0):   # un toque de tecla es poco (≈5 %): dos se notan
                codigo, _ = await _orden("gdbus", "call", "--session", "--dest", "org.kde.kglobalaccel",
                                         "--object-path", "/component/org_kde_powerdevil", "--method",
                                         "org.kde.kglobalaccel.Component.invokeShortcut", atajo)
                codigos.append(codigo)
            if codigos and all(c == 0 for c in codigos):
                await asyncio.sleep(0.3)   # Plasma lo cambia con una pequeña animación
                despues = await self._brillo("Brightness")
                if despues is not None and despues != antes:
                    return {"ok": True, "texto": "Brillo subido." if modo == "subir" else "Brillo bajado."}
                if modo == "subir" and maximo and antes >= maximo:
                    return {"ok": True, "texto": "El brillo ya está al máximo."}
                if modo == "bajar" and antes <= 1:
                    return {"ok": True, "texto": "El brillo ya está al mínimo."}
        else:
            pantalla = "/org/kde/ScreenBrightness/display0"
            maximo = await self._brillo("MaxBrightness")
            if maximo:
                valor = max(1, round(maximo * min(100, int(nivel)) / 100))
                codigo, _ = await _orden("gdbus", "call", "--session", "--dest", "org.kde.ScreenBrightness",
                                         "--object-path", pantalla, "--method",
                                         "org.kde.ScreenBrightness.Display.SetBrightness", str(valor), "0")
                if codigo == 0:
                    return {"ok": True, "texto": f"Brillo al {min(100, int(nivel))} %."}
        valor = {"subir": "+10%", "bajar": "10%-", "poner": f"{nivel}%"}[modo]
        codigo, _ = await _orden("brightnessctl", "set", valor)
        if codigo == 0:
            return {"ok": True, "texto": "Brillo cambiado."}
        if maximo is None:   # ninguna pantalla con brillo que se pueda tocar desde el equipo (monitor de mesa)
            return {"ok": False, "texto": "Esta pantalla no deja cambiar el brillo desde el equipo. Usa los botones "
                                          "del monitor (o, en un portátil, las teclas del sol)."}
        return {"ok": False, "texto": "No he podido cambiar el brillo desde aquí. Prueba con las teclas de brillo "
                                      "del teclado (Fn y las del sol)."}

    async def _red_estado(self, **_):
        codigo, redes = await _orden("nmcli", "-t", "-f", "ACTIVE,SSID", "device", "wifi")
        if codigo is None:
            return _no()
        _, general = await _orden("nmcli", "-t", "-f", "STATE,CONNECTIVITY", "general")
        activa = next((l.split(":", 1)[1] for l in redes.splitlines() if l.startswith("yes:")), "")
        internet = general.endswith(":full")
        if activa:
            return {"ok": True, "texto": f"Estás conectado al wifi «{activa}»{'' if internet else ', pero sin internet'}."}
        if general.startswith("connected"):
            return {"ok": True, "texto": f"Estás conectado por cable{'' if internet else ', pero sin internet'}."}
        return {"ok": True, "texto": "No estás conectado a ninguna red."}

    async def conectar_wifi(self, red, clave):
        # Sin el brazo de root no se maneja la contraseña del wifi (nunca en la línea de órdenes, donde se vería).
        return _no()

    async def _red_encender(self, **_):
        return await self._radio("on")

    async def _red_apagar(self, **_):
        return await self._radio("off")

    async def _radio(self, como):
        codigo, _ = await _orden("nmcli", "radio", "wifi", como)
        if codigo is None:
            return _no()
        otra = "apagar" if como == "on" else "encender"
        return {"ok": codigo == 0, "texto": ("Wifi encendido." if como == "on" else "Wifi apagado.") if codigo == 0
                else "No he podido cambiar el wifi.", "deshacer": {"herramienta": "red", "accion": otra, "args": {}}}


    # ── el técnico del equipo (07/11: «quiero agregar esta impresora», «conectar este computador con el de al
    # lado», los audífonos) para quien no sabe Linux. Todo en la sesión, sin root: la persona está en el grupo
    # lpadmin (impresoras) y sambashare (carpetas compartidas) desde el instalador.
    async def _equipo_complemento_hp(self, **_):
        # instalar el complemento de HP es cosa de root: lo hace el brazo del sistema (BrazoDBus → impresora.complemento_hp)
        return {"ok": False, "texto": frase("hp_sin_sistema")}

    async def _revisar_impresora(self):
        """JC 20/11: «la impresora está imprimiendo pero no termina». Se mira la cola de verdad: si es una HP que necesita
        su complemento, se ofrece (con su «sí»); si no, cuántos trabajos esperan y qué dice la impresora."""
        cola = await asyncio.to_thread(impresion.predeterminada) or (await asyncio.to_thread(impresion.colas)
                                                                      or [None])[0]
        if not cola:
            return {"ok": True, "texto": frase("impresora_ninguna")}
        pendientes = await asyncio.to_thread(impresion.trabajos, cola)
        hp = await asyncio.to_thread(impresion.falta_complemento, cola)
        if hp:
            return {"ok": True, "texto": frase("hp_falta_revisar", impresora=hp, n=len(pendientes)),
                    "datos": {"confirmar": {"herramienta": "equipo", "accion": "complemento_hp",
                                            "args": {"nombre": cola}, "texto": "complemento de HP para la impresora"}}}
        quien = impresion.bonito(cola)
        if not pendientes:
            return {"ok": True, "texto": frase("impresora_cola_vacia", impresora=quien)}
        estado = await asyncio.to_thread(impresion._estado_trabajo, cola, pendientes[0])
        if estado in ("no_responde", "sin_papel", "parada"):
            return {"ok": True, "texto": frase(f"impresora_cola_{estado}", impresora=quien, n=len(pendientes))}
        return {"ok": True, "texto": frase("impresora_cola_esperando", impresora=quien, n=len(pendientes))}

    async def _equipo_impresora(self, que="agregar", nombre="", **_):
        """«Pon la impresora». Fase 1 (16/11): antes ponía hasta 3 de la red sin preguntar (en una oficina, la del
        vecino). Ahora: una sola → se pone; varias → que elija (lista que se toca o se nombra); ninguna → qué mirar."""
        que = str(que).lower()
        if not impresion.hay_sistema():
            return {"ok": False, "texto": "Este equipo no tiene el sistema de impresión instalado."}
        if "revis" in que:
            return await self._revisar_impresora()
        if "prueba" in que:
            cola = await asyncio.to_thread(impresion.predeterminada) or (await asyncio.to_thread(impresion.colas)
                                                                          or [None])[0]
            if not cola:
                return {"ok": False, "texto": "No hay ninguna impresora puesta. Dime «agrega la impresora»."}
            ok = await asyncio.to_thread(impresion.mandar, cola, "/usr/share/cups/data/testprint")
            return {"ok": ok, "texto": f"Mandé una página de prueba a «{impresion.bonito(cola)}»." if ok
                    else "No pude mandar la página de prueba."}
        lista = await asyncio.to_thread(impresion.candidatas)
        nuevas = [c for c in lista if not c["puesta"]]
        if str(nombre).strip():
            elegidas = impresion.elegir(lista, nombre)
            if len(elegidas) == 1:
                nuevas = elegidas
        if not nuevas:
            ya = [c["nombre"] for c in lista if c["puesta"]]
            if ya:
                return {"ok": True, "texto": f"Ya tienes lista: {', '.join(ya)}. Si quieres probarla, dime «imprime "
                                             "una página de prueba»."}
            return {"ok": True, "texto": frase("impresora_ninguna")}
        if len(nuevas) > 1:
            nombres = [c["nombre"] for c in nuevas[:8]]
            return {"ok": True, "texto": frase("impresora_cual", lista=", ".join(nombres)),
                    "datos": {"opciones": [{"texto": n, "herramienta": "equipo", "accion": "impresora",
                                            "args": {"que": "agregar", "nombre": n}} for n in nombres]}}
        c = nuevas[0]
        cola = await asyncio.to_thread(impresion.poner, c)
        if cola is None:
            return {"ok": False, "texto": frase("impresora_no_se_pone", nombre=c["nombre"])}
        if not await asyncio.to_thread(impresion.predeterminada):
            await asyncio.to_thread(impresion.por_defecto, cola)
        return {"ok": True, "texto": f"Lista: {c['nombre']}. Ya puedes imprimir desde cualquier programa. ¿Quieres una "
                                     "página de prueba? Dime «imprime una página de prueba»."}

    # ── memorias USB (Fase 1): sacarla con seguridad, sin root (udisks2 deja a la persona de la sesión) ──
    async def _equipo_expulsar(self, nombre="", **_):
        hay = frenos.memorias(con_disco=True)
        dicho = _sin_tildes(nombre).strip()
        if dicho and not frenos.MEMORIA_DICHA.fullmatch(dicho):
            hay = [(r, d) for r, d in hay if dicho in _sin_tildes(r.name) or _sin_tildes(r.name) in dicho] or hay
        if not hay:
            return {"ok": True, "texto": frase("memoria_ninguna")}
        if len(hay) > 1:
            return {"ok": True, "texto": frase("memoria_cual", lista=", ".join(r.name for r, _ in hay)),
                    "datos": {"opciones": [{"texto": r.name, "herramienta": "equipo", "accion": "expulsar",
                                            "args": {"nombre": r.name}} for r, _ in hay[:8]]}}
        raiz, disco = hay[0]
        codigo, salida = await _orden("udisksctl", "unmount", "-b", disco, espera=60)   # escribe lo pendiente antes
        if codigo is None:
            return _no()
        if codigo != 0:
            registro.warning("udisksctl unmount: %s", salida[:200])
            return {"ok": False, "texto": frase("memoria_ocupada", nombre=raiz.name)}
        await _orden("udisksctl", "power-off", "-b", disco, espera=30)   # si no se apaga, igual ya se puede sacar
        return {"ok": True, "texto": frase("memoria_fuera", nombre=raiz.name)}

    # ── pantallas y proyector (Fase 1): una sola orden de kscreen-doctor; lo de antes se guarda para volver ──
    PANTALLA_MODOS = ("duplicar", "extender", "solo_externa", "solo_portatil")
    PRUEBA_PANTALLA = 20   # s: lo que dura el «¿se ve bien?» del núcleo (15 s) y un margen

    @staticmethod
    def _antes_pantalla():
        return frenos.DATOS / "pantalla-antes.json"

    async def _salidas(self):
        """Las pantallas conectadas (kscreen-doctor -j): None si no está kscreen-doctor; [] si no se entiende."""
        import json
        codigo, salida = await _orden("kscreen-doctor", "-j", espera=15)
        if codigo is None:
            return None
        try:
            datos, _ = json.JSONDecoder().raw_decode(salida[salida.index("{"):])
        except ValueError:
            registro.warning("kscreen-doctor -j: no se entiende")
            return []
        return [o for o in datos.get("outputs", []) if isinstance(o, dict) and o.get("connected") and o.get("name")]

    @staticmethod
    def _es_portatil(o):
        return o.get("type") in (7, "Panel", "panel") or re.match(r"(?:eDP|LVDS|DSI)", str(o.get("name", ""))) is not None

    @staticmethod
    def _modo(o, id_):
        return next((m for m in o.get("modes") or [] if str(m.get("id")) == str(id_)), None)

    @classmethod
    def _preferido(cls, o):
        for id_ in list(o.get("preferredModes") or []) + [o.get("currentModeId")]:
            m = cls._modo(o, id_)
            if m:
                return m
        return max(o.get("modes") or [], default=None, key=lambda m: (
            m.get("size", {}).get("width", 0) * m.get("size", {}).get("height", 0), m.get("refreshRate", 0)))

    @staticmethod
    def _tam(m):
        return (int(m.get("size", {}).get("width", 0)), int(m.get("size", {}).get("height", 0)))

    @classmethod
    def _orden_pantalla(cls, que, salidas):
        """Los argumentos de kscreen-doctor para `que`, o (None, frase) si no se puede."""
        portatil = next((o for o in salidas if cls._es_portatil(o)), None)
        if que in ("solo_externa", "solo_portatil") and portatil is None:
            return None, frase("pantalla_sin_portatil")
        principal = portatil or next((o for o in salidas if o.get("priority") == 1), None) or salidas[0]
        otras = [o for o in salidas if o is not principal]
        if not otras:
            return None, frase("pantalla_sin_otra")
        partes = []
        if que == "duplicar":
            comunes = {cls._tam(m) for m in principal.get("modes") or []}
            for o in otras:
                comunes &= {cls._tam(m) for m in o.get("modes") or []}
            comunes.discard((0, 0))
            if not comunes:
                return None, frase("pantalla_no_duplica")
            tam = max(comunes, key=lambda wh: wh[0] * wh[1])
            escalas = {float(o.get("scale") or 1) for o in [principal, *otras]}
            for o in [principal, *otras]:
                modo = max((m for m in o.get("modes") or [] if cls._tam(m) == tam),
                           key=lambda m: m.get("refreshRate", 0))
                partes += [f"output.{o['name']}.enable", f"output.{o['name']}.mode.{modo['id']}",
                           f"output.{o['name']}.position.0,0"]
                if len(escalas) > 1:   # con escalas distintas no se verían iguales
                    partes.append(f"output.{o['name']}.scale.1")
            return partes, frase("pantalla_duplicada")
        if que == "extender":
            modo = cls._modo(principal, principal.get("currentModeId")) or cls._preferido(principal)
            x = round(cls._tam(modo)[0] / float(principal.get("scale") or 1)) if modo else 1920
            partes += [f"output.{principal['name']}.enable", f"output.{principal['name']}.position.0,0"]
            for o in otras:
                m = cls._preferido(o)
                partes += [f"output.{o['name']}.enable", f"output.{o['name']}.position.{x},0"]
                if m:
                    partes.append(f"output.{o['name']}.mode.{m['id']}")
                    x += round(cls._tam(m)[0] / float(o.get("scale") or 1))
            return partes, frase("pantalla_extendida")
        if que == "solo_externa":
            x = 0
            for o in otras:
                m = cls._preferido(o)
                partes += [f"output.{o['name']}.enable", f"output.{o['name']}.position.{x},0"]
                if m:
                    partes.append(f"output.{o['name']}.mode.{m['id']}")
                    x += round(cls._tam(m)[0] / float(o.get("scale") or 1))
            partes.append(f"output.{principal['name']}.disable")
            return partes, frase("pantalla_solo_externa")
        m = cls._modo(principal, principal.get("currentModeId")) or cls._preferido(principal)
        partes += [f"output.{principal['name']}.enable", f"output.{principal['name']}.position.0,0"]
        if m:
            partes.append(f"output.{principal['name']}.mode.{m['id']}")
        partes += [f"output.{o['name']}.disable" for o in otras]
        return partes, frase("pantalla_solo_portatil")

    @staticmethod
    def _como_estaba(salidas):
        return [{"nombre": o["name"], "encendida": bool(o.get("enabled")), "modo": o.get("currentModeId"),
                 "x": int((o.get("pos") or {}).get("x", 0)), "y": int((o.get("pos") or {}).get("y", 0)),
                 "escala": o.get("scale") or 1} for o in salidas]

    async def _equipo_pantalla(self, que="", **_):
        """«Duplica la pantalla», «pon el proyector», «extiende la pantalla», «apaga la pantalla del portátil».
        Como KDE: se guarda cómo estaba, se cambia en UNA orden y el núcleo pregunta «¿se ve bien?»; si nadie
        contesta en 15 s, vuelve sola («que: volver»), y «deshaz» también vuelve."""
        import json
        que = str(que).strip().lower()
        archivo = self._antes_pantalla()
        if que == "volver":
            try:
                antes = json.loads(archivo.read_text())
            except (OSError, ValueError):
                return {"ok": False, "texto": frase("pantalla_nada_que_volver")}
            partes = []
            for o in antes:
                n = re.sub(r"[^A-Za-z0-9_.-]", "", str(o.get("nombre", "")))
                if not n:
                    continue
                if not o.get("encendida"):
                    partes.append(f"output.{n}.disable")
                    continue
                partes += [f"output.{n}.enable", f"output.{n}.position.{int(o.get('x', 0))},{int(o.get('y', 0))}"]
                if re.fullmatch(r"[\w@.x-]+", str(o.get("modo") or "")):
                    partes.append(f"output.{n}.mode.{o['modo']}")
                partes.append(f"output.{n}.scale.{float(o.get('escala') or 1):g}")
            if not partes:
                return {"ok": False, "texto": frase("pantalla_nada_que_volver")}
            codigo, _ = await _orden("kscreen-doctor", *partes, espera=20)
            if codigo is None:
                return _no()
            if codigo == 0:
                archivo.unlink(missing_ok=True)   # ya volvió: el próximo cambio guarda cómo esté entonces
            return {"ok": codigo == 0, "texto": frase("pantalla_volvi") if codigo == 0 else frase("pantalla_no_volvi")}
        if que not in self.PANTALLA_MODOS:
            return {"ok": False, "texto": frase("pantalla_que")}
        salidas = await self._salidas()
        if salidas is None:
            return _no()
        if not salidas:
            return {"ok": False, "texto": frase("pantalla_no_veo")}
        partes, texto = self._orden_pantalla(que, salidas)
        if partes is None:
            return {"ok": False, "texto": texto}
        archivo.parent.mkdir(parents=True, exist_ok=True)
        try:   # revisión 16/11: con la prueba de antes aún abierta («¿se ve bien?»), se vuelve a lo de ANTES de ella
            en_prueba = time.time() - archivo.stat().st_mtime < self.PRUEBA_PANTALLA
        except OSError:
            en_prueba = False
        if not en_prueba:
            archivo.write_text(json.dumps(self._como_estaba(salidas)))
        codigo, salida = await _orden("kscreen-doctor", *partes, espera=20)
        if codigo != 0:
            registro.warning("kscreen-doctor: %s", (salida or "")[:200])
            return {"ok": False, "texto": frase("pantalla_no_cambia")}
        return {"ok": True, "texto": texto, "datos": {"probar_pantalla": True},
                "deshacer": {"herramienta": "equipo", "accion": "pantalla", "args": {"que": "volver"}}}

    async def _equipo_compartir(self, carpeta="", que="", **_):
        """Comparte una carpeta (solo para ver, sin contraseña) con los equipos de la misma red; «dejar» la quita."""
        ruta = pathlib.Path(os.path.expanduser(str(carpeta))) if carpeta else \
            herramientas.carpeta_de("PUBLICSHARE", pathlib.Path.home())   # Público o Public (Asus 17/11)
        if not ruta.is_absolute():
            ruta = pathlib.Path.home() / ruta
        sin = "".join(c for c in unicodedata.normalize("NFD", ruta.name) if unicodedata.category(c) != "Mn")
        nombre = re.sub(r"[^A-Za-z0-9_-]+", "-", sin or "Compartida").strip("-")[:30] or "Compartida"  # «Público» → «Publico»
        if str(que).lower().startswith(("dejar", "quitar", "no")):
            if ruta.resolve().parent != pathlib.Path.home().resolve() or ruta.name.startswith("."):
                return {"ok": False, "texto": f"«{ruta.name}» no es una carpeta que yo comparta."}
            codigo, _ = await _orden("net", "usershare", "delete", nombre)
            if ruta.is_dir():
                await _orden("setfacl", "-R", "-x", "u:nobody", "-x", "d:u:nobody", str(ruta))  # también lo de antes
            _, quedan = await _orden("net", "usershare", "list")
            if not quedan.strip():  # sin nada compartido, el invitado ya no pasa por la carpeta personal
                await _orden("setfacl", "-x", "u:nobody", str(pathlib.Path.home()))
            return {"ok": codigo == 0, "texto": f"Ya no compartes «{ruta.name}»." if codigo == 0
                    else f"«{ruta.name}» no estaba compartida."}
        if not ruta.is_dir():
            return {"ok": False, "texto": f"No encuentro la carpeta «{ruta.name}»."}
        casa = pathlib.Path.home().resolve()
        if ruta.resolve().parent != casa or ruta.name.startswith(".") or ruta.is_symlink():  # como los frenos
            return {"ok": False, "texto": "Solo comparto una carpeta tuya de las de siempre (Descargas, Público…)."}
        codigo, salida = await _orden("net", "usershare", "add", nombre, str(ruta), "Markai", "Everyone:R",
                                      "guest_ok=y")
        if codigo is None:
            return {"ok": False, "texto": "Este equipo no tiene instalado lo de compartir carpetas."}
        if codigo != 0:
            registro.warning("usershare: %s", salida[:200])
            return {"ok": False, "texto": "No pude compartirla. Cierra sesión y vuelve a entrar (la primera vez hace "
                                          "falta) y pídemelo otra vez."}
        # Las carpetas personales están cerradas a los demás (750): el invitado de la red (nobody) solo puede
        # atravesar la personal, sin ver qué hay, y listar esta carpeta. Lo de dentro se ve con sus permisos de
        # siempre (lo normal, 644); nunca se abre a la fuerza lo que es solo tuyo (600). Revisión 08/11: el
        # «setfacl -R rX» de antes ensanchaba la máscara y dejaba leer hasta los archivos privados.
        for orden in (("setfacl", "-m", "u:nobody:--x", str(pathlib.Path.home())),
                      ("setfacl", "-m", "u:nobody:rx", str(ruta))):
            codigo, _ = await _orden(*orden)
            if codigo != 0:
                await _orden("net", "usershare", "delete", nombre)
                return {"ok": False, "texto": "No pude dar permiso para verla desde la red."}
        equipo = socket.gethostname()
        return {"ok": True, "texto": f"Listo: «{ruta.name}» se ve desde los equipos de tu red (solo para mirar y copiar). "
                                     f"En otro Markai o Linux: «smb://{equipo}.local/{nombre}»; en Windows: "
                                     f"«\\\\{equipo}\\{nombre}». Para dejar de compartirla: «deja de compartir {ruta.name}».",
                "deshacer": {"herramienta": "equipo", "accion": "compartir",
                             "args": {"carpeta": str(ruta), "que": "dejar"}}}

    async def _equipo_red_local(self, **_):
        """Los equipos e impresoras que se anuncian en la red (Avahi/Bonjour)."""
        codigo, salida = await _orden("avahi-browse", "-a", "-t", "-r", "-p", espera=15)
        if codigo is None:
            return _no()
        equipos, impresoras = set(), set()
        for l in salida.splitlines():
            c = l.split(";")
            if len(c) > 6 and c[0] == "=":
                nombre = c[3].replace("\\032", " ")
                if "_ipp" in c[4] or "_printer" in c[4] or "_pdl" in c[4]:
                    impresoras.add(nombre)
                elif c[4] in ("_workstation._tcp", "_smb._tcp", "_device-info._tcp", "_ssh._tcp"):
                    equipos.add(c[6].removesuffix(".local") or nombre)
        equipos.discard(socket.gethostname())
        if not equipos and not impresoras:
            return {"ok": True, "texto": "No veo otros equipos en tu red (algunos no se anuncian)."}
        partes = []
        if equipos:
            partes.append("Equipos: " + ", ".join(sorted(equipos)[:10]))
        if impresoras:
            partes.append("Impresoras: " + ", ".join(sorted(impresoras)[:10]))
        return {"ok": True, "texto": ". ".join(partes) + "."}

    # ── bluetooth (Fase 1): conectar lo conocido sin buscar, desconectar, olvidar; solo audio ──
    GENERICOS_BT = {"", "conectar", "buscar", "audifonos", "parlante", "auriculares", "cascos", "diadema", "bafle",
                    "altavoz", "los audifonos", "mis audifonos", "el parlante", "bluetooth"}

    async def _bt_info(self, mac):
        _, info = await _orden("bluetoothctl", "info", mac)
        return {"conectado": "Connected: yes" in info, "emparejado": "Paired: yes" in info,
                # solo audífonos y parlantes: un teclado ajeno con un nombre falso podría escribir por ti (revisión
                # 08/11); teclados y ratones, en Ajustes. El icono lo dice el propio aparato: si además trae teclado
                # (HID o HOGP), no es «solo audio» (revisión 16/11)
                "audio": re.search(r"Icon: audio", info) is not None and not self._bt_teclea(info)}

    @staticmethod
    def _bt_teclea(info):
        """¿Puede escribir o mover el ratón? (servicios HID 0x1124 y HOGP 0x1812 en `bluetoothctl info`)."""
        return re.search(r"0000(?:1124|1812)-0000-1000-8000-00805f9b34fb", info, re.I) is not None

    async def _bt_aparatos(self):
        """[(mac, nombre, info)] de los aparatos de audio que conoce el equipo."""
        _, lista = await _orden("bluetoothctl", "devices")
        aparatos = []
        for m in re.finditer(r"Device ([0-9A-F:]{17}) (.+)", lista):
            info = await self._bt_info(m.group(1))
            if info["audio"]:
                aparatos.append((m.group(1), m.group(2).strip(), info))
        return aparatos

    @classmethod
    def _bt_nombra(cls, aparatos, buscado):
        if buscado in cls.GENERICOS_BT:
            return aparatos
        return [a for a in aparatos if buscado in _sin_tildes(a[1]) or _sin_tildes(a[1]) in buscado]

    @staticmethod
    def _bt_elegir(texto, aparatos, que):
        return {"ok": True, "texto": texto,
                "datos": {"opciones": [{"texto": n, "herramienta": "equipo", "accion": "bluetooth",
                                        "args": {"que": que, "nombre": n}} for _, n, _ in aparatos[:6]]}}

    async def _bt_conectar(self, mac, n, nuevo=False):
        if nuevo:
            # sin «trust» (revisión 16/11): un aparato de confianza puede volver a conectarse solo, y un «audífono»
            # falso que también es teclado escribiría en tu sesión. Tras emparejar se mira qué es de verdad.
            await _orden("bluetoothctl", "pair", mac, espera=25)
            _, info = await _orden("bluetoothctl", "info", mac)
            if self._bt_teclea(info or ""):
                await _orden("bluetoothctl", "remove", mac, espera=15)
                return {"ok": False, "texto": frase("bt_teclado", nombre=n)}
        codigo, salida = await _orden("bluetoothctl", "connect", mac, espera=20)
        ok = codigo == 0 and "Failed" not in salida
        if ok:
            return {"ok": True, "texto": f"Conectado: {n}."}
        if nuevo:
            return {"ok": False, "texto": f"Encontré «{n}», pero no se dejó conectar. Ponlo otra vez en modo de "
                                          "emparejar y pídemelo de nuevo."}
        return {"ok": False, "texto": frase("bt_no_conecta", nombre=n)}

    async def _equipo_bluetooth(self, que="", nombre="", **_):
        """«Conecta mis audífonos» / «conecta el parlante JBL» / «prende el bluetooth» / «desconecta los audífonos» /
        «olvida el parlante». Lo que ya se conoce se conecta sin buscar (antes buscaba 12 s cada vez); lo nuevo se
        busca 12 s, se empareja y se conecta. Con varios, que elija (lista)."""
        if not shutil.which("bluetoothctl"):
            return _no()
        que = _sin_tildes(que).strip()
        buscado = _sin_tildes(nombre).strip()
        if que and que not in ("encender", "prender", "activar", "conectar", "desconectar", "olvidar", "emparejar"):
            buscado, que = buscado or que, "conectar"   # «que: JBL» de algunas IAs
        await _orden("rfkill", "unblock", "bluetooth")
        codigo, _ = await _orden("bluetoothctl", "power", "on")
        if que in ("encender", "prender", "activar"):
            return {"ok": codigo == 0, "texto": "Bluetooth encendido." if codigo == 0 else "No hay bluetooth en este equipo."}
        if codigo != 0:
            return {"ok": False, "texto": "Este equipo no tiene bluetooth, o está apagado desde una tecla."}
        conocidos = self._bt_nombra(await self._bt_aparatos(), buscado)
        if que == "desconectar":
            puestos = [a for a in conocidos if a[2]["conectado"]]
            if not puestos:
                return {"ok": True, "texto": frase("bt_nada_conectado")}
            if len(puestos) > 1:
                return self._bt_elegir(frase("bt_cual_desconecto"), puestos, "desconectar")
            mac, n, _ = puestos[0]
            codigo, _ = await _orden("bluetoothctl", "disconnect", mac, espera=15)
            return {"ok": codigo == 0, "texto": f"Desconecté {n}." if codigo == 0 else f"No pude desconectar {n}.",
                    **({"deshacer": {"herramienta": "equipo", "accion": "bluetooth",
                                     "args": {"que": "conectar", "nombre": n}}} if codigo == 0 else {})}
        if que == "olvidar":
            guardados = [a for a in conocidos if a[2]["emparejado"]]
            if not guardados:
                return {"ok": True, "texto": frase("bt_no_conozco")}
            if len(guardados) > 1:
                return self._bt_elegir(frase("bt_cual_olvido"), guardados, "olvidar")
            mac, n, _ = guardados[0]
            codigo, _ = await _orden("bluetoothctl", "remove", mac, espera=15)
            return {"ok": codigo == 0, "texto": frase("bt_olvidado", nombre=n) if codigo == 0
                    else f"No pude olvidar {n}."}
        # conectar: primero lo que ya está emparejado (sin buscar)
        ya = [a for a in conocidos if a[2]["conectado"]]
        if buscado not in self.GENERICOS_BT and ya:
            return {"ok": True, "texto": f"{ya[0][1]} ya está conectado."}
        guardados = [a for a in conocidos if a[2]["emparejado"] and not a[2]["conectado"]]
        if len(guardados) == 1:
            r = await self._bt_conectar(guardados[0][0], guardados[0][1])
            if r["ok"] or buscado not in self.GENERICOS_BT:
                return r
        elif len(guardados) > 1:
            return self._bt_elegir(frase("bt_cual_conecto"), guardados, "conectar")
        if que == "emparejar":   # ya con el «sí» de la persona: el que se encontró al buscar (sin volver a buscar)
            nuevos = [a for a in conocidos if not a[2]["emparejado"] and not a[2]["conectado"]]
            if len(nuevos) == 1:
                return await self._bt_conectar(nuevos[0][0], nuevos[0][1], nuevo=True)
        await _orden("bluetoothctl", "--timeout", "12", "scan", "on", espera=20)
        candidatos = [a for a in self._bt_nombra(await self._bt_aparatos(), buscado) if not a[2]["conectado"]]
        if not candidatos:
            return {"ok": True, "texto": "No encuentro nada nuevo para conectar. Pon tus audífonos o tu parlante en modo "
                                         "de emparejar (suele ser mantener el botón hasta que parpadee) y vuelve a pedírmelo."}
        if len(candidatos) > 1:
            return self._bt_elegir(frase("bt_encontre", lista=", ".join(n for _, n, _ in candidatos[:6])), candidatos,
                                   "conectar")
        mac, n, info = candidatos[0]
        if not info["emparejado"] and que != "emparejar":
            # uno que este equipo nunca vio: se pregunta antes de emparejarlo (revisión 16/11)
            return {"ok": True, "texto": frase("bt_nuevo", nombre=n),
                    "datos": {"confirmar": {"herramienta": "equipo", "accion": "bluetooth", "texto": n,
                                            "args": {"que": "emparejar", "nombre": n}}}}
        return await self._bt_conectar(mac, n, nuevo=not info["emparejado"])

    # ── por dónde suena (Fase 1): «que suene por los audífonos», «por el equipo» (wpctl, ya en la ISO) ──
    async def _salidas_sonido(self):
        """[{"id", "nombre", "actual", "bt"}] de las salidas de sonido; None si no hay wpctl."""
        codigo, salida = await _orden("wpctl", "status", espera=10)
        if codigo is None:
            return None
        salidas, dentro = [], False
        for linea in salida.splitlines():
            limpia = re.sub(r"[│├└─]", " ", linea)
            if re.search(r"\bSinks:", limpia):
                dentro = True
                continue
            if dentro:
                m = re.match(r"\s*(\*)?\s*(\d+)\.\s+(.+?)(?:\s+\[vol:[^\]]*\])?\s*$", limpia)
                if not m:
                    break   # se acabó la lista de salidas (la línea en blanco o «Sources:»)
                salidas.append({"id": m.group(2), "nombre": m.group(3).strip(), "actual": bool(m.group(1))})
        for s in salidas:
            _, info = await _orden("wpctl", "inspect", s["id"], espera=5)
            s["bt"] = "bluez" in (info or "")
        return salidas

    async def _equipo_sonido(self, nombre="", que="", **_):
        salidas = await self._salidas_sonido()
        if salidas is None:
            return _no()
        if not salidas:
            return {"ok": False, "texto": frase("sonido_sin_salidas")}
        dicho = _sin_tildes(nombre or que).strip()
        exactas = [s for s in salidas if _sin_tildes(s["nombre"]) == dicho]
        if exactas:   # la fila que tocó de la lista, o «deshaz»
            elegidas = exactas
        elif re.search(r"audifon|auricular|cascos|diadema|bluetooth|inalambric|parlante|bafle", dicho):
            elegidas = [s for s in salidas if s["bt"]] or [s for s in salidas if re.search(
                r"headphone|auricular|headset", s["nombre"], re.I)]
            if not elegidas:
                return {"ok": False, "texto": frase("sonido_sin_audifonos")}
        elif re.search(r"equipo|computador|portatil|\bpc\b|interno|este|parlantes del|altavoces del", dicho):
            internas = [s for s in salidas if not s["bt"] and not re.search(r"hdmi|displayport", s["nombre"], re.I)]
            elegidas = [s for s in internas if re.search(r"analog|speaker|built-in|interno", s["nombre"], re.I)] \
                or internas
        elif re.search(r"\btele|televisor|hdmi|pantalla|proyector|monitor", dicho):
            elegidas = [s for s in salidas if re.search(r"hdmi|displayport", s["nombre"], re.I)]
        else:
            palabras = [p for p in re.findall(r"\w{3,}", dicho) if p not in ("los", "las", "por", "del", "que")]
            elegidas = [s for s in salidas if any(p in _sin_tildes(s["nombre"]) for p in palabras)] if palabras else []
        if not elegidas:
            return {"ok": True, "texto": frase("sonido_cual", lista=", ".join(s["nombre"] for s in salidas[:6])),
                    "datos": {"opciones": [{"texto": s["nombre"], "herramienta": "equipo", "accion": "sonido",
                                            "args": {"nombre": s["nombre"]}} for s in salidas[:6]]}}
        if len(elegidas) > 1:
            return {"ok": True, "texto": frase("sonido_cual", lista=", ".join(s["nombre"] for s in elegidas[:6])),
                    "datos": {"opciones": [{"texto": s["nombre"], "herramienta": "equipo", "accion": "sonido",
                                            "args": {"nombre": s["nombre"]}} for s in elegidas[:6]]}}
        s = elegidas[0]
        if s["actual"]:
            return {"ok": True, "texto": frase("sonido_ya", nombre=s["nombre"])}
        antes = next((x for x in salidas if x["actual"]), None)
        codigo, _ = await _orden("wpctl", "set-default", s["id"])
        if codigo != 0:
            return {"ok": False, "texto": frase("sonido_no_cambia")}
        r = {"ok": True, "texto": frase("sonido_puesto", nombre=s["nombre"])}
        if antes:
            r["deshacer"] = {"herramienta": "equipo", "accion": "sonido", "args": {"nombre": antes["nombre"]}}
        return r


class BrazoDBus(Brazo):
    """El brazo de verdad: `markai-brazo` (root) por el bus del sistema, org.markai.Brazo (ver v3/brazo/).

    Traduce los verbos del núcleo («herramienta.accion») a los del brazo y deja en `BrazoSesion` lo que no necesita
    root (abrir programas, volumen, brillo, estado del wifi…). El permiso lo firma el brazo: aquí solo se pasa.
    `al_paso(texto, fraccion)` recibe el progreso (fraccion -1 si no se sabe); se llama en el bucle de asyncio.
    Necesita python3-gi (Debian). Sin él o sin el servicio, responde «no disponible» con una frase humana.
    """
    NOMBRE, RUTA, INTERFAZ = "org.markai.Brazo", "/org/markai/Brazo", "org.markai.Brazo1"
    SIN_ESPERA = 2147483647  # instalar puede tardar minutos: sin tope en la llamada (G_MAXINT)
    DE_ROOT = {"paquetes.instalar": "paquete.instalar", "paquetes.quitar": "paquete.quitar",
               # JC 30/11: lo que no está en la tienda, de la web oficial de su fabricante (lista cerrada del brazo)
               "paquetes.instalar_oficial": "programa.oficial",
               "equipo.complemento_hp": "impresora.complemento_hp",
               "paquetes.actualizar": "sistema.actualizar", "equipo.controladores": "controladores.instalar",
               "red.conectar": "red.conectar",
               # JC 24/11: volver a la foto del sistema (con el «sí» al plan) y el cortafuegos para el celular
               "respaldo.volver_sistema": "foto.volver", "respaldo.cortafuegos_celular": "red.celular",
               "respaldo.cerrar_celular": "red.celular_cerrar",
               # JC 25/11: lo mismo para tus otros equipos (Syncthing): 22000-22099 y 21027/udp, solo esa subred
               "respaldo.cortafuegos_equipos": "red.equipos", "respaldo.cerrar_equipos": "red.equipos_cerrar",
               # beta pública (25/11): la actualización de Markai por internet (solo tras el «sí» a su pregunta)
               "markai.actualizar": "markai.actualizar"}
    # Lo que el núcleo deja hacer sin preguntar pero el brazo firma igual (JC 29/10: el wifi, directo y con deshacer).
    SIN_PREGUNTA = {"red.conectar"}
    # verbo del brazo → (herramienta, accion) del núcleo, para el «deshacer»
    AL_NUCLEO = {"paquete.instalar": ("paquetes", "instalar"), "paquete.quitar": ("paquetes", "quitar"),
                 "red.conectar": ("red", "conectar")}

    def __init__(self, sesion=None, al_paso=None):
        self.sesion = sesion or BrazoSesion()
        self.al_paso = al_paso
        self._bus = self._GLib = None
        self._bucle = None
        self._controladores = {}  # ficha → argumentos de controladores.instalar (salen de la revisión)
        self._rechazos = {}       # (verbo, args) → por qué el brazo no dio permiso (para decirlo luego)

    # ---------- conexión ----------
    def _conectar(self):
        """Bus del sistema + un hilo con su propio bucle de GLib solo para recibir las señales `Paso`."""
        if self._bus is not None:
            return
        import threading
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        listo = threading.Event()

        def hilo():
            contexto = GLib.MainContext.new()
            contexto.push_thread_default()
            bus.signal_subscribe(self.NOMBRE, self.INTERFAZ, "Paso", self.RUTA, None, Gio.DBusSignalFlags.NONE,
                                 self._paso, None)
            listo.set()
            GLib.MainLoop.new(contexto, False).run()

        threading.Thread(target=hilo, name="brazo-pasos", daemon=True).start()
        listo.wait(5)
        self._bus, self._GLib = bus, GLib

    def _paso(self, _con, _remitente, _ruta, _interfaz, _senal, parametros, _datos):
        texto, fraccion = parametros.unpack()
        if self.al_paso and self._bucle:
            self._bucle.call_soon_threadsafe(self.al_paso, texto, fraccion)

    def _llamar(self, metodo, valores, firma, espera):
        self._conectar()
        GLib = self._GLib
        return self._bus.call_sync(self.NOMBRE, self.RUTA, self.INTERFAZ, metodo, GLib.Variant(firma, valores),
                                   GLib.VariantType("(s)"), 0, espera, None).unpack()[0]

    async def _dbus(self, metodo, valores, firma, espera):
        self._bucle = asyncio.get_running_loop()
        return await asyncio.to_thread(self._llamar, metodo, valores, firma, espera)

    async def _permiso_root(self, verbo, args):
        import json
        # la de la terminal pide antes la contraseña del sistema (polkit espera hasta 5 minutos)
        espera = 330000 if verbo == "terminal.root" else 30000
        try:
            return await self._dbus("Permiso", (verbo, json.dumps(args)), "(ss)", espera)
        except Exception as e:  # GLib.Error: rechazado (con el porqué en JSON) o sin servicio
            mensaje = getattr(e, "message", "")
            try:
                self._rechazos[(verbo, json.dumps(args, sort_keys=True))] = json.loads(mensaje)
            except ValueError:
                registro.warning("brazo: permiso %s: %r", verbo, e)
            return None

    async def _hacer_root(self, verbo, args, ficha="", clave=None):
        import json
        try:
            if clave is None:
                crudo = await self._dbus("Hacer", (verbo, json.dumps(args), ficha or ""), "(sss)", self.SIN_ESPERA)
            else:
                crudo = await self._dbus("ConectarWifi", (json.dumps(args), ficha or "", clave), "(sss)",
                                         self.SIN_ESPERA)
            r = json.loads(crudo)
        except Exception as e:
            registro.warning("brazo: %s no disponible: %s", verbo, type(e).__name__)  # nunca la clave
            return _no()
        if not r.get("ok") and not ficha:
            r = self._rechazos.pop((verbo, json.dumps(args, sort_keys=True)), r)
        nombre = args.get("nombre")
        if isinstance(nombre, str) and r.get("texto") and catalogo.nombre_de(nombre) != nombre:  # «Instalado GIMP.»
            r["texto"] = r["texto"].replace(nombre, catalogo.nombre_de(nombre))
        deshacer = r.pop("deshacer", None)
        if deshacer and deshacer.get("verbo") in self.AL_NUCLEO:
            herramienta, accion = self.AL_NUCLEO[deshacer["verbo"]]
            r["deshacer"] = {"herramienta": herramienta, "accion": accion, "args": deshacer.get("args", {})}
        return r

    # ---------- contrato del núcleo ----------
    def _args_root(self, verbo, args):
        if verbo == "paquetes.quitar" and args.get("boton") is True:
            # La persona tocó el botón «Sí» (no la voz): solo así se quita lo que trae el sistema.
            n = str(args.get("nombre", ""))
            if not catalogo.es_flathub(n):
                n = catalogo.flatpak_instalado(catalogo.paquete_de(n)) or n
            return {"nombre": n, "boton": True}
        if verbo == "paquetes.quitar":
            # VM 2912g: «desinstala obsidian» → el id de Flathub de lo instalado (el brazo solo conoce ids)
            n = catalogo.paquete_de(str(args.get("nombre", "")))
            return {"nombre": n if catalogo.es_flathub(n) else (catalogo.flatpak_instalado(n) or n)}
        if verbo.startswith("paquetes.") and verbo != "paquetes.actualizar":
            return {"nombre": catalogo.paquete_de(str(args.get("nombre", "")))}
        if verbo == "red.conectar":
            return {"red": str(args.get("red", ""))}
        boton = {"boton": True} if args.get("boton") is True else {}   # lo pone el núcleo con el botón (nunca la IA)
        if verbo == "respaldo.volver_sistema":
            return {"foto": str(args.get("foto", "")), "plan": str(args.get("plan", "")), **boton}
        if verbo == "markai.actualizar":   # la versión que vio la persona (el brazo solo pone esa)
            return {"version": str(args.get("version", ""))}
        if verbo in ("respaldo.cortafuegos_celular", "respaldo.cortafuegos_equipos"):
            # la conexión y la subred que vio la persona (las ponen celular.py y equipos.py)
            return {"conexion": str(args.get("conexion", "")), "subred": str(args.get("subred", "")), **boton}
        return {}

    @staticmethod
    def _foto_root(args):
        """respaldo.punto_restauracion → (verbo del brazo, argumentos): guardar una foto o mirar qué haría volver a una."""
        que = str(args.get("que", "")).lower()
        if que == "tomar":
            return "foto.tomar", {"motivo": "la pediste tú"}
        return "foto.ver", ({"tipo": que} if que in ("controladores", "actualizar", "markai", "manual", "volver")
                            else {})

    @staticmethod
    def _ia_root(args):
        """equipo.mejorar_ia → (verbo del brazo, argumentos): bajar una IA de la lista cerrada, o cancelar."""
        if str(args.get("que", "")).lower() == "cancelar":
            return "ia.cancelar", {}
        return "ia.mejorar", {"archivo": str(args.get("archivo", ""))}

    async def permiso(self, verbo, args):
        if verbo == "equipo.mejorar_ia":
            return await self._permiso_root(*self._ia_root(args))
        if verbo == "equipo.controladores" and args.get("paquetes"):
            # El núcleo ya revisó y la persona dijo «sí» a esta lista exacta: el permiso es para ella y nada más.
            lista = sorted(str(p) for p in args["paquetes"])
            ficha = await self._permiso_root("controladores.instalar", {"paquetes": lista})
            if ficha:
                self._controladores[ficha] = {"paquetes": lista}
            return ficha
        if verbo == "equipo.controladores":
            # Se revisa ahora (solo mirar) y el permiso es para instalar exactamente lo que salió.
            revision = await self._hacer_root("controladores.revisar", {})
            datos = revision.get("datos") or {}
            lista = sorted(datos.get("instalables", []) + ([] if datos.get("arranque_seguro") else
                                                           datos.get("con_llave", [])))
            if not lista:
                ficha = "nada:" + secrets.token_hex(8)
                self._controladores[ficha] = revision
                return ficha
            ficha = await self._permiso_root("controladores.instalar", {"paquetes": lista})
            if ficha:
                self._controladores[ficha] = {"paquetes": lista}
            return ficha
        if verbo in self.DE_ROOT:
            return await self._permiso_root(self.DE_ROOT[verbo], self._args_root(verbo, args))
        return await self.sesion.permiso(verbo, args)

    async def hacer(self, verbo, args, ficha=None):
        if verbo == "equipo.mejorar_ia":
            return await self._hacer_root(*self._ia_root(args), ficha)
        if verbo == "respaldo.punto_restauracion":   # JC 24/11: guardarla (lo pidió ella: firmado sin preguntar) o mirarla
            verbo_root, args_root = self._foto_root(args)
            if verbo_root == "foto.tomar" and ficha is None:
                ficha = await self._permiso_root(verbo_root, args_root)
            return await self._hacer_root(verbo_root, args_root, ficha)
        if verbo == "equipo.controladores":
            guardado = self._controladores.pop(ficha, None) if ficha else None
            if guardado is None:
                return _no("algo_fallo")
            if ficha.startswith("nada:"):  # no había nada que instalar: se cuenta la revisión
                return {"ok": bool(guardado.get("ok")), "texto": guardado.get("texto") or frase("no_disponible")}
            return await self._hacer_root("controladores.instalar", guardado, ficha)
        if verbo == "equipo.diagnosticar":
            que = str(args.get("que", "")).lower()
            if any(p in que for p in ("red", "wifi", "wi-fi", "internet", "conex")):
                return await self._hacer_root("red.diagnosticar", {})
            if any(p in que for p in ("controlador", "driver", "gráfica", "grafica", "firmware", "sonido",
                                      "bluetooth", "cámara", "camara", "impresora", "pieza")):
                return await self._hacer_root("controladores.revisar", {})
            return await self._hacer_root("equipo.info", {})
        if verbo in self.DE_ROOT:
            verbo_root, args_root = self.DE_ROOT[verbo], self._args_root(verbo, args)
            if ficha is None and verbo in self.SIN_PREGUNTA:
                ficha = await self._permiso_root(verbo_root, args_root)
            return await self._hacer_root(verbo_root, args_root, ficha)
        return await self.sesion.hacer(verbo, args, ficha)

    # ---------- la terminal con permiso (JC 27/11) ----------
    # Solo las llama Nucleo._terminal_*: el código («R45») lo genera el núcleo y lo dice la persona; el modelo nunca lo
    # ve. El brazo guarda el código de esa orden antes de preguntar («reto») y solo da el permiso si luego llega la
    # misma orden con el mismo código: sin él no hay ficha, y sin ficha no hay orden de administrador.
    tiene_root = True

    async def terminal_reto(self, orden, codigo):
        r = await self._hacer_root("terminal.reto", {"orden": str(orden), "codigo": str(codigo)})
        return bool(r.get("ok"))

    async def terminal_root(self, orden, codigo):
        import json
        args = {"orden": str(orden), "codigo": str(codigo)}
        ficha = await self._permiso_root("terminal.root", args)
        if not ficha:
            r = self._rechazos.pop(("terminal.root", json.dumps(args, sort_keys=True)), None) or {}
            return {"ok": False, "motivo": r.get("motivo") or "sin_ficha", "texto": r.get("texto") or ""}
        return await self._hacer_root("terminal.root", args, ficha)

    async def terminal_parar(self):
        return await self._hacer_root("terminal.parar", {})

    # ---------- el nivel de una cuenta estándar (JC 29/11): como lo delicado de la terminal, con su código ----------
    async def cuenta_reto(self, cuenta, nivel, codigo):
        r = await self._hacer_root("cuentas.reto", {"cuenta": str(cuenta), "nivel": str(nivel), "codigo": str(codigo)})
        return bool(r.get("ok"))

    async def cuenta_nivel(self, cuenta, nivel, codigo):
        import json
        args = {"cuenta": str(cuenta), "nivel": str(nivel), "codigo": str(codigo)}
        ficha = await self._permiso_root("cuentas.nivel", args)
        if not ficha:
            r = self._rechazos.pop(("cuentas.nivel", json.dumps(args, sort_keys=True)), None) or {}
            return {"ok": False, "motivo": r.get("motivo") or "sin_ficha", "texto": r.get("texto") or ""}
        return await self._hacer_root("cuentas.nivel", args, ficha)

    async def conectar_wifi(self, red, clave):
        """Para el campo de contraseña de la barra (lo escribe la persona, nunca el modelo). No se apunta en ningún
        registro ni pasa por el historial del modelo."""
        args = {"red": str(red)}
        ficha = await self._permiso_root("red.conectar", args)
        return await self._hacer_root("red.conectar", args, ficha, clave=str(clave))


async def brazo_de_root_disponible():
    """¿Está `org.markai.Brazo` en el bus del sistema (activable o ya en marcha)? Se mira una vez al arrancar."""
    if platform.system() != "Linux" or not shutil.which("gdbus"):
        return False
    for metodo in ("ListActivatableNames", "ListNames"):
        try:
            p = await asyncio.create_subprocess_exec(
                "gdbus", "call", "--system", "--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus",
                "--method", f"org.freedesktop.DBus.{metodo}", stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL)
            salida, _ = await asyncio.wait_for(p.communicate(), 3)
        except (OSError, TimeoutError):
            return False
        if "'org.markai.Brazo'" in salida.decode(errors="replace"):
            return True
    return False


async def elegir(al_paso=None, disponible=brazo_de_root_disponible):
    """El brazo de root si está; si no, sin decir nada, el de la sesión."""
    try:
        if await disponible():
            return BrazoDBus(al_paso=al_paso)
    except Exception:
        registro.info("brazo de root no disponible")
    sesion = BrazoSesion()
    sesion.al_paso = al_paso   # JC 24/11: lo largo de la sesión (la copia de seguridad) también cuenta cómo va
    return sesion
