# SPDX-License-Identifier: GPL-3.0-or-later
"""rutas.py · lo que ya se sabe hacer, sin la IA (JC, 29/10: «lo simple, instantáneo»).

Un pedido cotidiano («qué hora es», «cuánto es 15 por 12», «abre la calculadora», «sube el volumen») se reconoce con
frases fijas y va directo a la herramienta, en milésimas. La IA solo entra si no hay ruta o hay que pensar.
Regla: la frase tiene que casar ENTERA con una ruta; si no, decide la IA (mejor lento que equivocado).
Las rutas no saltan los frenos: lo que hace algo pasa por el núcleo → frenos.decidir, como con la IA.
v3: copiado de agente/rutas.py sin las plantillas de hassil (no es biblioteca estándar); con wifi sí/no.
"""
import ast
import datetime
import json
import operator
import re
import unicodedata

import fechas
import frenos

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def normal(texto):
    """minúsculas, sin tildes (salvo la ñ), sin signos ni «Markai» delante, espacios simples."""
    t = unicodedata.normalize("NFD", texto.lower().replace("ñ", "\0"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").replace("\0", "ñ")
    t = re.sub(r"(?<!\d),|,(?!\d)", " ", t)  # la coma decimal («2,5») se queda
    t = re.sub(r"[¿?¡!;:\"«»]", " ", t)
    t = re.sub(r"\.(?!\w)", " ", t)  # el punto final fuera; el de «2.5» o «reunion.txt», no
    t = re.sub(r"^\s*(oye\s+)?markai\b", " ", t)
    t = re.sub(r"^\s*(por favor|porfa)\b|\b(por favor|porfa)\s*$", " ", t)
    # El oído a veces convierte la orden en otra forma del verbo («pone», «hace»): se vuelve al imperativo
    t = re.sub(r"^\s*(pone|ponga)\b", "pon", t)
    t = re.sub(r"^\s*(hace|haga)\b", "haz", t)
    t = re.sub(r"^\s*(deshace|deshaga|desas|de sas)\b", "deshaz", t)
    t = re.sub(r"^\s*(sube|suba)\b", "sube", t)
    # Asus 14/11: el dictado oyó «tierra descargas» por «cierra descargas» (nunca empieza así una orden)
    t = re.sub(r"^\s*(tierra|sierra|cierre|cierran)\b", "cierra", t)
    t = " ".join(t.split())
    # Frases reales (14/11): «me puedes abrir YouTube», «quiero apagar el computador», «me cierras la calculadora»:
    # la misma orden dicha con cortesía o en infinitivo
    t = re.sub(r"^(?:(?:me|tu|usted) )?(?:puedes|podrias|puede|podria|pudieras|quiero|quisiera|necesito|ayudame a"
               r"|me ayudas a)(?: me)? (" + "|".join(INFINITIVOS) + r")(?:me|le|lo|la)?\b",
               lambda m: INFINITIVOS[m.group(1)], t)
    t = re.sub(r"^me (" + "|".join(TUTEO) + r")\b", lambda m: TUTEO[m.group(1)], t)
    # Primera palabra en usted, con el «me» suelto del dictado o mal oída: «ábrame» → «abreme», «súbale» → «subele»,
    # «cierra me» → «cierrame», «habré» → «abre»
    t = re.sub(r"^(\w+)(?: (me|le))?\b", lambda m: _verbo(m.group(1), m.group(2)), t, count=1)
    # Nombres mal escritos u oídos («yutub», «guasap», «el face», «blutu», «el compu»)
    return ALIAS.sub(lambda m: ALIAS_DE[m.group(0)], t)


INFINITIVOS = {"abrir": "abre", "cerrar": "cierra", "subir": "sube", "bajar": "baja", "apagar": "apaga",
               "prender": "prende", "encender": "enciende", "poner": "pon", "quitar": "quita", "activar": "activa",
               "desactivar": "desactiva", "silenciar": "silencia", "reiniciar": "reinicia", "bloquear": "bloquea",
               "pausar": "pausa", "mostrar": "muestra"}
TUTEO = {"abres": "abre", "cierras": "cierra", "subes": "sube", "bajas": "baja", "apagas": "apaga",
         "prendes": "prende", "enciendes": "enciende", "pones": "pon", "quitas": "quita", "activas": "activa",
         "muestras": "muestrame", "silencias": "silencia", "reinicias": "reinicia", "bloqueas": "bloquea"}
# Primera palabra → imperativo de tú (con «me» o «le» pegado si lo tenía)
VERBOS = {"habre": "abre", "abra": "abre", "abran": "abre", "abrame": "abreme", "habreme": "abreme",
          "cierreme": "cierrame", "cierrenme": "cierrame",
          "suban": "sube", "subale": "subele", "subanle": "subele", "subile": "subele", "subeme": "subeme",
          "baje": "baja", "bajen": "baja", "bajele": "bajale", "bajenle": "bajale", "bajeme": "bajame",
          "apague": "apaga", "apaguen": "apaga", "apagueme": "apagame", "prenda": "prende", "prendan": "prende",
          "prendame": "prendeme", "encienda": "enciende", "enciendame": "enciendeme", "active": "activa",
          "desactive": "desactiva", "quite": "quita", "quiteme": "quitame", "muestreme": "muestrame",
          "enseneme": "ensename", "enseñeme": "ensename", "enseñame": "ensename", "pongame": "ponme",
          "pongale": "ponle", "reinicie": "reinicia", "bloquee": "bloquea", "silencie": "silencia", "agreguele": "agregale", "agregue": "agrega",
          "anote": "anota", "apunte": "apunta"}
CON_ME = {"abre", "cierra", "pon", "sube", "baja", "apaga", "prende", "enciende", "muestra", "ensena", "quita",
          "busca", "dime", "da"}
CON_LE = {"sube", "baja", "pon", "agrega", "anade", "quita"}


def _verbo(palabra, pegado):
    v = VERBOS.get(palabra, palabra)
    if pegado == "me" and v in CON_ME:
        return {"pon": "ponme", "dime": "dime", "da": "dame"}.get(v, v + "me")
    if pegado == "le" and v in CON_LE:
        return {"pon": "ponle"}.get(v, v + "le")
    return v + (" " + pegado if pegado else "")


ALIAS_DE = {}
for _bien, _formas in [
    ("youtube", ["yutub", "yutube", "youtub", "yutu", "iutub", "you tube", "yu tub"]),
    ("whatsapp", ["whatsap", "wasap", "guasap", "watsap", "wassap", "whats app", "guatsap", "wasapp"]),
    ("facebook", ["face", "feisbuk", "feisbuc", "facebok", "fesbuk"]),
    ("instagram", ["insta", "instagran"]),
    ("spotify", ["spotifai", "espotifai", "spoti", "espotify"]),
    ("google", ["gugel", "gugle"]),
    ("gmail", ["gmial", "gimeil", "jimeil", "g mail", "gemail"]),
    ("tiktok", ["tik tok", "tic toc"]),
    ("chatgpt", ["chat gpt", "chat gbt", "chatgtp"]),
    ("firefox", ["fire fox", "faierfox"]),
    ("bluetooth", ["blutu", "blututh", "bluetuz", "bluetooh", "blutut", "bluetoot", "blu tooth", "bluetuh"]),
    ("wifi", ["guifi", "waifai", "wiffi", "wify"]),
    ("computador", ["compu"]),
    ("calculadora", ["calcu"]),
    ("brillo", ["briyo"]),
    ("volumen", ["bolumen", "volume", "volumne"]),
    ("pantallazo", ["pantallaso"]),
    ("navegador", ["navegador de internet", "navegador web"]),
]:
    ALIAS_DE.update(dict.fromkeys(_formas, _bien))
ALIAS = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, ALIAS_DE), key=len, reverse=True)) + r")\b")


