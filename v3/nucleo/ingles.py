# SPDX-License-Identifier: GPL-3.0-or-later
"""ingles · el camino rápido también en inglés (rama idioma-en, JC 14/12 vía Taller: DistroWatch).

Las ~930 reglas del camino rápido están en español y llevan meses de pruebas. En vez de copiarlas, en inglés:
  1. `a_espanol(texto)`: las órdenes más usadas («turn on dark mode», «set a timer for 5 minutes»…) se pasan a la frase
     española que ya entienden las reglas («pon el tema oscuro»). Lo demás sigue igual: va a la IA, que contesta en
     inglés. Los frenos miran lo mismo que en español (la orden que sale es la misma).
  2. `a_ingles(texto)`: las respuestas fijas de las acciones («Listo, tema oscuro.», «Volumen al 40 %.») se dicen en
     inglés. Lo que no esté en la tabla sale tal cual y queda apuntado en el registro para traducirlo después.
Solo se usa con el idioma en inglés (idioma.CODIGO == "en"); en español no se llama nunca.
"""
import logging
import re

registro = logging.getLogger("markai.ingles")

_N = r"(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|forty-five|sixty)"
_NUMEROS = {"a": "1", "an": "1", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
            "seven": "7", "eight": "8", "nine": "9", "ten": "10", "fifteen": "15", "twenty": "20", "thirty": "30",
            "forty": "40", "forty-five": "45", "sixty": "60"}
_UNIDADES = {"second": "segundos", "seconds": "segundos", "minute": "minutos", "minutes": "minutos", "min": "minutos",
             "mins": "minutos", "hour": "horas", "hours": "horas"}
_UNIDAD = r"(seconds?|minutes?|mins?|hours?)"


def _n(x):
    return _NUMEROS.get(x.lower(), x)


def _dur(n, unidad):
    n = _n(n)
    nombre = _UNIDADES[unidad.lower()]
    if n == "1":
        nombre = {"segundos": "segundo", "minutos": "minuto", "horas": "hora"}[nombre]
    return f"{n} {nombre}"


def _hora(h, m=None, ampm=None):
    """«7», «7:30», «7 pm» → «las 7», «las 7:30», «las 19»."""
    h = int(_n(h))
    if ampm and ampm.lower().startswith("p") and h < 12:
        h += 12
    if ampm and ampm.lower().startswith("a") and h == 12:
        h = 0
    return f"las {h}:{m}" if m else f"las {h}"


_HORA = r"(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?"
_POR_FAVOR = r"(?:please\s+|can you\s+|could you\s+|would you\s+)?"
_FIN = r"(?:\s+please)?[\s.!?]*$"

