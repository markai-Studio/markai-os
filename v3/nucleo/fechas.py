# SPDX-License-Identifier: GPL-3.0-or-later
"""Convierte expresiones de fecha en español («pasado mañana», «el martes que viene», «jueves 29») en fechas.

Las IAs pequeñas se equivocan contando días; aquí lo cuenta el programa. Si no entiende la expresión,
devuelve None y el agente pregunta en vez de inventar.
"""
import datetime
import re
import unicodedata

DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
NUMEROS = {"un": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "diez": 10,
           "quince": 15}


def _limpio(texto):
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")


def _siguiente_dia_del_mes(hoy, dia):
    fecha = hoy
    for _ in range(62):
        if fecha.day == dia and fecha >= hoy:
            return fecha
        fecha += datetime.timedelta(1)
    return None


def resolver(expresion, hoy=None):
    hoy = hoy or datetime.date.today()
    t = _limpio(expresion)
    t = re.sub(r"\b(por|de|a) la manana\b", " ", t)  # «el lunes por la mañana» no es «mañana»

    if "pasado manana" in t:
        return hoy + datetime.timedelta(2)
    if "manana" in t:
        return hoy + datetime.timedelta(1)
    if re.search(r"\bhoy\b", t):
        return hoy

    m = re.search(r"dentro de (\d+|\w+) (dia|dias|semana|semanas)\b", t)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else NUMEROS.get(m.group(1))
        if n:
            return hoy + datetime.timedelta(n * (7 if m.group(2).startswith("semana") else 1))

    m = re.search(r"\b(\d{1,2}) de (" + "|".join(MESES) + r")(?: de (\d{4}))?", t)
    if m:
        mes = MESES.index(m.group(2)) + 1
        anio = int(m.group(3)) if m.group(3) else hoy.year
        fecha = datetime.date(anio, mes, int(m.group(1)))
        if not m.group(3) and fecha < hoy:
            fecha = fecha.replace(year=anio + 1)
        return fecha

    m = re.search(r"\b(" + "|".join(DIAS) + r")\b(?:\s+(?:dia\s+)?(\d{1,2})\b)?", t)
    if m:
        semana = DIAS.index(m.group(1))
        if m.group(2):  # «jueves 29»: manda el número; el día de la semana solo confirma
            fecha = _siguiente_dia_del_mes(hoy, int(m.group(2)))
            return fecha if fecha and fecha.weekday() == semana else None
        faltan = (semana - hoy.weekday()) % 7
        if faltan == 0:
            faltan = 7  # «el sábado» dicho un sábado es el siguiente
        return hoy + datetime.timedelta(faltan)

    m = re.search(r"\bel (?:dia )?(\d{1,2})\b", t)
    if m:
        return _siguiente_dia_del_mes(hoy, int(m.group(1)))
    return None


def hora(expresion, madrugar=False):
    """«a las 9», «a las 9:30», «a las 3 de la tarde», «a las 8 pm», «al mediodía» → (hora, minuto) o None.
    madrugar: es una alarma o «despiértame»; «a las 6» sin más es de la mañana (JC 23/11)."""
    t = _limpio(expresion)
    if re.search(r"\bal? (?:mediodia|medio dia)\b", t):
        return 12, 0
    if re.search(r"\ba (?:la )?medianoche\b", t):
        return 0, 0
    m = re.search(r"\ba las? (\d{1,2})(?:[:.h ](\d{2}))?(?: y (media|cuarto))?(?:\s*(am|a\.? ?m\.?|pm|p\.? ?m\.?"
                  r"|de la manana|de la tarde|de la noche|de la madrugada))?", t)
    if not m:
        return None
    h, minuto = int(m.group(1)), int(m.group(2) or 0)
    minuto = {"media": 30, "cuarto": 15}.get(m.group(3), minuto)
    franja = (m.group(4) or "").replace(".", "").replace(" ", "")
    if franja == "delanoche" and h == 12:   # «a las 12 de la noche» es la medianoche (revisión 16/11)
        h = 0
    elif franja in ("pm", "delatarde", "delanoche") and h < 12:
        h += 12
    if franja in ("am", "delamanana", "delamadrugada") and h == 12:
        h = 0
    if not franja and 1 <= h <= 6 and not madrugar:  # «a las 3» sin más: de la tarde (nadie pide un recordatorio a las 3 de la mañana)
        h += 12
    return (h, minuto) if 0 <= h < 24 and 0 <= minuto < 60 else None


def momento(expresion, ahora=None, madrugar=False):
    """Día + hora de un recordatorio → datetime en el futuro, o None. Sin día: hoy si aún no pasó, si no mañana.
    Sin hora: las 9 de la mañana de ese día."""
    ahora = ahora or datetime.datetime.now()
    t = _limpio(expresion)
    m = re.search(r"\ben (\d+|\w+) (minuto|minutos|hora|horas)\b", t)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else NUMEROS.get(m.group(1))
        if n:
            return ahora + datetime.timedelta(minutes=n * (60 if m.group(2).startswith("hora") else 1))
    dia, h = resolver(t, ahora.date()), hora(t, madrugar)
    if dia is None and h is None:
        return None
    h = h or (9, 0)
    cuando = datetime.datetime.combine(dia or ahora.date(), datetime.time(*h))
    if dia is None and cuando <= ahora:
        cuando += datetime.timedelta(1)
    return cuando if cuando > ahora else None