# ---------- números dichos con palabras ----------
UNIDADES = {"cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
            "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14,
            "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20,
            "veintiun": 21, "veintiuno": 21, "veintiuna": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
            "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29}
DECENAS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90}
CENTENAS = {"cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200, "trescientos": 300, "trescientas": 300,
            "cuatrocientos": 400, "cuatrocientas": 400, "quinientos": 500, "quinientas": 500, "seiscientos": 600,
            "seiscientas": 600, "setecientos": 700, "setecientas": 700, "ochocientos": 800, "ochocientas": 800,
            "novecientos": 900, "novecientas": 900}
PALABRA_NUMERO = set(UNIDADES) | set(DECENAS) | set(CENTENAS) | {"mil", "y"}


def numeros_a_cifras(t):
    """«quince por doce» → «15 por 12»; «mil doscientos» → «1200». Solo enteros (los decimales, en cifras)."""
    palabras, salida, grupo = t.split(), [], []

    def cerrar():
        if not grupo:
            return
        total = parcial = 0
        for p in grupo:
            if p == "y":
                continue
            if p == "mil":
                total += (parcial or 1) * 1000
                parcial = 0
            else:
                parcial += UNIDADES.get(p) or DECENAS.get(p) or CENTENAS.get(p, 0)
        salida.append(str(total + parcial))
        grupo.clear()

    for i, p in enumerate(palabras):
        siguiente_es_numero = i + 1 < len(palabras) and palabras[i + 1] in PALABRA_NUMERO - {"y"}
        if p in PALABRA_NUMERO and (p != "y" or (grupo and siguiente_es_numero)):
            grupo.append(p)
        else:
            cerrar()
            salida.append(p)
    cerrar()
    return " ".join(salida)


