# SPDX-License-Identifier: GPL-3.0-or-later
"""pronunciar.py · el texto, listo para oírse con la voz del equipo (Piper, v3/sistema/voz_local.py).

La voz lee letra a letra lo que le llega: «1.000 €» o «PDF» salen mal, y un emoji o «✔» se leen como ruido. Aquí se
pasa a palabras lo que una persona diría en voz alta (español de Colombia, el primer mercado):
  · «Markai» → «Markái» (el acento donde lo dice JC) y «Markai OS» → «Markái o ese».
  · números con sus puntos de miles («1.000» → «mil»; «3,5» → «tres coma cinco»), horas («10:30» → «diez y treinta»;
    «8:00 p. m.» → «ocho de la noche»), monedas («$20.000» → «veinte mil pesos»; «1.000 €» → «mil euros»;
    «US$ 5» → «cinco dólares»), porcentajes, grados y fechas cortas («26/11» → «veintiséis de noviembre»).
  · siglas deletreadas («PDF» → «pe de efe»), salvo las que se dicen como palabra («ONU», «wifi»).
  · fuera emojis, ✔/✓/✗, viñetas, marcas de formato (**negrita**, `código`, # títulos) y enlaces.
Nada de esto cambia lo que se ve escrito: solo lo que se oye.
"""
import re
import unicodedata

UNIDADES = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis "
            "diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco "
            "veintiséis veintisiete veintiocho veintinueve").split()
DECENAS = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "ochenta", 9: "noventa"}
CENTENAS = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos", 6: "seiscientos",
            7: "setecientos", 8: "ochocientos", 9: "novecientos"}
MESES = ("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre").split()
LETRAS = {"A": "a", "B": "be", "C": "ce", "D": "de", "E": "e", "F": "efe", "G": "ge", "H": "hache", "I": "i",
          "J": "jota", "K": "ka", "L": "ele", "M": "eme", "N": "ene", "Ñ": "eñe", "O": "o", "P": "pe", "Q": "cu",
          "R": "erre", "S": "ese", "T": "te", "U": "u", "V": "ve", "W": "doble ve", "X": "equis", "Y": "ye",
          "Z": "zeta"}
# Siglas que se dicen como palabra (o que ya suenan bien); el resto se deletrea
COMO_PALABRA = {"ONU", "OTAN", "OEA", "UNESCO", "SIM", "PIN", "LED", "IVA", "DIAN", "EPS", "SENA", "ICETEX", "NASA",
                "FIFA", "OK", "WIFI", "RAM", "ROM", "SOAT", "RUT", "NIT", "COVID", "UCI", "ARL", "IPS"}
# … y las que tienen su forma de decirse
DICHAS = {"OK": "okey", "IA": "i a", "USB": "u ese be", "WIFI": "wifi", "WI-FI": "wifi", "GB": "gigas", "MB": "megas",
          "KB": "kas", "TB": "teras", "GHZ": "gigahercios", "MHZ": "megahercios", "KM": "kilómetros",
          "KG": "kilos", "CM": "centímetros", "MM": "milímetros", "IVA": "iva", "PIN": "pin", "SIM": "sim",
          "RAM": "ram", "LED": "led", "OS": "o ese", "PC": "pe ce", "TV": "te ve", "HD": "hache de",
          "CPU": "ce pe u", "QR": "cu erre", "WHATSAPP": "guasap"}
# palabras femeninas frecuentes: «1 hora» → «una hora», «21 personas» → «veintiuna personas»
FEMENINAS = re.compile(r"(?:hora|persona|vez|semana|foto|página|pagina|carpeta|canción|cancion|tarea|cita|alarma|"
                       r"llamada|copia|nota|imagen|aplicación|aplicacion|app|cuenta|factura|reunión|reunion|libra|"
                       r"tarjeta|línea|linea|ventana|pestaña|impresora|pantalla|tecla|letra|palabra|frase|cosa|"
                       r"actualización|actualizacion|descarga|unidad|memoria|noche|tarde|mañana|manana|"
                       r"gigas?|megas?|teras?|semanas)s?\b|veces\b", re.I)


def _menor_mil(n):
    if n < 30:
        return UNIDADES[n]
    if n < 100:
        d, u = divmod(n, 10)
        return DECENAS[d] + (f" y {UNIDADES[u]}" if u else "")
    if n == 100:
        return "cien"
    c, r = divmod(n, 100)
    return CENTENAS[c] + (f" {_menor_mil(r)}" if r else "")


def numero(n):
    """Un entero (≥ 0) en palabras: 1000 → «mil», 21000 → «veintiún mil», 2026 → «dos mil veintiséis»."""
    n = int(n)
    if n < 1000:
        return _menor_mil(n)
    if n >= 10 ** 15:   # cifras de verdad largas (un número de serie): de una en una
        return " ".join(UNIDADES[int(c)] for c in str(n))
    partes = []
    for valor, uno, varios in ((10 ** 12, "un billón", "billones"), (10 ** 6, "un millón", "millones")):
        if n >= valor:
            q, n = divmod(n, valor)
            partes.append(uno if q == 1 else f"{_apocope(numero(q))} {varios}")
    if n >= 1000:
        q, n = divmod(n, 1000)
        partes.append("mil" if q == 1 else f"{_apocope(_menor_mil(q))} mil")
    if n:
        partes.append(_menor_mil(n))
    return " ".join(partes)


