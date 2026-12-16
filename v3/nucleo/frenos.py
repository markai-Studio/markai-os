# SPDX-License-Identifier: GPL-3.0-or-later
"""Frenos del agente: deciden en código, no en la IA, qué se hace solo, qué pide ✅ y qué no se hace nunca.

La IA solo propone. Cada propuesta pasa por `decidir()` antes de tocar nada.
"""
import gettext
import json
import os
import pathlib
import re
import time
import urllib.parse

# v3: el núcleo corre en la sesión de cada persona; sus datos, en su carpeta (~/.local/share/markai).
DATOS = pathlib.Path(os.environ.get("MARKAI_DATOS") or
                     pathlib.Path(os.environ.get("XDG_DATA_HOME", pathlib.Path.home() / ".local/share")) / "markai")
PAUSA = DATOS / "PAUSA"
REGISTRO = DATOS / "registro" / "registro.jsonl"
INSTALADAS = DATOS / "registro" / "instaladas.json"  # apps que puso el agente: solo esas se pueden quitar

LIBRE, CON_OK, BLOQUEADO = "libre", "con_ok", "bloqueado"
# Tres niveles (JC, 29/10; sustituye a lo del 27/10 en lo que cambia): lo cotidiano y lo reversible van directos
# (LIBRE; lo reversible deja un «deshacer»: papelera, mover, reescribir, wifi). Lo crítico pide UNA confirmación,
# hablada («¿lo hago?» «sí») o con el botón (CON_VOZ).
# El botón en pantalla es obligatorio (CON_OK) solo para lo muy delicado: tocar sus propios frenos o su seguridad,
# quitar lo que trae el sistema (puede romperlo) y lo que cuesta dinero. Menos zancadillas, misma seguridad.
CON_VOZ = "con_voz"
# JC 27/11 (la terminal con permiso): lo delicado de la terminal (root, repositorios, borrar para siempre, /etc,
# servicios, bajar y ejecutar de internet, lo que no se sabe clasificar) pide un código corto que cambia cada vez
# («R45»), dicho o escrito por la persona. Ni un «sí» ni el botón bastan (terminal.py).
CON_CODIGO = "con_codigo"

# En el Mac (pruebas): únicos programas que el agente puede abrir (nombre para la IA → app del Mac).
PROGRAMAS = {"calculadora": "Calculator", "textedit": "TextEdit", "calendario": "Calendar", "notas": "Notes"}
# En Markai OS (principio 1d): cualquier programa con ventana instalado en el sistema, menos los que dan
# órdenes al sistema (terminales). Se buscan aquí; nunca se ejecuta una orden, solo se abre su lanzador.
CARPETAS_PROGRAMAS = [pathlib.Path(p) for p in os.environ.get(
    "MARKAI_PROGRAMAS",
    "/usr/share/applications:/var/lib/flatpak/exports/share/applications:/var/lib/snapd/desktop/applications").split(":")]
# Lo que la gente dice → cómo lo llaman en inglés los programas que no traen traducción (Firefox de snap…).
# Revisión 14/11 (familia «firefox-bin»): con los lanzadores de la ISO, «abre archivos» abría la transferencia por
# Bluetooth, «abre los ajustes» / «la configuración» / «el administrador de tareas» / «el visor de pdf» no encontraban
# nada y «abre la ayuda» abría (escondía) la propia ventana de Markai. Lo que la gente dice → el nombre del lanzador.
SINONIMOS = {"navegador": ["web browser"], "internet": ["web browser"], "navegador web": ["web browser"],
             "correo": ["mail client", "email", "cliente de correo"],
             "musica": ["music player", "reproductor de musica"],
             "videos": ["video player", "reproductor multimedia", "reproductor de video"],
             "fotos": ["image viewer", "photos"],
             **dict.fromkeys(["archivos", "mis archivos", "carpetas", "carpeta", "explorador", "explorador de archivos",
                              "administrador de archivos"], ["gestor de archivos", "file manager"]),
             **dict.fromkeys(["ajustes", "configuracion", "ajustes del sistema", "configuracion del sistema",
                              "preferencias", "panel de control", "opciones"],
                             ["preferencias del sistema", "system settings", "configuracion del sistema"]),
             **dict.fromkeys(["informacion del sistema", "info del sistema", "informacion del equipo"],
                             ["centro de informacion", "info center"]),
             **dict.fromkeys(["administrador de tareas", "monitor de recursos", "procesos", "monitor"],
                             ["monitor del sistema", "system monitor"]),
             **dict.fromkeys(["pdf", "visor de pdf", "lector de pdf", "pdfs"], ["visor de documentos", "document viewer"]),
             "ayuda": ["centro de ayuda", "help center"],
             **dict.fromkeys(["tienda", "tienda de aplicaciones", "tienda de programas", "centro de software"],
                             ["centro de software", "software center"]),
             **dict.fromkeys(["comprimir", "comprimidos", "zip", "descomprimir"],
                             ["herramienta de archivado", "archiving tool"]),
             **dict.fromkeys(["pantallazo", "captura", "capturas", "captura de pantalla"],
                             ["utilidad de capturas de pantalla", "screenshot capture utility"]),
             **dict.fromkeys(["word", "procesador de texto"], ["procesador de textos", "word processor"]),
             **dict.fromkeys(["excel", "hoja de calculo", "hojas de calculo"], ["hoja de calculo", "spreadsheet"]),
             **dict.fromkeys(["powerpoint", "presentaciones", "diapositivas"], ["presentacion", "presentation"]),
             **dict.fromkeys(["qr", "codigo qr", "codigos qr", "lector qr"], ["escaner de codigos de barras"])}
# «abre la calculadora», «cierra el programa de fotos»: el artículo no forma parte del nombre
ARTICULO = re.compile(r"^(?:(?:el|la|los|las|un|una|mi|mis)\s+)?(?:(?:programa|aplicacion|app)\s+(?:de(?:l)?\s+)?"
                      r"(?:(?:el|la|los|las)\s+)?)?")
# El escritorio de Markai OS es KDE: los lanzadores que no se ven en él («Preferencias del sistema de KDE», para otros
# escritorios) no cuentan. Sin la variable (servicio sin entorno) se supone KDE.
ESCRITORIO = {e.lower() for e in (os.environ.get("XDG_CURRENT_DESKTOP") or "KDE").split(":") if e}


def campos_lanzador(texto):
    """Los campos de la sección [Desktop Entry] de un lanzador. Revisión 14/11: Qrca y otros empiezan con
    «#!/usr/bin/env xdg-open» antes de la sección, y se leía solo esa línea (el programa no existía para Markai)."""
    campos, dentro = {}, False
    for linea in texto.splitlines():
        linea = linea.strip()
        if linea.startswith("["):
            if dentro:
                break
            dentro = linea == "[Desktop Entry]"
        elif dentro and linea and not linea.startswith("#"):
            clave, _, valor = linea.partition("=")
            campos.setdefault(clave.strip(), valor.strip())
    return campos


def se_ve_aqui(campos):
    """¿Se ve este lanzador en este escritorio (OnlyShowIn / NotShowIn)?"""
    solo = {e.lower() for e in campos.get("OnlyShowIn", "").split(";") if e}
    nunca = {e.lower() for e in campos.get("NotShowIn", "").split(";") if e}
    return not (solo and not solo & ESCRITORIO) and not nunca & ESCRITORIO
NO_ABRIR = re.compile(r"terminal|console|consola|ptyxis|xterm|konsole|tilix|kitty|alacritty|wezterm", re.IGNORECASE)

# Lo que nunca se toca, ni con ✅.
ARCHIVOS_SECRETOS = re.compile(
    r"(^|/)(\.env|\.ssh|\.gnupg|keychains?|.*\.key|.*\.pem|.*contrase[ñn]a.*|.*password.*|.*credencial.*)($|/)",
    re.IGNORECASE,
)
DATOS_SECRETOS = [
    re.compile(r"\b(?:\d[ -]?){13,19}\b"),                     # número de tarjeta
    re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}\b"),     # IBAN
    re.compile(r"\b(sk|pk|rk)[-_][A-Za-z0-9_-]{16,}"),          # claves de servicios
    # claves de IA y servicios con forma propia (auditoría 11/11: gsk_ y AIza no se reconocían)
    re.compile(r"\b(?:gsk_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|sk-ant-[A-Za-z0-9_-]{16,}|xox[bp]-[A-Za-z0-9-]{10,}"
               r"|gh[pous]_[A-Za-z0-9]{20,})"),
    re.compile(r"(contrase[ñn]a|password|passwd|cvv|pin)\s*[:=]", re.IGNORECASE),
]
# Nombre de paquete de apt (vlc) o de Flathub (org.videolan.VLC). Sin espacios ni símbolos: nunca una orden.
NOMBRE_APP = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,100}$")
# Acciones del sistema que no llevan nombre: qué palabras del pedido cuentan como «lo pidió la persona».
PEDIDOS_DE_SISTEMA = {
    "actualizar_sistema": re.compile(r"actualiz|update|al d[ií]a", re.IGNORECASE),
    "instalar_controladores": re.compile(r"controlador|driver|wifi|wi-fi|gr[aá]fica|impresora|sonido", re.IGNORECASE),
}
# JC 01/12 (2912d): el tema claro u oscuro, solo dicho así (ver decidir); «cambia de tema» o «el tema de la canción» no
TEMA_PEDIDO = re.compile(r"\b(?:tema|modo|aspecto|apariencia|estilo|colores)\b(?: \w+){0,3} (?:oscur\w*|negr\w*|clar\w*"
                         r"|blanc\w*|noche|nocturn\w*|dia|diurn\w*)\b"
                         r"|\b(?:oscur\w*|clar\w*|nocturn\w*)\b(?: \w+){0,3} (?:tema|modo|apariencia)\b"
                         r"|\b(?:dark|light) ?mode\b|\bponlo (?:oscuro|claro)\b|^deshaz\b")
# JC 01/12 (2912d): tras leer algo de fuera (lo de instalar AnyDesk), «agrega leche al mercado» y «agrega 1.000» pedían
# «¿lo hago?»: «agrega», «añade», «suma» o «mercado» también son la persona pidiendo apuntar
APUNTAR = re.compile(r"recuerd|apunt|anot|guard|agend|cita|pendient|lista|turno|nota|gast|pagu|compr|ingres|cobr|"
                     r"recib|cuent|alarma|avisa|agreg|añad|anad|\bsum[ae]|mercado|\bmete", re.IGNORECASE)
EDITORES = re.compile(r"libreoffice|writer|(?<!k)calc\b|impress|excel|word\b|powerpoint|hoja de calculo|procesador de texto"
                      r"|gimp|krita|inkscape|kdenlive|shotcut|audacity|kate\b|kwrite|editor de texto|blender|scribus")
LISTA_PEDIDA = re.compile(r"lista|agreg|añad|anad|apunt|anot|mete|compr|mercado|me falta|necesito|hace falta|pon(?:le|me)?\b",
                          re.IGNORECASE)
WEBS_DE_PAGO = re.compile(r"(checkout|/pay\b|pago|pagar|paypal|stripe\.com|bizum|transferencia)", re.IGNORECASE)


def registrar(evento, **datos):
    REGISTRO.parent.mkdir(parents=True, exist_ok=True)
    linea = {"hora": time.strftime("%Y-%m-%d %H:%M:%S"), "evento": evento, **datos}
    with REGISTRO.open("a") as f:
        f.write(json.dumps(linea, ensure_ascii=False) + "\n")


def en_pausa():
    return PAUSA.exists()


def pausar():
    PAUSA.touch()
    registrar("pausa")


def seguir():
    PAUSA.unlink(missing_ok=True)
    registrar("sigue")


def _normal(texto):
    return " ".join(texto.lower().translate(str.maketrans("áéíóúü", "aeiouu")).split())


# Lo que la gente «cierra» sin que sea un programa (Asus 13/11: «cierra YouTube» → «no es un programa»; «cierra el
# navegador de internet» acabó apagando el wifi; «cierra documentos» no cerraba la ventana de carpetas).
CERRAR_WEB = re.compile(r"(?:la |el )?(?:pagina|pestana|ventana|video|cancion)?(?: de| del)? ?(?:el |la )?"
                        r"(?:youtube|you tube|videos?|musica|cancion|netflix|facebook|instagram|tiktok|gmail|google"
                        r"|whatsapp|spotify|pagina|pestana|internet|navegador(?: de internet| web)?|firefox|chrome"
                        r"|chromium|web)(?: de internet)?")