# ---------- cuentas, sin eval: solo números y + − × ÷ ----------
OPERADORES = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
              ast.Pow: operator.pow, ast.USub: operator.neg}
NUM = r"\d+(?:[.,]\d+)?"


def _valor(nodo):
    if isinstance(nodo, ast.Constant) and isinstance(nodo.value, (int, float)):
        return nodo.value
    if isinstance(nodo, ast.BinOp) and type(nodo.op) in OPERADORES:
        izq, der = _valor(nodo.left), _valor(nodo.right)
        if isinstance(nodo.op, ast.Pow) and abs(der) > 10:
            raise ValueError("potencia demasiado grande")
        return OPERADORES[type(nodo.op)](izq, der)
    if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, ast.USub):
        return -_valor(nodo.operand)
    raise ValueError("no es una cuenta")


def cifra(x):
    """180 → «180»; 2.5 → «2,5»; 1234567 → «1.234.567» (como se escribe en español)."""
    if abs(x - round(x)) < 1e-9:
        return f"{round(x):,}".replace(",", ".")
    return f"{x:,.4f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")


def cuenta(t):
    """«15 por 12» → 180.0; None si no es una cuenta de verdad."""
    t = re.sub(rf"\bel ({NUM}) ?(?:%|por ciento) de ({NUM})", r"(\1/100*\2)", t)
    t = re.sub(rf"\b({NUM}) ?(?:%|por ciento) de ({NUM})", r"(\1/100*\2)", t)
    t = re.sub(rf"\braiz cuadrada de ({NUM})", r"(\1**0.5)", t)
    t = re.sub(r"^(?:la|el)\s+", "", t)
    for palabras, signo in [(r"multiplicado por|por|x|×", "*"), (r"dividido (?:entre|por)|entre|÷", "/"),
                            (r"mas", "+"), (r"menos", "-"), (r"al cuadrado", "**2"), (r"al cubo", "**3")]:
        t = re.sub(rf"(?<=[\d)\s])(?:{palabras})(?=[\s\d(]|$)", f" {signo} ", t)
    t = re.sub(r"(\d),(\d)", r"\1.\2", t).replace(" ", "")
    if not re.fullmatch(r"[\d.+\-*/()]+", t) or not re.search(r"\d[+\-*/(]|\)\*\*", t + ")"):
        return None
    try:
        return float(_valor(ast.parse(t, mode="eval").body))
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError):
        return None


