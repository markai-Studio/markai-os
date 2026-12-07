# SPDX-License-Identifier: GPL-3.0-or-later
"""repetir · recordatorios que se repiten (JC 16/11): «cada lunes a las 8 recuérdame sacar la basura», «todos los días
a las 7 tomar la pastilla», «el 5 de cada mes pagar el arriendo», «cada 2 horas tomar agua».

Como el recordatorio de una vez (brazo.BrazoSesion._sistema_recordatorio), es un temporizador de systemd de la
persona, que sobrevive a reiniciar (Persistent=true: si el equipo estaba apagado a esa hora, suena al encender). La
línea OnCalendar la arma SIEMPRE este código con piezas ya comprobadas (días, horas en cifras): nada de lo que diga la
IA o la persona llega tal cual al archivo del temporizador.

Lo de menos de una hora no se pone (para eso está el temporizador); «cada N horas» va de 8 a. m. a 9 p. m. (un pitido
a las 2 de la madrugada no ayuda a nadie).
"""
import re
import unicodedata

import fechas

DIAS = [("lunes", "Mon"), ("martes", "Tue"), ("miercoles", "Wed"), ("jueves", "Thu"), ("viernes", "Fri"),
        ("sabado", "Sat"), ("domingo", "Sun")]
DIAS_BONITOS = {"lunes": "lunes", "martes": "martes", "miercoles": "miércoles", "jueves": "jueves",
                "viernes": "viernes", "sabado": "sábado", "domingo": "domingo"}
NUMEROS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
           "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15, "veinte": 20, "treinta": 30}
DESDE, HASTA = 8, 21   # «cada N horas»: de 8 a. m. a 9 p. m.


def _sin_tildes(texto):
    return "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")


def _hora_bonita(h, m):
    return f"{h % 12 or 12}:{m:02d} {'a. m.' if h < 12 else 'p. m.'}"


def _hora(hora):
    """«08:00», «8», «a las 8 de la noche», «7 pm» → (h, m) o None."""
    t = _sin_tildes(hora).strip()
    if not t:
        return None
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(?::00)?", t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        return (h, mi) if h < 24 and mi < 60 else None
    return fechas.hora(t if re.match(r"\ba (?:las?|la)\b|\bal? ", t) else "a las " + t)


def con_periodo(h, cada, hora_dicha=""):
    """«Todas las noches a las 10» son las 10 p. m.; «cada mañana a las 6», las 6 a. m.; «a las 12 de la noche», las
    12 a. m. (revisión 16/11). Solo si la hora no dice ya su franja (a. m., p. m., de la tarde…)."""
    if not h:
        return h
    hh, mm = h
    c, dicho = _sin_tildes(cada), _sin_tildes(hora_dicha)
    if re.search(r"\b(?:am|pm|a\. ?m|p\. ?m|de la (?:manana|tarde|noche|madrugada))\b", dicho):
        return h
    if re.search(r"\bnoches?\b", c) and hh == 12:
        return 0, mm
    if re.search(r"\b(?:noches?|tardes?)\b", c) and 1 <= hh < 12:
        return hh + 12, mm
    if re.search(r"\bmananas?\b", c) and 13 <= hh <= 18:   # fechas.hora pone «a las 6» por la tarde
        return hh - 12, mm
    return h


def _numero(texto):
    texto = str(texto or "").strip()
    return int(texto) if texto.isdigit() else NUMEROS.get(texto)


# «cada 15 días», «cada dos semanas», «un día sí y otro no»: el calendario de systemd no cuenta días seguidos
# («*-*-01/15» es el 1 y el 16 de cada mes, no cada 15 días). Revisión pre-ISO 17/11: se volvían «todos los días». Se
# pregunta por algo que sí se puede poner fijo.
CADA_N = re.compile(r"\bcada (?:(?:\d{1,3}|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|quince|veinte"
                    r"|treinta) (?:dias|semanas)|tercer dia|otro dia)\b|\bquincena(?:l|s)?\b|\bdia (?:si|de por medio)\b"
                    r"|\bdia por medio\b|\bdias? alternos?\b|\binterdiari")
_FRANJA = re.compile(r"\b(?:am|pm|a\. ?m|p\. ?m|manana|mananas|tarde|tardes|noche|noches|madrugada|mediodia|medianoche)\b")


def hora_dudosa(hora, cada=""):
    """«a las 6» (o «6», «6:30») sin decir si de la mañana o de la tarde, de 1 a 6: None si está clara; si no, la hora
    dicha («6:30») para preguntar. «06:00» o «18:00» (como las escribe la IA) están claras (revisión pre-ISO 17/11:
    «todos los días a las 6 meditar» quedaba a las 6 de la tarde)."""
    t, c = _sin_tildes(hora).strip(), _sin_tildes(cada)
    if not t or _FRANJA.search(t) or _FRANJA.search(c):
        return None
    m = re.fullmatch(r"(?:a las? )?([1-6])(?:[:.h ](\d{2}))?( y (?:media|cuarto))?", t)
    if not m:
        return None
    return m.group(1) + (f":{m.group(2)}" if m.group(2) else "") + (m.group(3) or "")


