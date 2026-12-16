# SPDX-License-Identifier: GPL-3.0-or-later
"""italiano · el camino rápido también en italiano (rama idioma-en, mismo método que ingles.py).

Las ~930 reglas del camino rápido están en español. En italiano, igual que en inglés:
  1. `a_espanol(texto)`: las órdenes más usadas («metti il tema scuro», «imposta un timer di 5 minuti»…) se pasan a la
     frase española que ya entienden las reglas («pon el tema oscuro»). Lo demás sigue igual: va a la IA, que contesta
     en italiano. Los frenos miran lo mismo que en español (la orden que sale es la misma).
  2. `a_italiano(texto)`: las respuestas fijas de las acciones («Listo, tema oscuro.», «Volumen al 40 %.») se dicen en
     italiano (con «tu»). Lo que no esté en la tabla sale tal cual y queda apuntado en el registro.
Solo se usa con el idioma en italiano (idioma.CODIGO == "it"); en español no se llama nunca.
"""
import logging
import re

registro = logging.getLogger("markai.italiano")

_N = (r"(\d+|un|uno|una|due|tre|quattro|cinque|sei|sette|otto|nove|dieci|quindici|venti|trenta|quaranta|"
      r"quarantacinque|sessanta)")
_NUMEROS = {"un": "1", "uno": "1", "una": "1", "due": "2", "tre": "3", "quattro": "4", "cinque": "5", "sei": "6",
            "sette": "7", "otto": "8", "nove": "9", "dieci": "10", "quindici": "15", "venti": "20", "trenta": "30",
            "quaranta": "40", "quarantacinque": "45", "sessanta": "60", "dodici": "12", "undici": "11"}
_UNIDADES = {"secondo": "segundos", "secondi": "segundos", "minuto": "minutos", "minuti": "minutos", "min": "minutos",
             "ora": "horas", "ore": "horas"}
_UNIDAD = r"(secondi|secondo|minuti|minuto|min|ore|ora)"


def _n(x):
    return _NUMEROS.get(x.lower(), x)


def _dur(n, unidad):
    n = _n(n)
    nombre = _UNIDADES[unidad.lower()]
    if n == "1":
        nombre = {"segundos": "segundo", "minutos": "minuto", "horas": "hora"}[nombre]
    return f"{n} {nombre}"


def _hora(h, m=None, ampm=None):
    """«7», «7:30», «7 di sera» → «las 7», «las 7:30», «las 19»."""
    h = int(_n(h))
    if ampm and re.match(r"(?:di sera|del pomeriggio|stasera|di pomeriggio)", ampm.lower()) and h < 12:
        h += 12
    return f"las {h}:{m}" if m else f"las {h}"


_HORAS = r"\d{1,2}|una|due|tre|quattro|cinque|sei|sette|otto|nove|dieci|undici|dodici"
_HORA = (r"(?:alle(?:\s+ore)?|all'|per le|a|ore)\s*(" + _HORAS + r")(?:[:.](\d{2}))?"
         r"(?:\s*(di mattina|del mattino|di sera|del pomeriggio|di pomeriggio|stasera|di notte))?")
_POR_FAVOR = r"(?:(?:per favore|per piacere|per cortesia|puoi|potresti|mi puoi|mi potresti)\s+)?"
_FIN = r"(?:\s+(?:per favore|per piacere|grazie))?[\s.!?]*$"
_ART = r"(?:(?:il|lo|la|l'|i|gli|le|un|una)\s*)?"

