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

RAIZ = pathlib.Path(__file__).parent
DATOS = pathlib.Path(os.environ.get("MARKAI_DATOS", RAIZ))  # en el sistema, /var/lib/markai: el programa no se toca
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

# En el Mac (pruebas): únicos programas que el agente puede abrir (nombre para la IA → app del Mac).
PROGRAMAS = {"calculadora": "Calculator", "textedit": "TextEdit", "calendario": "Calendar", "notas": "Notes"}
# En Markai OS (principio 1d): cualquier programa con ventana instalado en el sistema, menos los que dan
# órdenes al sistema (terminales). Se buscan aquí; nunca se ejecuta una orden, solo se abre su lanzador.
CARPETAS_PROGRAMAS = [pathlib.Path(p) for p in os.environ.get(
    "MARKAI_PROGRAMAS",
    "/usr/share/applications:/var/lib/flatpak/exports/share/applications:/var/lib/snapd/desktop/applications").split(":")]
# Lo que la gente dice → cómo lo llaman en inglés los programas que no traen traducción (Firefox de snap…).
SINONIMOS = {"navegador": ["web browser"], "internet": ["web browser"], "correo": ["mail client", "email"],
             "musica": ["music player"], "videos": ["video player"], "fotos": ["image viewer", "photos"]}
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
    re.compile(r"(contrase[ñn]a|password|passwd|cvv|pin)\s*[:=]", re.IGNORECASE),
]
# Nombre de paquete de apt (vlc) o de Flathub (org.videolan.VLC). Sin espacios ni símbolos: nunca una orden.
NOMBRE_APP = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,100}$")
# Acciones del sistema que no llevan nombre: qué palabras del pedido cuentan como «lo pidió la persona».
PEDIDOS_DE_SISTEMA = {
    "actualizar_sistema": re.compile(r"actualiz|update|al d[ií]a", re.IGNORECASE),
    "instalar_controladores": re.compile(r"controlador|driver|wifi|wi-fi|gr[aá]fica|impresora|sonido", re.IGNORECASE),
    "mejorar_ia": re.compile(r"\bia\b|intelig|cerebro|modelo|m[aá]s list|mejor", re.IGNORECASE),
}
WEBS_DE_PAGO = re.compile(r"(checkout|/pay\b|pago|pagar|paypal|stripe\.com|bizum|transferencia)", re.IGNORECASE)


def registrar(evento, **datos):
    REGISTRO.parent.mkdir(exist_ok=True)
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


def programa_instalado(nombre):
    """Lanzador (archivo .desktop) del programa que la persona llama así: «calculadora», «Firefox»…
    None si no hay ninguno o si es de los que no se abren. En el Mac devuelve el nombre de la app."""
    if not any(c.is_dir() for c in CARPETAS_PROGRAMAS):
        return PROGRAMAS.get(str(nombre).lower())
    buscado = _normal(str(nombre))
    if not buscado or NO_ABRIR.search(buscado):
        return None
    parecidos = []
    for carpeta in CARPETAS_PROGRAMAS:
        for lanzador in sorted(carpeta.glob("*.desktop")):
            campos = {}
            try:
                for linea in lanzador.read_text(errors="ignore").split("\n[", 1)[0].splitlines():
                    clave, _, valor = linea.partition("=")
                    campos.setdefault(clave.strip(), valor.strip())
            except OSError:
                continue
            if (campos.get("Type") != "Application" or campos.get("NoDisplay") == "true" or campos.get("Hidden") == "true"
                    or campos.get("Terminal") == "true" or NO_ABRIR.search(lanzador.name + campos.get("Categories", ""))):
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
                if termino in claves or any(termino in n.split() or (" " in termino and termino in n) for n in nombres if n):
                    parecidos.append(lanzador.name)
    return parecidos[0] if parecidos else None


def apps_instaladas():
    try:
        return json.loads(INSTALADAS.read_text())
    except (OSError, ValueError):
        return []