# ---------- conversiones de unidades ----------
UNIDAD = {  # nombre → (magnitud, cuánto vale en la unidad base)
    "milimetros": ("l", 0.001), "mm": ("l", 0.001), "centimetros": ("l", 0.01), "cm": ("l", 0.01),
    "metros": ("l", 1), "m": ("l", 1), "kilometros": ("l", 1000), "km": ("l", 1000),
    "gramos": ("p", 1), "g": ("p", 1), "kilos": ("p", 1000), "kilogramos": ("p", 1000), "kg": ("p", 1000),
    "toneladas": ("p", 1e6), "mililitros": ("v", 0.001), "ml": ("v", 0.001), "litros": ("v", 1), "l": ("v", 1),
    "segundos": ("t", 1), "minutos": ("t", 60), "horas": ("t", 3600), "dias": ("t", 86400), "semanas": ("t", 604800),
}
SINGULAR = {"milimetro": "milimetros", "centimetro": "centimetros", "metro": "metros", "kilometro": "kilometros",
            "gramo": "gramos", "kilo": "kilos", "kilogramo": "kilogramos", "tonelada": "toneladas",
            "mililitro": "mililitros", "litro": "litros", "segundo": "segundos", "minuto": "minutos", "hora": "horas",
            "dia": "dias", "semana": "semanas", "grado": "grados"}
BONITO = {"milimetros": "milímetros", "centimetros": "centímetros", "kilometros": "kilómetros", "dias": "días"}


def convertir(cantidad, de, a):
    de, a = SINGULAR.get(de, de), SINGULAR.get(a, a)
    if {de, a} <= {"celsius", "centigrados", "fahrenheit"}:
        if de == a:
            return None
        return cantidad * 9 / 5 + 32 if a == "fahrenheit" else (cantidad - 32) * 5 / 9
    if de not in UNIDAD or a not in UNIDAD or UNIDAD[de][0] != UNIDAD[a][0]:
        return None
    return cantidad * UNIDAD[de][1] / UNIDAD[a][1]


# ---------- las rutas ----------
# Cada ruta: patrón (sobre el texto normal, ENTERO) → función que devuelve
#   ("decir", texto)                        respuesta hecha, sin tocar nada
#   ("hacer", herramienta, args, plantilla)  pasa por los frenos; la plantilla se rellena con el resultado
#   None                                    no era para esta ruta: sigue la IA
_POCO = r"(?: un poco| un poquito| un poquitico| un pelito| mas)?"
APP = r"(?:(?P<art>el|la|los|las|un|una|mi) )?(?P<app>[a-z0-9ñ][a-z0-9ñ .+-]{1,40})"


def _hora(m, ahora):
    return ("decir", f"Son las {ahora:%H:%M}.")


def _fecha(m, ahora):
    return ("decir", f"Hoy es {DIAS[ahora.weekday()]}, {ahora.day} de {MESES[ahora.month - 1]} de {ahora.year}.")


def _fecha_relativa(m, ahora):
    dia = fechas.resolver(m["cuando"], ahora.date())
    if not dia:
        return None
    return ("decir", f"Será {DIAS[dia.weekday()]}, {dia.day} de {MESES[dia.month - 1]} de {dia.year}.")


def _cuenta(m, ahora):
    resultado = cuenta(m["cuenta"])
    return None if resultado is None else ("decir", f"Son {cifra(resultado)}.")


def _convertir(m, ahora):
    cantidad = float(m["n"].replace(",", "."))
    resultado = convertir(cantidad, m["de"], m["a"])
    if resultado is None:
        return None
    a = SINGULAR.get(m["a"], m["a"])
    a = "grados" if a in ("celsius", "centigrados", "fahrenheit") else BONITO.get(a, a)
    return ("decir", f"Son {cifra(resultado)} {a}.")


def _abrir(m, ahora):
    # Solo si es un programa instalado: «abre el archivo…» o «abre la puerta del garaje» los piensa la IA
    if not frenos.programa_instalado(m["app"]):
        return None
    nombre = f"{m['art'] or 'el programa'} {m['app']}"
    return ("hacer", "abrir_programa", {"nombre": m["app"]},
            lambda r: f"Ahí tienes {nombre}." if r.startswith("Abierto") else r)


