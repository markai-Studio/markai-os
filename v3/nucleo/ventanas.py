# SPDX-License-Identifier: GPL-3.0-or-later
"""ventanas · con el panel lateral abierto, las ventanas se acomodan a su lado (JC 19/11: «el panel tapa las ventanas»).

El panel ya reserva su sitio (zona exclusiva de layer-shell, cara/main.cpp: prepararPanel): KWin encoge solo las
ventanas MAXIMIZADAS. Las que no lo están (el navegador que abre el agente, un documento) se quedaban debajo. Aquí, al
abrirse el panel, un guion de KWin (el que maneja las ventanas) aparta o estrecha las que entran en su franja; al
cerrarse, devuelve el ancho a las que dejó pegadas a él. Las maximizadas se vuelven a ajustar al sitio libre.

Seguridad: el guion lo escribe este archivo (nunca texto de fuera; solo entra un sí/no), se carga, se ejecuta una vez y
se quita. No cierra, no mueve de escritorio ni toca ventanas especiales (paneles, avisos, el escritorio).
JC 20/11: también ver y cerrar las ventanas abiertas (lista, cerrar; ver más abajo): cerrar es como su ✕.
Gasto: una llamada al abrir o cerrar el panel (unos milisegundos en KWin); nada mientras está abierto.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import time

import tamano

NOMBRE = "markai-panel-ventanas"
ESPERA = 0.45   # a que KWin ya tenga (o ya no tenga) el panel: entra en 320 ms y sale en 220 ms

# El mismo ancho que Panel.qml (360 px a 1366 de ancho, 460 a 1920, por el tamaño de todo, entre 300 y 560; JC 20/11 y
# 22/11). Las ventanas que ya acaban antes del panel no se tocan. «abrir» y «tam» los pone el código: true o false y un
# número (tamano.py), nada más.
GUION = """
(function () {
    const abrir = %s;
    const tam = %s;
    const salida = workspace.activeScreen;
    const pantalla = workspace.clientArea(KWin.FullScreenArea, salida, workspace.currentDesktop);
    const ancho = Math.round(Math.max(300, Math.min(560, (360 + (pantalla.width - 1366) * 0.18) * tam)));
    const borde = pantalla.x + pantalla.width - ancho;
    const derecha = pantalla.x + pantalla.width;
    workspace.windowList().forEach(function (w) {
        if (!w.normalWindow || w.specialWindow || w.fullScreen || w.minimized || w.output !== salida) return;
        if (!w.moveable || !w.resizeable) return;
        const g = w.frameGeometry;
        const maximizada = (typeof w.maximizeMode === "number") ? w.maximizeMode !== 0
            : (g.width >= pantalla.width - 2 && g.height >= pantalla.height * 0.85);
        if (maximizada) {   // que vuelva a ocupar el sitio libre (con el panel o sin él)
            if (abrir ? g.x + g.width > borde + 1 : g.x + g.width < derecha - 1) {
                w.setMaximize(false, false);
                w.setMaximize(true, true);
            }
            return;
        }
        if (abrir) {
            if (g.x + g.width <= borde + 1) return;              // no entra en la franja del panel
            const minimo = Math.max(320, (w.minSize && w.minSize.width) || 0);
            let x = g.x, an = g.width;
            const mover = Math.min(x + an - borde, Math.max(0, x - pantalla.x));
            x -= mover;                                          // primero se aparta hacia la izquierda
            if (x + an > borde) an = Math.max(minimo, borde - x);  // y si no cabe, se estrecha
            w.frameGeometry = {x: x, y: g.y, width: an, height: g.height};
        } else if (Math.abs(g.x + g.width - borde) <= 2) {      // la que quedó pegada al panel recupera el sitio
            w.frameGeometry = {x: g.x, y: g.y, width: Math.min(g.width + ancho, derecha - g.x), height: g.height};
        }
    });
})();
"""


def guion(abrir, tam=1.0):
    return GUION % ("true" if abrir else "false", repr(float(tamano.ajustar(tam))))


def _gdbus(*argumentos):
    return subprocess.run(["gdbus", "call", "--session", "--dest", "org.kde.KWin", *argumentos],
                          capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)


def _hay_kwin():
    return bool(shutil.which("gdbus")) and os.environ.get("XDG_SESSION_TYPE", "wayland") == "wayland"


def _correr_guion(texto, nombre=NOMBRE):
    """Carga en KWin un guion escrito aquí, lo ejecuta una vez y lo quita. True si KWin lo ejecutó."""
    carpeta = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir())
    try:
        # un archivo nuevo y solo suyo (no uno que alguien dejara con ese nombre)
        with tempfile.NamedTemporaryFile("w", suffix=".js", prefix=nombre + "-", dir=carpeta, delete=False) as f:
            f.write(texto)
        archivo = pathlib.Path(f.name)
    except OSError:
        return False
    try:
        _gdbus("--object-path", "/Scripting", "--method", "org.kde.kwin.Scripting.unloadScript", nombre)
        hecho = _gdbus("--object-path", "/Scripting", "--method", "org.kde.kwin.Scripting.loadScript",
                       str(archivo), nombre)
        numero = re.search(r"(-?\d+)", hecho.stdout or "")
        if hecho.returncode != 0 or not numero or int(numero[1]) < 0:
            return False
        # KWin 6: /Scripting/ScriptN; antes, /N
        for ruta in (f"/Scripting/Script{numero[1]}", f"/{numero[1]}"):
            if _gdbus("--object-path", ruta, "--method", "org.kde.kwin.Script.run").returncode == 0:
                time.sleep(0.3)   # que KWin lo lea y lo haga antes de quitarlo
                return True
        return False
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        try:
            _gdbus("--object-path", "/Scripting", "--method", "org.kde.kwin.Scripting.unloadScript", nombre)
        except (OSError, subprocess.SubprocessError):
            pass
        archivo.unlink(missing_ok=True)


def acomodar(abrir, espera=ESPERA):
    """Aparta las ventanas del panel (abrir=True) o les devuelve el sitio (False). True si KWin lo ejecutó."""
    if not _hay_kwin():
        return False
    time.sleep(espera)
    return _correr_guion(guion(abrir, tamano.factor()))


# ───────────────────── ver y cerrar las ventanas abiertas (JC 20/11) ─────────────────────
# «cierra todas las ventanas» → «no tengo ninguna ventana abierta»: el agente no veía las ventanas. En Wayland solo
# KWin sabe cuáles hay: un guion suyo las cuenta y se las pasa a este proceso por el bus de la sesión (callDBus a una
# conexión privada que se abre solo para eso y que solo acepta lo que llega de KWin). Cerrar es como la ✕ de cada
# ventana (closeWindow): el programa pregunta si guardar lo que no esté guardado; nunca se mata nada.
# Nunca se cierran ni se cuentan: la barra, el dock y el panel de Markai, el escritorio, los paneles de Plasma, avisos,
# menús ni nada que no sea una ventana normal.
NOMBRE_LISTA, NOMBRE_CERRAR = "markai-ventanas-lista", "markai-ventanas-cerrar"
RUTA_DBUS, INTERFAZ_DBUS = "/markai/ventanas", "org.markai.Ventanas"
XML_DBUS = f"""<node><interface name="{INTERFAZ_DBUS}"><method name="lista"><arg type="s" direction="in"/></method>
</interface></node>"""
UNICO = re.compile(r"^:\d+\.\d+$")
ID_VENTANA = re.compile(r"^\{?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}?$")
# lo propio y lo del escritorio: nunca entra
DEL_SISTEMA = re.compile(r"markai|plasmashell|org\.kde\.plasmashell|krunner|kwin|ksmserver|xdg-desktop-portal"
                         r"|polkit|ksplash|org\.kde\.kded|spectacle-overlay", re.I)

GUION_LISTA = """
(function () {
    const lista = [];
    const orden = workspace.stackingOrder || workspace.windowList();
    orden.forEach(function (w) {
        lista.push({id: String(w.internalId), titulo: String(w.caption || ""), clase: String(w.resourceClass || ""),
                    programa: String(w.desktopFileName || ""), normal: !!w.normalWindow, especial: !!w.specialWindow,
                    saltar: !!w.skipTaskbar, cerrable: w.closeable !== false, activa: w === workspace.activeWindow});
    });
    callDBus(%s, "%s", "%s", "lista", JSON.stringify(lista));
})();
"""

GUION_CERRAR = """
(function () {
    const cerrar = %s;
    workspace.windowList().forEach(function (w) {
        if (cerrar.indexOf(String(w.internalId)) >= 0 && w.normalWindow && w.closeable !== false) w.closeWindow();
    });
})();
"""


def guion_lista(unico):
    """El guion que cuenta las ventanas; `unico` (el nombre en el bus, «:1.42») lo pone el código y se comprueba."""
    if not UNICO.fullmatch(str(unico)):
        raise ValueError("nombre en el bus no válido")
    return GUION_LISTA % (json.dumps(unico), RUTA_DBUS, INTERFAZ_DBUS)


def guion_cerrar(ids):
    """El guion que cierra esas ventanas (solo ids con forma de UUID: nada de fuera entra como código)."""
    ids = [str(i) for i in ids if ID_VENTANA.fullmatch(str(i))]
    return GUION_CERRAR % json.dumps(ids)


def nombre_de(v):
    """Cómo se le dice a la persona: «Firefox», «Descargas — Dolphin» → «Descargas (carpetas)»."""
    titulo = re.sub(r"\s+", " ", str(v.get("titulo") or "")).strip()
    clase = str(v.get("programa") or v.get("clase") or "").split(".")[-1]
    programa = {"dolphin": "carpetas", "firefox": "Firefox", "org.kde.dolphin": "carpetas", "okular": "Okular",
                "gwenview": "Gwenview", "kate": "Kate", "konsole": "Consola", "libreoffice": "LibreOffice",
                "soffice": "LibreOffice"}.get(clase.lower(), clase)
    titulo = re.sub(r"\s+[—–-]\s+[^—–-]+$", "", titulo) if titulo else ""
    if titulo and programa and programa.lower() not in titulo.lower():
        return f"{titulo[:50]} ({programa})"
    return (titulo or programa or "ventana")[:60]


def de_la_persona(lista):
    """Solo las ventanas normales de la persona (nada de Markai ni del escritorio), de la de arriba a la de abajo."""
    buenas = []
    for v in lista if isinstance(lista, list) else []:
        if not isinstance(v, dict) or not v.get("normal") or v.get("especial") or not v.get("cerrable", True):
            continue
        if not ID_VENTANA.fullmatch(str(v.get("id", ""))):
            continue
        if DEL_SISTEMA.search(f"{v.get('clase', '')} {v.get('programa', '')}"):
            continue
        buenas.append({"id": str(v["id"]), "nombre": nombre_de(v), "clase": str(v.get("clase") or ""),
                       "programa": str(v.get("programa") or ""), "activa": bool(v.get("activa"))})
    return list(reversed(buenas))   # stackingOrder va de abajo arriba: la primera es la de delante


def lista(espera=3.0):
    """Las ventanas abiertas de la persona ([{id, nombre, clase, programa, activa}], la de delante primero), o None si
    no se puede saber (fuera de Plasma, sin KWin o sin python3-gi)."""
    if not _hay_kwin():
        return None
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
    except (ImportError, ValueError):
        return None
    contexto = GLib.MainContext.new()
    contexto.push_thread_default()
    conexion, registro, llegado = None, None, []
    try:
        direccion = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
        conexion = Gio.DBusConnection.new_for_address_sync(
            direccion, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
            | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        kwin = conexion.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                  "GetNameOwner", GLib.Variant("(s)", ("org.kde.KWin",)), GLib.VariantType("(s)"),
                                  Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]

        def al_llamar(_c, remitente, _ruta, _interfaz, metodo, parametros, invocacion):
            if remitente == kwin and metodo == "lista" and not llegado:   # solo lo que manda KWin
                try:
                    llegado.append(json.loads(parametros.unpack()[0]))
                except ValueError:
                    llegado.append([])
            invocacion.return_value(None)

        info = Gio.DBusNodeInfo.new_for_xml(XML_DBUS).interfaces[0]
        registro = conexion.register_object(RUTA_DBUS, info, al_llamar, None, None)
        if not _correr_guion(guion_lista(conexion.get_unique_name()), NOMBRE_LISTA):
            return None
        fin = time.monotonic() + espera
        while not llegado and time.monotonic() < fin:
            if not contexto.iteration(False):
                time.sleep(0.02)
        return de_la_persona(llegado[0]) if llegado else None
    except Exception:   # GLib.Error, sin bus…: no se sabe
        return None
    finally:
        if conexion is not None:
            if registro:
                conexion.unregister_object(registro)
            conexion.close_sync(None)
        contexto.pop_thread_default()


def cerrar(ids):
    """Cierra esas ventanas como su ✕ (cada programa pregunta si guardar). True si KWin lo ejecutó."""
    ids = [i for i in ids if ID_VENTANA.fullmatch(str(i))]
    if not ids or not _hay_kwin():
        return False
    return _correr_guion(guion_cerrar(ids), NOMBRE_CERRAR)


TODAS = {"todas", "todo", "todas las ventanas", "las ventanas", "mis ventanas"}
UNA = {"", "esa", "esta", "la de delante", "delante", "actual", "esa ventana", "la ventana"}


def es_de_programa(nombre):
    return _simple(nombre) not in TODAS | UNA


def _simple(texto):
    import unicodedata
    t = unicodedata.normalize("NFD", str(texto or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).strip()


_PROGRAMAS = {"carpetas": "dolphin", "carpeta": "dolphin", "archivos": "dolphin", "descargas": "dolphin",
              "documentos": "dolphin", "explorador": "dolphin", "navegador": "firefox", "internet": "firefox",
              "consola": "konsole", "terminal": "konsole", "fotos": "gwenview", "imagenes": "gwenview",
              "pdf": "okular", "documento": "libreoffice", "word": "libreoffice", "excel": "libreoffice"}


def cuales(abiertas, nombre=""):
    """De las ventanas abiertas (lista()), las que se cierran: todas, la de delante o las de un programa (por su
    nombre, su clase o lo que dice su título: «las de Descargas»)."""
    n = _simple(nombre)
    if n in TODAS:
        return list(abiertas)
    if n in UNA:
        return abiertas[:1]
    clave = _PROGRAMAS.get(n, n)
    return [v for v in abiertas if clave in _simple(f"{v.get('clase')} {v.get('programa')}")
            or n in _simple(v.get("nombre"))]