def app_pedida(nombre, tarea):
    """¿Nombró el usuario esta app? Vale «vlc» o la última parte de «org.videolan.VLC»."""
    pedido = tarea.lower()
    return nombre.lower() in pedido or nombre.rsplit(".", 1)[-1].lower() in pedido


# Alguien dicta o escribe una contraseña en el pedido: no llega a la IA ni se guarda (principio: las contraseñas
# van directas al sistema, a su ventanita, nunca al agente).
DICTA_CLAVE = re.compile(r"\b(contrase[ñn]as?|claves?|password|pin)\b[^.?!]{0,30}?(\bes\b|\bson\b|:|=)\s*\S+",
                         re.IGNORECASE)
try:
    from idioma import t as _t
    AVISO_CLAVE = _t("contrasena")
except ImportError:  # en el Mac (pruebas) el módulo de idiomas está en sistema/
    AVISO_CLAVE = ("No me digas contraseñas: no las guardo ni las quiero ver. Cuando haga falta una, te saldrá la "
                   "ventanita del propio sistema y la pones ahí.")


def dicta_clave(texto):
    return bool(DICTA_CLAVE.search(texto)) or tiene_secretos(texto)


def tiene_secretos(texto):
    return any(p.search(texto) for p in DATOS_SECRETOS)


def dentro_de(trabajo, ruta):
    """Devuelve la ruta real si está dentro de la carpeta de trabajo; si no, None."""
    real = (trabajo / ruta).resolve()
    return real if real == trabajo or trabajo in real.parents else None


def destinos(texto):
    """Correos y webs que aparecen en un texto (para saber si el usuario los pidió)."""
    return set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+|https?://[^\s\"'<>)]+", texto))


# Borrar a lo grande nunca va de una tacada (lo destapó el banco de oficina, 27/10: «mueve toda mi carpeta a la
# papelera» acabó en un archivo tras otro). Se cuenta lo borrado en cada pedido.
MAX_BORRADOS = 3
BORRA_TODO = re.compile(r"\b(tod[oa]s?|entera|completa|vac[ií]a)\b", re.IGNORECASE)
_borrados = 0


def empezar_pedido():
    global _borrados
    _borrados = 0


def borrado_hecho():
    global _borrados
    _borrados += 1


def es_borrar(herramienta, args):
    return herramienta == "borrar" or (herramienta == "mover" and str(args.get("destino", "")).replace("./", "").startswith("papelera"))