# (italiano, español). El español es una frase que el camino rápido ya entiende (prueba_italiano lo comprueba).
ORDENES = [
    (r"(?:metti|imposta|attiva|passa (?:a|al|alla)|usa|metti su|abilita)\s+(?:il\s+|la\s+)?(?:tema|modalit[àa])\s+scur[oa]",
     lambda m: "pon el tema oscuro"),
    (r"(?:metti|imposta|attiva|passa (?:a|al|alla)|usa|metti su|abilita)\s+(?:il\s+|la\s+)?(?:tema|modalit[àa])\s+chiar[oa]",
     lambda m: "pon el tema claro"),
    (r"(?:disattiva|togli|spegni)\s+(?:il\s+|la\s+)?(?:tema|modalit[àa])\s+scur[oa]", lambda m: "pon el tema claro"),
    (r"(?:alza|aumenta|sali con|metti piu forte|metti più forte)\s+(?:il\s+)?(?:volume|suono|audio)|volume su|più forte|"
     r"piu forte", lambda m: "sube el volumen"),
    (r"(?:abbassa|diminuisci|riduci)\s+(?:il\s+)?(?:volume|suono|audio)|volume giù|volume giu|più piano|piu piano|"
     r"più basso|piu basso", lambda m: "baja el volumen"),
    (r"(?:muto|silenzia(?:\s+(?:il\s+)?(?:suono|volume|audio))?|metti in muto|"
     r"(?:disattiva|spegni)\s+(?:il\s+)?(?:suono|volume|audio)|metti\s+(?:il\s+)?(?:suono|volume|audio)\s+in\s+muto)",
     lambda m: "silencia el sonido"),
    (r"(?:riattiva|attiva|rimetti|accendi|togli il muto(?: a)?)\s+(?:il\s+|l')?(?:suono|volume|audio)(?:\s+(?:di nuovo|ancora))?|"
     r"togli il muto|riattiva l'audio", lambda m: "activa el sonido"),
    (r"(?:metti|imposta|porta)\s+(?:il\s+)?volume\s+(?:a|al|all'|su)\s*(\d{1,3})\s*(?:%|per cento|percento)?",
     lambda m: f"pon el volumen al {m[1]}"),
    (r"(?:alza|aumenta)\s+(?:la\s+)?luminosit[àa]|più luminoso|piu luminoso|più luce|piu luce|luminosit[àa] su",
     lambda m: "sube el brillo"),
    (r"(?:abbassa|diminuisci|riduci)\s+(?:la\s+)?luminosit[àa]|(?:abbassa|oscura|scurisci)\s+(?:lo\s+)?schermo|"
     r"meno luminoso|meno luce|luminosit[àa] gi[ùu]", lambda m: "baja el brillo"),
    (r"(?:apri|avvia|lancia)\s+(?:la\s+)?calcolatrice", lambda m: "abre la calculadora"),
    (r"(?:apri|avvia|lancia)\s+(?:il\s+)?(?:gestore (?:dei |di )?file|file manager|esplora file|i miei file|file)",
     lambda m: "abre el gestor de archivos"),
    (r"(?:apri|mostra(?:mi)?)\s+(?:la\s+cartella\s+)?(?:(?:i\s+)?miei\s+)?documenti(?:\s+cartella)?",
     lambda m: "abre mis documentos"),
    (r"(?:apri|mostra(?:mi)?)\s+(?:la\s+cartella\s+)?(?:(?:i\s+)?miei\s+)?(?:download|scaricati|scaricamenti)",
     lambda m: "abre mis descargas"),
    (r"(?:apri|mostra(?:mi)?)\s+(?:la\s+cartella\s+)?(?:(?:le\s+)?mie\s+)?(?:immagini|foto|fotografie)",
     lambda m: "abre mis imágenes"),
    (r"(?:apri|avvia|lancia)\s+(?:il\s+)?(?:browser|internet|navigatore|web browser)", lambda m: "abre el navegador"),
    (r"(?:apri|vai su|vai a)\s+youtube", lambda m: "abre youtube"),
    (r"(?:chiudi|esci da)\s+" + _ART + r"(.+?)", lambda m: f"cierra {m[1]}"),
    (r"(?:disinstalla|rimuovi|togli|elimina il programma)\s+" + _ART + r"(?:app\s+|programma\s+)?(.+?)",
     lambda m: f"desinstala {m[1]}"),
    (r"(?:installa|installami|scarica e installa|prendimi)\s+" + _ART + r"(?:app\s+|programma\s+)?(.+?)",
     lambda m: f"instala {m[1]}"),
    (r"(?:apri|avvia|lancia|esegui)\s+" + _ART + r"(?:app\s+|programma\s+)?(.+?)", lambda m: f"abre {m[1]}"),
    (r"(?:metti|imposta|avvia|fai partire)\s+(?:un\s+)?timer\s+(?:di|da|per)\s+" + _N + r"\s+" + _UNIDAD,
     lambda m: f"pon un temporizador de {_dur(m[1], m[2])}"),
    (r"timer\s+(?:di|da)\s+" + _N + r"\s+" + _UNIDAD, lambda m: f"pon un temporizador de {_dur(m[1], m[2])}"),
    (_N + r"\s+" + _UNIDAD + r"\s+di\s+timer", lambda m: f"pon un temporizador de {_dur(m[1], m[2])}"),
    (r"(?:metti|imposta|programma)\s+(?:una\s+)?sveglia\s+" + _HORA, lambda m: f"pon una alarma a {_hora(m[1], m[2], m[3])}"),
    (r"svegliami\s+" + _HORA, lambda m: f"pon una alarma a {_hora(m[1], m[2], m[3])}"),
    (r"ricordami\s+(?:di\s+)?(.+?)\s+tra\s+" + _N + r"\s+" + _UNIDAD,
     lambda m: f"recuérdame {m[1]} en {_dur(m[2], m[3])}"),
    (r"ricordami\s+tra\s+" + _N + r"\s+" + _UNIDAD + r"\s+(?:di\s+)?(.+?)",
     lambda m: f"recuérdame {m[3]} en {_dur(m[1], m[2])}"),
    (r"ricordami\s+(?:di\s+)?(.+?)\s+" + _HORA, lambda m: f"recuérdame a {_hora(m[2], m[3], m[4])} {m[1]}"),
    (r"ricordami\s+" + _HORA + r"\s+(?:di\s+)?(.+?)", lambda m: f"recuérdame a {_hora(m[1], m[2], m[3])} {m[4]}"),
    (r"(?:aggiungi|metti|scrivi)\s+(.+?)\s+(?:alla|nella|sulla)\s+(?:mia\s+)?lista\s+(?:della\s+)?(?:spesa|supermercato)",
     lambda m: f"agrega {m[1]} a la lista del mercado"),
    (r"(?:aggiungi|metti|scrivi)\s+(.+?)\s+(?:alla|nella|sulla)\s+(?:mia\s+)?lista",
     lambda m: f"agrega {m[1]} a la lista"),
    (r"(?:cosa|che cosa|che)\s+(?:c'è|ce|c'e|ho)\s+(?:nella|sulla|in)\s+(?:mia\s+)?lista\s+(?:della\s+)?(?:spesa|supermercato)|"
     r"(?:mostra(?:mi)?|leggi(?:mi)?|dimmi)\s+(?:la\s+)?(?:mia\s+)?lista\s+(?:della\s+)?(?:spesa|supermercato)",
     lambda m: "qué hay en la lista del mercado"),
    (r"(?:che ore sono|che ora è|che ora e|dimmi l'ora|che ore fai|quanto fa l'ora)", lambda m: "qué hora es"),
    (r"(?:che giorno è(?: oggi)?|che giorno e(?: oggi)?|che data è(?: oggi)?|che data e(?: oggi)?|"
     r"(?:dimmi )?(?:la )?data di oggi|quanti ne abbiamo(?: oggi)?)", lambda m: "qué día es hoy"),
    (r"(?:che tempo fa|che tempo c'è|com'è il tempo|com'è il meteo|com'è il clima|che tempo farà oggi|"
     r"meteo|previsioni del tempo|dimmi il meteo)\s+(?:a|ad|in|su|di|per)\s+(.+?)", lambda m: f"cómo está el clima en {m[1]}"),
    (r"(?:fai|fammi|scatta|prendi)\s+(?:uno\s+|una\s+)?(?:screenshot|schermata|cattura(?: dello schermo| di schermo)?)",
     lambda m: "haz una captura de pantalla"),
    (r"blocca\s+(?:lo\s+)?(?:schermo|computer|pc)", lambda m: "bloquea la pantalla"),
    (r"(?:spegni|disattiva)\s+(?:il\s+)?wi-?fi", lambda m: "apaga el wifi"),
    (r"(?:accendi|attiva)\s+(?:il\s+)?wi-?fi", lambda m: "prende el wifi"),
    (r"(?:accendi|attiva)\s+(?:il\s+)?bluetooth", lambda m: "prende el bluetooth"),
    (r"(?:spegni|disattiva)\s+(?:il\s+)?bluetooth", lambda m: "apaga el bluetooth"),
    (r"spegni\s+(?:il\s+)?(?:computer|pc|portatile|sistema)", lambda m: "apaga el equipo"),
    (r"(?:riavvia|reinizializza)\s+(?:il\s+)?(?:computer|pc|portatile|sistema)", lambda m: "reinicia el equipo"),
    (r"(?:quanto spazio (?:ho|mi resta|mi rimane|c'è|e rimasto|è rimasto)(?: sul disco| libero)?|"
     r"quanto spazio libero (?:ho|c'è))", lambda m: "cuánto espacio me queda"),
    (r"svuota\s+(?:il\s+)?cestino", lambda m: "vacía la papelera"),
    (r"(?:annulla (?:quello|questo|l'ultima(?: cosa| azione)?)|torna indietro|disfa(?:lo)?|"
     r"non (?:era|intendevo|volevo) (?:questo|quello)(?: che (?:volevo|intendevo))?|non è quello che (?:volevo|intendevo)|"
     r"non e quello che (?:volevo|intendevo))",
     lambda m: "deshaz eso"),
    (r"(?:stop|stop stop|basta|ora basta|ok basta|fermati|fermo|ferma|smettila|zitta|zitto|silenzio|annulla|"
     r"lascia stare|lascia perdere|non importa)", lambda m: "para"),
    (r"(?:ripeti(?: pure)?|ripetilo|dillo di nuovo|ridillo)", lambda m: "repite"),
]
ORDENES = [(re.compile(r"^\s*(?:(?:ehi|ei|ok|okay|ciao|oh)\s+)?(?:markai[\s,.:;!]*)?" + _POR_FAVOR + a + _FIN, re.I), b)
           for a, b in ORDENES]