def _cerrar(m, ahora):
    # «cierra YouTube» (Asus 11/11: no lo entendía): YouTube se ve en el navegador, así que se cierra el navegador
    real = frenos.a_cerrar(f"{m['art'] or ''} {m['app']}")
    if real == "navegador" and re.search(r"youtube|you tube|video|musica|cancion|netflix|pagina|pestana", m["app"]):
        return ("hacer", "cerrar_programa", {"nombre": "navegador"},
                lambda r: "Listo, cerré el navegador (y la página con él)." if r.startswith("Listo") else r)
    if real in ("navegador", "dolphin"):
        return ("hacer", "cerrar_programa", {"nombre": real}, lambda r: r)
    if not frenos.programa_instalado(m["app"]):
        return None
    nombre = f"{m['art'] or 'el programa'} {m['app']}"
    return ("hacer", "cerrar_programa", {"nombre": m["app"]},
            lambda r: f"He cerrado {nombre}." if r.startswith("Cerrado") else r)


def _encontrados(resultado):
    archivos = list(dict.fromkeys(linea.split(":", 1)[0] for linea in resultado.splitlines() if ":" in linea))
    if not archivos:
        return "No he encontrado nada con ese nombre."
    return ("Está en " if len(archivos) == 1 else "Lo he encontrado en: ") + ", ".join(archivos[:5]) + "."


def _abrir_archivo(m, ahora):
    return ("hacer", "abrir_archivo", {"archivo": m["archivo"]},
            lambda r: f"Ahí tienes {m['archivo']}." if r.startswith("Abierto") else r)


def _buscar_archivo(m, ahora):
    return ("hacer", "buscar", {"texto": m["que"]}, _encontrados)


def _sistema(herramienta, **args):
    return lambda m, ahora: ("hacer", herramienta, dict(args, **{k: v for k, v in m.groupdict().items() if v}), "{resultado}")


def _mejorar_ia(m, ahora):
    """«Baja la IA alta», «mejora tu IA», «cancela la descarga de la IA». Qué bajar (y si da) lo decide el núcleo
    (equipo.plan_mejora) y siempre pregunta antes."""
    if m.groupdict().get("cancelar"):
        return ("hacer", "mejorar_ia", {"que": "cancelar"}, "{resultado}")
    nivel = (m.groupdict().get("nivel") or "").strip()
    return ("hacer", "mejorar_ia", {"nivel": nivel} if nivel in ("media", "alta", "muy alta") else {}, "{resultado}")


def _temporizador(m, ahora):
    n = int(m["n"]) if m["n"] else 1
    segundos = n * {"segundo": 1, "minuto": 60, "hora": 3600}[SINGULAR.get(m["u"], m["u"]).rstrip("s")]
    if not 0 < segundos <= 24 * 3600:
        return None
    return ("hacer", "temporizador", {"segundos": str(segundos)}, "{resultado}")


