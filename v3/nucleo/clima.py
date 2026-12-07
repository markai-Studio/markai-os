# SPDX-License-Identifier: GPL-3.0-or-later
"""clima · el tiempo de ahora en una ciudad, directo y corto (JC 19/11).

JC 19/11: «¿cuál es el clima en Cali, Colombia?» pidió «¿lo hago?» y contestó con lo que dice Wikipedia de Cali. El
clima no es una búsqueda: se pregunta a un servicio del tiempo y se contesta en una frase («En Cali: 24 °C, nublado»).

Por qué Open-Meteo (open-meteo.com) y no wttr.in ni el buscador:
  - gratis y sin cuenta ni llave (nada que cobre ni que la persona tenga que crear), con licencia CC BY 4.0;
  - trae su buscador de ciudades (geocoding-api.open-meteo.com) en español, con el país: «Cali, Colombia» sale bien;
  - contesta con NÚMEROS y un código del tiempo (WMO), no con texto: la frase la escribe Markai con sus palabras, así
    que no entra nada de fuera que la IA pudiera tomar por una orden (no cuenta como «leído de fuera»);
  - wttr.in es un proyecto personal con límites de uso y texto libre; el buscador traía enciclopedias, no el tiempo.
Solo sale del equipo el nombre de la ciudad (los frenos miran que lo dijera la persona tras leer algo de fuera).
"""
import json
import re
import unicodedata
import urllib.parse
import urllib.request

CIUDADES = "https://geocoding-api.open-meteo.com/v1/search"
TIEMPO = "https://api.open-meteo.com/v1/forecast"
ESPERA = 8

# códigos WMO (los que usa Open-Meteo) → cómo se dice
CODIGOS = {
    0: "despejado", 1: "casi despejado", 2: "parcialmente nublado", 3: "nublado", 45: "con niebla", 48: "con niebla",
    51: "con llovizna suave", 53: "con llovizna", 55: "con llovizna fuerte", 56: "con llovizna helada",
    57: "con llovizna helada", 61: "con lluvia suave", 63: "con lluvia", 65: "con lluvia fuerte",
    66: "con lluvia helada", 67: "con lluvia helada", 71: "con nieve suave", 73: "con nieve", 75: "con nieve fuerte",
    77: "con granizo fino", 80: "con chubascos suaves", 81: "con chubascos", 82: "con chubascos fuertes",
    85: "con nieve", 86: "con nieve fuerte", 95: "con tormenta", 96: "con tormenta y granizo",
    99: "con tormenta y granizo",
}


def _plano(texto):
    return "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")