def a_espanol(texto):
    """La frase en italiano → la española que ya entiende el camino rápido, o None si no es de las conocidas."""
    t = str(texto).strip().replace("’", "'")
    for regla, hacer in ORDENES:
        m = regla.match(t)
        if m:
            return hacer(m)
    return None


# ---------------------------------------------------------------- respuestas
_DIAS = {"lunes": "lunedì", "martes": "martedì", "miércoles": "mercoledì", "jueves": "giovedì", "viernes": "venerdì",
         "sábado": "sabato", "domingo": "domenica"}
_MESES = {"enero": "gennaio", "febrero": "febbraio", "marzo": "marzo", "abril": "aprile", "mayo": "maggio",
          "junio": "giugno", "julio": "luglio", "agosto": "agosto", "septiembre": "settembre", "octubre": "ottobre",
          "noviembre": "novembre", "diciembre": "dicembre"}


def _duracion_it(d):
    d = re.sub(r"\bsegundos?\b", lambda m: "secondi" if m[0].endswith("s") else "secondo", d)
    d = re.sub(r"\bminutos?\b", lambda m: "minuti" if m[0].endswith("s") else "minuto", d)
    d = re.sub(r"\bhoras?\b", lambda m: "ore" if m[0].endswith("s") else "ora", d)
    return d.replace(" y ", " e ")


def _dia_it(d):
    d = d.strip()
    d = re.sub(r"\bel (\w+) (\d{1,2}) de (\w+)",
               lambda m: f"{_DIAS.get(m[1], m[1])} {m[2]} {_MESES.get(m[3], m[3])}", d)
    d = re.sub(r"\bcada (\w+)", lambda m: "ogni " + {"día": "giorno", "mañana": "mattina", "tarde": "pomeriggio",
                                                      "noche": "sera"}.get(m[1], _DIAS.get(m[1], m[1])), d)
    d = re.sub(r"\ba las (\d{1,2}(?::\d{2})?)", r"alle \1", d)
    d = {"hoy": "oggi", "mañana": "domani", "pasado mañana": "dopodomani"}.get(d, d)
    for es, it in {**_DIAS, **_MESES}.items():
        d = re.sub(rf"\b{es}\b", it, d)
    return re.sub(r"\bel (lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica)", r"\1", d)


_TEMA = {"oscuro": "scuro", "claro": "chiaro"}
_CIELO = {"despejado": "sereno", "casi despejado": "quasi sereno", "parcialmente nublado": "parzialmente nuvoloso",
          "nublado": "nuvoloso", "con niebla": "con nebbia", "con llovizna suave": "con pioggerella leggera",
          "con llovizna": "con pioggerella", "con llovizna fuerte": "con pioggerella intensa",
          "con llovizna helada": "con pioggerella gelata", "con lluvia suave": "con pioggia leggera",
          "con lluvia": "con pioggia", "con lluvia fuerte": "con pioggia forte", "con lluvia helada": "con pioggia gelata",
          "con nieve suave": "con neve leggera", "con nieve": "con neve", "con nieve fuerte": "con neve forte",
          "con granizo fino": "con grandine fine", "con chubascos suaves": "con rovesci leggeri",
          "con chubascos": "con rovesci", "con chubascos fuertes": "con rovesci forti",
          "con tormenta": "con temporale", "con tormenta y granizo": "con temporale e grandine"}
# nombre genérico → (artículo, nombre); los nombres de programas se dejan tal cual
_APPS = {"calculadora": ("la", "calcolatrice"), "navegador": ("il", "browser"),
         "gestor de archivos": ("il", "gestore file"), "terminal": ("il", "terminale"),
         "configuración": ("le", "impostazioni"), "papelera": ("il", "cestino"), "reloj": ("l'", "orologio"),
         "editor de texto": ("l'", "editor di testo"), "reproductor de música": ("il", "lettore musicale"),
         "calendario": ("il", "calendario")}
_DE = {"la": "della", "il": "del", "lo": "dello", "l'": "dell'", "i": "dei", "le": "delle"}


def _base(x):
    x = x.strip()
    m = re.match(r"^(?:la|el|las|los)\s+(.+)$", x, re.I)
    return (m[1] if m else x).strip()


