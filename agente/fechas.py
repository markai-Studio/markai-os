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