def _limpio(texto, tope=60):
    """Lo que viene de fuera (el nombre de la ciudad), solo letras, espacios y poco más: nunca una «orden»."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s,.'-]", "", str(texto or ""))).strip()[:tope]


def _bajar(url, params):
    pedido = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": "markai-libre"})
    with urllib.request.urlopen(pedido, timeout=ESPERA) as r:
        return json.loads(r.read(300_000).decode("utf-8", errors="replace"))


def separar(lugar):
    """«Cali, Colombia» → («Cali», «colombia»); «Madrid España» no se corta (podría ser el nombre)."""
    lugar = re.sub(r"\s+", " ", str(lugar or "")).strip(" .,;:¿?¡!")
    lugar = re.sub(r"^(?:la ciudad de|el pueblo de|el municipio de)\s+", "", lugar, flags=re.I)
    if "," in lugar:
        nombre, _, pista = lugar.partition(",")
        return nombre.strip(), _plano(pista.strip())
    return lugar, ""


def ciudad(lugar):
    """El sitio de Open-Meteo para lo que dijo («Cali, Colombia»): (dict con name, country, latitude…, el nombre que
    dio con él: «Cali») o (None, "")."""
    nombre, pista = separar(lugar)
    if len(nombre) < 2:
        return None, ""
    # dictado no trae comas: «cali colombia», «la paz bolivia». Si el nombre entero no sale, las últimas palabras
    # son la pista (el país o el departamento)
    palabras = nombre.split()
    intentos = [(nombre, pista)] + ([] if pista else [(" ".join(palabras[:-n]), _plano(" ".join(palabras[-n:])))
                                                      for n in (1, 2) if len(palabras) > n])
    for nombre, pista in intentos:
        resultados = _bajar(CIUDADES, {"name": nombre, "count": 10, "language": "es", "format": "json"}).get(
            "results") or []
        if pista:
            con_pista = [r for r in resultados if pista in _plano(r.get("country", ""))
                         or pista in _plano(r.get("admin1", "")) or pista == _plano(r.get("country_code", ""))]
            if not con_pista and len(intentos) > 1 and (nombre, pista) != intentos[0]:
                continue   # «cali colombia» → «cali» + «colombia» solo vale si de verdad está en Colombia
            resultados = con_pista or resultados
        if resultados:
            return resultados[0], nombre
    return None, ""


def _grados(x):
    return f"{round(float(x))} °C"


def frase(dicho, sitio, datos, cuando="hoy"):
    """La respuesta en una o dos frases cortas («En Cali: 24 °C, nublado. Hoy entre 20 y 28 °C; lluvia: 40 %.»)."""
    nombre = _limpio(sitio.get("name", ""))
    pedido = _limpio(separar(dicho)[0]).title() if dicho else ""
    # se nombra como lo dijo la persona si es el mismo sitio («Cali» y no «Santiago de Cali»); si no, con su país
    sitio_plano = _plano(nombre)
    if pedido and _plano(pedido) in sitio_plano and len(sitio_plano) == len(nombre):
        inicio = sitio_plano.index(_plano(pedido))
        donde = nombre[inicio:inicio + len(pedido)]   # con las tildes y mayúsculas de verdad («Medellín»)
    else:
        pais = _limpio(sitio.get("country", ""), 40)
        donde = f"{nombre}, {pais}" if pais else nombre
    diario = datos.get("daily") or {}
    if cuando == "mañana" and len(diario.get("time") or []) > 1:
        cielo = CODIGOS.get(int(diario["weather_code"][1]), "")
        lluvia = diario.get("precipitation_probability_max", [None, None])[1]
        texto = (f"Mañana en {donde}: entre {round(float(diario['temperature_2m_min'][1]))} y "
                 f"{_grados(diario['temperature_2m_max'][1])}" + (f", {cielo}" if cielo else "") + ".")
        return texto + (f" Probabilidad de lluvia: {int(lluvia)} %." if lluvia is not None else "")
    ahora = datos.get("current") or {}
    cielo = CODIGOS.get(int(ahora.get("weather_code", -1)), "")
    texto = f"En {donde}: {_grados(ahora['temperature_2m'])}" + (f", {cielo}" if cielo else "") + "."
    sensacion = ahora.get("apparent_temperature")
    if sensacion is not None and abs(float(sensacion) - float(ahora["temperature_2m"])) >= 3:
        texto = texto[:-1] + f" (se siente como {_grados(sensacion)})."
    if diario.get("time"):
        lluvia = (diario.get("precipitation_probability_max") or [None])[0]
        texto += (f" Hoy entre {round(float(diario['temperature_2m_min'][0]))} y {_grados(diario['temperature_2m_max'][0])}"
                  + (f"; lluvia: {int(lluvia)} %." if lluvia is not None else "."))
    return texto


def consultar(lugar, cuando="hoy"):
    """(texto, ok, motivo). `lugar` como lo dijo la persona; `cuando`: «hoy» (lo de ahora) o «mañana»."""
    lugar = str(lugar or "").strip()
    if not lugar:
        return ("¿De qué ciudad? Dime, por ejemplo, «el clima en Cali». Si me dices dónde vives, lo recuerdo.", False,
                "falta_dato")
    try:
        sitio, dicho = ciudad(lugar)
        if not sitio:
            return f"No encuentro la ciudad «{_limpio(lugar)}». Dímela de otra forma, por ejemplo «Cali, Colombia».", \
                False, "falta_dato"
        datos = _bajar(TIEMPO, {
            "latitude": sitio["latitude"], "longitude": sitio["longitude"],
            "current": "temperature_2m,apparent_temperature,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
            "timezone": "auto", "forecast_days": 2})
        return frase(dicho, sitio, datos, "mañana" if _plano(cuando).startswith("manana") else "hoy"), True, ""
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return "No pude mirar el clima ahora (el servicio del tiempo no contestó). Prueba en un momento.", False, "web"