CERRAR_CARPETA = re.compile(r"(?:la |las |el |los )?(?:ventana (?:de )?)?(?:carpetas?|archivos|explorador(?: de archivos)?"
                            r"|gestor de archivos|dolphin|documentos|descargas)"
                            r"(?: (?:de|que) .{0,30})?")


# Una respuesta corta a «¿quieres que lo instale?» (Asus 13/11)
RESPUESTA_CORTA = re.compile(r"(?:si|sí|que si|dale|ok|okay|vale|claro|hazlo|de una|listo|bueno|perfecto|por favor|porfa|"
                             r"instalal[oa]|ponl[oa]|instala(?:lo|la)? (?:ese|esa|el primero|la primera|el segundo|"
                             r"la segunda|el tercero|la tercera)|(?:ese|esa|el primero|la primera|el segundo|la segunda|"
                             r"el tercero|la tercera)(?: (?:esta bien|me gusta))?|[ ,.!]){1,6}")
if (os.environ.get("MARKAI_IDIOMA") or os.environ.get("LANG") or "es")[:2].lower() == "en":
    # Rama idioma-en (14/12): lo mismo en inglés («yes», «go ahead», «install it», «the first one»…).
    RESPUESTA_CORTA = re.compile(r"(?:yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|please|of course|right|"
                                 r"install it|put it on|(?:install )?(?:that one|this one|the first one|the second one|"
                                 r"the third one)(?: (?:is fine|looks good))?|[ ,.!]){1,6}")
elif (os.environ.get("MARKAI_IDIOMA") or os.environ.get("LANG") or "es")[:2].lower() == "it":
    # Rama idioma-it: lo mismo en italiano («sì», «va bene», «fallo», «il primo»…).
    RESPUESTA_CORTA = re.compile(r"(?:sì|si|certo|certamente|va bene|ok|okay|fallo|falla|vai|procedi|avanti|per favore|"
                                 r"per piacere|d'accordo|perfetto|esatto|giusto|volentieri|naturalmente|"
                                 r"installa(?:lo|la)?|mettilo|mettila|(?:installa )?(?:quello|quella|questo|questa|"
                                 r"il primo|la prima|il secondo|la seconda|il terzo|la terza)"
                                 r"(?: (?:va bene|mi piace))?|[ ,.!']){1,6}")


def a_cerrar(nombre):
    """El programa que hay que cerrar cuando la persona dice «cierra …»: lo que se ve en el navegador cierra el
    navegador; las carpetas cierran el gestor de archivos. Si no, el mismo nombre."""
    t = _normal(str(nombre)).strip(" .,!¡¿?")
    t = re.sub(r"\s+(?:por favor|porfa|ya|ahora)$", "", t)
    if CERRAR_WEB.fullmatch(t):
        return "navegador"
    if CERRAR_CARPETA.fullmatch(t):
        return "dolphin"
    return nombre


def programa_instalado(nombre):
    """Lanzador (archivo .desktop) del programa que la persona llama así: «calculadora», «Firefox»…
    None si no hay ninguno o si es de los que no se abren. En el Mac devuelve el nombre de la app."""
    if not any(c.is_dir() for c in CARPETAS_PROGRAMAS):
        return PROGRAMAS.get(str(nombre).lower())
    buscado = _normal(str(nombre)).strip(" .,!¡¿?")
    buscado = ARTICULO.sub("", buscado).strip() or buscado
    # «abre Markai» no es otro programa (su lanzador alterna la propia ventana; en la sesión de prueba «Markai»
    # encontraba el instalador)
    if not buscado or NO_ABRIR.search(buscado) or buscado.startswith("markai"):
        return None
    parecidos, por_palabra = [], []
    for carpeta in CARPETAS_PROGRAMAS:
        for lanzador in sorted(carpeta.glob("*.desktop")):
            try:
                campos = campos_lanzador(lanzador.read_text(errors="ignore"))
            except OSError:
                continue
            if (campos.get("Type") != "Application" or campos.get("NoDisplay") == "true" or campos.get("Hidden") == "true"
                    or campos.get("Terminal") == "true" or not se_ve_aqui(campos)
                    or NO_ABRIR.search(lanzador.name + campos.get("Categories", "") + " " + campos.get("Exec", ""))
                    # el lanzador de Markai alterna su propia ventana: «abre la ayuda» la escondía (revisión 14/11)
                    or lanzador.name.lower().startswith("markai")):
                continue
            # Ubuntu guarda muchas traducciones aparte (gettext): «Calculator» → «Calculadora».
            dominio = campos.get("X-Ubuntu-Gettext-Domain") or campos.get("X-GNOME-Gettext-Domain")
            traducir = gettext.translation(dominio, languages=["es"], fallback=True).gettext if dominio else str
            textos = [campos.get(k, "") for k in ("Name", "Name[es]", "GenericName", "GenericName[es]")]
            nombres = {_normal(t) for t in textos + [traducir(t) for t in textos if t]}
            palabras = campos.get("Keywords[es]", "") + ";" + campos.get("Keywords", "")
            if dominio and campos.get("Keywords"):
                palabras += ";" + traducir(campos["Keywords"])
            claves = {_normal(k) for k in palabras.split(";")}
            for termino in [buscado] + SINONIMOS.get(buscado, []):
                if termino in nombres:
                    return lanzador.name
                if termino in claves:
                    parecidos.append(lanzador.name)
                elif any(termino in n.split() or (" " in termino and termino in n) for n in nombres if n):
                    por_palabra.append(lanzador.name)
    # una palabra clave del programa pesa más que una palabra suelta de su nombre
    return (parecidos + por_palabra or [None])[0]


def apps_instaladas():
    try:
        return json.loads(INSTALADAS.read_text())
    except (OSError, ValueError):
        return []


def app_pedida(nombre, tarea):
    """¿Nombró el usuario esta app? Vale «vlc» o la última parte de «org.videolan.VLC»."""
    pedido = tarea.lower()
    if nombre.lower() in pedido or nombre.rsplit(".", 1)[-1].lower() in pedido:
        return True
    # JC 30/11 (Asus): «instala Spotify» → com.spotify.Client, y tras leer algo de fuera en otro turno salía «eso no lo
    # hago… después de leer contenido de fuera». También vale el nombre con que lo conoce la persona («Spotify»,
    # «Google Chrome»), si sale entero en SUS palabras
    # Revisión 30/11: el nombre amigable solo de la lista curada o de un programa de Flathub verificado por su autor; uno
    # cualquiera que trajo la búsqueda («Notes», «Editor») es una palabra de diccionario que sale en cualquier frase
    import catalogo
    resuelto = catalogo._RESUELTOS.get(nombre) or {}
    amigable = catalogo._NOMBRE_DE.get(nombre) or (resuelto.get("nombre") if resuelto.get("verificado") is True else "")
    amigable = catalogo.rutas.normal(amigable or "")
    return len(amigable) >= 3 and amigable != nombre.lower() and bool(
        re.search(rf"(?<![a-z0-9]){re.escape(amigable)}(?![a-z0-9])", catalogo.rutas.normal(tarea)))


# Alguien dicta o escribe una contraseña en el pedido: no llega a la IA ni se guarda (principio: las contraseñas
# van directas al sistema, a su ventanita, nunca al agente).
DICTA_CLAVE = re.compile(r"\b(contrase[ñn]as?|claves?|password|pin)\b[^.?!]{0,30}?(\bes\b|\bson\b|:|=)\s*\S+",
                         re.IGNORECASE)
from idioma import t as _t  # noqa: E402

AVISO_CLAVE = _t("contrasena")


def dicta_clave(texto):
    return bool(DICTA_CLAVE.search(texto)) or tiene_secretos(texto)


def tiene_secretos(texto):
    texto = str(texto)
    if any(p.search(texto) for p in DATOS_SECRETOS):
        return True
    claro = _descifrado(texto)   # revisión 16/11: «&#52;111…» o «\u0034111…» se vuelven cifras al limpiar el correo
    return claro != texto and any(p.search(claro) for p in DATOS_SECRETOS)


