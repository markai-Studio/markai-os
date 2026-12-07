# SPDX-License-Identifier: GPL-3.0-or-later
"""confianza · ¿el cliente del socket es de verdad la cara o el oído de Markai? (revisión de seguridad 28/11, C1)

El socket del núcleo lo puede abrir cualquier programa de la persona. Antes, cualquiera que se presentara podía leer
las tarjetas (con el código de una orden delicada) y contestarlas: root sin humano. Ahora:
  - las tarjetas, los pasos y el eco solo van a la cara comprobada;
  - el código y el «sí» de la terminal solo valen de la cara o del oído comprobados.
Se comprueba como el brazo comprueba al núcleo (v3/brazo/servicio.es_el_nucleo): por SO_PEERCRED (lo dice el núcleo
del sistema operativo, no el cliente) el proceso es de la misma persona, vive en su unidad (markai-cara.service o
markai-dictado.service), su ejecutable y su orden son los instalados, todo lo que tiene cargado es de root y nadie más
puede escribirlo (sin LD_PRELOAD ni bibliotecas de la casa), nadie lo depura y comparte los espacios de nombres del
núcleo.
Revisión 28/11 (H1): además, su entorno (/proc/PID/environ) no trae nada que cambie lo que carga (MARKAI_*, QT_* salvo
los de pantalla y teclado, QML*, QSG_*, LD_*, PYTHON*, módulos de GTK/GIO, un PATH con carpetas que no son de root,
un XDG_RUNTIME_DIR que no es el suyo), su padre es el systemd de la persona (el mismo que el del núcleo) y todo se
vuelve a mirar al aceptar cada código o cada «sí» (no solo al saludar).
Fuera de Linux (el Mac de desarrollo) o con MARKAI_CLIENTES_SIN_COMPROBAR=1 (solo las pruebas; la pone dobles.py) se
fía de lo que dice el «hola».
"""
import os
import platform
import re
import socket
import struct

CLIENTES = {
    "cara": {"unidad": "markai-cara.service", "orden": ["/usr/lib/markai/v3/cara/markai-cara"],
             "ejecutable": "/usr/lib/markai/v3/cara/markai-cara"},
    "oido": {"unidad": "markai-dictado.service",
             "orden": ["/usr/bin/python3", "-s", "-E", "/usr/lib/markai/v3/sistema/oido"],
             "ejecutable": "/usr/bin/python3"},
}
# Los QT_* que solo eligen pantalla, escala, accesibilidad o teclado (plugins del sistema, por nombre): Ubuntu y Plasma
# los ponen en la sesión. Cualquier otro (QT_PLUGIN_PATH, QT_QPA_PLATFORM_PLUGIN_PATH, QT_QUICK_CONTROLS_*…), fuera.
QT_PERMITIDOS = {"QT_QPA_PLATFORM", "QT_QPA_PLATFORMTHEME", "QT_AUTO_SCREEN_SCALE_FACTOR", "QT_SCALE_FACTOR",
                 "QT_SCREEN_SCALE_FACTORS", "QT_ENABLE_HIGHDPI_SCALING", "QT_FONT_DPI", "QT_ACCESSIBILITY",
                 "QT_LINUX_ACCESSIBILITY_ALWAYS_ON", "QT_IM_MODULE", "QT_IM_MODULES",
                 "QT_WAYLAND_RECONNECT"}   # prueba en Linux 28/11: Plasma 6 lo pone en toda la sesión (solo 0/1)
ENTORNO_PROHIBIDO = re.compile(r"^(?:MARKAI_|LD_|QML|QSG_|PYTHON|GIO_EXTRA_MODULES$|GIO_MODULE_DIR$|GTK_MODULES$"
                               r"|GTK_PATH$|GST_PLUGIN|PIPEWIRE_MODULE_DIR$|SPA_PLUGIN_DIR$|MALLOC_|GCONV_PATH$"
                               r"|LOCPATH$|NLSPATH$|HOSTALIASES$|RESOLV_HOST_CONF$|TMPDIR$|QTWEBENGINE)")