def calendario(cada, hora=""):
    """(«lunes», «08:00») → («Mon *-*-* 08:00:00», «cada lunes a las 8:00 a. m.»); si falta algo, (None, pregunta)."""
    c = re.sub(r"\s+", " ", _sin_tildes(cada)).strip(" .,")
    if CADA_N.search(c):
        return None, ("Cada tantos días no lo puedo poner fijo. ¿Te sirve «el 1 y el 15 de cada mes» (dímelo como dos "
                      "recordatorios), «cada lunes» o «todos los días»?")
    dudosa = hora_dudosa(hora, c)
    if dudosa:
        return None, f"¿A las {dudosa} de la mañana o de la tarde?"
    h = con_periodo(_hora(hora), c, hora) if hora else None
    if not c:
        return None, "¿Cada cuánto te lo recuerdo? Por ejemplo: «cada lunes», «todos los días» o «el 5 de cada mes»."
    m = re.search(r"(?:(\d{1,3}|un|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|quince|veinte"
                  r"|treinta) )?(hora|horas|minuto|minutos|min)\b", c)
    if m and not any(d in c for d, _ in DIAS):
        if m.group(2).startswith("min"):
            return None, ("Menos de una hora no lo pongo como recordatorio fijo. Para algo cercano dime, por ejemplo, "
                          "«avísame en 20 minutos».")
        n = _numero(m.group(1)) if m.group(1) else 1
        if not n or not 1 <= n <= 12:
            return None, "Cada cuántas horas: de 1 a 12."
        horas = ",".join(f"{x:02d}" for x in range(DESDE, HASTA + 1, n))
        return f"*-*-* {horas}:00:00", ("cada hora" if n == 1 else f"cada {n} horas") + \
            f" (de {_hora_bonita(DESDE, 0)} a {_hora_bonita(HASTA, 0)})"
    if re.search(r"\bultimo dia\b|\bfin de mes\b|\bfinal de(?: cada)? mes\b", c):
        h = h or (9, 0)
        return f"*-*~01 {h[0]:02d}:{h[1]:02d}:00", f"el último día de cada mes a las {_hora_bonita(*h)}"
    m = re.search(r"\b(\d{1,2})\b", c) if re.search(r"\bmes(?:es)?\b|\bdia \d", c) or re.fullmatch(r"(?:todos )?(?:el |los )?(?:dia )?\d{1,2}", c) else None
    if m:
        dia = int(m.group(1))
        if not 1 <= dia <= 28:
            return None, ("Ese día no lo tienen todos los meses. Para fin de mes dime «el último día de cada mes»."
                          if 29 <= dia <= 31 else "¿Qué día del mes? Del 1 al 28.")
        h = h or (9, 0)   # sin hora: a las 9 de la mañana de ese día (como los recordatorios de una vez)
        return f"*-*-{dia:02d} {h[0]:02d}:{h[1]:02d}:00", f"el {dia} de cada mes a las {_hora_bonita(*h)}"
    dias = []
    if re.search(r"entre semana|lunes a viernes|dias habiles|dias de semana|de semana$", c) and "fin" not in c:
        dias = ["lunes", "martes", "miercoles", "jueves", "viernes"]
        nombre = "de lunes a viernes"
    elif re.search(r"\bfine?s? de semana\b", c):
        dias = ["sabado", "domingo"]
        nombre = "los sábados y domingos"
    else:
        dias = [d for d, _ in DIAS if re.search(rf"\b{d}s?\b", c)]
        nombre = "cada " + " y ".join(DIAS_BONITOS[d] for d in dias) if dias else ""
    if dias:
        if not h:
            return None, "¿A qué hora te lo recuerdo?"
        codigos = ",".join(cod for d, cod in DIAS if d in dias)
        return f"{codigos} *-*-* {h[0]:02d}:{h[1]:02d}:00", f"{nombre} a las {_hora_bonita(*h)}"
    if re.search(r"\b(?:dia|dias|diario|diaria|diariamente|manana|mananas|tarde|tardes|noche|noches|siempre)\b", c):
        if not h:
            return None, "¿A qué hora te lo recuerdo cada día?"
        return f"*-*-* {h[0]:02d}:{h[1]:02d}:00", f"todos los días a las {_hora_bonita(*h)}"
    if re.search(r"\bsemana\b", c):
        return None, "¿Qué día de la semana? Por ejemplo: «cada lunes a las 8»."
    return None, "¿Cada cuánto te lo recuerdo? Por ejemplo: «cada lunes», «todos los días» o «el 5 de cada mes»."