def _apocope(palabras, femenino=False):
    """«veintiuno» delante de un nombre: «veintiún» («veintiuna» si es femenino); «uno» → «un» / «una»."""
    if femenino:
        return re.sub(r"(?:uno|ún)$", "una", re.sub(r"veintiuno$", "veintiuna", palabras))
    return re.sub(r"veintiuno$", "veintiún", re.sub(r"\buno$", "un", palabras))


def _entero(cifras):
    """«1.000», «20.000», «1,000,000» o «1000» → entero (los puntos y comas de miles, fuera)."""
    return int(re.sub(r"[.,\s]", "", cifras))


def _decimal(texto):
    """«3,5» → «tres coma cinco»; «1.25» (escrito a la inglesa) → «uno punto veinticinco»."""
    m = re.fullmatch(r"(\d+)([.,])(\d+)", texto)
    if not m:
        return numero(_entero(texto))
    entero, signo, resto = m.groups()
    dichos = numero(resto) if not resto.startswith("0") else " ".join(UNIDADES[int(c)] for c in resto)
    return f"{numero(int(entero))} {'coma' if signo == ',' else 'punto'} {dichos}"


# un número con miles (1.000 / 20.000 / 1,000,000) o decimal (3,5) o entero
_NUM = r"\d{1,3}(?:[.,]\d{3})+(?![.,]?\d)|\d+(?:[.,]\d+)?"


def _cantidad(cifras, siguiente=""):
    """La cifra tal cual va en el texto → palabras (con su género si la sigue un nombre)."""
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", cifras):
        dicho = numero(_entero(cifras))
    elif re.fullmatch(r"\d+[.,]\d+", cifras):
        return _decimal(cifras)
    else:
        dicho = numero(int(cifras))
    if siguiente and re.match(r"\s*[^\W\d_]", siguiente):
        return _apocope(dicho, bool(FEMENINAS.match(siguiente.strip())))
    return dicho


def _hora(h, m, sufijo=""):
    h, m = int(h), int(m)
    momento = ""
    if sufijo:
        tarde = sufijo.lower().startswith("p")
        if tarde:
            momento = " de la tarde" if h % 12 < 7 and h % 12 != 0 else " de la noche"
            momento = " del mediodía" if h == 12 else momento
        else:
            momento = " de la mañana" if h % 12 >= 5 else (" de la madrugada" if h % 12 else " de la noche")
        h = h % 12 or 12
    hora = "una" if h in (1, 13) else ("veintiuna" if h == 21 else numero(h))
    if m == 0:
        return f"{hora}{' en punto' if not momento else ''}{momento}"
    if m == 30:
        return f"{hora} y media{momento}" if momento else f"{hora} y treinta"
    if m == 15:
        return f"{hora} y cuarto{momento}" if momento else f"{hora} y quince"
    return f"{hora} y {numero(m)}{momento}"


_EMOJI = re.compile("[←-⇿⌀-⏿①-➿⤀-⥿⬀-⯿〰〽㊗㊙"
                    "\U0001f000-\U0001faff︎️‍⃣]")


def _sin_simbolos(t):
    """Fuera emojis, ✔/✓/✗, flechas y viñetas (se leen como ruido o con su nombre en inglés)."""
    t = _EMOJI.sub(" ", t)
    return "".join(c if c == "°" or unicodedata.category(c) not in ("So", "Sk", "Co", "Cs") else " " for c in t)


def _sigla(m):
    palabra = m.group(0)
    clave = palabra.upper()
    if clave in DICHAS:
        return DICHAS[clave]
    if clave in COMO_PALABRA:
        return palabra.lower()
    if not palabra.isupper() or len(palabra) > 5:
        return palabra
    return " ".join(LETRAS.get(c, c) for c in palabra)