# Tercera revisión 28/11 (A1): también los VALORES. Lo que decide dónde se pinta la cara o con quién habla (otro
# compositor, un VNC, otro bus, un lector de pantalla ajeno) tiene que ser lo mismo que tiene el núcleo.
IGUALES_AL_NUCLEO = ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS")
FUERA = re.compile(r"^(?:IBUS_|AT_SPI_|GTK_IM_MODULE_FILE$|XMODIFIERS$)")
XDG_DE_SERIE = {"XDG_CONFIG_HOME": ".config", "XDG_DATA_HOME": ".local/share", "XDG_CACHE_HOME": ".cache",
                "XDG_STATE_HOME": ".local/state"}


def entorno_limpio(entorno, uid, programa_seguro=None, propio=None, casa=None):
    """→ "" si el entorno de la cara o del oído no cambia lo que cargan ni dónde se pinta; si no, el porqué."""
    programa_seguro = programa_seguro or _solo_de_root
    propio = os.environ if propio is None else propio
    casa = casa or os.path.expanduser("~")
    for k, v in entorno.items():
        if ENTORNO_PROHIBIDO.match(k) or FUERA.match(k) or (k.startswith("QT_") and k not in QT_PERMITIDOS):
            return f"entorno {k}"
    if entorno.get("QT_QPA_PLATFORM", "wayland") != "wayland":
        return "entorno QT_QPA_PLATFORM"
    # si el núcleo arrancó antes de que la sesión pusiera la variable, solo el valor de siempre
    de_siempre = {"WAYLAND_DISPLAY": {"wayland-0"}, "DISPLAY": {":0", ":1"},
                  "DBUS_SESSION_BUS_ADDRESS": {f"unix:path=/run/user/{uid}/bus"}}
    for k in IGUALES_AL_NUCLEO:
        if k in entorno and entorno[k] != propio.get(k) and not (k not in propio and entorno[k] in de_siempre[k]):
            return f"entorno {k}"
    for k, v in entorno.items():
        if k in XDG_DE_SERIE and os.path.normpath(v) != os.path.join(casa, XDG_DE_SERIE[k]):
            return f"entorno {k}"
        if k.startswith("XDG_") and k.endswith("_DIRS") and v != propio.get(k):
            for carpeta in v.split(":"):
                try:
                    if carpeta and (not carpeta.startswith("/") or not programa_seguro(carpeta)):
                        return f"entorno {k}"
                except OSError:
                    continue
    if "XDG_RUNTIME_DIR" in entorno and entorno["XDG_RUNTIME_DIR"].rstrip("/") != f"/run/user/{uid}":
        return "entorno XDG_RUNTIME_DIR"
    for carpeta in entorno.get("PATH", "").split(":"):
        try:
            if not carpeta.startswith("/") or not programa_seguro(carpeta):
                return "entorno PATH"
        except OSError:
            continue   # una carpeta que no existe no carga nada
    return ""


CGROUP = re.compile(r"^0::/user\.slice/user-(\d+)\.slice/user@(\d+)\.service/(?:.+/)?([^/]+\.service)$")


def sin_comprobar():
    if platform.system() != "Linux":
        return True
    # auditoría 03/12: el instalado, nunca por una variable (ver nucleo.ENTORNO_QUITADO); solo en una de pruebas
    # (el archivo /etc/markai/pruebas lo pone root en las máquinas de prueba; la ISO comprueba que no lo lleva)
    if os.path.realpath(__file__).startswith("/usr/lib/markai/"):
        return _prueba_de_root()
    return os.environ.get("MARKAI_CLIENTES_SIN_COMPROBAR") == "1"


def _prueba_de_root(ruta="/etc/markai/pruebas"):
    try:
        st = os.stat(ruta, follow_symlinks=False)
    except OSError:
        return False
    return st.st_uid == 0 and not st.st_mode & 0o022


def _solo_de_root(ruta):
    ruta = os.path.realpath(ruta)
    while True:
        st = os.stat(ruta)
        if st.st_uid != 0 or st.st_mode & 0o022:
            return False
        if ruta == "/":
            return True
        ruta = os.path.dirname(ruta)