# (inglés, español). El español es una frase que el camino rápido ya entiende (prueba_ingles lo comprueba).
ORDENES = [
    (r"(?:turn on|switch to|use|set|put on|enable|activate)\s+(?:the\s+)?dark\s*(?:mode|theme)", lambda m: "pon el tema oscuro"),
    (r"(?:make it|go)\s+dark", lambda m: "pon el tema oscuro"),
    (r"(?:turn on|switch to|use|set|put on|enable|activate)\s+(?:the\s+)?light\s*(?:mode|theme)", lambda m: "pon el tema claro"),
    (r"(?:turn off|disable)\s+(?:the\s+)?dark\s*(?:mode|theme)", lambda m: "pon el tema claro"),
    (r"(?:turn|crank)\s+(?:the\s+)?(?:volume|sound)\s+up|(?:turn\s+it\s+up|louder|volume up|raise the volume)",
     lambda m: "sube el volumen"),
    (r"(?:turn\s+(?:the\s+)?(?:volume|sound)\s+down|turn\s+it\s+down|quieter|volume down|lower the volume)",
     lambda m: "baja el volumen"),
    (r"(?:mute|mute (?:the )?(?:sound|volume|audio)|silence (?:the )?sound)", lambda m: "silencia el sonido"),
    (r"(?:unmute|unmute (?:the )?(?:sound|volume|audio)|turn (?:the )?sound (?:back )?on)", lambda m: "activa el sonido"),
    (r"(?:set|put)\s+(?:the\s+)?volume\s+(?:to|at)\s+(\d{1,3})\s*(?:%|percent)?", lambda m: f"pon el volumen al {m[1]}"),
    (r"(?:turn\s+(?:the\s+)?brightness\s+up|brighter|increase (?:the )?brightness|raise (?:the )?brightness)",
     lambda m: "sube el brillo"),
    (r"(?:turn\s+(?:the\s+)?brightness\s+down|dimmer|dim the screen|decrease (?:the )?brightness|lower (?:the )?brightness)",
     lambda m: "baja el brillo"),
    (r"(?:open|launch|start)\s+(?:the\s+)?calculator", lambda m: "abre la calculadora"),
    (r"(?:open|launch|start)\s+(?:the\s+)?(?:files|file manager|my files)", lambda m: "abre el gestor de archivos"),
    (r"(?:open|show)\s+(?:my\s+)?documents(?:\s+folder)?", lambda m: "abre mis documentos"),
    (r"(?:open|show)\s+(?:my\s+)?downloads(?:\s+folder)?", lambda m: "abre mis descargas"),
    (r"(?:open|show)\s+(?:my\s+)?(?:pictures|photos)(?:\s+folder)?", lambda m: "abre mis imágenes"),
    (r"(?:open|launch|start)\s+(?:the\s+)?(?:browser|internet|web browser)", lambda m: "abre el navegador"),
    (r"(?:open|go to)\s+youtube", lambda m: "abre youtube"),
    (r"(?:close|quit)\s+(?:the\s+)?(.+?)", lambda m: f"cierra {m[1]}"),
    (r"(?:uninstall|remove)\s+(?:the\s+)?(?:app\s+|program\s+)?(.+?)", lambda m: f"desinstala {m[1]}"),
    (r"(?:install|get me|download and install)\s+(?:the\s+)?(?:app\s+|program\s+)?(.+?)", lambda m: f"instala {m[1]}"),
    (r"(?:open|launch|start|run)\s+(?:the\s+)?(?:app\s+)?(.+?)", lambda m: f"abre {m[1]}"),
    (r"(?:set|start|put)\s+(?:a\s+)?timer\s+(?:for\s+)?" + _N + r"\s+" + _UNIDAD,
     lambda m: f"pon un temporizador de {_dur(m[1], m[2])}"),
    (_N + r"[\s-]+" + _UNIDAD + r"\s+timer", lambda m: f"pon un temporizador de {_dur(m[1], m[2])}"),
    (r"(?:set|put)\s+(?:an\s+)?alarm\s+(?:for|at)\s+" + _HORA, lambda m: f"pon una alarma a {_hora(m[1], m[2], m[3])}"),
    (r"wake me up at\s+" + _HORA, lambda m: f"pon una alarma a {_hora(m[1], m[2], m[3])}"),
    (r"remind me (?:to\s+)?(.+?)\s+in\s+" + _N + r"\s+" + _UNIDAD,
     lambda m: f"recuérdame {m[1]} en {_dur(m[2], m[3])}"),
    (r"remind me in\s+" + _N + r"\s+" + _UNIDAD + r"\s+(?:to\s+)?(.+?)",
     lambda m: f"recuérdame {m[3]} en {_dur(m[1], m[2])}"),
    (r"remind me (?:to\s+)?(.+?)\s+at\s+" + _HORA, lambda m: f"recuérdame a {_hora(m[2], m[3], m[4])} {m[1]}"),
    (r"remind me at\s+" + _HORA + r"\s+(?:to\s+)?(.+?)", lambda m: f"recuérdame a {_hora(m[1], m[2], m[3])} {m[4]}"),
    (r"(?:add|put)\s+(.+?)\s+(?:to|on)\s+(?:my|the)\s+(?:shopping|grocery)\s+list",
     lambda m: f"agrega {m[1]} a la lista del mercado"),
    (r"(?:add|put)\s+(.+?)\s+(?:to|on)\s+(?:my|the)\s+list", lambda m: f"agrega {m[1]} a la lista"),
    (r"(?:what'?s|what is)\s+on\s+(?:my|the)\s+(?:shopping|grocery)\s+list|(?:show|read)(?: me)? (?:my|the) "
     r"(?:shopping|grocery) list", lambda m: "qué hay en la lista del mercado"),
    (r"(?:what time is it|what'?s the time|tell me the time)", lambda m: "qué hora es"),
    (r"(?:what day is (?:it|today)|what'?s (?:the date|today'?s date)|what is today'?s date)", lambda m: "qué día es hoy"),
    (r"(?:what'?s|what is|how'?s|how is)\s+the\s+weather(?:\s+like)?\s+in\s+(.+?)", lambda m: f"cómo está el clima en {m[1]}"),
    (r"(?:take|grab)\s+a\s+screenshot", lambda m: "haz una captura de pantalla"),
    (r"lock\s+(?:the\s+)?(?:screen|computer)", lambda m: "bloquea la pantalla"),
    (r"(?:turn|switch)\s+off\s+(?:the\s+)?wi-?fi|(?:turn|switch)\s+(?:the\s+)?wi-?fi\s+off", lambda m: "apaga el wifi"),
    (r"(?:turn|switch)\s+on\s+(?:the\s+)?wi-?fi|(?:turn|switch)\s+(?:the\s+)?wi-?fi\s+on", lambda m: "prende el wifi"),
    (r"(?:turn|switch)\s+on\s+(?:the\s+)?bluetooth|(?:turn|switch)\s+(?:the\s+)?bluetooth\s+on", lambda m: "prende el bluetooth"),
    (r"(?:turn|switch)\s+off\s+(?:the\s+)?bluetooth|(?:turn|switch)\s+(?:the\s+)?bluetooth\s+off", lambda m: "apaga el bluetooth"),
    (r"(?:shut down|turn off|power off)\s+(?:the\s+)?(?:computer|pc|laptop|system)", lambda m: "apaga el equipo"),
    (r"(?:restart|reboot)\s+(?:the\s+)?(?:computer|pc|laptop|system)", lambda m: "reinicia el equipo"),
    (r"(?:how much (?:disk )?space (?:do i have|is left)|how much storage (?:do i have|is left))", lambda m: "cuánto espacio me queda"),
    (r"empty\s+(?:the\s+)?(?:trash|recycle bin)", lambda m: "vacía la papelera"),
    (r"(?:undo(?: that)?|that'?s not what i meant)", lambda m: "deshaz eso"),
    (r"(?:stop|stop it|be quiet|enough|cancel|never mind)", lambda m: "para"),
    (r"(?:repeat(?: that)?|say (?:that|it) again)", lambda m: "repite"),
]
ORDENES = [(re.compile(r"^\s*(?:(?:hey|ok|okay)\s+)?(?:markai[\s,.:;!]*)?" + _POR_FAVOR + a + _FIN, re.I), b)
           for a, b in ORDENES]