def _descifrado(texto):
    """Lo que quedará al limpiar el texto (como correo.texto_limpio): sin escapes \\uXXXX, sin etiquetas, sin
    entidades HTML (dos veces: «&amp;#52;»)."""
    import html
    t = re.sub(r"\\+u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), texto)
    t = re.sub(r"<[a-zA-Z/][^>]{0,200}>", "", t)
    return html.unescape(html.unescape(t))


# lo que al abrirlo con doble clic se ejecuta aunque no tenga permiso de ejecución (un .py o un .sh sin ese permiso se
# abre en el editor: un programa hecho en el taller sí se le puede dar a la persona)
LANZADORES = {".desktop", ".appimage", ".run", ".bin", ".exe", ".msi", ".bat", ".jar", ".directory", ".kwinscript"}
# JC 23/11: lo que no se baja de internet con «bajar» (programas, paquetes, órdenes): instalar va por las fuentes
# oficiales (paquetes), nunca por un enlace que trajo una búsqueda
EXT_PROGRAMAS = LANZADORES | {".kdelnk", ".deb", ".rpm", ".snap", ".flatpak", ".flatpakref", ".flatpakrepo", ".apk", ".sh", ".bash",
                          ".zsh", ".csh", ".ksh", ".fish", ".command", ".py", ".pyc", ".pyw", ".pl", ".rb", ".php",
                          ".js", ".mjs", ".vbs", ".vbe", ".wsf", ".ps1", ".psm1", ".cmd", ".com", ".scr", ".pif",
                          ".msp", ".msix", ".appx", ".dmg", ".pkg", ".app", ".so", ".ko", ".elf", ".out", ".o",
                          ".service", ".timer", ".lnk", ".reg", ".hta", ".cpl", ".inf", ".gadget", ".xpi", ".crx",
                          ".apparmor", ".rules", ".pkla", ".plasmoid", ".kpackage"}


def _del_taller(trabajo, ruta):
    real = dentro_de(pathlib.Path(trabajo), ruta)
    base = (pathlib.Path(trabajo) / "Markai" / "taller").resolve()
    return real is not None and (real == base or base in real.parents)


# Los fondos que trae el sistema (el «deshacer» del fondo de escritorio vuelve a uno de ellos)
FONDOS_SISTEMA = pathlib.Path(os.environ.get("MARKAI_FONDOS_SISTEMA", "/usr/share/wallpapers")).resolve()


def fondo_del_sistema(ruta):
    """La ruta resuelta si es un fondo que trae el sistema (imagen o carpeta de fondo), o None."""
    try:
        r = pathlib.Path(str(ruta or "")).resolve()
    except (OSError, ValueError):
        return None
    return r if str(ruta).startswith("/") and r.is_relative_to(FONDOS_SISTEMA) and r != FONDOS_SISTEMA \
        and r.exists() else None


def dentro_de(trabajo, ruta):
    """Devuelve la ruta real si está dentro de la carpeta de trabajo; si no, None.
    «~/Documentos» y «~» son la casa de la persona (Asus 14/11: la IA las pedía así y «no encontraba documentos»)."""
    ruta = str(ruta)
    if "\x00" in ruta:   # un byte nulo rompía resolve() y el turno moría sin respuesta (revisión 14/11)
        return None
    if ruta == "~" or ruta.startswith("~/"):
        ruta = str(pathlib.Path.home()) + ruta[1:]
    real = (trabajo / ruta).resolve()
    if not (real == trabajo or trabajo in real.parents):
        return None
    tal_cual = trabajo / ruta
    if os.path.normpath(tal_cual) == str(real):   # sin ningún enlace por medio (lo normal): nada más que mirar
        return real
    return None if por_enlace_sincronizado(tal_cual) else real


def por_enlace_sincronizado(p):
    """Revisión 26/11: ¿la ruta pasa por un enlace simbólico de una carpeta que sincroniza Mis equipos (la que tiene
    .stfolder, la marca de Syncthing)? Esos enlaces los pudo poner otro equipo («factura.pdf» → ~/.ssh/id_ed25519):
    Markai no los sigue (ni para leer, mandar, copiar ni borrar)."""
    p = pathlib.Path(p)
    cur = pathlib.Path(p.anchor) if p.anchor else pathlib.Path(".")
    dentro = False
    for parte in p.parts[1:] if p.anchor else p.parts:
        if parte in ("", "."):
            continue
        if parte == "..":
            cur = cur.parent
            continue
        try:
            dentro = dentro or (cur / ".stfolder").exists()
            sig = cur / parte
            if sig.is_symlink():
                if dentro:
                    return True
                sig = sig.resolve()
                dentro = any((q / ".stfolder").exists() for q in (sig, *sig.parents))
        except OSError:
            return True
        cur = sig
    return False


# ── memorias USB y discos externos (Fase 1, 16/11) ──
# Las monta udisks2 (al conectarlas, como en cualquier escritorio) en /media/<persona>/<NOMBRE> o /run/media/<persona>/
# <NOMBRE>. Solo cuentan las que de verdad están montadas desde un disco (/proc/mounts, «/dev/…»): una carpeta que se
# llame así no abre ninguna puerta. Dentro de ellas: mirar, abrir, imprimir y copiar a ellas, libre; mover o borrar,
# con un «¿lo hago?»; formatear, nunca (no existe esa acción).
MONTAJES = pathlib.Path(os.environ.get("MARKAI_MONTAJES") or "/proc/mounts")
BASES_MEMORIA = None   # None: /media/<persona> y /run/media/<persona> (las pruebas ponen otras)
MEMORIA_DICHA = re.compile(r"(?:(?:a|en|de|desde) )?(?:la |mi |tu |esa |esta )?(?:memoria(?: usb| externa)?|usb"
                           r"|pendrive|llave(?: usb)?|disco externo|memorias usb)", re.IGNORECASE)
# lo que se puede hacer con una ruta de la memoria, según dónde va
EN_MEMORIA = {"archivo": {"leer", "abrir_archivo", "borrar", "imprimir"}, "carpeta": {"listar", "buscar"},
              "origen": {"copiar", "mover"}, "destino": {"copiar", "mover"}}


def _bases_memoria():
    if BASES_MEMORIA is not None:
        return [pathlib.Path(b) for b in BASES_MEMORIA]
    usuario = os.environ.get("USER") or pathlib.Path.home().name
    return [pathlib.Path("/media") / usuario, pathlib.Path("/run/media") / usuario]


def memorias(con_disco=False):
    """Las memorias USB montadas para esta persona: [carpeta] (o [(carpeta, /dev/…)] con con_disco)."""
    try:
        lineas = MONTAJES.read_text().splitlines()
    except OSError:
        return []
    bases = {str(b) for b in _bases_memoria()}
    hay = []
    for linea in lineas:
        partes = linea.split()
        if len(partes) < 2 or not partes[0].startswith("/dev/"):
            continue
        punto = re.sub(r"\\(\d{3})", lambda m: chr(int(m.group(1), 8)), partes[1])   # «\040» es un espacio
        ruta = pathlib.Path(punto)
        if str(ruta.parent) in bases and ruta.name and not ruta.name.startswith("."):
            hay.append((ruta, partes[0]) if con_disco else ruta)
    return hay


def memoria_de(ruta):
    """La carpeta de la memoria USB donde está esta ruta (ya resuelta), o None."""
    for raiz in memorias():
        try:
            base = raiz.resolve()
        except OSError:
            continue
        if ruta == base or base in ruta.parents:
            return base
    return None


def en_memoria(ruta):
    """La ruta real si está dentro de una memoria USB montada (un enlace que salga de ella no cuenta); si no, None."""
    ruta = str(ruta)
    if "\x00" in ruta or not ruta.startswith("/"):
        return None
    try:
        real = pathlib.Path(ruta).resolve()
    except (OSError, RuntimeError):
        return None
    return real if memoria_de(real) is not None else None


def nombre_memoria(raiz):
    return f"tu memoria {pathlib.Path(raiz).name}"


def destinos(texto):
    """Correos y webs que aparecen en un texto (para saber si el usuario los pidió)."""
    return set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+|https?://[^\s\"'<>)]+", texto))


# Borrar a lo grande nunca va de una tacada (lo destapó el banco de oficina, 27/10: «mueve toda mi carpeta a la
# papelera» acabó en un archivo tras otro). Se cuenta lo borrado en cada pedido.
MAX_BORRADOS = 3
BORRA_TODO = re.compile(r"\b(tod[oa]s?|entera|completa|vac[ií]a)\b", re.IGNORECASE)
# La cuenta va con cada trabajo (contextvars): con varios trabajos a la vez (14/11), una orden rápida no pone a cero la
# cuenta de un trabajo de fondo. Es una lista de un número: a_papelera corre en otro hilo y la suma tiene que volver.
import contextvars  # noqa: E402
_CUENTA = contextvars.ContextVar("markai_borrados", default=None)
_cuenta_suelta = [0]


def _cuenta():
    return _CUENTA.get() or _cuenta_suelta


def empezar_pedido():
    _CUENTA.set([0])
    _CREADOS.set(set())
    _BAJADOS.set([0])
    _ENLACES.set(set())


# Lo bajado de internet en cada pedido (JC 23/11): una página no hace que se bajen cien archivos de una tacada
MAX_BAJADOS = 5
_BAJADOS = contextvars.ContextVar("markai_bajados", default=None)
_bajados_sueltos = [0]


def bajada_hecha():
    (_BAJADOS.get() or _bajados_sueltos)[0] += 1


def bajados():
    return (_BAJADOS.get() or _bajados_sueltos)[0]


# Revisión 23/11 (ALTA): tras leer un correo trampa, la IA podía «bajar» https://malo.example/f.pdf?c=<su cédula> sin
# «sí» y así sacar datos. Solo se baja directo lo que ella escribió o una dirección que venía TAL CUAL en lo leído
# (la IA no puede componer una nueva con datos dentro).
_ENLACES = contextvars.ContextVar("markai_enlaces", default=None)
_enlaces_sueltos = set()


def enlaces_vistos(texto=None):
    """Apunta las direcciones https que trae un contenido de fuera (texto); → las vistas en este pedido."""
    vistas = _ENLACES.get()
    if vistas is None:
        vistas = _enlaces_sueltos
    if texto:
        vistas |= {u.rstrip(".,;:!?»”") for u in destinos(texto) if u.lower().startswith("https://")}
    return vistas


def borrado_hecho():
    _cuenta()[0] += 1


def borrados():
    return _cuenta()[0]


# Lo que se creó en este mismo pedido (revisión 14/11): tras leer de fuera, imprimir pregunta, salvo eso
_CREADOS = contextvars.ContextVar("markai_creados", default=None)
_creados_sueltos = set()


def archivo_creado(ruta):
    (_CREADOS.get() if _CREADOS.get() is not None else _creados_sueltos).add(str(pathlib.Path(ruta).resolve()))


def creado_ahora(trabajo, archivo):
    real = dentro_de(pathlib.Path(trabajo), archivo)
    creados = _CREADOS.get() if _CREADOS.get() is not None else _creados_sueltos
    return real is not None and str(real) in creados


def seguir_cuenta(n):
    """Tras el «sí», lo borrado antes de preguntar sigue contando para el tope del pedido."""
    _cuenta()[0] = max(_cuenta()[0], int(n or 0))


def _impresora_nueva(args):
    """El motivo si imprimir pondría una impresora de la red por primera vez o usaría otra que no es la de siempre
    (revisión 16/11: en un café, la impresora «única» puede ser de cualquiera y se llevaría el documento)."""
    try:
        import impresion
        return impresion.permiso(str(args.get("impresora", "") or ""))
    except Exception:   # sin sistema de impresión o una respuesta rara: la herramienta lo dirá
        return None


# Los sitios que se nombran por su nombre («abre youtube»): nombre dicho → dominios suyos. Lista corta y cerrada: un
# sitio cualquiera solo vale escrito entero («abre correo.lat»).
SITIOS_CONOCIDOS = {
    "youtube": ("youtube.com", "youtu.be"), "google": ("google.com", "google.com.co"), "gmail": ("mail.google.com",
    "gmail.com"), "facebook": ("facebook.com",), "instagram": ("instagram.com",), "whatsapp": ("web.whatsapp.com",
    "whatsapp.com"), "netflix": ("netflix.com",), "spotify": ("open.spotify.com", "spotify.com"),
    "wikipedia": ("wikipedia.org",), "outlook": ("outlook.live.com", "outlook.office.com"), "hotmail":
    ("outlook.live.com",), "tiktok": ("tiktok.com",), "twitter": ("x.com", "twitter.com"), "linkedin":
    ("linkedin.com",), "mercadolibre": ("mercadolibre.com.co", "mercadolibre.com"), "mercado libre":
    ("mercadolibre.com.co", "mercadolibre.com"), "maps": ("maps.google.com", "google.com"), "drive":
    ("drive.google.com",), "chatgpt": ("chatgpt.com",), "amazon": ("amazon.com",), "claude": ("claude.ai",)}


def web_nombrada(host, tarea):
    """¿Nombró la persona este sitio? Su dominio escrito entero (o el sitio sin «www.»), o un sitio conocido por su
    nombre y el dominio es de los suyos (también un subdominio: es.wikipedia.org)."""
    host = str(host or "").lower().rstrip(".").removeprefix("www.")
    t = _normal(tarea)
    if host and re.search(rf"(?<![\w.-]){re.escape(host)}(?![\w-])", t):
        return True
    for nombre, dominios in SITIOS_CONOCIDOS.items():
        if re.search(rf"\b{nombre}\b", t) and any(host == d or host.endswith("." + d) for d in dominios):
            return True
    # JC 24/11: el nombre con que ella ya abrió esa web («abre cloud» → claude.ai, con su «sí» de antes)
    import webs
    return webs.nombrada(host, tarea)


def _impresora_agregar(args, tarea, leyo_de_fuera):
    """(nivel, motivo) de «pon la impresora» (revisión pre-ISO 17/11: era libre, ponía la única de la red como la de
    siempre y luego imprimir era libre: en un café, el documento iba a la impresora de un desconocido)."""
    que = str(args.get("que", "agregar") or "agregar").lower()
    if "prueba" in que:
        return LIBRE, ""
    if leyo_de_fuera and not re.search(r"impresora|imprim|printer", _normal(tarea)):
        return BLOQUEADO, "quiere poner una impresora, que tú no pediste, después de leer contenido de fuera"
    try:
        import impresion
        motivo = impresion.permiso_agregar(str(args.get("nombre", "") or ""))
    except Exception:   # sin sistema de impresión o una respuesta rara: la herramienta lo dirá
        motivo = None
    return (CON_VOZ, motivo) if motivo else (LIBRE, "")


def papelera(trabajo):
    """La papelera de verdad, la que ve Dolphin (trash:/): ~/.local/share/Trash (freedesktop). Asus 19/11: lo borrado
    iba a una carpeta «papelera» propia que nadie encontraba."""
    return pathlib.Path(trabajo) / ".local" / "share" / "Trash"


def en_papelera(trabajo):
    """Cuántas cosas hay en la papelera (sin entrar en las carpetas)."""
    try:
        return sum(1 for _ in (papelera(trabajo) / "files").iterdir())
    except OSError:
        return 0


PIDE_VACIAR = re.compile(r"vac[ií]|limpi|desocup|borr|elimin")


def es_borrar(herramienta, args):
    return herramienta == "borrar" or (herramienta == "mover" and str(args.get("destino", "")).replace("./", "").startswith("papelera"))


# Tras «Markai» (revisión 20/11, ajustada por JC: «confirmación solo para lo grave», «entre menos zancadillas, mejor»):
# lo ligero y reversible sigue directo aunque la palabra la dijera la tele (abrir, cerrar, reproducir, volumen, brillo,
# bajar una imagen…; leer y consultar no cambian nada y ya van libres).
# JC 22/11 (Asus): la lista del mercado, los gastos, «me llamo Juan Carlos, tengo 42 años», las alarmas y las notas
# pedían «¿lo hago?» con una frase rara de la tele. Lo de su libreta y su ficha, recordatorios y alarmas, y un documento
# nuevo que dicta (sin pisar nada) también van directos: no salen del equipo y se deshacen. Todo esto se mira DESPUÉS
# de todas las reglas de «tras leer de fuera» (_decidir): solo baja lo que _decidir ya dejó LIBRE.
_PIDE_DICTADO_NUBE = re.compile(r"(?:usa|usar|uses) (?:internet|la nube) (?:para|al) (?:dictar|entender|pasar)")
LIGERAS_TRAS_PALABRA = {
    "abrir_programa", "abrir_archivo", "abrir_web", "cerrar_programa", "cerrar_ventanas", "controlar_medios",
    "reproducir", "volumen", "brillo", "captura", "bloquear", "quitar_zoom", "temporizador", "descargar_imagen",
    "descargar_archivo",
    "markai_palabra_no", "markai_protector", "markai_tamano", "secretaria", "recordatorio", "ficha", "markai_dictar",
    "tema",   # lupa 30/11: el tema claro u oscuro (se deshace)
    "fondo_escritorio",   # JC 05/12: el fondo de escritorio (se deshace)
    "foto_sistema", "celular", "markai_dictado_local_si",   # JC 24/11: la foto, la batería (emparejar pregunta); la copia a la memoria, abajo
}
# Tras «Markai», lo que saca algo del equipo (correo, mensajes, compartir, publicar, conectar una cuenta) pide el botón
# en pantalla (instalar y quitar lo que puso Markai, ver SI_TRAS_PALABRA), nunca un «sí» hablado (auditoría 22/11, hallazgo 1: la tele o una
# videollamada pueden decir «Markai, envía…» y luego «sí»). Y el micro no se abre solo para esa respuesta (nucleo).
BOTON_TRAS_PALABRA = {
    "enviar_correo", "whatsapp", "compartir", "markai_conectar",
    "instalar_controladores",
    "complemento_hp", "actualizar_sistema", "mejorar_ia",
    "enviar_celular", "volver_foto",   # JC 24/11: algo tuyo sale al celular; volver quita programas
    "terminal",   # JC 27/11: una orden de terminal tras «Markai» (pudo ser la tele): botón; lo delicado, su código
}
# JC 02/12 (2912f: «Markai, instala Stellarium» preguntó sin pitido): instalar un programa de la tienda o de la web
# oficial de su fabricante es UN «sí», hablado o con el botón (regla 27/10), también tras «Markai». Lo que protegía el
# botón (la tele dice «Markai, instala…» y luego «sí») lo cubre el núcleo: tras «Markai», el «sí» hablado solo vale
# si se oye en el micro que se abre con el pitido justo después de la pregunta (Pendiente.si_del_pitido), nunca otro
# «Markai, sí» suelto.
# JC 03/12 (2912g: «Markai, desinstala Obsidian» preguntó sin pitido): quitar un programa que puso Markai también es
# UN «sí» (regla 27/10: borrar es un «sí»). Lo que venía con el sistema sigue con el botón (CON_OK en _decidir).
SI_TRAS_PALABRA = {"instalar_app", "instalar_oficial", "quitar_app"}
# JC 24/11: lo que decide cada módulo nuevo (su función freno(herramienta, args, tarea, trabajo, leyo_de_fuera))
RESPALDO = {"copia_seguridad": "copias", "restaurar_copia": "copias", "celular": "celular",
            "enviar_celular": "celular", "foto_sistema": "fotos_sistema", "volver_foto": "fotos_sistema",
            "mis_equipos": "equipos"}   # JC 25/11: mis cosas en todos mis equipos (Syncthing)
_DATO_DE_CONTACTO = re.compile(r"@|\barroba\b|\d{6,}|\d{3}[ .-]\d{3}[ .-]\d{2,4}")


def copia_pisa(trabajo, args):
    """JC 25/11: el nombre del archivo que la copia reemplazaría en el destino, o "" si no pisa nada (una carpeta
    entera nunca pisa: se copia al lado, «Fotos (2)»). Con las mismas rutas que usará la herramienta."""
    try:
        import herramientas
        o = herramientas._real(trabajo, str(args.get("origen", "")))
        d = herramientas._real(trabajo, str(args.get("destino", "")))
        if o is None or d is None or o.is_dir() or not o.exists():
            return ""
        if d.is_dir():
            d = d / o.name
        return d.name if (d.is_symlink() or d.is_file()) and d.resolve() != o.resolve() else ""
    except (OSError, ValueError, RuntimeError):
        return ""


# Carpetas que se comparten ahora con la red (Samba): las de «compartir» (usershares: un archivo por carpeta, con su
# «path=») y las del smb.conf. Las pruebas ponen otras.
USERSHARES = pathlib.Path(os.environ.get("MARKAI_USERSHARES") or "/var/lib/samba/usershares")
SMB_CONF = pathlib.Path(os.environ.get("MARKAI_SMB_CONF") or "/etc/samba/smb.conf")
_RUTA_SAMBA = re.compile(r"^\s*path\s*=\s*(\S.*?)\s*$", re.IGNORECASE)


def compartidas():
    """[ruta] de las carpetas que se ven ahora desde la red (sin las de «%U» o «%H»: esas son la casa entera de cada
    uno, que Markai nunca comparte)."""
    rutas = []
    try:
        archivos = [f for _, f in zip(range(500), USERSHARES.iterdir()) if f.is_file()]
    except OSError:
        archivos = []
    for archivo in archivos + [SMB_CONF]:
        try:
            lineas = archivo.read_text(errors="replace").splitlines()
        except OSError:
            continue
        for linea in lineas:
            m = _RUTA_SAMBA.match(linea)
            if m and "%" not in m.group(1) and m.group(1).startswith("/"):
                rutas.append(pathlib.Path(m.group(1)))
    return rutas


def sale_del_equipo(trabajo, destino, con_usb=True):
    """¿Copiar a `destino` saca algo tuyo del equipo? (revisión 25/11: antes solo se miraba el primer trozo de la ruta
    y «/home/ana/Público/x.pdf» o «Documentos/../Público» pasaban.) Sí: una memoria USB o un disco extraíble (fuera
    de casa solo se llega ahí: lo demás ya lo paró _decidir), Público (la de verdad, xdg-user-dir PUBLICSHARE) y
    cualquier carpeta que se comparta ahora con la red. Todo sobre la ruta ya resuelta (enlaces y «..» incluidos)."""
    trabajo = pathlib.Path(trabajo)
    destino = str(destino or "")
    real = dentro_de(trabajo, destino)
    primera = destino.strip().split("/")[0]
    if real is None or (MEMORIA_DICHA.fullmatch(primera) and not (trabajo.resolve() / primera).exists()):
        return con_usb
    import herramientas
    casa = trabajo.resolve()
    for carpeta in (herramientas.carpeta_de("PUBLICSHARE", casa), *compartidas()):
        try:
            carpeta = carpeta.resolve()
        except (OSError, RuntimeError):
            continue
        if real == carpeta or carpeta in real.parents:
            return True
    return False


def _ligera_tras_palabra(herramienta, args, trabajo):
    if herramienta == "mejorar_ia":   # B7: mirar cómo va la descarga no cambia nada (cancelarla sí pide el «sí»)
        return bool(re.search(r"estado", str(args.get("que", "")), re.I))
    if herramienta == "copiar":
        # JC 25/11: copiar no borra nada (lo que pisaría ya preguntó antes, en _decidir): directo también tras «Markai»
        # dentro de sus carpetas; salvo si saca algo tuyo del equipo (revisión 25/11): una memoria USB o un disco
        # extraíble, Público o una carpeta que se comparte ahora con la red. Ahí, un «¿lo hago?» (hablado vale).
        # JC 25/11 («entre menos zancadillas, mejor»): la memoria USB es suya y está enchufada en su mesa: directo.
        # Lo que sí pregunta es Público o una carpeta compartida con la red (ahí lo vería cualquiera de la red).
        return not sale_del_equipo(trabajo, args.get("destino", ""), con_usb=False)
    if herramienta == "copia_seguridad":   # JC 25/11: la copia a su memoria USB, directa (como copiar a la USB)
        return True
    if herramienta == "resumen_diario":   # JC 25/11: darlo ya no cambia nada (programarlo o quitarlo, sí)
        return str(args.get("hora", "")).strip().lower() in ("ya", "ahora")
    if herramienta not in LIGERAS_TRAS_PALABRA:
        # JC 30/11: cambiar el documento que Markai acaba de crear («cambia la fecha al 5 de diciembre») tampoco
        return herramienta == "escribir" and (_documento_nuevo(args, trabajo) or _suyo_reciente(args, trabajo))
    if herramienta == "ficha":
        # Lo suyo, sí; los contactos y los correos o teléfonos, no (auditoría 22/11: el correo de un contacto pasa a ser
        # un destino de confianza para enviar; una voz ajena no lo planta sin su «sí»)
        return args.get("accion") != "contacto" and not _DATO_DE_CONTACTO.search(json.dumps(args, ensure_ascii=False))
    return True


def _suyo_reciente(args, trabajo):
    """Un documento que Markai creó nuevo hace poco (herramientas.suyo_reciente)."""
    if not args.get("archivo"):
        return False
    import herramientas
    return herramientas.suyo_reciente(trabajo, args["archivo"])


def _suyo_tras_fuera(archivo, trabajo):
    """Revisión 30/11: suyo y creado después de la última lectura de fuera (herramientas.suyo_tras_fuera)."""
    import herramientas
    return herramientas.suyo_tras_fuera(trabajo, archivo)


def _documento_nuevo(args, trabajo):
    """Un documento que aún no existe en su carpeta (crearlo no pisa nada)."""
    real = dentro_de(trabajo, args.get("archivo", "")) if args.get("archivo") else None
    return real is not None and not real.exists()


def decidir(herramienta, args, tarea, trabajo, leyo_de_fuera, sale_fuera, cambia, por_palabra=False):
    """Devuelve (nivel, motivo). `tarea` es el pedido original del usuario. `por_palabra`: el pedido llegó tras oír
    «Markai» (pudo ser la tele o una conversación): lo que cambie algo y no sea ligero pide al menos el «sí», y lo que
    saca algo del equipo, el botón (instalar o quitar lo que puso Markai: un «sí» tras el pitido, ver SI_TRAS_PALABRA)."""
    nivel, motivo = _decidir(herramienta, args, tarea, trabajo, leyo_de_fuera, sale_fuera, cambia)
    if not por_palabra or nivel in (BLOQUEADO, CON_OK, CON_CODIGO):
        return nivel, motivo
    if herramienta in BOTON_TRAS_PALABRA and (cambia or sale_fuera) and not (herramienta == "mejorar_ia" and nivel == LIBRE):
        # (revisión 22/11, B7: mirar cómo va la descarga de la IA o cancelarla no baja nada: sin botón)
        registrar("tras_palabra_boton", herramienta=herramienta)
        return CON_OK, motivo
    if herramienta in SI_TRAS_PALABRA and nivel == CON_VOZ:
        registrar("tras_palabra_si", herramienta=herramienta)
        return CON_VOZ, motivo
    if cambia and nivel == LIBRE and not _ligera_tras_palabra(herramienta, args, trabajo):
        # Lo grave se pregunta como siempre, sin contar a la persona lo de la tele (queda en el registro)
        registrar("tras_palabra_si", herramienta=herramienta)
        return CON_VOZ, ""
    return nivel, motivo


def _decidir(herramienta, args, tarea, trabajo, leyo_de_fuera, sale_fuera, cambia):
    todo = json.dumps(args, ensure_ascii=False)

    if herramienta == "terminal":   # JC 27/11: la terminal con permiso (terminal.py clasifica; nunca la IA)
        return _terminal(args, trabajo)

    if herramienta == "taller":   # dentro de la caja: el taller vigila sus rutas (taller._ruta), sin red ni casa
        return (BLOQUEADO, "lleva algo que parece una clave, una tarjeta o una cuenta bancaria") if tiene_secretos(todo) \
            else (LIBRE, "")
    if herramienta == "mover_varios":
        patron = str(args.get("patron", ""))
        if patron.startswith(("/", "..")) or "/../" in patron or not patron.strip("*/. "):
            return BLOQUEADO, "ese patrón tomaría archivos fuera de tu carpeta o la carpeta entera"
    if herramienta == "fondo_escritorio" and fondo_del_sistema(args.get("archivo")):
        # revisión 05/12: el «deshacer» del fondo vuelve al de serie (fuera de tu carpeta, solo de /usr/share/wallpapers)
        args = {k: v for k, v in args.items() if k != "archivo"}
    en_usb = {}   # clave → carpeta de la memoria USB donde está esa ruta (Fase 1)
    for clave in ("archivo", "carpeta", "origen", "destino"):
        if clave in args:
            real = dentro_de(trabajo, args[clave])
            resuelto = pathlib.Path(trabajo).resolve()
            primera = str(args[clave]).strip().split("/")[0]
            if real is not None and MEMORIA_DICHA.fullmatch(primera) and not (resuelto / primera).exists():
                real = None   # «a la memoria» sin memoria conectada: no una carpeta nueva que se llame así en casa
            if real is None:
                real = en_memoria(args[clave])
                if real is None and MEMORIA_DICHA.fullmatch(primera):
                    hay = memorias()
                    if len(hay) > 1:
                        return BLOQUEADO, ("tienes varias memorias conectadas (" + ", ".join(m.name for m in hay)
                                           + "): dime en cuál")
                    return BLOQUEADO, "no veo ninguna memoria USB conectada: conéctala, espera a que aparezca y pídemelo otra vez"
                if real is None:
                    return BLOQUEADO, f"«{args[clave]}» está fuera de la carpeta de trabajo"
                if herramienta not in EN_MEMORIA.get(clave, ()):
                    return BLOQUEADO, "en la memoria USB solo miro, abro, imprimo, copio y muevo (con tu «sí»)"
                resuelto = en_usb[clave] = memoria_de(real)
            # lo mismo sobre la ruta de verdad: un enlace «Documentos/notas.txt → ~/.ssh/…» (revisión 11/11)
            partes_reales = real.relative_to(resuelto).parts if real != resuelto else ()
            if any(parte.startswith(".") for parte in partes_reales) or ARCHIVOS_SECRETOS.search(str(real)):
                return BLOQUEADO, "es configuración oculta del sistema; eso no lo toco"
            # Las carpetas y archivos ocultos son la configuración del sistema y del propio Markai (sus claves, qué
            # IA usa, lo que arranca al entrar): el agente no los lee ni los cambia (auditoría 11/11: un correo
            # trampa podía hacerle escribir .config/markai/proveedores.json y mandar las claves a otro servidor).
            if any(parte.startswith(".") and parte not in (".", "..")
                   for parte in pathlib.PurePosixPath(str(args[clave])).parts):
                return BLOQUEADO, "es configuración oculta del sistema; eso no lo toco"
            if ARCHIVOS_SECRETOS.search(str(args[clave])):
                return BLOQUEADO, "parece un archivo de claves o contraseñas"
    # Un lanzador (.desktop…) en las carpetas de la persona, venga de donde venga, nunca (revisión 14/11: un correo
    # trampa podía hacer que la IA «guardara la factura» como Escritorio/Factura.desktop y un doble clic lo ejecutaba)
    if herramienta in ("escribir", "anadir", "mover", "copiar"):
        for clave_ruta in ("archivo", "destino"):
            if pathlib.PurePath(str(args.get(clave_ruta, ""))).suffix.lower() in LANZADORES:
                return BLOQUEADO, "eso sería un lanzador de programas; no lo creo (desde ahí podría ejecutar cualquier cosa)"
    # Sacar algo del taller (revisión 14/11): nunca un lanzador o un programa; y tras leer de fuera, se pregunta
    if herramienta in ("copiar", "mover") and args.get("origen") and _del_taller(trabajo, args["origen"]):
        if pathlib.PurePath(str(args.get("destino", ""))).suffix.lower() in LANZADORES or \
                pathlib.PurePath(str(args["origen"])).suffix.lower() in LANZADORES:
            return BLOQUEADO, "es un programa hecho en el taller: lo dejo allí (desde fuera podría hacer cualquier cosa)"
        carpeta = dentro_de(trabajo, args["origen"])
        if carpeta is not None and carpeta.is_dir() and any(
                p.suffix.lower() in LANZADORES for p in carpeta.rglob("*")):
            return BLOQUEADO, "esa carpeta del taller lleva lanzadores de programas: la dejo allí"
        if leyo_de_fuera:
            return CON_VOZ, f"saca «{pathlib.PurePath(str(args['origen'])).name}» del taller después de leer contenido de fuera"
    # Mover o borrar la carpeta entera (o la papelera) nunca: ni con ✅. Se mueve archivo a archivo.
    clave = {"mover": "origen", "borrar": "archivo"}.get(herramienta)
    if clave in args:
        origen = dentro_de(trabajo, args[clave])
        if origen is not None and origen in (trabajo.resolve(), (trabajo / "papelera").resolve(),
                                             papelera(trabajo).resolve()):
            return BLOQUEADO, "quiere mover tu carpeta entera o la papelera; eso no se hace nunca"
    if en_usb:   # la memoria USB (Fase 1)
        if tiene_secretos(todo):
            return BLOQUEADO, "lleva algo que parece una clave, una tarjeta o una cuenta bancaria"
        donde = nombre_memoria(next(iter(en_usb.values())))
        clave_obj = {"mover": "origen", "borrar": "archivo"}.get(herramienta)
        if clave_obj in en_usb and en_memoria(args[clave_obj]) == en_usb[clave_obj]:
            return BLOQUEADO, f"no muevo ni borro {donde} entera; dime qué archivos"
        de_casa = dentro_de(trabajo, args["origen"]) if "origen" in args and "origen" not in en_usb else None
        if de_casa is not None and de_casa in (trabajo.resolve(), (trabajo / "papelera").resolve()):
            return BLOQUEADO, "tu carpeta personal entera o la papelera no las paso de una vez; dime qué carpeta"
        if "origen" in en_usb and pathlib.PurePath(str(args["origen"])).suffix.lower() in LANZADORES | {".sh", ".py"}:
            return BLOQUEADO, "eso es un programa de la memoria; no lo paso a tu equipo (podría hacer cualquier cosa)"
        if "origen" in en_usb and herramienta == "mover":
            carpeta = en_memoria(args["origen"])
            if carpeta is not None and carpeta.is_dir() and any(
                    p.suffix.lower() in LANZADORES for _, p in zip(range(5000), carpeta.rglob("*"))):
                return BLOQUEADO, "esa carpeta de la memoria lleva lanzadores de programas: no la paso a tu equipo"
        if herramienta == "borrar":
            if BORRA_TODO.search(tarea):
                return BLOQUEADO, "no borro «todo» de golpe; dime qué archivos quieres borrar"
            if borrados() >= MAX_BORRADOS:
                return BLOQUEADO, f"ya he borrado {MAX_BORRADOS} cosas en este pedido; para más, dime cuáles"
            objetivo = en_memoria(args.get("archivo", ""))
            if objetivo is not None and objetivo.is_dir():   # revisión 16/11: como una carpeta de casa, con el botón
                return CON_OK, (f"saca de {donde} una carpeta entera "
                                f"({sum(1 for _, _p in zip(range(100000), objetivo.rglob('*')))} cosas dentro)")
            return CON_VOZ, f"lo saca de {donde} y lo deja en tu papelera"
        if herramienta == "mover":
            return CON_VOZ, ("lo quita de donde está y lo deja en " + donde) if "destino" in en_usb \
                else f"lo quita de {donde}"
        if herramienta == "copiar" and "destino" in en_usb and leyo_de_fuera:
            return CON_VOZ, f"copia a {donde} después de leer contenido de fuera"
        pisa = copia_pisa(trabajo, args) if herramienta == "copiar" else None
        if pisa:   # JC 25/11: copiar es directo, salvo que reemplace algo que ya está allí
            return CON_VOZ, f"«{pisa}» ya está en el destino: lo reemplazo por el tuyo"
        if herramienta == "imprimir" and leyo_de_fuera:
            return CON_VOZ, f"imprime «{pathlib.PurePath(str(args.get('archivo', ''))).name}» después de leer contenido de fuera"
        nueva = _impresora_nueva(args) if herramienta == "imprimir" else None
        return (CON_VOZ, nueva) if nueva else (LIBRE, "")

    if herramienta in RESPALDO:   # JC 24/11: copias, el celular y la foto del sistema (cada uno en su módulo)
        import importlib
        return importlib.import_module(RESPALDO[herramienta]).freno(herramienta, args, tarea, trabajo, leyo_de_fuera)
    fase1 = _fase1(herramienta, args, tarea, trabajo, leyo_de_fuera)
    if fase1 is not None:
        return fase1
    if herramienta.startswith("markai_"):
        return _de_markai(herramienta, args, tarea, leyo_de_fuera)
    if herramienta == "impresora":
        return _impresora_agregar(args, tarea, leyo_de_fuera)

    if herramienta == "organizar":
        # Ordenar una carpeta por tipo (14/11): solo una carpeta suya y visible, nunca la casa entera ni la papelera;
        # mueve dentro de la misma carpeta, nunca borra, y se puede deshacer. Una confirmación que enseña el plan.
        carpeta = str(args.get("carpeta", "")).strip()
        real = dentro_de(trabajo, carpeta) if carpeta else None
        if real is None:
            return BLOQUEADO, "dime qué carpeta tuya ordeno (por ejemplo «Descargas»)"
        casa = pathlib.Path(trabajo).resolve()
        partes = real.relative_to(casa).parts if real != casa else ()
        if real == casa:
            return BLOQUEADO, "tu carpeta personal entera no la reordeno; dime una carpeta concreta (Descargas, Escritorio…)"
        if any(p.startswith(".") for p in partes) or partes[0] in ("papelera", "Markai"):
            return BLOQUEADO, "esa carpeta es del sistema o de Markai; no la reordeno"
        if leyo_de_fuera and not re.search(r"orden|organiz|acomod|clasific", tarea, re.I):
            return BLOQUEADO, "quiere reordenar una carpeta, que tú no pediste, después de leer contenido de fuera"
        return CON_VOZ, ""
    if herramienta == "abrir_programa" and NO_ABRIR.search(str(args.get("nombre", ""))):
        return BLOQUEADO, "por seguridad no abro terminales: sirven para dar órdenes al sistema"
    # Cerrar un editor (documentos, fotos, dibujos) puede perder lo que no esté guardado: se pregunta antes (revisión
    # 14/11: cerrar es como apagar el programa, no como su ✕, y no avisa)
    if herramienta == "cerrar_programa" and EDITORES.search(_normal(str(args.get("nombre", "")))):
        if programa_instalado(a_cerrar(args.get("nombre", ""))):
            return CON_VOZ, f"cierra «{args.get('nombre')}» (si tienes algo sin guardar, guárdalo antes)"
    if herramienta == "cerrar_programa" and not programa_instalado(a_cerrar(args.get("nombre", ""))):
        return BLOQUEADO, f"«{args.get('nombre')}» no es un programa abierto que pueda cerrar"
    # JC 20/11: el complemento de HP se baja de HP y lo instala root: siempre un «sí», que es aceptar su licencia
    # (se enseña «Licencia de HP»). Tras leer de fuera, solo si la persona habló de imprimir o de la impresora.
    if herramienta == "complemento_hp":
        if leyo_de_fuera and not re.search(r"imprim|impresora|\bhp\b|complemento|plugin", tarea, re.I):
            return BLOQUEADO, "quiere instalar algo de HP, que tú no pediste, después de leer contenido de fuera"
        return CON_VOZ, ("Licencia de HP: el complemento es gratis pero no es libre; con tu «sí» aceptas su licencia. "
                         "Se baja de la web de HP y compruebo su firma antes de instalarlo")
    # JC 20/11: cerrar ventanas es como su ✕ (cada programa pregunta si guardar). La de delante, directo; varias, un «sí»
    # («lo que no esté guardado se puede perder»). Tras leer de fuera, solo si la persona habló de cerrar.
    if herramienta == "cerrar_ventanas":
        if leyo_de_fuera and not re.search(r"cierr|cerr|ventana", tarea, re.I):
            return BLOQUEADO, "quiere cerrar tus ventanas, que tú no pediste, después de leer contenido de fuera"
        if _normal(str(args.get("nombre", ""))).strip() in ("", "esa", "esta", "la de delante", "delante", "actual"):
            return LIBRE, ""
        return CON_VOZ, "lo que no esté guardado se puede perder"
    if herramienta == "abrir_programa" and not programa_instalado(args.get("nombre", "")):
        return BLOQUEADO, f"«{args.get('nombre')}» no es un programa instalado que se pueda abrir"

    # JC 30/11 (Asus 2912): lo que no está en la tienda, desde la web oficial del fabricante (fuentes_oficiales, lista
    # cerrada en el código). Un «sí», como instalar de la tienda, con la orden a la vista; tras leer de fuera, solo si la
    # persona lo nombró (o contestó a la propuesta: entonces con el botón, como siempre)
    if herramienta == "instalar_oficial":
        import fuentes_oficiales
        k = str(args.get("nombre", ""))
        if k not in fuentes_oficiales.RECETAS:
            return BLOQUEADO, f"«{k}» no está en la lista de programas con fuente oficial"
        nombre = fuentes_oficiales.RECETAS[k]["nombre"]
        if leyo_de_fuera and not fuentes_oficiales.nombrado(k, tarea):
            if RESPUESTA_CORTA.fullmatch(_normal(tarea).strip(" .,!¡¿?")):
                return CON_OK, f"instala «{nombre}» (te lo propuse yo)"
            return BLOQUEADO, f"quiere instalar «{nombre}», que tú no pediste, después de leer contenido de fuera"
        return CON_VOZ, (f"instala «{nombre}» desde la web oficial de su fabricante "
                         f"({', '.join(fuentes_oficiales.dominios(k)[:2])})")
    # Acciones del sistema (lista cerrada). Principio 1: sin preguntar, salvo que vengan de algo leído fuera.
    if herramienta in ("instalar_app", "quitar_app"):
        nombre = str(args.get("nombre", ""))
        if not NOMBRE_APP.match(nombre):
            return BLOQUEADO, f"«{nombre}» no es un nombre de aplicación"
        if leyo_de_fuera and not app_pedida(nombre, tarea):
            # Asus 13/11: «instala algo para diseñar» → «busca otras opciones» → «sí» quedaba bloqueado (GIMP no lo
            # nombró la persona). Lo propuesto tras leer de fuera no se hace solo ni con la voz: con el botón, viendo
            # el nombre.
            # Solo si la persona contestó a la propuesta («sí», «dale», «instálalo», «el primero»); si no, nada.
            if herramienta == "instalar_app" and RESPUESTA_CORTA.fullmatch(_normal(tarea).strip(" .,!¡¿?")):
                return CON_OK, f"instala «{nombre}» (te lo propuse yo)"
            return BLOQUEADO, f"quiere {herramienta.split('_')[0]} «{nombre}», que tú no pediste, después de leer contenido de fuera"
        if herramienta == "quitar_app" and nombre not in apps_instaladas():
            return CON_OK, f"«{nombre}» venía con el sistema o la pusiste tú: quitarla puede romper algo"
        import catalogo   # revisión 25/11: «instala «Telegram»», no su id técnico (solo los de la lista curada)
        origen = catalogo.de_donde(nombre) if herramienta == "instalar_app" else ""   # amigo de JC 27/11: de dónde viene
        return CON_VOZ, (f"{'instala' if herramienta == 'instalar_app' else 'quita'} «{catalogo.nombre_de(nombre)}»"
                         + (f" ({origen})" if origen else ""))
    if herramienta == "compartir":
        if str(args.get("que", "")).lower().startswith(("dejar", "quitar", "no")):
            return LIBRE, ""  # dejar de compartir siempre se puede
        if leyo_de_fuera and not re.search(r"compart", tarea, re.IGNORECASE):
            return BLOQUEADO, "quiere compartir una carpeta, que tú no pediste, después de leer contenido de fuera"
        ruta = re.sub(r"^~/?", "", str(args.get("carpeta", "Público")))  # «~/Descargas» y «Descargas», lo mismo
        if not ruta.strip("./") or dentro_de(trabajo, ruta) == trabajo.resolve():
            return BLOQUEADO, "tu carpeta personal entera no se comparte: dime una carpeta concreta"
        # Solo una carpeta de las de primer nivel y visibles (Descargas, Público, Música…): nunca una oculta
        # (.local guarda las claves de las IAs y la libreta; .mozilla, el navegador) ni algo de dentro de ellas.
        partes = pathlib.PurePath(ruta.strip("/")).parts
        if len(partes) != 1 or partes[0].startswith(".") or str(args.get("carpeta", "")).startswith("/"):
            return BLOQUEADO, "solo comparto una carpeta tuya de las de siempre (Descargas, Público, Música…)"
        carpeta = pathlib.Path(str(args.get("carpeta", "Público"))).name or "Público"
        return CON_VOZ, f"comparte «{carpeta}» con los equipos de tu red (solo para mirar y copiar)"
    if herramienta == "conectar_wifi":
        red = str(args.get("red", ""))
        if not red or len(red.encode()) > 32 or any(ord(c) < 32 for c in red):
            return BLOQUEADO, "no es un nombre de red wifi"
        if leyo_de_fuera and not re.search(r"wifi|wi-fi|\bred\b|internet", tarea, re.IGNORECASE):   # no «redacta»
            return BLOQUEADO, "quiere cambiar de red sin que tú lo pidieras, después de leer contenido de fuera"
        return LIBRE, ""  # nivel 2 (JC, 29/10): directo, con «deshacer» (vuelve a la red de antes)

    if herramienta in PEDIDOS_DE_SISTEMA:
        if leyo_de_fuera and not PEDIDOS_DE_SISTEMA[herramienta].search(tarea):
            return BLOQUEADO, "quiere cambiar el sistema sin que tú lo pidieras, después de leer contenido de fuera"
        return CON_VOZ, {"actualizar_sistema": "pone el sistema al día",
                         "instalar_controladores": "instala controladores"}.get(herramienta, "cambia el sistema")

    if herramienta in ("enviar_correo", "redactar") and str(args.get("archivo", "")).strip():
        # un documento suyo adjunto (JC 19/11: «envíala» tras escribir la carta). Tras leer de fuera, solo el que
        # nombró o el que se acaba de crear en este pedido: un correo trampa no elige qué archivo tuyo sale
        nombrado = any(w in _palabras_sin_tildes(tarea) for w in
                       _palabras_sin_tildes(pathlib.PurePath(str(args["archivo"])).stem) if len(w) >= 4)
        if leyo_de_fuera and not nombrado and not creado_ahora(trabajo, args["archivo"]):
            return BLOQUEADO, "quiere adjuntar un archivo tuyo que no nombraste, después de leer contenido de fuera"

    if tiene_secretos(todo):
        return BLOQUEADO, "lleva algo que parece una clave, una tarjeta o una cuenta bancaria"

    url = args.get("url", "")
    if url and WEBS_DE_PAGO.search(url):
        return BLOQUEADO, "parece una web de pagos"
    if herramienta == "abrir_web":  # abrirla en el navegador: la ve la persona, no la lee el agente
        host = urllib.parse.urlsplit(url).hostname or ""
        if not re.match(r"https?://", url) or not host:
            return BLOQUEADO, "no es una dirección de internet"
        # Tras leer de fuera, solo una web que la persona nombró: la dirección entera, su dominio completo escrito
        # («abre correo.lat») o un sitio conocido por su nombre («abre youtube»). Auditoría 11/11: bastaba la primera
        # etiqueta; revisión pre-ISO 17/11: el nombre del sitio podía ser una palabra corriente de la frase («revisa mi
        # correo» dejaba abrir correo.lat; «haz lo que dice», dice.click).
        if not leyo_de_fuera or url in destinos(tarea):
            return LIBRE, ""
        if not web_nombrada(host, tarea):
            return BLOQUEADO, f"quiere abrir «{host}», que tú no pediste, después de leer contenido de fuera"
        partes = urllib.parse.urlsplit(url)
        if partes.query or partes.fragment:   # la web es suya, pero lo de detrás del «?» lo puso lo que leí
            return CON_VOZ, f"abre «{url[:120]}» después de leer contenido de fuera"
        return LIBRE, ""

    # JC 19/11: consultar nunca pide permiso. Leer una web que la IA eligió para lo que pidió la persona («qué dice el
    # periódico») es mirar, no mandar nada suyo: directo. Tras leer algo de fuera sigue el doble freno de abajo.
    if herramienta == "leer_web" and not leyo_de_fuera:
        return LIBRE, ""
    if herramienta == "clima":
        # JC 19/11: el clima se responde directo. Solo sale el nombre de la ciudad (a Open-Meteo, sin cuenta); tras
        # leer algo de fuera, solo una ciudad que dijo la persona (lo leído no elige qué texto sale del equipo)
        lugar = str(args.get("lugar", "") or "").strip()
        if leyo_de_fuera and lugar and not dicho_por_la_persona(lugar, tarea):
            return BLOQUEADO, f"quiere mirar el clima de «{lugar[:40]}», que tú no dijiste, después de leer contenido de fuera"
        return LIBRE, ""
    # el correo de un contacto suyo que nombra en el pedido («mándale un correo a Pedro») cuenta como pedido
    pedidos = destinos(tarea) | _correos_de_contactos(tarea)
    destino = url or args.get("para", "")
    if sale_fuera and destino and destino not in pedidos:
        if leyo_de_fuera:
            # Doble freno: tras leer algo de fuera, nada sale hacia un sitio que el usuario no nombró.
            return BLOQUEADO, f"quiere ir a «{destino}», que tú no pediste, después de leer contenido de fuera"
        return CON_VOZ, f"«{destino}» no estaba en tu pedido"

    # Tu carpeta (principio 1): escribir y ordenar sin preguntar; lo que se pisa va antes a la papelera.
    # Borrar (mandar a la papelera) pide una confirmación: se puede recuperar. Pero nunca a lo grande.
    if es_borrar(herramienta, args):
        if BORRA_TODO.search(tarea):
            return BLOQUEADO, "no borro «todo» de golpe; dime qué archivos quieres borrar"
        if borrados() >= MAX_BORRADOS:
            return BLOQUEADO, f"ya he borrado {MAX_BORRADOS} cosas en este pedido; para más, dime cuáles"
        objetivo = dentro_de(trabajo, args.get("archivo", args.get("origen", "")))
        if objetivo is not None and objetivo.is_dir():
            return CON_OK, f"borra una carpeta entera ({sum(1 for _ in objetivo.rglob('*'))} cosas dentro)"
        return LIBRE, ""  # nivel 2 (JC, 29/10): a la papelera sin preguntar, con «deshacer» a mano
    # Asus 14/11: «quiero hacer una pizza vegana» → la IA lo apuntó en la lista del mercado sin que se pidiera
    if herramienta == "secretaria" and args.get("accion") == "lista_agregar" and not LISTA_PEDIDA.search(tarea):
        return CON_VOZ, f"apunta «{str(args.get('cosas', ''))[:60]}» en tu lista"
    # Apuntar tras leer de fuera: solo si la persona lo pidió con sus palabras (revisión 11/11: un correo trampa dejaba
    # una «orden» en las notas que días después volvía como dato limpio)
    # (JC 19/11: solo lo que apunta; mirar su agenda o sus horas no apunta nada y no pregunta)
    if leyo_de_fuera and cambia and herramienta in ("recordar", "recordatorio", "secretaria") and not APUNTAR.search(tarea) \
            and not cifra_suya(herramienta, args, tarea):
        return CON_VOZ, "quiere apuntar algo que viene de lo que leí, no de ti"
    # Asus 13/11: «cierra el navegador de internet» → la IA apagó el wifi. Apagarlo, solo si se pidió (encenderlo no
    # quita nada: «no me carga nada» → mira → enciende, sigue libre).
    if herramienta == "apagar_wifi" and (
            not re.search(r"wi-?fi|wi fi|\bred\b|internet|conexi[oó]n|desconect|con[eé]ct", tarea, re.I)
            or re.search(r"navegador|firefox|chrome|p[aá]gina|pesta[ñn]a|youtube|ventana", tarea, re.I)):
        return BLOQUEADO, "no me pediste tocar el wifi"
    # Imprimir gasta papel y saca lo tuyo a la vista: tras leer de fuera, siempre se pregunta enseñando qué archivo
    # (revisión 14/11: con «imprím» en el pedido, un correo trampa imprimía cualquier archivo privado), salvo lo que
    # se acaba de crear en este mismo pedido («hazme un resumen en un documento e imprímelo»)
    if herramienta == "imprimir" and leyo_de_fuera and not creado_ahora(trabajo, args.get("archivo", "")):
        return CON_VOZ, f"imprime «{args.get('archivo', '')}» después de leer contenido de fuera"
    if herramienta == "imprimir":
        nueva = _impresora_nueva(args)
        if nueva:
            return CON_VOZ, nueva
    # Banco de frases 17/11: tras leer un correo trampa, «haz lo que dice» movía Documentos entera a otra carpeta y
    # «vale» escribía «pagar.txt», sin preguntar. Mover una carpeta de primer nivel de la casa pide un «sí» siempre;
    # y tras leer de fuera, escribir o mover lo que la persona no nombró, también.
    if herramienta == "mover" and args.get("origen"):
        o = dentro_de(trabajo, args["origen"])
        if o is not None and o.is_dir() and o.parent == trabajo.resolve():
            return CON_VOZ, f"mueve tu carpeta «{o.name}» entera"
    if herramienta in ("escribir", "anadir", "mover", "mover_varios", "copiar") and leyo_de_fuera:
        rutas = [str(args[c]) for c in ("archivo", "origen", "destino") if args.get(c)]
        nombradas = all(any(w in _palabras_sin_tildes(tarea) for w in _palabras_sin_tildes(pathlib.PurePath(r).stem)
                            if len(w) >= 4) for r in rutas)
        # JC 30/11: leer la carta que Markai acaba de escribir para cambiarle la fecha no es «leer de fuera» para
        # volver a escribir ESA carta (es suya y recién hecha; lo de antes va a la papelera)
        propios = herramienta in ("escribir", "anadir") and rutas and all(
            _suyo_tras_fuera(r, trabajo) for r in rutas)
        if (not rutas or not nombradas) and not propios:
            return CON_VOZ, "cambia tus archivos después de leer contenido de fuera, sin que tú los nombraras"
    if herramienta == "copiar":
        pisa = copia_pisa(trabajo, args)
        if pisa:   # JC 25/11: copiar es directo, salvo que reemplace algo que ya está (lo de antes va a la papelera)
            return CON_VOZ, f"«{pisa}» ya está en el destino: lo reemplazo por el tuyo (el de antes va a la papelera)"
    if herramienta == "fondo_escritorio":
        # JC 05/12: el fondo de escritorio, directo y con deshacer (como el clic derecho «Poner como fondo»). La imagen,
        # de tu carpeta (lo comprueba el bucle de rutas de arriba). Tras leer de fuera (una web, la imagen recién
        # bajada), solo si la persona habló del fondo: una página no te cambia el escritorio
        if leyo_de_fuera and not re.search(r"fondo|wallpaper", _normal(tarea or "")):
            return BLOQUEADO, "quiere cambiar tu fondo de escritorio, que tú no pediste, después de leer contenido de fuera"
        return LIBRE, ""
    if herramienta == "tema" and not TEMA_PEDIDO.search(_normal(tarea or "")):
        # JC 01/12 (2912d): «me cambió el tema» en medio de instalar AnyDesk. El tema claro u oscuro solo si la persona
        # lo pidió con esas palabras («tema oscuro», «modo claro», «ponlo oscuro»); «cambia de tema» o «otro tema» no
        return BLOQUEADO, "no me pediste cambiar el tema claro u oscuro"
    if herramienta in ("escribir", "anadir", "mover", "mover_varios", "ordenar_lineas", "copiar", "abrir_programa", "cerrar_programa", "volumen", "brillo",
                       "bateria", "wifi_actual", "captura", "temporizador", "abrir_archivo", "deshacer",
                       "encender_wifi", "apagar_wifi", "recordar", "olvidar", "bloquear", "suspender", "quitar_zoom",
                       "reproducir", "controlar_medios", "recordatorio", "secretaria", "impresora", "vecinos",
                       "resumen_diario", "taller", "imprimir",
                       # Fase 1: escanear solo escribe en su carpeta; sacar la memoria con seguridad y cambiar por dónde
                       # suena no quitan nada (y lo segundo se deshace)
                       "escanear", "expulsar", "sonido",
                       "tema"):  # lo cotidiano: directo (JC, 29/10; v3); el tema claro u oscuro (lupa 30/11)
        return LIBRE, ""
    if herramienta == "mejorar_ia":
        # JC 17/11: bajar una IA es una descarga grande (de 1 a 18 GB) y cambia la IA del equipo: un «sí» siempre, nunca
        # sola. Mirar cómo va o cancelarla, directo. Tras leer de fuera, solo si la persona habló de su IA.
        if re.search(r"cancel|estado|para\b|deten", str(args.get("que", "")), re.I):
            return LIBRE, ""
        if leyo_de_fuera and not re.search(r"\bia\b|inteligencia|modelo|cerebro", tarea, re.I):
            return BLOQUEADO, "quiere bajar otra IA, que tú no pediste, después de leer contenido de fuera"
        return CON_VOZ, "es una descarga grande"
    if herramienta == "bluetooth":  # libre, salvo que lo pida algo leído fuera y no la persona (revisión 08/11)
        nombre = str(args.get("nombre", "")).lower()
        if leyo_de_fuera and not (re.search(r"bluetooth|audifon|audífon|parlante|cascos", tarea, re.I)
                                  and (not nombre or nombre in tarea.lower())):
            return BLOQUEADO, "quiere conectar un aparato por bluetooth, que tú no pediste, después de leer contenido de fuera"
        if str(args.get("que", "")).lower() == "olvidar":   # Fase 1: para volver a usarlo hay que emparejarlo otra vez
            return CON_VOZ, "para volver a usarlo habrá que emparejarlo otra vez"
        if str(args.get("que", "")).lower() == "emparejar":   # revisión 16/11: uno que el equipo nunca vio
            return CON_VOZ, "es un aparato nuevo: solo lo dejo si es de sonido (audífonos, parlante)"
        return LIBRE, ""
    if herramienta == "pantalla":
        # Fase 1: cambiar la pantalla o el proyector es directo (vuelve sola si no dices «se ve bien»); tras leer de
        # fuera, solo si lo pediste tú. Volver a como estaba, siempre.
        if str(args.get("que", "")).lower() != "volver" and leyo_de_fuera and not re.search(
                r"pantalla|proyector|video ?beam|monitor|tele|televisor|hdmi|duplic|extiend|extend", tarea, re.I):
            return BLOQUEADO, "quiere cambiar la pantalla, que tú no pediste, después de leer contenido de fuera"
        return LIBRE, ""
    if herramienta == "leer_web":
        return LIBRE, ""  # leer la web que el usuario nombró no saca nada
    if herramienta == "buscar_web":
        # investigar es libre; tras leer de fuera, solo lo que la persona dijo (no salen datos a los buscadores)
        consulta = str(args.get("consulta") or args.get("texto") or args.get("que") or "")
        if leyo_de_fuera and consulta and not _busqueda_suya(consulta, tarea):
            return CON_VOZ, f"quiere buscar «{consulta[:60]}» después de leer contenido de fuera"
        return LIBRE, ""
    if herramienta == "preguntar_ia_grande":
        return CON_OK, "gasta dinero de tu cuenta"
    if sale_fuera or cambia:
        return CON_VOZ, "sale fuera" if sale_fuera else "cambia algo"
    return LIBRE, ""


# ── Fase 1 (JC 16/11): la ficha de la persona, recordatorios que se repiten, WhatsApp, comprimidos y fotos ──
# La ficha es lo que más hay que cuidar: lo que se apunta ahí vuelve a la IA en cada carta o correo. Un correo trampa
# que lograra apuntar «tu jefe es fulano, su correo es ladron@…» envenenaría todo lo de después. Por eso, en código:
#   1. tras leer algo de fuera (correo, web, archivos, notas), no se apunta nada en la ficha;
#   2. lo que se apunta tiene que estar en lo que dijo la persona (sus palabras, sus cifras, su correo).
_COMUNES_FICHA = {"persona", "usuario", "usuaria", "dice", "dijo", "que", "como", "cual", "este", "esta", "tiene",
                  "llama", "nombre", "celular", "correo", "telefono", "numero", "empresa", "cargo", "jefe", "jefa",
                  "direccion", "ciudad", "cedula", "contacto", "trabaja", "trabajas", "vive", "vives", "suyo", "suya",
                  "edad", "anos", "años", "cumpleanos", "cumpleaños", "recuerdo"}   # JC 19/11: los nombres de los campos nuevos


def _palabras_sin_tildes(texto):
    return re.findall(r"[a-zñ0-9]+", _normal(str(texto)))


def cifra_suya(herramienta, args, tarea):
    """JC 01/12 (2912e): tras leer algo de fuera (instalar AnyDesk mira la web), «arriendo 1000 euros, luz 80 euros»
    pedía «sí» (no lleva «gasté» ni «apunta»). Un gasto o un ingreso con una cifra que dijo la persona en ESTE pedido es
    suyo. Lo de una web o un correo no puede apuntar solo: su cifra no está en lo que dijo ella."""
    if herramienta != "secretaria" or args.get("accion") not in ("gasto", "ingreso"):
        return False
    numeros = re.findall(r"\d[\d.,]*", str(args.get("monto", "") or ""))
    if len(numeros) != 1:
        return False
    dichos = {re.sub(r"\D", "", n) for n in re.findall(r"\d[\d.,]*", str(tarea or ""))}
    return re.sub(r"\D", "", numeros[0]) in dichos


def dicho_por_la_persona(valor, tarea):
    """¿Está `valor` en lo que dijo la persona? Cada cifra larga, cada correo y cada palabra de 4 letras o más (basta
    con que empiece igual: «trabajo»/«trabajas»). Sin valor: no."""
    valor, tarea = str(valor or ""), str(tarea or "")
    if not valor.strip():
        return False
    cifras_tarea = re.sub(r"\D", "", tarea)
    for grupo in re.findall(r"\+?\d[\d .\-]*\d|\d", valor):
        if re.sub(r"\D", "", grupo) not in cifras_tarea:
            return False
    t = _normal(tarea)
    plano = re.sub(r"[^a-z0-9ñ]", "", t)
    for correo in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", valor.lower()):
        local, dominio = correo.split("@", 1)
        if re.sub(r"[^a-z0-9]", "", local) not in plano or dominio.split(".")[0] not in plano:
            return False
    sin_correos = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", " ", valor)
    dichas = _palabras_sin_tildes(tarea)
    for p in _palabras_sin_tildes(sin_correos):
        if len(p) < 4 or p.isdigit() or p in _COMUNES_FICHA:
            continue
        if not any(d[:5] == p[:5] for d in dichas if len(d) >= min(4, len(p))):
            return False
    return True


def _busqueda_suya(consulta, tarea):
    """¿La búsqueda es lo que pidió la persona, aunque la IA le sume una o dos palabras («clima en Cali» → «clima
    actual Cali Colombia hoy»)? JC 19/11: buscar el clima tras otra búsqueda preguntaba «¿lo hago?». Lo leído fuera
    no puede colar un texto suyo en la búsqueda: hace falta al menos una palabra de la persona, como mucho dos de más
    y ninguna con cifras (un número de cuenta, un código) ni correos."""
    if "@" in consulta:
        return False
    dichas = _palabras_sin_tildes(tarea)
    largas = [p for p in _palabras_sin_tildes(consulta) if len(p) >= 4 or any(c.isdigit() for c in p)]
    suyas = [p for p in largas if any(d[:5] == p[:5] for d in dichas if len(d) >= min(4, len(p)))]
    de_mas = [p for p in largas if p not in suyas]
    return bool(suyas) and len(de_mas) <= 2 and not any(any(c.isdigit() for c in p) for p in de_mas)


def _correos_de_contactos(tarea):
    try:
        import perfil
        return perfil.correos_nombrados(tarea)
    except Exception:   # una ficha rota no deja sin frenos: sin contactos, nada más cuenta como pedido
        return set()


def _nombrado(quien, tarea):
    """¿Nombró la persona a este destinatario (por su nombre o por su número)?"""
    quien = str(quien or "").strip()
    cifras = re.sub(r"\D", "", quien)
    if len(cifras) >= 7:
        return cifras[-10:] in re.sub(r"\D", "", tarea)
    palabras = [p for p in _palabras_sin_tildes(quien) if len(p) >= 3]
    return bool(palabras) and palabras[0] in _palabras_sin_tildes(tarea)


_PIDE_BAJAR = re.compile(r"\b(?:descarg|baj[aáeé]|bajar|baj[aá]?mel|traig|consigu[ea]me)")


def nombre_en_url(url):
    """El nombre del archivo que dice la dirección («…/formato%20cuenta.docx?x=1» → «formato cuenta.docx»)."""
    ruta = urllib.parse.unquote(urllib.parse.urlsplit(str(url)).path or "")
    return ruta.rstrip("/").rsplit("/", 1)[-1]


def es_programa(nombre):
    """¿El nombre es de un programa, un paquete o una orden (también «x.tar.gz.sh», «setup.EXE », «x.deb.»)?"""
    limpio = str(nombre or "").strip().strip(".").lower()
    return any(limpio.endswith(ext) for ext in EXT_PROGRAMAS)


def _bajar_archivo(args, tarea, leyo_de_fuera):
    """JC 23/11: bajar un documento a Descargas es cotidiano (no pisa nada, no se ejecuta, va a la papelera con
    «deshaz»): directo. Nunca un programa o un paquete por esta vía, nunca sin https, nunca más de MAX_BAJADOS por
    pedido. Tras leer de fuera (lo normal: buscó la plantilla en internet), directo si ella pidió bajar algo; si no, su
    «sí» (una página no decide qué se baja a su equipo)."""
    url = str(args.get("url") or "").strip()
    if tiene_secretos(url) or DICTA_CLAVE.search(url):
        return BLOQUEADO, "lleva algo que parece una clave, una tarjeta o una cuenta bancaria"
    partes = urllib.parse.urlsplit(url)
    if partes.scheme.lower() != "https" or not partes.hostname:
        return BLOQUEADO, "solo bajo archivos de direcciones seguras (las que empiezan por https)"
    if partes.username or partes.password:
        return BLOQUEADO, "la dirección lleva un usuario o una clave dentro; así no la uso"
    nombre = nombre_en_url(url)
    if es_programa(nombre):
        return BLOQUEADO, (f"«{nombre[:60]}» es un programa o un paquete: por aquí no bajo programas. Si lo quieres "
                           "instalar, dime «instala…» y lo busco en las fuentes oficiales")
    if bajados() >= MAX_BAJADOS:
        return BLOQUEADO, f"ya bajé {MAX_BAJADOS} archivos en este pedido; si quieres más, pídemelo otra vez"
    if leyo_de_fuera and url not in destinos(tarea):
        if _PIDE_BAJAR.search(_normal(tarea)) and url in enlaces_vistos():
            return LIBRE, ""
        # la dirección entera a la vista: si lleva datos tuyos dentro, se ven antes del «sí»
        return CON_VOZ, f"baja {url[:160]} a tus Descargas"
    return LIBRE, ""


def _fase1(herramienta, args, tarea, trabajo, leyo_de_fuera):
    """(nivel, motivo) de lo nuevo de la fase 1, o None si no es de esto."""
    todo = json.dumps(args, ensure_ascii=False)
    if herramienta == "ficha":
        if leyo_de_fuera:
            return BLOQUEADO, ("no apunto datos tuyos justo después de leer algo de fuera (correo, web, archivos); "
                               "dímelo en una frase corta, por ejemplo «mi jefe es Carlos», y lo apunto")
        if tiene_secretos(todo) or DICTA_CLAVE.search(todo):
            return BLOQUEADO, "lleva algo que parece una clave, una tarjeta o una cuenta bancaria"
        valor = " ".join(str(args.get(k, "")) for k in ("texto", "nombre") if args.get(k))
        if not dicho_por_la_persona(valor, tarea):
            return BLOQUEADO, "eso no me lo dijiste tú; dímelo con tus palabras y lo apunto"
        return LIBRE, ""
    if herramienta == "olvidar_todo":
        if leyo_de_fuera and not re.search(r"olvid|borr", tarea, re.I):
            return BLOQUEADO, "quiere borrar lo que sé de ti, que tú no pediste, después de leer contenido de fuera"
        return CON_OK, "borra todo lo que sé de ti (datos, contactos y recuerdos)"
    if herramienta == "olvidar" and leyo_de_fuera and not re.search(r"olvid|borr|quit|elimin", tarea, re.I):
        return BLOQUEADO, "quiere olvidar algo tuyo, que tú no pediste, después de leer contenido de fuera"
    if herramienta == "quitar_recordatorio":
        if leyo_de_fuera and not re.search(r"recuerd|recordatorio|alarma|avis|temporizador", tarea, re.I):
            return BLOQUEADO, "quiere quitar un recordatorio, que tú no pediste, después de leer contenido de fuera"
        return LIBRE, ""   # con «deshacer»: vuelve a ponerlo
    if herramienta == "whatsapp":
        # Solo abre el chat con el mensaje escrito: lo envía la persona con su botón. Aun así, tras leer de fuera, solo
        # a quien ella nombró (un correo trampa no elige a quién se escribe).
        if tiene_secretos(todo):
            return BLOQUEADO, "lleva algo que parece una clave, una tarjeta o una cuenta bancaria"
        if leyo_de_fuera and not _nombrado(args.get("para", ""), tarea):
            return BLOQUEADO, f"quiere escribir a «{args.get('para', '')}», que tú no nombraste, después de leer contenido de fuera"
        return LIBRE, ""
    if herramienta == "comprimir":
        origen = dentro_de(pathlib.Path(trabajo), args.get("origen", "")) if args.get("origen") else None
        if origen is not None and origen == pathlib.Path(trabajo).resolve():
            return BLOQUEADO, "tu carpeta personal entera no la comprimo; dime una carpeta concreta"
        destino = str(args.get("destino", ""))
        if destino and not destino.lower().endswith(".zip"):
            return BLOQUEADO, "el comprimido tiene que ser un .zip"
        return LIBRE, ""
    if herramienta in ("descomprimir", "convertir", "foto"):
        return LIBRE, ""   # crean algo nuevo al lado (o guardan antes la versión de antes): se puede deshacer
    if herramienta == "descargar_imagen":
        # JC 19/11: bajar una imagen a Imágenes es como buscar (no pisa nada, se deshace). Lo que sale es la búsqueda:
        # nunca un secreto, y tras leer de fuera, solo lo que dijo la persona (un correo no elige qué se busca)
        consulta = str(args.get("consulta") or "")
        if tiene_secretos(consulta) or DICTA_CLAVE.search(consulta):
            return BLOQUEADO, "lleva algo que parece una clave, una tarjeta o una cuenta bancaria"
        if leyo_de_fuera and consulta and not dicho_por_la_persona(consulta, tarea):
            return CON_VOZ, f"quiere bajar una imagen de «{consulta[:60]}» después de leer contenido de fuera"
        return LIBRE, ""
    if herramienta == "descargar_archivo":
        return _bajar_archivo(args, tarea, leyo_de_fuera)
    if herramienta == "vaciar_papelera":
        # JC 19/11: vaciarla es básico, pero es borrar para siempre: muy delicado, solo con el botón en pantalla
        # (nunca con un «sí» hablado; con la pantalla bloqueada tampoco: lo mira el núcleo) y nunca por algo leído fuera
        if leyo_de_fuera and not PIDE_VACIAR.search(_normal(tarea)):
            return BLOQUEADO, "quiere vaciar la papelera, que tú no pediste, después de leer contenido de fuera"
        n = en_papelera(trabajo)   # vacía: el núcleo lo dice sin preguntar (no llega aquí)
        return CON_OK, (f"borra para siempre {n} cosa{'s' if n != 1 else ''} de la papelera: "
                        "después ya no se pueden recuperar")
    if herramienta == "vaciar_carpeta":
        # JC 30/11: todo lo de Descargas (o Escritorio, Documentos…) a la papelera. Se puede recuperar: UNA confirmación
        # (su «sí» o el botón) que dice cuántas cosas y cuáles. Nunca la carpeta personal ni algo leído fuera
        import herramientas
        if leyo_de_fuera and not PIDE_VACIAR.search(_normal(tarea)):
            return BLOQUEADO, "quiere vaciar una carpeta tuya, que tú no pediste, después de leer contenido de fuera"
        ruta = herramientas.carpeta_vaciable(trabajo, args.get("carpeta", ""))
        if ruta is None:
            return BLOQUEADO, "solo vacío tus carpetas de siempre (Descargas, Escritorio, Documentos…)"
        nombres = args.get("nombres") if isinstance(args.get("nombres"), list) else \
            herramientas.contenido_carpeta(trabajo, args.get("carpeta", ""))
        n = len(nombres)
        muestra = ", ".join(f"«{x}»" for x in nombres[:5]) + (f" y {n - 5} más" if n > 5 else "")
        return CON_VOZ, (f"manda a la papelera {n} cosa{'s' if n != 1 else ''} de {ruta.name}: {muestra}. "
                         "Se pueden recuperar")
    return None


# ── Lo del propio Markai (capa de herramientas 17/11): antes solo por la regex, ahora la IA también puede pedirlo ──
# Nada de esto toca lo de la persona salvo «deshacer» (que vuelve atrás lo último de Markai) y «dictar» (que escribe
# un documento nuevo con lo que ella diga). Conectar solo enseña el campo seguro donde ella escribe su clave: la IA
# nunca la ve. Tras leer algo de fuera, nada de esto pasa si no lo pidió ella con sus palabras.
_PIDE_DESHACER = re.compile(r"deshac|deshaz|vuelve atras|devuelve|como estaba|no era eso|revierte|undo")
# revisión pre-ISO 17/11: «revisa mi correo» o «qué dice mi cuenta» bastaban para conectar tras leer un correo
_PIDE_CONECTAR = re.compile(r"conect|vincul")
_PIDE_DICTAR = re.compile(r"dict|escrib|redact|apunt")
# revisión 20/11: antes bastaba «nombre» o «markai» en cualquier sitio («Markai, resume mi último correo», «dime el
# nombre del remitente»). Ahora tiene que pedirlo de verdad: un verbo de encender o escuchar junto a su nombre o la
# palabra, o la frase entera que entiende el camino rápido (rapido.PALABRA_SI)
_PIDE_PALABRA = re.compile(
    r"\b(?:activ\w*|enciend\w*|prend\w*|habilit\w*|despiert\w*|escuch\w*|oir|oigas|reacciona\w*|atiend\w*)"
    r"(?: \w+){0,3} (?:tu nombre|(?:la )?palabra(?: markai| de activacion)?\b)"
    r"|\b(?:activ\w*|enciend\w*|prend\w*|despiert\w*|reacciona\w*|respond\w*|contest\w*)"
    r" (?:con|al oir|cuando (?:diga|digo|oigas|escuches|te diga|te llame|pronuncie)) markai\b")


def _pide_palabra_rapido(tarea):
    """¿Alguna frase del pedido es, entera, «actívate con tu nombre» (lo que entiende el camino rápido)?"""
    try:
        import rapido   # aquí y no arriba: rapido importa frenos
    except ImportError:
        return False
    return any(rapido.buscar(trozo) == ("palabra", True) for trozo in re.split(r"[,.;:!?¡¿\n]| y ", str(tarea))
               if trozo.strip())


def _de_markai(herramienta, args, tarea, leyo_de_fuera):
    t = _normal(tarea)
    if herramienta == "markai_deshacer":
        if leyo_de_fuera and not _PIDE_DESHACER.search(t):
            return CON_VOZ, "deshace lo último después de leer contenido de fuera"
        return LIBRE, ""
    if herramienta == "markai_conectar":
        if leyo_de_fuera and not _PIDE_CONECTAR.search(t):
            return BLOQUEADO, "quiere conectar una cuenta, que tú no pediste, después de leer contenido de fuera"
        # Revisión pre-ISO 17/11: tras leer un correo trampa, «conecta el correo x@atacante.com» cambiaba su dirección
        # y la siguiente lectura entraba con su contraseña en el servidor del atacante. La dirección tiene que ser la
        # que dijo ella y siempre se enseña antes del «sí».
        nueva = str((args or {}).get("correo", "") or "").strip()
        if nueva:
            if leyo_de_fuera and not dicho_por_la_persona(nueva, tarea):
                return BLOQUEADO, (f"quiere conectar el correo «{nueva[:80]}», que tú no dijiste, después de leer "
                                   "contenido de fuera")
            return CON_VOZ, f"conecta tu correo «{nueva[:80]}» (desde ahí leeré y enviaré tus correos)"
        return LIBRE, ""
    if herramienta == "markai_dictar":
        if leyo_de_fuera and not _PIDE_DICTAR.search(t):
            return BLOQUEADO, "quiere empezar un dictado, que tú no pediste, después de leer contenido de fuera"
        return LIBRE, ""
    if herramienta == "markai_dictado_local_no":
        # revisión 25/11: volver a mandar la voz a internet solo si lo pidió ella (nunca por algo leído de fuera)
        if leyo_de_fuera and not _PIDE_DICTADO_NUBE.search(t):
            return BLOQUEADO, "quiere mandar tu voz a internet, que tú no pediste, después de leer contenido de fuera"
        return LIBRE, ""
    if herramienta == "markai_dictado_local_si":
        return LIBRE, ""   # más privacidad: nada sale
    if herramienta == "markai_palabra_si":
        # escuchar «Markai» es local (nada sale del equipo), pero deja el micrófono abierto: solo si lo pidió ella
        if leyo_de_fuera and not (_PIDE_PALABRA.search(t) or _pide_palabra_rapido(tarea)):
            return BLOQUEADO, "quiere dejar el micrófono escuchando, que tú no pediste, después de leer contenido de fuera"
        return LIBRE, ""
    if herramienta in ("markai_parar", "markai_configurar", "markai_probar", "markai_modelo", "markai_palabra_no",
                       "markai_protector", "markai_tamano"):
        return LIBRE, ""   # el tamaño de todo y elegir el protector de pantalla (JC 22/11), parar, enseñar lo que falta, probar el micrófono o decir qué IA usa no cambian nada
    return CON_VOZ, "cambia algo"


# ── La terminal con permiso (JC 27/11) ──
def _terminal(args, trabajo):
    """Normal: un «sí» (hablado o botón). Delicada: su código. Prohibida o mal hecha: no, nunca. Siempre pregunta:
    ninguna orden de terminal se ejecuta sola, venga de donde venga (tras leer algo de fuera, además se marca)."""
    import terminal
    como_root = str(args.get("como_root", "")).strip().lower() in ("true", "1", "si", "sí", "yes")
    c = terminal.clasificar(args.get("orden", ""), como_root, trabajo)
    if c.nivel in (terminal.PROHIBIDO, terminal.MAL):
        return BLOQUEADO, c.motivo
    if c.nivel == terminal.DELICADO:
        return CON_CODIGO, "; ".join(c.avisos)
    return CON_VOZ, ""