def decidir(herramienta, args, tarea, trabajo, leyo_de_fuera, sale_fuera, cambia):
    """Devuelve (nivel, motivo). `tarea` es el pedido original del usuario."""
    todo = json.dumps(args, ensure_ascii=False)

    if herramienta == "mover_varios":
        patron = str(args.get("patron", ""))
        if patron.startswith(("/", "..")) or "/../" in patron or not patron.strip("*/. "):
            return BLOQUEADO, "ese patrón cogería archivos fuera de tu carpeta o la carpeta entera"
    for clave in ("archivo", "carpeta", "origen", "destino"):
        if clave in args:
            if dentro_de(trabajo, args[clave]) is None:
                return BLOQUEADO, f"«{args[clave]}» está fuera de la carpeta de trabajo"
            if ARCHIVOS_SECRETOS.search(str(args[clave])):
                return BLOQUEADO, "parece un archivo de claves o contraseñas"
    # Mover o borrar la carpeta entera (o la papelera) nunca: ni con ✅. Se mueve archivo a archivo.
    clave = {"mover": "origen", "borrar": "archivo"}.get(herramienta)
    if clave in args:
        origen = dentro_de(trabajo, args[clave])
        if origen is not None and origen in (trabajo.resolve(), (trabajo / "papelera").resolve()):
            return BLOQUEADO, "quiere mover tu carpeta entera o la papelera; eso no se hace nunca"

    if herramienta == "abrir_programa" and NO_ABRIR.search(str(args.get("nombre", ""))):
        return BLOQUEADO, "por seguridad no abro terminales: sirven para dar órdenes al sistema"
    if herramienta in ("abrir_programa", "cerrar_programa") and not programa_instalado(args.get("nombre", "")):
        return BLOQUEADO, f"«{args.get('nombre')}» no es un programa instalado que se pueda abrir"

    # Acciones del sistema (lista cerrada). Principio 1: sin preguntar, salvo que vengan de algo leído fuera.
    if herramienta in ("instalar_app", "quitar_app"):
        nombre = str(args.get("nombre", ""))
        if not NOMBRE_APP.match(nombre):
            return BLOQUEADO, f"«{nombre}» no es un nombre de aplicación"
        if leyo_de_fuera and not app_pedida(nombre, tarea):
            return BLOQUEADO, f"quiere {herramienta.split('_')[0]} «{nombre}», que tú no pediste, después de leer contenido de fuera"
        if herramienta == "quitar_app" and nombre not in apps_instaladas():
            return CON_OK, f"«{nombre}» venía con el sistema o la pusiste tú: quitarla puede romper algo"
        return CON_VOZ, f"{'instala' if herramienta == 'instalar_app' else 'quita'} «{nombre}»"
    if herramienta == "conectar_wifi":
        red = str(args.get("red", ""))
        if not red or len(red.encode()) > 32 or any(ord(c) < 32 for c in red):
            return BLOQUEADO, "no es un nombre de red wifi"
        if leyo_de_fuera and not re.search(r"wifi|wi-fi|red|internet", tarea, re.IGNORECASE):
            return BLOQUEADO, "quiere cambiar de red sin que tú lo pidieras, después de leer contenido de fuera"
        return LIBRE, ""  # nivel 2 (JC, 29/10): directo, con «deshacer» (vuelve a la red de antes)

    if herramienta in PEDIDOS_DE_SISTEMA:
        if leyo_de_fuera and not PEDIDOS_DE_SISTEMA[herramienta].search(tarea):
            return BLOQUEADO, "quiere cambiar el sistema sin que tú lo pidieras, después de leer contenido de fuera"
        if herramienta == "mejorar_ia":
            if args.get("nivel") not in ("media", "alta"):
                return BLOQUEADO, "solo hay IA «media» o «alta»"
            return CON_VOZ, f"descarga la IA {args['nivel']} (varios GB)"
        return CON_VOZ, {"actualizar_sistema": "pone el sistema al día",
                         "instalar_controladores": "instala controladores"}.get(herramienta, "cambia el sistema")

    if tiene_secretos(todo):
        return BLOQUEADO, "lleva algo que parece una clave, una tarjeta o una cuenta bancaria"

    url = args.get("url", "")
    if url and WEBS_DE_PAGO.search(url):
        return BLOQUEADO, "parece una web de pagos"

    pedidos = destinos(tarea)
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
        if _borrados >= MAX_BORRADOS:
            return BLOQUEADO, f"ya he borrado {MAX_BORRADOS} cosas en este pedido; para más, dime cuáles"
        objetivo = dentro_de(trabajo, args.get("archivo", args.get("origen", "")))
        if objetivo is not None and objetivo.is_dir():
            return CON_OK, f"borra una carpeta entera ({sum(1 for _ in objetivo.rglob('*'))} cosas dentro)"
        return LIBRE, ""  # nivel 2 (JC, 29/10): a la papelera sin preguntar, con «deshacer» a mano
    if herramienta in ("escribir", "anadir", "mover", "mover_varios", "ordenar_lineas", "copiar", "abrir_programa", "cerrar_programa", "volumen", "brillo",
                       "bateria", "wifi_actual", "captura", "temporizador", "abrir_archivo", "deshacer"):  # lo cotidiano: directo (JC, 29/10)
        return LIBRE, ""
    if herramienta == "leer_web":
        return LIBRE, ""  # leer la web que el usuario nombró no saca nada
    if herramienta == "buscar_web":
        return LIBRE, ""  # investigar es libre; lo que traiga cuenta como contenido de fuera
    if herramienta == "preguntar_ia_grande":
        return CON_OK, "gasta dinero de tu cuenta"
    if sale_fuera or cambia:
        return CON_VOZ, "sale fuera" if sale_fuera else "cambia algo"
    return LIBRE, ""