def a_espanol(texto):
    """La frase en inglés → la española que ya entiende el camino rápido, o None si no es de las conocidas."""
    t = str(texto).strip()
    for regla, hacer in ORDENES:
        m = regla.match(t)
        if m:
            return hacer(m)
    return None


# ---------------------------------------------------------------- respuestas
_DIAS = {"lunes": "Monday", "martes": "Tuesday", "miércoles": "Wednesday", "jueves": "Thursday", "viernes": "Friday",
         "sábado": "Saturday", "domingo": "Sunday"}
_MESES = {"enero": "January", "febrero": "February", "marzo": "March", "abril": "April", "mayo": "May", "junio": "June",
          "julio": "July", "agosto": "August", "septiembre": "September", "octubre": "October",
          "noviembre": "November", "diciembre": "December"}


def _duracion_en(d):
    d = re.sub(r"\bsegundos?\b", lambda m: "seconds" if m[0].endswith("s") else "second", d)
    d = re.sub(r"\bminutos?\b", lambda m: "minutes" if m[0].endswith("s") else "minute", d)
    d = re.sub(r"\bhoras?\b", lambda m: "hours" if m[0].endswith("s") else "hour", d)
    return d.replace(" y ", " and ")


def _dia_en(d):
    d = d.strip()
    d = re.sub(r"\bcada (\w+)", lambda m: "every " + {"día": "day", "mañana": "morning", "tarde": "afternoon", "noche": "night"}.get(
        m[1], _DIAS.get(m[1], m[1])), d)
    d = re.sub(r"\ba las (\d{1,2}(?::\d{2})?)", r"at \1", d)
    d = {"hoy": "today", "mañana": "tomorrow", "pasado mañana": "the day after tomorrow"}.get(d, d)
    for es, en in {**_DIAS, **_MESES}.items():
        d = re.sub(rf"\b{es}\b", en, d)
    return re.sub(r"\bel (\w+) (\d{1,2}) de (\w+)", r"\1, \3 \2", d)


_TEMA = {"oscuro": "dark", "claro": "light"}
_CIELO = {"despejado": "clear", "casi despejado": "mostly clear", "parcialmente nublado": "partly cloudy",
          "nublado": "cloudy", "con niebla": "foggy", "con llovizna suave": "with light drizzle",
          "con llovizna": "with drizzle", "con llovizna fuerte": "with heavy drizzle",
          "con llovizna helada": "with freezing drizzle", "con lluvia suave": "with light rain",
          "con lluvia": "with rain", "con lluvia fuerte": "with heavy rain", "con lluvia helada": "with freezing rain",
          "con nieve suave": "with light snow", "con nieve": "with snow", "con nieve fuerte": "with heavy snow",
          "con granizo fino": "with fine hail", "con chubascos suaves": "with light showers",
          "con chubascos": "with showers", "con chubascos fuertes": "with heavy showers",
          "con tormenta": "with a thunderstorm", "con tormenta y granizo": "with a thunderstorm and hail"}
_APPS = {"calculadora": "calculator", "navegador": "browser", "gestor de archivos": "file manager",
         "terminal": "terminal", "configuración": "settings", "papelera": "trash", "reloj": "clock",
         "editor de texto": "text editor", "reproductor de música": "music player", "calendario": "calendar"}


def _app(x):
    """«la calculadora» → «the calculator» (nombre genérico); el nombre de un programa se deja tal cual."""
    x = x.strip()
    m = re.match(r"^(?:la|el|las|los)\s+(.+)$", x, re.I)
    base = (m[1] if m else x).strip()
    en = _APPS.get(base.lower())
    return f"the {en}" if en else x


def _lista(x):
    return re.sub(r"\s+y\s+", " and ", x)


def _cosas(n):
    return "item" if str(n) == "1" else "items"


def _s(n, uno, varios):
    return uno if str(n) == "1" else varios


def _cielo(c):
    return _CIELO.get(c.strip(), c.strip())


def _g(x):
    return x.replace("°C", "°C")