# ── lo que se entiende sin IA (rapido) ──
_DIA = r"(?:lunes|martes|miercoles|jueves|viernes|sabados?|domingos?)"
_N = r"(?:\d{1,2}|un|una|dos|tres|cuatro|cinco|seis|ocho|doce)"
VERBO = re.compile(r"\b(?:recuerdame|recuerdeme|recordarme|acuerdame|acuerdeme|avisame|aviseme|ponme un recordatorio"
                   r"|pon un recordatorio|crea(?:me)? un recordatorio|hazme un recordatorio)\b(?:\s+(?:que|de|para|a))?")
MARCAS = [
    re.compile(rf"\b(?:cada|todos los|todas las)\s+(?:{_N}\s+)?(?:horas?|minutos?)\b"),
    re.compile(r"\b(?:el|los)\s+(?:dia\s+)?\d{1,2}\s+de\s+cada\s+mes\b|\bcada\s+mes\s+el\s+(?:dia\s+)?\d{1,2}\b"
               r"|\btodos los (?:dias\s+)?\d{1,2}\s+de\s+cada\s+mes\b|\btodos los\s+\d{1,2}\b"
               r"|\b(?:el\s+)?ultimo dia de(?: cada)? mes\b|\bcada fin de mes\b"),
    re.compile(r"\b(?:de lunes a viernes|entre semana|(?:los )?dias habiles|(?:los |cada )?fin(?:es)? de semana)\b"),
    re.compile(rf"\b(?:cada|todos los|todas los|los)\s+{_DIA}(?:\s*(?:,|y)\s*(?:los\s+)?{_DIA})*\b"),
    re.compile(r"\b(?:todos los dias|todas las (?:mananas|tardes|noches)|cada (?:dia|manana|tarde|noche)"
               r"|diariamente|a diario)\b"),
]
HORA = re.compile(r"\b(?:a las?|a la) \d{1,2}(?:[:.h ]\d{2})?(?: y (?:media|cuarto))?(?:\s*(?:am|pm|a\. ?m\.|p\. ?m\."
                  r"|de la manana|de la tarde|de la noche|de la madrugada))?\b|\bal mediodia\b|\ba medianoche\b")
QUITAR = re.compile(r"(?:quita(?:me)?|borra(?:me)?|elimina(?:me)?|cancela(?:me)?|desactiva|apaga)(?: el| la| mi)?"
                    r" (?:recordatorio|alarma|aviso)(?: de| del| para| que dice)? (?P<que>.+?)(?: por favor)?"
                    r"|ya no me (?:recuerdes|avises|recuerde|avise)(?: de| que| lo de)? (?P<que2>.+?)(?: por favor)?"
                    r"|no me (?:recuerdes|avises) mas(?: de| que| lo de)? (?P<que3>.+?)(?: por favor)?")


def entender(texto):
    """«cada lunes a las 8 recuérdame sacar la basura» → («hacer», «sistema», «repetir», {cada, hora, que});
    «ya no me recuerdes sacar la basura» → («hacer», «sistema», «quitar_recordatorio», {que}); si no, None."""
    original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(texto))).strip(" ¿?¡!.")
    sin = "".join(unicodedata.normalize("NFD", c)[0] for c in original).lower()   # ñ → n, letra por letra
    if len(sin) > 300:
        return None
    m = QUITAR.fullmatch(sin)
    if m:
        g = "que" if m.group("que") else "que2" if m.group("que2") else "que3"
        que = original[m.start(g):m.end(g)].strip(" ,.:;«»\"'")
        return ("hacer", "sistema", "quitar_recordatorio", {"que": que})
    verbo = VERBO.search(sin)
    if not verbo:
        return None
    marca = next((x for x in (p.search(sin) for p in MARCAS) if x), None)
    if not marca:
        return None
    quitar = [(verbo.start(), verbo.end()), (marca.start(), marca.end())]
    hora = HORA.search(sin)
    if hora:
        quitar.append((hora.start(), hora.end()))
    queda = [True] * len(original)
    for a, b in quitar:
        queda[a:b] = [False] * (b - a)
    que = re.sub(r"\s+", " ", "".join(c for i, c in enumerate(original) if queda[i])).strip(" ,.:;")
    que = re.sub(r"^(?:(?:que|de|a|para|y)\s+)+", "", que, flags=re.I).strip(" ,.:;")
    if len(que) < 2 or re.search(r"\b(?:y|luego|despues) (?:abre|pon|apaga|cierra|busca)\b", _sin_tildes(que)):
        return None
    cada = marca.group(0)
    if CADA_N.search(sin):   # «cada 15 días…»: que lo pregunte calendario()
        cada = CADA_N.search(sin).group(0)
    if hora and hora_dudosa(hora.group(0), cada):   # «a las 6» sin franja: tal cual, para que se pregunte
        return ("hacer", "sistema", "repetir", {"cada": cada, "hora": hora.group(0), "que": que[:200]})
    h = con_periodo(fechas.hora(hora.group(0)), cada, hora.group(0)) if hora else None
    return ("hacer", "sistema", "repetir", {"cada": cada, "hora": f"{h[0]:02d}:{h[1]:02d}" if h else "",
                                            "que": que[:200]})
