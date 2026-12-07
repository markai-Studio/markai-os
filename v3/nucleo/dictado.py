# SPDX-License-Identifier: GPL-3.0-or-later
"""dictado · «voy a dictar una carta»: lo que dice la persona se va escribiendo en un documento, sin pasar por la IA.

Aquí solo el texto: cuándo empieza un dictado y cómo se llama el archivo, las órdenes de dentro («punto y aparte»,
«coma», «borra lo último») y cuándo se acaba («fin del dictado», «listo»). El núcleo lleva el modo (nucleo.py) y los
frenos deciden si ese archivo se puede escribir, como cualquier otro.
"""
import datetime
import re
import unicodedata

CADUCA = 600   # 10 min sin voz: el dictado se cierra solo (lo escrito queda guardado)


def normal(texto):
    t = unicodedata.normalize("NFD", str(texto).lower().replace("ñ", "\0"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").replace("\0", "ñ")
    return " ".join(re.sub(r"[^\wñ ]+", " ", t).split())


_EMPIEZA = re.compile(
    r"(?:(?:quiero|voy a|vamos a|necesito|ayudame a|me ayudas a) )?"
    r"(?:dictar(?:te)?|dictarle|hacer un dictado|empezar un dictado|empieza(?:r)? (?:a|el) dictado|empieza a escribir"
    r"|modo dictado|dictado|toma(?:me)? (?:nota|apuntes)(?: de)?(?: lo que (?:te )?(?:digo|diga|voy a decir|dicto))?"
    r"|escribe(?:me)? (?:lo que (?:te )?(?:digo|diga|voy a decir|dicto))|apunta lo que (?:te )?(?:digo|diga|dicto))"
    r"(?: (?P<que>una carta|un correo|una nota|un acta|unas notas|un documento|un texto|un mensaje|una lista|un cuento"
    r"|un informe|una receta|un poema|un discurso))?"
    r"(?: (?:en|a) (?:un |el )?(?:documento|archivo)(?: nuevo)?)?"
    r"(?: (?:que se llame|llamad[oa]|con el nombre(?: de)?|de nombre|titulad[oa]) (?P<nombre>.+?))?"
    r"(?: por favor)?")
_FIN = re.compile(r"(?:(?:ya )?(?:fin|final|termina|terminar|terminamos|termine|acaba|acabe|acabamos|para|deja|cierra)"
                  r"(?: (?:el|de|del|con el))?(?: (?:dictado|dictar|escribir|tomar nota))?|listo(?: ya)?|ya (?:esta|termine)"
                  r"|eso es todo|ya acabe|ya termine|fin del dictado|se acabo el dictado)(?: markai)?(?: por favor)?")
_BORRAR = re.compile(r"(?:borra|quita|elimina|borrame|quitame|deshaz)(?: lo)? (?:ultimo|lo ultimo|la ultima frase"
                     r"|esa frase|eso|lo que dije)(?: que dije| que escribiste)?|borra eso|tacha eso|no eso no")
# las órdenes de puntuación dichas solas, o dentro de lo dictado
SOLAS = {"punto y aparte": "\n\n", "nuevo parrafo": "\n\n", "punto y seguido": ". ", "punto": ". ",
         "nueva linea": "\n", "salto de linea": "\n", "coma": ", ", "dos puntos": ": ", "punto y coma": "; ",
         "signo de interrogacion": "? ", "abre interrogacion": "¿", "cierra interrogacion": "? "}
_DENTRO = [(re.compile(r"\s*\b(?:punto y aparte|nuevo p[aá]rrafo)\b[\s.,]*", re.I), ".\n\n"),
           (re.compile(r"\s*\b(?:nueva l[ií]nea|salto de l[ií]nea)\b[\s.,]*", re.I), "\n"),
           (re.compile(r"\s*\bpunto y seguido\b[\s.,]*", re.I), ". "),
           (re.compile(r"\s*\bpunto y coma\b[\s.,]*", re.I), "; "),
           (re.compile(r"\s*\bdos puntos\b[\s.,]*", re.I), ": ")]
# «… coma» o «… punto» al final de lo dicho (en medio son palabras: «que el niño coma bien»)
_AL_FINAL = re.compile(r"\s+\b(coma|punto)\s*[.,]?$", re.I)


def empieza(texto):
    """«voy a dictar una carta» → (nombre del archivo sin carpeta, qué es) ; None si no es empezar un dictado."""
    t = normal(texto)
    m = _EMPIEZA.fullmatch(t)
    if not m:
        return None
    hoy = datetime.date.today().isoformat()
    nombre = m.group("nombre")
    if nombre:
        # el nombre que dijo la persona, con sus mayúsculas y tildes si se pueden recuperar
        original = re.search(re.escape(nombre).replace(r"\ ", r"\s+"), _sin_tildes_igual(texto), re.I)
        nombre = texto[original.start():original.end()] if original else nombre
        nombre = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", " ", nombre).strip(" .")[:60] or None
    que = (m.group("que") or "").split(" ", 1)[-1]
    if not nombre:
        nombre = f"{que.capitalize() if que and que != 'documento' else 'Dictado'} {hoy}"
    if not nombre.lower().endswith(".txt"):
        nombre += ".txt"
    return nombre, que


def _sin_tildes_igual(texto):
    """El texto sin tildes y con la misma longitud (para buscar sobre él y cortar el original)."""
    return "".join(c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in texto)


def es_fin(texto):
    return bool(_FIN.fullmatch(normal(texto)))


def es_borrar(texto):
    return bool(_BORRAR.fullmatch(normal(texto)))


def orden_sola(texto):
    """«punto y aparte», «coma» dichos solos → lo que se escribe; None si es texto."""
    return SOLAS.get(normal(texto))


def limpiar(texto):
    """Lo dictado → lo que se escribe: las órdenes de puntuación de dentro, cambiadas por su signo."""
    t = re.sub(r"\s+", " ", str(texto)).strip()
    for patron, signo in _DENTRO:
        t = patron.sub(signo, t)
    m = _AL_FINAL.search(t)
    if m:
        t = t[:m.start()] + (", " if m.group(1).lower() == "coma" else ". ")
    return t.replace(" .", ".").replace(" ,", ",")


def juntar(trozos):
    """Los trozos dictados → el documento. Cada frase empieza con mayúscula; un salto de párrafo cierra la frase."""
    texto = ""
    for trozo in trozos:
        if not trozo:
            continue
        if trozo in SOLAS.values():   # una orden de puntuación dicha sola
            texto = texto.rstrip(" ")
            if trozo.startswith("\n") and texto and not texto.rstrip("\n").endswith((".", "?", "!", ":", "\n")):
                texto += "."
            if texto or trozo == "¿":
                texto += trozo
            continue
        tras_punto = not texto.strip() or texto.rstrip(" ").endswith((".", "?", "!", "\n", "¿", ":"))
        if tras_punto and trozo[:1].islower():
            trozo = trozo[0].upper() + trozo[1:]
        separador = "" if not texto or texto.endswith((" ", "\n", "¿")) else " "
        texto += separador + trozo
        # lo de dentro: tras «punto y aparte» la frase siguiente también va con mayúscula
        texto = re.sub(r"([.?!]\s+|\n)([a-zñáéíóú])", lambda m: m.group(1) + m.group(2).upper(), texto)
    texto = texto.strip(" ")
    return texto + "\n" if texto and not texto.endswith("\n") else texto


TRAS = re.compile(r"(?:(?:si|vale|dale|ok)[ ,]*)?(?P<que>abre(?:lo|la|me)?|abrir|muestramelo|imprime(?:lo|la|me)?|imprimir"
                  r"|imprimelo|guarda(?:lo|la)?(?: asi)?|guardalo asi|dejalo asi|asi esta bien|asi|nada|no|no gracias"
                  r"|ninguna|asi esta bien gracias)(?: por favor)?")


def tras(texto):
    """La respuesta a «¿lo abro, lo imprimo o lo guardo así?» → "abrir" · "imprimir" · "guardar" · None."""
    m = TRAS.fullmatch(normal(texto))
    if not m:
        return None
    que = m.group("que")
    return "abrir" if que.startswith(("abr", "muestra")) else "imprimir" if que.startswith("impr") else "guardar"