def _app(x):
    """«la calculadora» → «la calcolatrice» (nombre genérico); el nombre de un programa se deja tal cual."""
    art = _APPS.get(_base(x).lower())
    if not art:
        return x.strip()
    return f"{art[0]}{art[1]}" if art[0] == "l'" else f"{art[0]} {art[1]}"


def _di(x):
    """«di» + el programa: «della calcolatrice», «del browser», «di Firefox»."""
    art = _APPS.get(_base(x).lower())
    if not art:
        return f"di {x.strip()}"
    return f"{_DE[art[0]]}{art[1]}" if art[0] == "l'" else f"{_DE[art[0]]} {art[1]}"


def _lista(x):
    return re.sub(r"\s+y\s+", " e ", x)


def _s(n, uno, varios):
    return uno if str(n) == "1" else varios


def _hay(n):
    return "c'è" if str(n) == "1" else "ci sono"


def _cosas(n):
    return _s(n, "cosa", "cose")


def _cielo(c):
    return _CIELO.get(c.strip(), c.strip())


def _pc(x):
    return x.replace(" %", "%")


_NUEVAS = [
    # abrir / cerrar programas
    (r"No encuentro ningún programa que se llame «(.+)»\.", lambda m: f"Non trovo nessun programma che si chiami «{m[1]}»."),
    (r"Le pedí al sistema que abra (.+); está tardando en aparecer\.",
     lambda m: f"Ho chiesto al sistema di aprire {m[1]}; ci mette un po' ad apparire."),
    (r"No he podido abrir YouTube\.", lambda m: "Non sono riuscita ad aprire YouTube."),
    (r"No he podido abrir la papelera\.", lambda m: "Non sono riuscita ad aprire il cestino."),
    (r"No he podido abrir los fondos\. Clic derecho en el escritorio → «Configurar escritorio y fondo»\.",
     lambda m: "Non sono riuscita ad aprire gli sfondi. Clic destro sulla scrivania → «Configura desktop e sfondo»."),
    (r"No he podido abrir el navegador\.", lambda m: "Non sono riuscita ad aprire il browser."),
    (r"No he podido abrir (.+)\.", lambda m: f"Non sono riuscita ad aprire {_app(m[1])}."),
    (r"No veo abierta la ventana de (.+)\.", lambda m: f"Non vedo aperta nessuna finestra {_di(m[1])}."),
    (r"Le pedí a (.+) que se cierre, pero sigue abierto: quizá te está preguntando algo en su ventana\.",
     lambda m: f"Ho chiesto di chiudere {_app(m[1])}, ma è ancora aperto: forse ti sta chiedendo qualcosa nella sua finestra."),
    (r"No sé cerrar (.+) desde aquí; ciérralo con la ✕ de su ventana\.",
     lambda m: f"Da qui non so chiudere {_app(m[1])}; chiudilo con la ✕ della sua finestra."),
    (r"No veo programas abiertos\.", lambda m: "Non vedo programmi aperti."),
    (r"Tienes abiertos: (.+)\.", lambda m: f"Hai aperti: {m[1]}."),
    (r"Listo, cerré el navegador \(y la página con él\)\.", lambda m: "Fatto, ho chiuso il browser (e la pagina con lui)."),
    (r"Ahí tienes (.+)\.", lambda m: f"Ecco {_app(m[1])}."),
    (r"No he encontrado nada con ese nombre\.", lambda m: "Non ho trovato niente con quel nome."),
    (r"No encuentro «(.+)»\.", lambda m: f"Non trovo «{m[1]}»."),
    (r"«(.+)» es un programa, no un documento: por seguridad no lo abro yo\.",
     lambda m: f"«{m[1]}» è un programma, non un documento: per sicurezza non lo apro io."),
    (r"Abierto (.+)\.", lambda m: f"Ho aperto {_app(m[1])}."),
    # papelera y archivos
    (r"Te abrí la papelera\.", lambda m: "Ti ho aperto il cestino."),
    (r"Está vacía\.", lambda m: "È vuoto."),
    (r"Tiene (\d+) cosas?\.", lambda m: f"{_hay(m[1]).capitalize()} {m[1]} {_cosas(m[1])}."),
    (r"La papelera ya está vacía\.", lambda m: "Il cestino è già vuoto."),
    (r"Papelera vacía: borré para siempre (\d+) cosas?\.",
     lambda m: f"Cestino svuotato: ho cancellato per sempre {m[1]} {_cosas(m[1])}."),
    (r"Borré (\d+) de (\d+) cosas de la papelera; (\d+) no se dejaron borrar\.",
     lambda m: f"Ho cancellato {m[1]} cose su {m[2]} dal cestino; {m[3]} non si sono lasciate cancellare."),
    (r"Listo: pasé (\d+) archivos? de (.+) a la papelera\. Puedes recuperarlos?\.",
     lambda m: f"Fatto: ho spostato {m[1]} {_s(m[1], 'file', 'file')} da {m[2]} nel cestino. Puoi "
               f"recuperar{_s(m[1], 'lo', 'li')}."),
    (r"No pude mandar nada de (.+) a la papelera\.", lambda m: f"Non sono riuscita a spostare niente di {m[1]} nel cestino."),
    (r"No encuentro (?:.+)?«(.+)» en tu carpeta personal\.(?: En (tu carpeta personal|«.+») hay: (.+)\.)?(?: (.+))?",
     lambda m: f"Non trovo «{m[1]}» nella tua cartella personale."
     + (f" {'Nella tua cartella personale' if m[2].startswith('tu') else 'In ' + m[2]} ci sono: {m[3]}." if m[3] else "")
     + (f" {m[4]}" if m[4] else "")),
    (r"No puedo mirar dentro de «(.+)»\.", lambda m: f"Non posso guardare dentro «{m[1]}»."),
    (r"No puedo mirar «(.+)»\.", lambda m: f"Non posso guardare «{m[1]}»."),
    (r"No he mandado nada a la papelera\.", lambda m: "Non ho spostato niente nel cestino."),
    (r"No se ha movido nada\.", lambda m: "Non è stato spostato niente."),
    (r"No se ha copiado nada\.", lambda m: "Non è stato copiato niente."),
    (r"No he enviado nada\.", lambda m: "Non ho inviato niente."),
    (r"No he encontrado nada con «(.+)» en (.+?)(?: \(.*)?\.", lambda m: f"Non ho trovato niente con «{m[1]}» in {m[2]}."),
    (r"No he encontrado nada en internet con «(.+)»\. Prueba con otras palabras\.",
     lambda m: f"Non ho trovato niente su internet con «{m[1]}». Prova con altre parole."),
    # disco, memoria, batería
    (r"Te quedan (\d+) GB libres en el disco\.", lambda m: f"Ti restano {m[1]} GB liberi sul disco."),
    (r"Hay ([\d.,]+) GB de memoria libre\.", lambda m: f"Ci sono {m[1]} GB di memoria libera."),
    (r"Te queda el (\d+) % de batería( y se está cargando|, cargada del todo)?\.",
     lambda m: f"Ti resta il {m[1]}% di batteria" + {" y se está cargando": " e si sta caricando",
                                                    ", cargada del todo": ", completamente carica"}.get(m[2] or "", "") + "."),
    (r"Este equipo no tiene batería: va enchufado\.", lambda m: "Questo computer non ha la batteria: va collegato alla corrente."),
    (r"No puedo mirar la memoria en este equipo\.", lambda m: "Su questo computer non riesco a controllare la memoria."),
    # volumen / sonido / pantalla / sistema
    (r"Dime si lo subo, lo bajo o a cuánto lo pongo\.", lambda m: "Dimmi se lo alzo, lo abbasso o a quanto lo metto."),
    (r"Lo pongo a dormir\. Toca una tecla para volver\.", lambda m: "Lo metto a dormire. Tocca un tasto per riattivarlo."),
    (r"Apagando el equipo\. Hasta luego\.", lambda m: "Spengo il computer. A dopo."),
    (r"Reiniciando el equipo\. Vuelvo enseguida\.", lambda m: "Riavvio il computer. Torno subito."),
    (r"No he podido bloquear la pantalla\.", lambda m: "Non sono riuscita a bloccare lo schermo."),
    (r"Listo, la pantalla vuelve a su tamaño\.", lambda m: "Fatto, lo schermo è tornato alla sua dimensione."),
    (r"No he podido quitar el zoom\..*", lambda m: "Non sono riuscita a togliere lo zoom. Prova con il tasto Windows e il tasto meno."),
    (r"No he podido hacer la captura\.", lambda m: "Non sono riuscita a fare lo screenshot."),
    (r"Esta pantalla no deja cambiar el brillo desde el equipo\..*",
     lambda m: "Questo schermo non permette di cambiare la luminosità dal computer. Usa i pulsanti del monitor (o, su un portatile, i tasti con il sole)."),
    (r"No he podido cambiar el brillo desde aquí\..*",
     lambda m: "Da qui non sono riuscita a cambiare la luminosità. Prova con i tasti della luminosità della tastiera (Fn e i tasti con il sole)."),
    (r"Te abro los fondos: elige el que quieras\.", lambda m: "Ti apro gli sfondi: scegli quello che vuoi."),
    (r"No he podido ponerla de fondo\..*",
     lambda m: "Non sono riuscita a metterla come sfondo. Prova con il clic destro sull'immagine → «Imposta come sfondo»."),
    (r"«(.+)» no es una imagen: el fondo tiene que ser una foto o imagen\.",
     lambda m: f"«{m[1]}» non è un'immagine: lo sfondo deve essere una foto o un'immagine."),
    (r"Listo, «(.+)» de fondo de escritorio\.", lambda m: f"Fatto, «{m[1]}» è ora lo sfondo della scrivania."),
    # temporizadores
    (r"Dime cuánto tiempo: por ejemplo, 5 minutos\.", lambda m: "Dimmi quanto tempo: per esempio, 5 minuti."),
    (r"No he podido poner el temporizador\.", lambda m: "Non sono riuscita a impostare il timer."),
    (r"No tienes ningún temporizador puesto\.", lambda m: "Non hai nessun timer impostato."),
    (r"Faltan (.+) \(el temporizador de (.+)\)\.", lambda m: f"Mancano {_duracion_it(m[1])} (il timer da {m[2]})."),
    (r"Tienes (\d+) temporizadores: (.+)\.", lambda m: f"Hai {m[1]} timer: "
     + re.sub(r"el de (.+?), faltan (.+?)(?=; |$)", r"quello da \1, mancano \2", m[2]) + "."),
    (r"Tienes varios: (.+)\. ¿Cuál quito\? \(o dime «todos»\)\.",
     lambda m: "Ne hai diversi: " + re.sub(r"el de (.+?)(?=; |$)", r"quello da \1", m[1]) + ". Quale tolgo? (o dimmi «tutti»)."),
    (r"Quitados los (\d+) temporizadores\.", lambda m: f"Tolti tutti e {m[1]} i timer."),
    (r"Quitado el temporizador de (.+)\. Si fue sin querer, dime «deshaz»\.",
     lambda m: f"Tolto il timer da {m[1]}. Se è stato un errore, dimmi «annulla l'ultima»."),
    # recordatorios, alarmas, agenda
    (r"Dime cuándo: por ejemplo, «mañana a las 9»\.", lambda m: "Dimmi quando: per esempio, «domani alle 9»."),
    (r"Dime qué te recuerdo y para cuándo \(más tarde que ahora\)\.",
     lambda m: "Dimmi cosa ti ricordo e per quando (più tardi di adesso)."),
    (r"Dime qué te recuerdo\.", lambda m: "Dimmi cosa ti ricordo."),
    (r"Dime a qué hora: por ejemplo, «cada mañana a las 8»\.", lambda m: "Dimmi a che ora: per esempio, «ogni mattina alle 8»."),
    (r"No he podido poner el recordatorio\.", lambda m: "Non sono riuscita a impostare il promemoria."),
    (r"No tienes recordatorios (?:pendientes|puestos)\.", lambda m: "Non hai promemoria impostati."),
    (r"Ese aviso no es de Markai\.", lambda m: "Quell'avviso non è di Markai."),
    (r"Quitado: ya no te doy el resumen de la mañana\.", lambda m: "Tolto: non ti darò più il riassunto del mattino."),
    (r"Listo: cada día a las (\S+) te doy un resumen corto.*",
     lambda m: f"Fatto: ogni giorno alle {m[1]} ti darò un breve riassunto di agenda, posta nuova, promemoria e liste."),
    (r"No encuentro ese recordatorio\. Tienes: (.+)\.", lambda m: f"Non trovo quel promemoria. Hai: {m[1]}."),
    (r"Tengo varios parecidos: (.+)\. Dime cuál quito\.", lambda m: f"Ne ho diversi simili: {m[1]}. Dimmi quale tolgo."),
    (r"Quitado: «(.+)» \((.+)\)\. Si fue sin querer, dime «deshaz»\.",
     lambda m: f"Tolto: «{m[1]}» ({_dia_it(m[2])}). Se è stato un errore, dimmi «annulla l'ultima»."),
    (r"No tienes pendientes\.", lambda m: "Non hai niente in sospeso."),
    (r"No tienes citas en la agenda\.", lambda m: "Non hai appuntamenti in agenda."),
    (r"No tienes nada en la agenda (.+)\.", lambda m: f"Non hai niente in agenda {_dia_it(m[1])}."),
    (r"Apuntado como pendiente(.*): (.+)\. Te lo recuerdo cada mañana hasta que me digas que ya está\.",
     lambda m: f"Segnato come in sospeso{_dia_it(m[1]) if m[1] else ''}: {m[2]}. Te lo ricordo ogni mattina finché non mi dici che è fatto."),
    # listas
    (r"Agregado a la lista (.+): (.+)\. Ahora tiene (\d+)\.",
     lambda m: f"Aggiunto alla lista {m[1]}: {_lista(m[2])}. Ora ne ha {m[3]}."),
    (r"En la lista (.+) hay (\d+) cosas?\.", lambda m: f"Nella lista {m[1]} {_hay(m[2])} {m[2]} {_cosas(m[2])}."),
    (r"La lista (.+) está vacía\. Tienes: (.+)\.", lambda m: f"La lista {m[1]} è vuota. Hai: {m[2]}."),
    (r"Tus listas: (.+)\.", lambda m: f"Le tue liste: {m[1]}."),
    (r"No tienes ninguna lista todavía\. Dime, por ejemplo, «agrega leche a la lista del mercado»\.",
     lambda m: "Non hai ancora nessuna lista. Dimmi, per esempio, «aggiungi il latte alla lista della spesa»."),
    (r"Quité (.+) de (.+)\.", lambda m: f"Ho tolto {_lista(m[1])} da {m[2]}."),
    (r"Ahora tiene (\d+)\.", lambda m: f"Ora ne ha {m[1]}."),
    (r"Ya está vacía\.", lambda m: "Ora è vuota."),
    (r"(.+) ya está vacía\.", lambda m: f"{m[1]} è già vuota."),
    (r"Ya tienes una lista que se llama (.+)\. Dime otro nombre\.",
     lambda m: f"Hai già una lista che si chiama {m[1]}. Dimmi un altro nome."),
    (r"No tengo (.+) en (.+)\.", lambda m: f"Non ho {_lista(m[1])} in {m[2]}."),
    # gastos
    (r"Este mes todavía no tienes nada anotado\..*",
     lambda m: "Questo mese non hai ancora annotato niente. Dimmi, per esempio, «ho speso 20 mila di benzina»."),
    (r"Tu saldo: (.+)\.", lambda m: f"Il tuo saldo: {m[1]}."),
    (r"No tienes cuentas guardadas de antes\.", lambda m: "Non hai conti salvati da prima."),
    # video / música / web
    (r"¿Qué te pongo\? Dime una canción, un artista o un vídeo\.",
     lambda m: "Cosa ti metto? Dimmi una canzone, un artista o un video."),
    (r"Ahora no tengo internet, así que no puedo ponerte «(.+)»\. Revisa el wifi \(arriba a la derecha\) y pídemelo otra vez\.",
     lambda m: f"Adesso non ho internet, quindi non posso metterti «{m[1]}». Controlla il wifi (in alto a destra) e richiedimelo."),
    (r"Te pongo «(.+)» en YouTube\.", lambda m: f"Ti metto «{m[1]}» su YouTube."),
    (r"No encontré un vídeo exacto: te abro YouTube con «(.+)»\.",
     lambda m: f"Non ho trovato un video preciso: ti apro YouTube con «{m[1]}»."),
    (r"Te abro (.+)\.", lambda m: f"Ti apro {m[1]}."),
    # clima
    (r"No encuentro la ciudad «(.+)»\. Dímela de otra forma, por ejemplo «Cali, Colombia»\.",
     lambda m: f"Non trovo la città «{m[1]}». Dimmela in un altro modo, per esempio «Cali, Colombia»."),
    (r"No pude mirar el clima ahora \(el servicio del tiempo no contestó\)\. Prueba en un momento\.",
     lambda m: "Adesso non sono riuscita a controllare il meteo (il servizio non ha risposto). Riprova tra un attimo."),
    (r"Mañana en (.+): entre (-?\d+) y (-?\d+ °C)(?:, ([^.]+))?\.(?: Probabilidad de lluvia: (\d+) %\.)?",
     lambda m: f"Domani a {m[1]}: tra {m[2]} e {m[3]}" + (f", {_cielo(m[4])}" if m[4] else "") + "."
     + (f" Probabilità di pioggia: {m[5]}%." if m[5] else "")),
    (r"En (.+?): (-?\d+ °C)(?:, ([^.(]+?))?(?: \(se siente como (-?\d+ °C)\))?\.(?: Hoy entre (-?\d+) y (-?\d+ °C)(?:; lluvia: (\d+) %)?\.)?",
     lambda m: f"A {m[1]}: {m[2]}" + (f", {_cielo(m[3])}" if m[3] else "")
     + (f" (percepiti {m[4]})" if m[4] else "") + "."
     + (f" Oggi tra {m[5]} e {m[6]}" + (f"; pioggia: {m[7]}%" if m[7] else "") + "." if m[5] else "")),
    # red, wifi, bluetooth
    (r"Estás conectado al wifi «(.+)»(, pero sin internet)?\.",
     lambda m: f"Sei collegato al wifi «{m[1]}»" + (", ma senza internet" if m[2] else "") + "."),
    (r"Estás conectado por cable(, pero sin internet)?\.",
     lambda m: "Sei collegato via cavo" + (", ma senza internet" if m[1] else "") + "."),
    (r"No estás conectado a ninguna red\.", lambda m: "Non sei collegato a nessuna rete."),
    (r"Wifi encendido\.", lambda m: "Wifi acceso."),
    (r"Wifi apagado\.", lambda m: "Wifi spento."),
    (r"No he podido cambiar el wifi\.", lambda m: "Non sono riuscita a cambiare il wifi."),
    (r"No veo redes wifi cerca\.", lambda m: "Non vedo reti wifi vicine."),
    (r"Redes que veo: (.+)\.", lambda m: f"Reti che vedo: {_pc(m[1])}."),
    (r"Bluetooth apagado\.", lambda m: "Bluetooth spento."),
    (r"Este equipo no tiene bluetooth, o está apagado desde una tecla\.",
     lambda m: "Questo computer non ha il bluetooth, o è spento da un tasto."),
    (r"Conectado: (.+)\.", lambda m: f"Collegato: {m[1]}."),
    (r"Desconecté (.+)\.", lambda m: f"Ho scollegato {m[1]}."),
    (r"No pude desconectar (.+)\.", lambda m: f"Non sono riuscita a scollegare {m[1]}."),
    (r"(.+) ya está conectado\.", lambda m: f"{m[1]} è già collegato."),
    (r"Encontré «(.+)», pero no se dejó conectar\..*",
     lambda m: f"Ho trovato «{m[1]}», ma non si è lasciato collegare. Rimettilo in modalità di abbinamento e richiedimelo."),
    (r"No encuentro nada nuevo para conectar\..*",
     lambda m: "Non trovo niente di nuovo da collegare. Metti le cuffie o l'altoparlante in modalità di abbinamento (di solito tenendo premuto il pulsante) e richiedimelo."),
    # impresora
    (r"Este equipo no tiene el sistema de impresión instalado\.", lambda m: "Questo computer non ha il sistema di stampa installato."),
    (r"No hay ninguna impresora puesta\. Dime «agrega la impresora»\.",
     lambda m: "Non c'è nessuna stampante configurata. Dimmi «aggiungi la stampante»."),
    (r"Mandé una página de prueba a «(.+)»\.", lambda m: f"Ho mandato una pagina di prova a «{m[1]}»."),
    (r"No pude mandar la página de prueba\.", lambda m: "Non sono riuscita a mandare la pagina di prova."),
    # carpetas compartidas
    (r"Ya no compartes «(.+)»\.", lambda m: f"Non condividi più «{m[1]}»."),
    (r"«(.+)» no estaba compartida\.", lambda m: f"«{m[1]}» non era condivisa."),
    (r"No encuentro la carpeta «(.+)»\.", lambda m: f"Non trovo la cartella «{m[1]}»."),
    (r"No veo otros equipos en tu red \(algunos no se anuncian\)\.",
     lambda m: "Non vedo altri computer nella tua rete (alcuni non si annunciano)."),
    # programas (instalar / quitar / actualizar)
    (r"Instalado: (.+?)\. Reinicia el equipo cuando puedas para que empiece a usarlo\.",
     lambda m: f"Installato: {_lista(m[1])}. Riavvia il computer quando puoi, così inizia a usarlo."),
    (r"Instalado (.+)\.", lambda m: f"Installato {m[1]}."),
    (r"(.+) ya estaba instalado\.", lambda m: f"{m[1]} era già installato."),
    (r"«(.+)» no está instalado\.", lambda m: f"«{m[1]}» non è installato."),
    (r"Sistema al día: (\d+) actualizacion(?:es)? instaladas?\.(.*)",
     lambda m: f"Sistema aggiornato: {m[1]} {_s(m[1], 'aggiornamento installato', 'aggiornamenti installati')}."
     + (f" {m[2].strip()}" if m[2].strip() else "")),
    (r"Listo, quité (.+) de tu cuenta\.", lambda m: f"Fatto, ho tolto {m[1]} dal tuo account."),
    (r"Te recomiendo (.+)\. ¿Instalo alguno\?", lambda m: f"Ti consiglio {_lista(m[1])}. Ne installo uno?"),
    # permisos y frenos del brazo (verbos.TEXTOS)
    (r"La pantalla está bloqueada\. Desbloquéala y lo hago\.", lambda m: "Lo schermo è bloccato. Sbloccalo e lo faccio."),
    (r"Solo lo hago con alguien delante del equipo\.", lambda m: "Lo faccio solo con qualcuno davanti al computer."),
    (r"Para eso necesito antes tu «sí»\.", lambda m: "Per questo mi serve prima il tuo «sì»."),
    (r"No he entendido bien qué hay que hacer\.", lambda m: "Non ho capito bene cosa c'è da fare."),
    (r"Eso no lo puedo hacer\.", lambda m: "Questo non posso farlo."),
    (r"No ha salido bien\. Lo he dejado como estaba\.", lambda m: "Non è andata bene. L'ho lasciato com'era."),
    (r"Estoy terminando otra cosa del sistema\. En cuanto acabe, lo hago\.",
     lambda m: "Sto finendo un'altra cosa del sistema. Appena ho finito, lo faccio."),
    (r"La contraseña no se aceptó: no cambié nada\.", lambda m: "La password non è stata accettata: non ho cambiato niente."),
    (r"Eso lo hace el administrador del equipo\.", lambda m: "Questo lo fa l'amministratore del computer."),
    # pregunta de confirmación suelta y acuses
    (r"¿Lo hago\?", lambda m: "Lo faccio?"),
    (r"¿Lo instalo\?", lambda m: "Lo installo?"),
    (r"¿Cuánto y de qué\?", lambda m: "Quanto, e per cosa?"),
    (r"No tengo internet\.", lambda m: "Non ho internet."),
    (r"No entiendo esa orden\.", lambda m: "Non capisco quel comando."),
    (r"Ya hecho antes: no lo repitas\.", lambda m: "Già fatto prima: non ripeterlo."),
]