_NUEVAS = [
    # abrir / cerrar programas
    (r"No encuentro ningún programa que se llame «(.+)»\.", lambda m: f"I can't find any app called “{m[1]}”."),
    (r"Le pedí al sistema que abra (.+); está tardando en aparecer\.",
     lambda m: f"I asked the system to open {m[1]}; it's taking a while to appear."),
    (r"No he podido abrir YouTube\.", lambda m: "I couldn't open YouTube."),
    (r"No he podido abrir la papelera\.", lambda m: "I couldn't open the trash."),
    (r"No he podido abrir los fondos\. Clic derecho en el escritorio → «Configurar escritorio y fondo»\.",
     lambda m: "I couldn't open the wallpapers. Right-click the desktop → “Configure Desktop and Wallpaper”."),
    (r"No he podido abrir el navegador\.", lambda m: "I couldn't open the browser."),
    (r"No he podido abrir (.+)\.", lambda m: f"I couldn't open {_app(m[1])}."),
    (r"No veo abierta la ventana de (.+)\.", lambda m: f"I don't see a window of {_app(m[1])} open."),
    (r"Le pedí a (.+) que se cierre, pero sigue abierto: quizá te está preguntando algo en su ventana\.",
     lambda m: f"I asked {_app(m[1])} to close, but it's still open: maybe it's asking you something in its window."),
    (r"No sé cerrar (.+) desde aquí; ciérralo con la ✕ de su ventana\.",
     lambda m: f"I don't know how to close {_app(m[1])} from here; close it with the ✕ on its window."),
    (r"No veo programas abiertos\.", lambda m: "I don't see any open apps."),
    (r"Tienes abiertos: (.+)\.", lambda m: f"You have these open: {m[1]}."),
    (r"Listo, cerré el navegador \(y la página con él\)\.", lambda m: "Done, I closed the browser (and the page with it)."),
    (r"Ahí tienes (.+)\.", lambda m: f"Here is {_app(m[1])}."),
    (r"No he encontrado nada con ese nombre\.", lambda m: "I didn't find anything with that name."),
    (r"No encuentro «(.+)»\.", lambda m: f"I can't find “{m[1]}”."),
    (r"«(.+)» es un programa, no un documento: por seguridad no lo abro yo\.",
     lambda m: f"“{m[1]}” is a program, not a document: for safety I don't open it myself."),
    (r"Abierto (.+)\.", lambda m: f"Opened {_app(m[1])}."),
    # papelera y archivos
    (r"Te abrí la papelera\.", lambda m: "I opened the trash."),
    (r"Está vacía\.", lambda m: "It's empty."),
    (r"Tiene (\d+) cosas?\.", lambda m: f"It has {m[1]} {_cosas(m[1])}."),
    (r"La papelera ya está vacía\.", lambda m: "The trash is already empty."),
    (r"Papelera vacía: borré para siempre (\d+) cosas?\.",
     lambda m: f"Trash emptied: I permanently deleted {m[1]} {_cosas(m[1])}."),
    (r"Borré (\d+) de (\d+) cosas de la papelera; (\d+) no se dejaron borrar\.",
     lambda m: f"I deleted {m[1]} of {m[2]} items from the trash; {m[3]} couldn't be deleted."),
    (r"Listo: pasé (\d+) archivos? de (.+) a la papelera\. Puedes recuperarlos?\.",
     lambda m: f"Done: I moved {m[1]} {_s(m[1], 'file', 'files')} from {m[2]} to the trash. You can get "
               f"{_s(m[1], 'it', 'them')} back."),
    (r"No pude mandar nada de (.+) a la papelera\.", lambda m: f"I couldn't send anything from {m[1]} to the trash."),
    (r"No encuentro (?:.+)?«(.+)» en tu carpeta personal\.(?: En (tu carpeta personal|«.+») hay: (.+)\.)?(?: (.+))?",
     lambda m: f"I can't find “{m[1]}” in your personal folder."
     + (f" In {'your personal folder' if m[2].startswith('tu') else m[2].replace('«', '“').replace('»', '”')} there are: {m[3]}." if m[3] else "")
     + (f" {m[4]}" if m[4] else "")),
    (r"No puedo mirar dentro de «(.+)»\.", lambda m: f"I can't look inside “{m[1]}”."),
    (r"No puedo mirar «(.+)»\.", lambda m: f"I can't look at “{m[1]}”."),
    (r"No he mandado nada a la papelera\.", lambda m: "I haven't sent anything to the trash."),
    (r"No se ha movido nada\.", lambda m: "Nothing was moved."),
    (r"No se ha copiado nada\.", lambda m: "Nothing was copied."),
    (r"No he enviado nada\.", lambda m: "I haven't sent anything."),
    (r"No he encontrado nada con «(.+)» en (.+?)(?: \(.*)?\.", lambda m: f"I didn't find anything with “{m[1]}” in {m[2]}."),
    (r"No he encontrado nada en internet con «(.+)»\. Prueba con otras palabras\.",
     lambda m: f"I didn't find anything on the internet for “{m[1]}”. Try other words."),
    # disco, memoria, batería
    (r"Te quedan (\d+) GB libres en el disco\.", lambda m: f"You have {m[1]} GB free on the disk."),
    (r"Hay ([\d.,]+) GB de memoria libre\.", lambda m: f"There are {m[1]} GB of free memory."),
    (r"Te queda el (\d+) % de batería( y se está cargando|, cargada del todo)?\.",
     lambda m: f"You have {m[1]}% battery left" + {" y se está cargando": " and it's charging",
                                                   ", cargada del todo": ", fully charged"}.get(m[2] or "", "") + "."),
    (r"Este equipo no tiene batería: va enchufado\.", lambda m: "This computer has no battery: it's plugged in."),
    (r"No puedo mirar la memoria en este equipo\.", lambda m: "I can't check the memory on this computer."),
    # volumen / sonido / pantalla / sistema
    (r"Dime si lo subo, lo bajo o a cuánto lo pongo\.", lambda m: "Tell me whether to turn it up, down, or to what level."),
    (r"Lo pongo a dormir\. Toca una tecla para volver\.", lambda m: "Putting it to sleep. Press a key to wake it."),
    (r"Apagando el equipo\. Hasta luego\.", lambda m: "Shutting down. See you later."),
    (r"Reiniciando el equipo\. Vuelvo enseguida\.", lambda m: "Restarting. I'll be right back."),
    (r"No he podido bloquear la pantalla\.", lambda m: "I couldn't lock the screen."),
    (r"Listo, la pantalla vuelve a su tamaño\.", lambda m: "Done, the screen is back to its normal size."),
    (r"No he podido quitar el zoom\..*", lambda m: "I couldn't remove the zoom. Try the Windows key and the minus key."),
    (r"No he podido hacer la captura\.", lambda m: "I couldn't take the screenshot."),
    (r"Esta pantalla no deja cambiar el brillo desde el equipo\..*",
     lambda m: "This screen doesn't let the computer change its brightness. Use the monitor's buttons (or, on a laptop, the sun keys)."),
    (r"No he podido cambiar el brillo desde aquí\..*",
     lambda m: "I couldn't change the brightness from here. Try the keyboard's brightness keys (Fn and the sun keys)."),
    (r"Te abro los fondos: elige el que quieras\.", lambda m: "Opening the wallpapers: pick the one you like."),
    (r"No he podido ponerla de fondo\..*",
     lambda m: "I couldn't set it as the wallpaper. Try right-clicking the image → “Set as Desktop Background”."),
    (r"«(.+)» no es una imagen: el fondo tiene que ser una foto o imagen\.",
     lambda m: f"“{m[1]}” is not an image: the wallpaper has to be a photo or picture."),
    (r"Listo, «(.+)» de fondo de escritorio\.", lambda m: f"Done, “{m[1]}” is now your wallpaper."),
    # temporizadores
    (r"Dime cuánto tiempo: por ejemplo, 5 minutos\.", lambda m: "Tell me how long: for example, 5 minutes."),
    (r"No he podido poner el temporizador\.", lambda m: "I couldn't set the timer."),
    (r"No tienes ningún temporizador puesto\.", lambda m: "You don't have any timer set."),
    (r"Faltan (.+) \(el temporizador de (.+)\)\.", lambda m: f"{m[1]} left (the {m[2]} timer)."),
    (r"Tienes (\d+) temporizadores: (.+)\.", lambda m: f"You have {m[1]} timers: "
     + re.sub(r"el de (.+?), faltan (.+?)(?=; |$)", r"the \1 one, \2 left", m[2]) + "."),
    (r"Tienes varios: (.+)\. ¿Cuál quito\? \(o dime «todos»\)\.",
     lambda m: "You have several: " + re.sub(r"el de (.+?)(?=; |$)", r"the \1 one", m[1]) + ". Which one do I remove? (or say “all”)."),
    (r"Quitados los (\d+) temporizadores\.", lambda m: f"Removed all {m[1]} timers."),
    (r"Quitado el temporizador de (.+)\. Si fue sin querer, dime «deshaz»\.",
     lambda m: f"Removed the {m[1]} timer. If that was a mistake, say “undo”."),
    # recordatorios, alarmas, agenda
    (r"Dime cuándo: por ejemplo, «mañana a las 9»\.", lambda m: "Tell me when: for example, “tomorrow at 9”."),
    (r"Dime qué te recuerdo y para cuándo \(más tarde que ahora\)\.",
     lambda m: "Tell me what to remind you of and when (later than now)."),
    (r"Dime qué te recuerdo\.", lambda m: "Tell me what to remind you of."),
    (r"Dime a qué hora: por ejemplo, «cada mañana a las 8»\.", lambda m: "Tell me what time: for example, “every morning at 8”."),
    (r"No he podido poner el recordatorio\.", lambda m: "I couldn't set the reminder."),
    (r"No tienes recordatorios (?:pendientes|puestos)\.", lambda m: "You have no reminders set."),
    (r"Ese aviso no es de Markai\.", lambda m: "That alert isn't from Markai."),
    (r"Quitado: ya no te doy el resumen de la mañana\.", lambda m: "Removed: I won't give you the morning summary anymore."),
    (r"Listo: cada día a las (\S+) te doy un resumen corto.*",
     lambda m: f"Done: every day at {m[1]} I'll give you a short summary of your agenda, new mail, reminders and lists."),
    (r"No encuentro ese recordatorio\. Tienes: (.+)\.", lambda m: f"I can't find that reminder. You have: {m[1]}."),
    (r"Tengo varios parecidos: (.+)\. Dime cuál quito\.", lambda m: f"I have several similar ones: {m[1]}. Tell me which to remove."),
    (r"Quitado: «(.+)» \((.+)\)\. Si fue sin querer, dime «deshaz»\.",
     lambda m: f"Removed: “{m[1]}” ({_dia_en(m[2])}). If that was a mistake, say “undo”."),
    (r"No tienes pendientes\.", lambda m: "You have nothing pending."),
    (r"No tienes citas en la agenda\.", lambda m: "You have no appointments in your calendar."),
    (r"No tienes nada en la agenda (.+)\.", lambda m: f"You have nothing in your calendar {_dia_en(m[1])}."),
    (r"Apuntado como pendiente(.*): (.+)\. Te lo recuerdo cada mañana hasta que me digas que ya está\.",
     lambda m: f"Noted as pending{_dia_en(m[1]) if m[1] else ''}: {m[2]}. I'll remind you every morning until you tell me it's done."),
    # listas
    (r"Agregado a la lista (.+): (.+)\. Ahora tiene (\d+)\.",
     lambda m: f"Added to the {m[1]} list: {_lista(m[2])}. It now has {m[3]}."),
    (r"En la lista (.+) hay (\d+) cosas?\.", lambda m: f"The {m[1]} list has {m[2]} {_cosas(m[2])}."),
    (r"La lista (.+) está vacía\. Tienes: (.+)\.", lambda m: f"The {m[1]} list is empty. You have: {m[2]}."),
    (r"Tus listas: (.+)\.", lambda m: f"Your lists: {m[1]}."),
    (r"No tienes ninguna lista todavía\. Dime, por ejemplo, «agrega leche a la lista del mercado»\.",
     lambda m: "You don't have any list yet. Say, for example, “add milk to the shopping list”."),
    (r"Quité (.+) de (.+)\.", lambda m: f"Removed {_lista(m[1])} from {m[2]}."),
    (r"Ahora tiene (\d+)\.", lambda m: f"It now has {m[1]}."),
    (r"Ya está vacía\.", lambda m: "It's now empty."),
    (r"(.+) ya está vacía\.", lambda m: f"{m[1]} is already empty."),
    (r"Ya tienes una lista que se llama (.+)\. Dime otro nombre\.",
     lambda m: f"You already have a list called {m[1]}. Give me another name."),
    (r"No tengo (.+) en (.+)\.", lambda m: f"I don't have {_lista(m[1])} in {m[2]}."),
    # gastos
    (r"Este mes todavía no tienes nada anotado\..*",
     lambda m: "You haven't noted anything yet this month. Say, for example, “I spent 20 thousand on gas”."),
    (r"Tu saldo: (.+)\.", lambda m: f"Your balance: {m[1]}."),
    (r"No tienes cuentas guardadas de antes\.", lambda m: "You have no accounts saved from before."),
    # video / música / web
    (r"¿Qué te pongo\? Dime una canción, un artista o un vídeo\.", lambda m: "What should I play? Tell me a song, an artist or a video."),
    (r"Ahora no tengo internet, así que no puedo ponerte «(.+)»\. Revisa el wifi \(arriba a la derecha\) y pídemelo otra vez\.",
     lambda m: f"I don't have internet right now, so I can't play “{m[1]}”. Check the wifi (top right) and ask me again."),
    (r"Te pongo «(.+)» en YouTube\.", lambda m: f"Playing “{m[1]}” on YouTube."),
    (r"No encontré un vídeo exacto: te abro YouTube con «(.+)»\.",
     lambda m: f"I didn't find an exact video: opening YouTube with “{m[1]}”."),
    (r"Te abro (.+)\.", lambda m: f"Opening {m[1]}."),
    # clima
    (r"No encuentro la ciudad «(.+)»\. Dímela de otra forma, por ejemplo «Cali, Colombia»\.",
     lambda m: f"I can't find the city “{m[1]}”. Tell me another way, for example “Cali, Colombia”."),
    (r"No pude mirar el clima ahora \(el servicio del tiempo no contestó\)\. Prueba en un momento\.",
     lambda m: "I couldn't check the weather now (the weather service didn't answer). Try again in a moment."),
    (r"Mañana en (.+): entre (-?\d+) y (-?\d+ °C)(?:, ([^.]+))?\.(?: Probabilidad de lluvia: (\d+) %\.)?",
     lambda m: f"Tomorrow in {m[1]}: between {m[2]} and {m[3]}" + (f", {_cielo(m[4])}" if m[4] else "") + "."
     + (f" Chance of rain: {m[5]}%." if m[5] else "")),
    (r"En (.+?): (-?\d+ °C)(?:, ([^.(]+?))?(?: \(se siente como (-?\d+ °C)\))?\.(?: Hoy entre (-?\d+) y (-?\d+ °C)(?:; lluvia: (\d+) %)?\.)?",
     lambda m: f"In {m[1]}: {m[2]}" + (f", {_cielo(m[3])}" if m[3] else "")
     + (f" (feels like {m[4]})" if m[4] else "") + "."
     + (f" Today between {m[5]} and {m[6]}" + (f"; rain: {m[7]}%" if m[7] else "") + "." if m[5] else "")),
    # red, wifi, bluetooth
    (r"Estás conectado al wifi «(.+)»(, pero sin internet)?\.",
     lambda m: f"You're connected to the wifi “{m[1]}”" + (", but there's no internet" if m[2] else "") + "."),
    (r"Estás conectado por cable(, pero sin internet)?\.",
     lambda m: "You're connected by cable" + (", but there's no internet" if m[1] else "") + "."),
    (r"No estás conectado a ninguna red\.", lambda m: "You're not connected to any network."),
    (r"Wifi encendido\.", lambda m: "Wifi on."),
    (r"Wifi apagado\.", lambda m: "Wifi off."),
    (r"No he podido cambiar el wifi\.", lambda m: "I couldn't change the wifi."),
    (r"No veo redes wifi cerca\.", lambda m: "I don't see any wifi networks nearby."),
    (r"Redes que veo: (.+)\.", lambda m: f"Networks I can see: {m[1].replace(' %', '%')}."),
    (r"Bluetooth apagado\.", lambda m: "Bluetooth off."),
    (r"Este equipo no tiene bluetooth, o está apagado desde una tecla\.",
     lambda m: "This computer has no Bluetooth, or it's turned off with a key."),
    (r"Conectado: (.+)\.", lambda m: f"Connected: {m[1]}."),
    (r"Desconecté (.+)\.", lambda m: f"I disconnected {m[1]}."),
    (r"No pude desconectar (.+)\.", lambda m: f"I couldn't disconnect {m[1]}."),
    (r"(.+) ya está conectado\.", lambda m: f"{m[1]} is already connected."),
    (r"Encontré «(.+)», pero no se dejó conectar\..*",
     lambda m: f"I found “{m[1]}”, but it wouldn't connect. Put it in pairing mode again and ask me once more."),
    (r"No encuentro nada nuevo para conectar\..*",
     lambda m: "I can't find anything new to connect. Put your headphones or speaker in pairing mode (usually by holding the button) and ask again."),
    # impresora
    (r"Este equipo no tiene el sistema de impresión instalado\.", lambda m: "This computer doesn't have the printing system installed."),
    (r"No hay ninguna impresora puesta\. Dime «agrega la impresora»\.",
     lambda m: "No printer is set up. Say “add the printer”."),
    (r"Mandé una página de prueba a «(.+)»\.", lambda m: f"I sent a test page to “{m[1]}”."),
    (r"No pude mandar la página de prueba\.", lambda m: "I couldn't send the test page."),
    # carpetas compartidas
    (r"Ya no compartes «(.+)»\.", lambda m: f"You no longer share “{m[1]}”."),
    (r"«(.+)» no estaba compartida\.", lambda m: f"“{m[1]}” wasn't shared."),
    (r"No encuentro la carpeta «(.+)»\.", lambda m: f"I can't find the folder “{m[1]}”."),
    (r"No veo otros equipos en tu red \(algunos no se anuncian\)\.",
     lambda m: "I don't see other computers on your network (some don't announce themselves)."),
    # programas (instalar / quitar / actualizar)
    (r"Instalado: (.+?)\. Reinicia el equipo cuando puedas para que empiece a usarlo\.",
     lambda m: f"Installed: {_lista(m[1])}. Restart the computer when you can so it starts being used."),
    (r"Instalado (.+)\.", lambda m: f"Installed {m[1]}."),
    (r"(.+) ya estaba instalado\.", lambda m: f"{m[1]} was already installed."),
    (r"«(.+)» no está instalado\.", lambda m: f"“{m[1]}” isn't installed."),
    (r"Sistema al día: (\d+) actualizacion(?:es)? instaladas?\.(.*)",
     lambda m: f"System up to date: {m[1]} {_s(m[1], 'update', 'updates')} installed." + (f" {m[2].strip()}" if m[2].strip() else "")),
    (r"Listo, quité (.+) de tu cuenta\.", lambda m: f"Done, I removed {m[1]} from your account."),
    (r"Te recomiendo (.+)\. ¿Instalo alguno\?", lambda m: f"I recommend {_lista(m[1])}. Shall I install one?"),
    # permisos y frenos del brazo (verbos.TEXTOS)
    (r"La pantalla está bloqueada\. Desbloquéala y lo hago\.", lambda m: "The screen is locked. Unlock it and I'll do it."),
    (r"Solo lo hago con alguien delante del equipo\.", lambda m: "I only do that with someone in front of the computer."),
    (r"Para eso necesito antes tu «sí»\.", lambda m: "I need your “yes” for that first."),
    (r"No he entendido bien qué hay que hacer\.", lambda m: "I didn't quite understand what to do."),
    (r"Eso no lo puedo hacer\.", lambda m: "I can't do that."),
    (r"No ha salido bien\. Lo he dejado como estaba\.", lambda m: "That didn't work out. I left everything as it was."),
    (r"Estoy terminando otra cosa del sistema\. En cuanto acabe, lo hago\.",
     lambda m: "I'm finishing something else on the system. As soon as I'm done, I'll do it."),
    (r"La contraseña no se aceptó: no cambié nada\.", lambda m: "The password wasn't accepted: I changed nothing."),
    (r"Eso lo hace el administrador del equipo\.", lambda m: "The computer's administrator does that."),
    # pregunta de confirmación suelta y acuses
    (r"¿Lo hago\?", lambda m: "Shall I do it?"),
    (r"¿Lo instalo\?", lambda m: "Shall I install it?"),
    (r"¿Cuánto y de qué\?", lambda m: "How much, and for what?"),
    (r"No tengo internet\.", lambda m: "I don't have internet."),
    (r"No entiendo esa orden\.", lambda m: "I don't understand that command."),
    (r"Ya hecho antes: no lo repitas\.", lambda m: "Already done before: don't repeat it."),
]