RUTAS = [
    (r"(?:que hora es|que horas son|dime la hora|me dices la hora|la hora)(?: ahora)?", _hora),
    (r"(?:que dia es hoy|que dia es|a que estamos hoy|a que estamos|que fecha es hoy|que fecha es|dime la fecha"
     r"|en que dia estamos|que dia de la semana es hoy)", _fecha),
    (r"(?:que dia (?:sera|es|cae|caera)|que fecha (?:sera|es)) (?P<cuando>(?:manana|pasado manana|dentro de .{1,30}"
     r"|el .{1,30}|en .{1,30}))", _fecha_relativa),
    (r"(?:cuanto es|cuanto son|calcula|calculame|cuanto da|dime cuanto es|me dices cuanto es) (?P<cuenta>.{1,80})", _cuenta),
    (rf"(?:convierte|pasa|cuantos? (?:son|es)|cuanto es) (?P<n>{NUM}) (?:grados )?(?P<de>[a-z]+) (?:a|en) "
     r"(?:grados )?(?P<a>[a-z]+)", _convertir),
    (r"(?:(?:pon|ponme|programa|activa) (?:un |una |1 )?)?(?:temporizador|cronometro|alarma) (?:de |para dentro de |dentro de |en )?"
     r"(?P<n>\d{1,4} )?(?P<u>segundos?|minutos?|horas?)", _temporizador),
    (r"avisame (?:en|dentro de) (?P<n>\d{1,4} )?(?P<u>segundos?|minutos?|horas?)", _temporizador),
    (r"(?:borra|borrame|elimina|tira|manda a la papelera|mueve a la papelera) (?:el |la )?(?:archivo |documento |fichero )?"
     r"(?P<archivo>[a-z0-9ñ_/-]{1,60}\.[a-z0-9]{2,4})",
     lambda m, ahora: ("hacer", "borrar", {"archivo": m["archivo"]},
                       lambda r: f"Hecho: {m['archivo']} está en la papelera." if "papelera" in r else r)),
    (r"(?:markai )?(?:deshaz|deshazlo|deshacer|deshaz eso|deshaz lo ultimo|deshaz lo que has hecho|vuelve atras"
     r"|me he equivocado deshazlo|no era eso deshazlo)", lambda m, ahora: ("hacer", "deshacer", {}, "{resultado}")),
    (r"(?:busca|buscame|encuentra|donde esta|donde estan) (?:el |la |los |las |mi |mis )?(?:archivos?|documentos?|ficheros?)"
     r" (?:de |del |de la |que se llaman? |llamados? )?(?P<que>[a-z0-9ñ ._-]{2,40})", _buscar_archivo),
    (r"(?:abre|abreme|ensename|muestrame) (?:el |la |mi )?(?:archivo|documento|fichero|foto|hoja) (?P<archivo>[a-z0-9ñ_/-]{1,60}\.[a-z0-9]{2,4})",
     _abrir_archivo),
    (rf"(?:abre|abreme|abrir|lanza|arranca|inicia|ejecuta|pon|ponme) {APP}", _abrir),
    (rf"(?:cierra|cierrame|cerrar|quita|quitame|sal de) {APP}", _cerrar),
    # «súbele al volumen», «súbele un poquito», «más duro», «bájale», «más pasito» (frases reales, 14/11)
    (r"(?:sube|subeme|subele|aumenta|mas) (?:el |al |un poco el |un poco al |un poco |un poquito )?(?:volumen|sonido)"
     rf"{_POCO}|(?:sube|subele) (?:la |a la )?musica{_POCO}|subele{_POCO}|(?:ponlo |ponle |un poco )?mas (?:alto|duro|fuerte)",
     _sistema("volumen", accion="subir")),
    (r"(?:baja|bajame|bajale|disminuye|menos) (?:el |al |un poco el |un poco al |un poco |un poquito )?(?:volumen|sonido)"
     rf"{_POCO}|(?:baja|bajale) (?:la |a la )?musica{_POCO}|bajale{_POCO}"
     r"|(?:ponlo |ponle |un poco )?mas (?:bajo|bajito|pasito|pasitico|suave|despacio)", _sistema("volumen", accion="bajar")),
    (r"(?:silencia|silenciar|silencio|silenci|quita|mutea|apaga) (?:el |al )?(?:sonido|volumen|audio)|silencio|modo silencio"
     r"|(?:silencia|mutea) (?:el |este |mi )?(?:computador|equipo|pc|portatil)", _sistema("volumen", accion="silenciar")),
    (r"(?:(?:pon|ponme|sube|subele|deja) (?:el |al )?)?(?:volumen|sonido) (?:al |a |en )?(?:el |la )?(?P<cual>maximo|tope|todo|mitad|minimo)",
     lambda m, ahora: ("hacer", "volumen", {"accion": "poner", "nivel": {"maximo": "100", "tope": "100", "todo": "100",
                                                                          "mitad": "50", "minimo": "10"}[m["cual"]]},
                       "{resultado}")),
    (r"(?:activa|pon|enciende|devuelve) (?:el )?(?:sonido|volumen|audio)|quita el silencio", _sistema("volumen", accion="activar")),
    (r"(?:pon|ponme|ajusta|deja|dejame|sube|subeme|baja|bajame|cambia) (?:el )?(?:volumen|sonido) (?:al |a |en |hasta )?(?:el )?"
     r"(?P<nivel>\d{1,3}) ?(?:%|por ciento)?|volumen (?:al |a |en )?(?P<nivel2>\d{1,3}) ?(?:%|por ciento)?",
     lambda m, ahora: ("hacer", "volumen", {"accion": "poner", "nivel": m["nivel"] or m["nivel2"]}, "{resultado}")),
    (r"(?:sube|subeme|subele|aumenta|mas) (?:el |al |un poco el |un poco al )?brillo"
     rf"{_POCO}|(?:la pantalla|el computador|la pantalla del computador) (?:esta|se ve|quedo) (?:muy |demasiado )?oscur[ao]",
     _sistema("brillo", accion="subir")),
    (r"(?:baja|bajame|bajale|disminuye|menos) (?:el |al |un poco el |un poco al )?brillo"
     rf"{_POCO}|la pantalla (?:esta|brilla) (?:muy |demasiado )?(?:brillante|mucho)", _sistema("brillo", accion="bajar")),
    (r"(?:pon|ajusta) el brillo (?:al |a )?(?P<nivel>\d{1,3}) ?(?:%|por ciento)?", _sistema("brillo", accion="poner")),
    (r"(?:(?:pon|ponme|sube|subele|deja) (?:el |al )?)?brillo (?:al |a |en )?(?:el |la )?(?P<cual>maximo|tope|todo|mitad|minimo)",
     lambda m, ahora: ("hacer", "brillo", {"accion": "poner", "nivel": {"maximo": "100", "tope": "100", "todo": "100",
                                                                         "mitad": "50", "minimo": "10"}[m["cual"]]},
                       "{resultado}")),
    (r"(?:cuanta bateria (?:me )?queda|cuanta bateria (?:tengo|hay|tiene)|como (?:va|esta|anda) la bateria|(?:nivel de )?bateria)", _sistema("bateria")),
    (r"(?:activa|activame|enciende|enciendeme|prende|prendeme|pon|ponme|conecta) (?:el )?(?:wifi|wi-fi|wi fi|internet)",
     _sistema("encender_wifi")),
    (r"(?:desactiva|desactivame|apaga|apagame|quita|quitame|desconecta|desconectame) (?:el )?(?:wifi|wi-fi|wi fi|internet)",
     _sistema("apagar_wifi")),
    (r"(?:a que (?:wifi|red) estoy conectad[oa]|que (?:wifi|red) (?:tengo|uso|estoy usando)|(?:estoy|tengo) (?:conectad[oa] a )?(?:internet|wifi)"
     r"|hay (?:internet|wifi|se[nñ]al)|(?:si )?(?:hay|tengo) conexion(?: a internet)?|funciona (?:el )?(?:internet|wifi))",
     _sistema("wifi_actual")),
    (r"(?:haz|hazme|toma|tomame|tomale|saca|sacame|sacale) (?:una |1 |un )?(?:captura|foto|pantallazo)(?: (?:de|a) (?:la )?pantalla)?|captura (?:de )?(?:la )?pantalla|captura|pantallazo",
     _sistema("captura")),
    (r"(?:baja|bajame|descarga|descargame|pon|ponme|instala|instalame|quiero) (?:la |una )?(?:ia|inteligencia(?: artificial)?)"
     r" (?P<nivel>muy alta|media|alta|mejor|mas lista|mas potente|grande)"
     r"|mejora (?:tu|la|mi) (?:ia|inteligencia(?: artificial)?)(?: (?:del|de este) (?:equipo|computador))?"
     # JC 02/12: «¿puedes cambiar el modelo de IA?» iba a la IA, que preguntó «¿a la nube?» y luego «no puedo» sin
     # decir por qué. Va aquí: la respuesta honesta del equipo (si da para más, cuál; si no, por qué y la nube gratis)
     r"|(?:(?:puedes|podrias|se puede|quiero|me gustaria) )?(?:cambiar|cambia|cambiame|cambies|subir|sube|mejorar)"
     r" (?:de |el |la |tu |mi )?(?:modelo|ia|inteligencia(?: artificial)?|cerebro)"
     r"(?: de (?:ia|inteligencia artificial|lenguaje))?(?: (?:por|a) (?:uno|una|otro|otra)(?: (?:mejor|mas (?:potente|grande|list[oa])))?)?"
     r"|(?:quiero|pon|ponme|usa) (?:otro|otra) (?:modelo|ia)(?: de ia)?(?: mejor| mas potente)?"
     r"|(?P<cancelar>(?:cancela|para|deten) (?:la )?descarga de (?:la )?(?:ia|inteligencia(?: artificial)?)"
     r"|no (?:bajes|descargues) (?:la )?(?:ia|inteligencia(?: artificial)?))", _mejorar_ia),
]
RUTAS = [(re.compile(rf"(?:{p})"), f) for p, f in RUTAS]