def pid_de(escritor):
    """El proceso que abrió la conexión, según el sistema operativo (SO_PEERCRED) → (pid, uid) o (0, -1)."""
    try:
        s = escritor.get_extra_info("socket")
        pid, uid, _ = struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
        return pid, uid
    except (OSError, AttributeError, struct.error, TypeError):
        return 0, -1


def es_cliente(pid, uid, soy, proc="/proc", propio="self", programa_seguro=_solo_de_root, gestor=None,
               propio_entorno=None):
    """¿El proceso es el cliente `soy` instalado, de esta persona, sin nada metido? → (sí, motivo del no)."""
    esperado = CLIENTES.get(soy)
    if not esperado:
        return False, "cliente"
    if pid <= 0 or uid != os.getuid():
        return False, "uid"
    base = f"{proc}/{pid}"
    try:
        with open(f"{base}/status") as f:
            estado = dict(l.split(":", 1) for l in f.read().splitlines() if ":" in l)
        if {int(x) for x in estado["Uid"].split()} != {uid}:
            return False, "uid"
        if int(estado.get("TracerPid", "0").strip() or 0) != 0:
            return False, "depurado"
        if int(estado.get("PPid", "0").strip() or 0) != (os.getppid() if gestor is None else gestor):
            return False, "padre"   # su padre es el systemd de la persona, el mismo que el del núcleo
        with open(f"{base}/cgroup") as f:
            m = CGROUP.match(f.read().strip().splitlines()[-1])
        if not m or int(m.group(1)) != uid or int(m.group(2)) != uid or m.group(3) != esperado["unidad"]:
            return False, "unidad"
        with open(f"{base}/cmdline", "rb") as f:
            argv = [a.decode(errors="replace") for a in f.read().split(b"\0")[:-1]]
        if argv != esperado["orden"]:
            return False, "orden"
        exe, real = os.stat(f"{base}/exe"), os.stat(esperado["ejecutable"])
        if (exe.st_dev, exe.st_ino) != (real.st_dev, real.st_ino):
            return False, "ejecutable"
        if not programa_seguro(esperado["orden"][-1]):
            return False, "programa"
        with open(f"{base}/environ", "rb") as f:
            entorno = dict(e.decode(errors="replace").split("=", 1) for e in f.read().split(b"\0") if b"=" in e)
        motivo = entorno_limpio(entorno, uid, programa_seguro, propio=propio_entorno)
        if motivo:
            return False, motivo
        vistos = set()
        with open(f"{base}/maps") as f:
            for linea in f:
                partes = linea.split(None, 5)
                if len(partes) < 6 or "x" not in partes[1] or not partes[5].startswith("/"):
                    continue
                ruta = partes[5].rstrip("\n")
                if ruta.endswith(" (deleted)"):
                    ruta = os.path.dirname(ruta[:-len(" (deleted)")]) or "/"
                if ruta not in vistos:
                    vistos.add(ruta)
                    if not programa_seguro(ruta):
                        return False, "cargado"
        for ns in ("mnt", "user", "pid"):
            if os.readlink(f"{base}/ns/{ns}") != os.readlink(f"{proc}/{propio}/ns/{ns}"):
                return False, f"ns {ns}"
    except (OSError, ValueError, KeyError, IndexError) as e:
        return False, f"no se pudo mirar ({type(e).__name__})"
    return True, ""


def de_confianza(escritor, soy):
    """¿Este cliente del socket es la cara o el oído de verdad? (y «prueba», solo en las pruebas)"""
    if soy not in CLIENTES and soy != "prueba":
        return False
    if sin_comprobar():
        return True
    if soy == "prueba":
        return False
    pid, uid = pid_de(escritor)
    return es_cliente(pid, uid, soy)[0]


def sigue_siendo(escritor, soy):
    """H1: al aceptar un código o un «sí», se vuelve a mirar todo (depurador, entorno, lo cargado…)."""
    return de_confianza(escritor, soy)