RESPUESTAS = [
    (r"Listo, tema (oscuro|claro)\.", lambda m: f"Done, {_TEMA[m[1]]} mode."),
    (r"Ya tienes el tema (oscuro|claro)\.", lambda m: f"You already have {_TEMA[m[1]]} mode."),
    (r"No he podido poner el tema (oscuro|claro)\. Prueba en Preferencias → Apariencia\.",
     lambda m: f"I couldn't switch to {_TEMA[m[1]]} mode. Try Settings → Appearance."),
    (r"Este equipo no tiene el tema (oscuro|claro) de Markai\.", lambda m: f"This computer doesn't have Markai's {_TEMA[m[1]]} theme."),
    (r"Volumen más alto\.", lambda m: "Volume up."),
    (r"Volumen más bajo\.", lambda m: "Volume down."),
    (r"Sonido silenciado\.", lambda m: "Sound muted."),
    (r"Sonido activado\.", lambda m: "Sound on."),
    (r"Volumen al (\d+) %\.", lambda m: f"Volume at {m[1]}%."),
    (r"Quité el silencio\. Volumen al (\d+) %\.", lambda m: f"Unmuted. Volume at {m[1]}%."),
    (r"Volumen al (\d+) %\. El sonido está silenciado: dime «activa el sonido» para oírlo\.",
     lambda m: f"Volume at {m[1]}%. Sound is muted: say “unmute” to hear it."),
    (r"No he podido cambiar el volumen\.", lambda m: "I couldn't change the volume."),
    (r"Brillo subido\.", lambda m: "Brightness up."),
    (r"Brillo bajado\.", lambda m: "Brightness down."),
    (r"El brillo ya está al máximo\.", lambda m: "Brightness is already at maximum."),
    (r"El brillo ya está al mínimo\.", lambda m: "Brightness is already at minimum."),
    (r"Brillo al (\d+) %\.", lambda m: f"Brightness at {m[1]}%."),
    (r"Brillo cambiado\.", lambda m: "Brightness changed."),
    (r"Listo, ya tienes (.+) en pantalla\.", lambda m: f"Done, {_app(m[1])} is open."),
    (r"Listo, ya puedes usar (.+)\.", lambda m: f"Done, you can use {_app(m[1])} now."),
    (r"Listo, cerré (.+)\.", lambda m: f"Done, I closed {_app(m[1])}."),
    (r"No he podido cerrar (.+)\.", lambda m: f"I couldn't close {_app(m[1])}."),
    (r"No he podido abrirlo\.", lambda m: "I couldn't open it."),
    (r"Listo, te aviso en (.+)\.", lambda m: f"Done, I'll let you know in {_duracion_en(m[1])}."),
    (r"Se acabó el tiempo \((.+)\)\.", lambda m: f"Time's up ({_duracion_en(m[1])})."),
    (r"Listo: (.+?) a las (\S+) te recuerdo «([^»]+)»\.(?: Para quitarlo, dime «ya no me recuerdes (.+)»\.)?",
     lambda m: f"Done: {_dia_en(m[1])} at {m[2]} I'll remind you “{m[3]}”."
     + (f" To remove it, say “stop reminding me {m[4]}”." if m[4] else "")),
    (r"Listo: (.+?) te recuerdo «([^»]+)»\.(?: Para quitarlo, dime «ya no me recuerdes (.+)»\.)?",
     lambda m: f"Done: {_dia_en(m[1])} I'll remind you “{m[2]}”."
     + (f" To remove it, say “stop reminding me {m[3]}”." if m[3] else "")),
    (r"Pantalla bloqueada\.", lambda m: "Screen locked."),
    (r"Bluetooth encendido\.", lambda m: "Bluetooth on."),
    (r"No hay bluetooth en este equipo\.", lambda m: "This computer has no Bluetooth."),
    (r"Captura guardada en (.+)/Capturas \((.+)\)\.", lambda m: f"Screenshot saved in {m[1]}/Capturas ({m[2]})."),
    (r"Son las (\d{1,2}:\d{2})\.", lambda m: f"It's {m[1]}."),
    (r"Hoy es (\w+), (\d{1,2}) de (\w+) de (\d{4})\.",
     lambda m: f"Today is {_DIAS.get(m[1], m[1])}, {_MESES.get(m[3], m[3])} {m[2]}, {m[4]}."),
    *_NUEVAS,
    (r"Listo\.", lambda m: "Done."),
    (r"Hecho\.", lambda m: "Done."),
]
RESPUESTAS = [(re.compile(a + r"$"), b) for a, b in RESPUESTAS]
# Señales de que un texto está en español (para apuntar lo que falta por traducir; nada más)
_ESPANOL = re.compile(r"[ñ¿¡áéíóú]|\b(?:el|la|los|las|de|del|que|ya|tu|te|es|está|en|con|por|para|no he|listo|lo|un|una|hay|veo|puedo|tienes|ahora|este|esta|equipo|cerca|dime)\b", re.I)


def _una(t):
    for regla, hacer in RESPUESTAS:
        m = regla.match(t)
        if m:
            return hacer(m)
    return None


def a_ingles(texto):
    """Una respuesta fija en español → en inglés. Varias frases seguidas se traducen una a una. Lo que no está en la
    tabla sale igual (y se apunta en el registro, para la siguiente ronda)."""
    if not texto or not isinstance(texto, str):
        return texto
    t = texto.strip()
    for regla, hacer in RESPUESTAS:
        m = regla.match(t)
        if m:
            return hacer(m)
    # varias frases (o líneas) seguidas: una a una; lo que no esté en la tabla se queda como está
    trozos = [x for x in re.split(r"(?<=[.!?])[ \t]+|\n+", t) if x.strip()]
    if len(trozos) > 1:
        hecho = [_una(x) for x in trozos]
        if any(h is not None for h in hecho):
            salida = " ".join(h if h is not None else x for h, x in zip(hecho, trozos))
            if any(h is None for h in hecho) and _ESPANOL.search(salida):
                registro.info("ingles: sin traducir: %s", t[:200])
            return salida
    if _ESPANOL.search(t):
        registro.info("ingles: sin traducir: %s", t[:200])
    return texto