# ---------- rutas aprendidas (JC, 29/10) ----------
# Si la IA resuelve dos veces la misma frase con UNA sola acción, la frase pasa a ser ruta: la próxima vez, al
# momento. Son datos (frase → herramienta + argumentos), nunca código; se ven y se borran desde el panel, y al
# usarlas pasan por los frenos como todo (lo crítico sigue preguntando). Solo acciones: una pregunta («¿cuántas
# facturas hay?») necesita que la IA piense la respuesta cada vez.
APRENDIBLES = {"abrir_programa", "cerrar_programa", "abrir_archivo", "volumen", "brillo", "captura", "temporizador",
               "escribir", "anadir", "mover", "borrar", "conectar_wifi", "instalar_app", "quitar_app",
               "actualizar_sistema", "instalar_controladores"}
VECES_PARA_APRENDER = 2
MAXIMO_APRENDIDAS = 200
FALLO = ("BLOQUEADO", "El usuario NO", "Error", "NO ", "No ")


def _archivo_aprendidas():
    return frenos.DATOS / "rutas-aprendidas.json"


def aprendidas():
    try:
        return json.loads(_archivo_aprendidas().read_text())
    except (OSError, ValueError):
        return {}


def _guardar(rutas):
    _archivo_aprendidas().write_text(json.dumps(rutas, ensure_ascii=False, indent=1))