RESPUESTAS = [
    (r"Listo, tema (oscuro|claro)\.", lambda m: f"Fatto, tema {_TEMA[m[1]]}."),
    (r"Ya tienes el tema (oscuro|claro)\.", lambda m: f"Hai già il tema {_TEMA[m[1]]}."),
    (r"No he podido poner el tema (oscuro|claro)\. Prueba en Preferencias → Apariencia\.",
     lambda m: f"Non sono riuscita a mettere il tema {_TEMA[m[1]]}. Prova in Preferenze → Aspetto."),
    (r"Este equipo no tiene el tema (oscuro|claro) de Markai\.",
     lambda m: f"Questo computer non ha il tema {_TEMA[m[1]]} di Markai."),
    (r"Volumen más alto\.", lambda m: "Volume più alto."),
    (r"Volumen más bajo\.", lambda m: "Volume più basso."),
    (r"Sonido silenciado\.", lambda m: "Audio disattivato."),
    (r"Sonido activado\.", lambda m: "Audio attivato."),
    (r"Volumen al (\d+) %\.", lambda m: f"Volume al {m[1]}%."),
    (r"Quité el silencio\. Volumen al (\d+) %\.", lambda m: f"Audio riattivato. Volume al {m[1]}%."),
    (r"Volumen al (\d+) %\. El sonido está silenciado: dime «activa el sonido» para oírlo\.",
     lambda m: f"Volume al {m[1]}%. L'audio è disattivato: dimmi «riattiva l'audio» per sentirlo."),
    (r"No he podido cambiar el volumen\.", lambda m: "Non sono riuscita a cambiare il volume."),
    (r"Brillo subido\.", lambda m: "Luminosità alzata."),
    (r"Brillo bajado\.", lambda m: "Luminosità abbassata."),
    (r"El brillo ya está al máximo\.", lambda m: "La luminosità è già al massimo."),
    (r"El brillo ya está al mínimo\.", lambda m: "La luminosità è già al minimo."),
    (r"Brillo al (\d+) %\.", lambda m: f"Luminosità al {m[1]}%."),
    (r"Brillo cambiado\.", lambda m: "Luminosità cambiata."),
    (r"Listo, ya tienes (.+) en pantalla\.", lambda m: f"Fatto, ho aperto {_app(m[1])}."),
    (r"Listo, ya puedes usar (.+)\.", lambda m: f"Fatto, ora puoi usare {_app(m[1])}."),
    (r"Listo, cerré (.+)\.", lambda m: f"Fatto, ho chiuso {_app(m[1])}."),
    (r"No he podido cerrar (.+)\.", lambda m: f"Non sono riuscita a chiudere {_app(m[1])}."),
    (r"No he podido abrirlo\.", lambda m: "Non sono riuscita ad aprirlo."),
    (r"Listo, te aviso en (.+)\.", lambda m: f"Fatto, ti avviso tra {_duracion_it(m[1])}."),
    (r"Se acabó el tiempo \((.+)\)\.", lambda m: f"Tempo scaduto ({_duracion_it(m[1])})."),
    (r"Listo: (.+?) a las (\S+) te recuerdo «([^»]+)»\.(?: Para quitarlo, dime «ya no me recuerdes (.+)»\.)?",
     lambda m: f"Fatto: {_dia_it(m[1])} alle {m[2]} ti ricordo «{m[3]}»."
     + (f" Per toglierlo, dimmi «non ricordarmi più {m[4]}»." if m[4] else "")),
    (r"Listo: (.+?) te recuerdo «([^»]+)»\.(?: Para quitarlo, dime «ya no me recuerdes (.+)»\.)?",
     lambda m: f"Fatto: {_dia_it(m[1])} ti ricordo «{m[2]}»."
     + (f" Per toglierlo, dimmi «non ricordarmi più {m[3]}»." if m[3] else "")),
    (r"Pantalla bloqueada\.", lambda m: "Schermo bloccato."),
    (r"Bluetooth encendido\.", lambda m: "Bluetooth acceso."),
    (r"No hay bluetooth en este equipo\.", lambda m: "Questo computer non ha il bluetooth."),
    (r"Captura guardada en (.+)/Capturas \((.+)\)\.", lambda m: f"Screenshot salvato in {m[1]}/Capturas ({m[2]})."),
    (r"(?:Son las|Es la) (\d{1,2}):(\d{2})\.",
     lambda m: f"È l'una e {m[2]}." if m[1] == "1" else f"Sono le {m[1]}:{m[2]}."),
    (r"Hoy es (\w+), (\d{1,2}) de (\w+) de (\d{4})\.",
     lambda m: f"Oggi è {_DIAS.get(m[1], m[1])} {m[2]} {_MESES.get(m[3], m[3])} {m[4]}."),
    *_NUEVAS,
    (r"Listo\.", lambda m: "Fatto."),
    (r"Hecho\.", lambda m: "Fatto."),
]
RESPUESTAS = [(re.compile(a + r"$"), b) for a, b in RESPUESTAS]
# Señales de que un texto sigue en español (solo para apuntar lo que falta por traducir; sin palabras que también
# existen en italiano: la, lo, un, una, con, te, tu, che…)
_ESPANOL = re.compile(r"[ñ¿¡áíóú]|\b(?:el|los|las|ya|está|por|para|no he|listo|hay|veo|puedo|tienes|ahora|este|esta|"
                      r"equipo|cerca|dime|tengo|una vez|pantalla|cuando|puedes|hecho)\b", re.I)


def _una(t):
    for regla, hacer in RESPUESTAS:
        m = regla.match(t)
        if m:
            return hacer(m)
    return None


def a_italiano(texto):
    """Una respuesta fija en español → en italiano. Varias frases seguidas se traducen una a una. Lo que no está en la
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
                registro.info("italiano: sin traducir: %s", t[:200])
            return salida
    if _ESPANOL.search(t):
        registro.info("italiano: sin traducir: %s", t[:200])
    return texto