def para_oir(texto):
    """El texto que se ve → el que se dice. Vacío si no queda nada que decir (un emoji solo)."""
    t = str(texto or "")
    # formato y enlaces (como v3/voz/voz.py: sin_marcas)
    t = re.sub(r"https?://\S+|www\.\S+", " ", t)
    t = re.sub(r"`{1,3}[^`]*`{1,3}", " ", t) if t.count("`") >= 2 else t
    t = re.sub(r"[*_#>`~|]+", " ", t)
    t = re.sub(r"^\s*(?:[-•·▪◦]|\d+[.)])\s+", "", t, flags=re.M)
    t = re.sub(r"\s[•·▪◦]\s", ", ", t)
    t = _sin_simbolos(t)
    t = re.sub(r"([\w.+-]+)@([\w-]+)\.([\w.]+)",
               lambda m: f"{m.group(1)} arroba {m.group(2)} punto {m.group(3).replace('.', ' punto ')}", t)
    # el nombre
    t = re.sub(r"\bMarkai\s+OS\b", "Markái o ese", t, flags=re.I)
    t = re.sub(r"\bMarkai\b", "Markái", t, flags=re.I)
    # las voces («¿qué voz usas?», JC 28/11): davefx se deletrea a la española; ElevenLabs, como en inglés
    t = re.sub(r"\bdavefx\b", "deiv efe equis", t, flags=re.I)
    t = re.sub(r"\bElevenLabs\b", "Íleven Labs", t)
    # horas: 10:30, 8:00 p. m., 7 a.m.
    am_pm = r"\s*([ap])\.?\s?m\.?(?=\W|$)"
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)(?:" + am_pm + r")?",
               lambda m: _hora(m.group(1), m.group(2), m.group(3) or ""), t, flags=re.I)
    t = re.sub(r"\b(1[0-2]|0?[1-9])" + am_pm, lambda m: _hora(m.group(1), 0, m.group(2)), t, flags=re.I)
    # fechas cortas: 26/11 o 26/11/2026
    t = re.sub(r"\b([0-3]?\d)/([01]?\d)(?:/(\d{2,4}))?\b",
               lambda m: (f"{'primero' if int(m.group(1)) == 1 else numero(int(m.group(1)))} de "
                          f"{MESES[int(m.group(2)) - 1]}" + (f" de {numero(int(m.group(3)))}" if m.group(3) else ""))
               if 1 <= int(m.group(1)) <= 31 and 1 <= int(m.group(2)) <= 12 else m.group(0), t)
    # monedas: $20.000, US$ 5, 1.000 €, € 3, 5 USD, COP 1.000
    def moneda(cifras, cual):
        n = _cantidad(cifras)
        unidad = {"pesos": "pesos", "dolares": "dólares", "euros": "euros"}[cual]
        if re.fullmatch(r"(?:un|uno)", n):
            return {"pesos": "un peso", "dolares": "un dólar", "euros": "un euro"}[cual]
        n = _apocope(n)
        if re.search(r"(?:millón|millones|billón|billones)$", n):
            return f"{n} de {unidad}"
        return f"{n} {unidad}"
    t = re.sub(r"(?:US\$|USD|U\$S)\s?(" + _NUM + ")", lambda m: moneda(m.group(1), "dolares"), t)
    t = re.sub(r"(" + _NUM + r")\s?(?:USD|dólares|dolares)\b", lambda m: moneda(m.group(1), "dolares"), t)
    t = re.sub(r"(?:COP\s?)?\$\s?(" + _NUM + r")(?:\s?COP\b)?", lambda m: moneda(m.group(1), "pesos"), t)
    t = re.sub(r"(" + _NUM + r")\s?(?:COP|pesos)\b", lambda m: moneda(m.group(1), "pesos"), t)
    t = re.sub(r"(?:€|EUR)\s?(" + _NUM + ")", lambda m: moneda(m.group(1), "euros"), t)
    t = re.sub(r"(" + _NUM + r")\s?(?:€|EUR\b|euros\b)", lambda m: moneda(m.group(1), "euros"), t)
    # porcentajes y grados
    t = re.sub(r"(" + _NUM + r")\s?%", lambda m: f"{_cantidad(m.group(1))} por ciento", t)
    t = re.sub(r"(-?)(" + _NUM + r")\s?°\s?C\b", lambda m: f"{'menos ' if m.group(1) else ''}"
               f"{_cantidad(m.group(2))} grados", t)
    t = re.sub(r"(" + _NUM + r")\s?°", lambda m: f"{_cantidad(m.group(1))} grados", t)
    # ordinales cortos: 1.º, 2.ª
    t = re.sub(r"\b(\d{1,2})\.?\s?[ºª°]", lambda m: {1: "primero", 2: "segundo", 3: "tercero", 4: "cuarto",
                                                       5: "quinto"}.get(int(m.group(1)), numero(m.group(1))), t)
    # siglas (antes que los números: «5 GB»)
    t = re.sub(r"\b(?:WI-FI|[A-ZÑ]{2,5}|GHz|MHz|[kK]m|[kK]g|cm|mm|Gb|Mb|WhatsApp|Whatsapp)\b", _sigla, t)
    # lo que queda de números
    t = re.sub(r"(-?)\b(" + _NUM + r")\b(\s*\S*)",
               lambda m: f"{'menos ' if m.group(1) else ''}{_cantidad(m.group(2), m.group(3))}{m.group(3)}", t)
    # signos sueltos que se leerían con su nombre
    t = t.replace("&", " y ").replace("+", " más ").replace("=", " igual a ")
    t = re.sub(r"\s*/\s*", " o ", t) if re.search(r"[^\W\d_]\s*/\s*[^\W\d_]", t) else t
    t = re.sub(r"[\[\]{}<>\\^]", " ", t)
    t = re.sub(r"\s+([,.;:!?…])", r"\1", t)
    t = " ".join(t.split())
    return t if re.search(r"\w", t) else ""