def apuntar(texto, herramienta, args, respuesta):
    """La IA lo resolvió con una sola acción. Devuelve True si con esta vez queda aprendida."""
    frase = normal(texto)
    if herramienta not in APRENDIBLES or not frase or len(frase) > 120 or frenos.dicta_clave(texto):
        return False
    rutas = aprendidas()
    previa = rutas.get(frase)
    if previa and previa["herramienta"] == herramienta and previa["args"] == args:
        previa["veces"] += 1
    else:
        previa = rutas[frase] = {"herramienta": herramienta, "args": args, "veces": 1}
    previa["respuesta"], previa["fecha"] = respuesta[:300], datetime.date.today().isoformat()
    nueva = previa["veces"] == VECES_PARA_APRENDER
    if len(rutas) > MAXIMO_APRENDIDAS:  # se olvidan las más viejas
        for vieja in sorted(rutas, key=lambda f: rutas[f]["fecha"])[:len(rutas) - MAXIMO_APRENDIDAS]:
            del rutas[vieja]
    _guardar(rutas)
    return nueva


def olvidar(frase):
    rutas = aprendidas()
    if rutas.pop(frase, None) is None:
        return False
    _guardar(rutas)
    return True


def _aprendida(frase):
    ruta = aprendidas().get(frase)
    if not ruta or ruta["veces"] < VECES_PARA_APRENDER:
        return None
    return ("hacer", ruta["herramienta"], ruta["args"],
            lambda r: r if r.startswith(FALLO) else (ruta["respuesta"] or r))


def buscar(texto, ahora=None):
    """El pedido → lo que haría una ruta, o None si lo tiene que pensar la IA."""
    t = normal(texto)
    if not t or len(t) > 120:
        return None
    ahora = ahora or datetime.datetime.now()
    for version in dict.fromkeys([t, numeros_a_cifras(t)]):  # «pon un temporizador» y «quince por doce»
        for patron, funcion in RUTAS:
            m = patron.fullmatch(version)
            if m:
                accion = funcion(m, ahora)
                if accion:
                    return accion
    return _aprendida(t)
