# SPDX-License-Identifier: GPL-3.0-or-later
"""plantillas · documentos bonitos de serie (JC 23/11: la carta salió «con un formato a la maldita sea»).

Antes, «crear» pasaba el texto de la IA a HTML y LibreOffice lo convertía: letra de página web, sin márgenes de carta,
todo pegado. Ahora el .odt y el .docx se escriben aquí mismo, solo con la biblioteca estándar (un ODF o un DOCX es un zip
con XML dentro), a partir de plantillas que trae el sistema:
  carta_formal    ciudad y fecha, destinatario, asunto, saludo, cuerpo justificado, despedida y firma (como la GTC 185)
  carta_sencilla  la fecha a la derecha, saludo, cuerpo y firma, sin protocolo
  cotizacion      quién cotiza y a quién, tabla (descripción, cantidad, valor unitario, total), IVA si lo dijo, total en
                  números y en letras, condiciones y firma
  cuenta_cobro    «CUENTA DE COBRO No.», ciudad y fecha, quién paga (NIT o C.C.), «DEBE A» quién cobra (C.C.), la suma en
                  letras y en números, el concepto y la firma
  documento       lo demás: títulos, párrafos, listas y tablas
Papel carta (el que se usa en Colombia), letra Carlito (mide igual que Calibri: el .docx sale igual en Word, que usa
Calibri) y los márgenes de cada plantilla. Lo de la persona y de la IA se escapa SIEMPRE: nada de lo que escriban se
vuelve XML, estilos ni enlaces.

La IA escribe texto normal; la plantilla pone el formato. Para cotizacion y cuenta_cobro, una línea por dato
(«Cliente: ACME S.A.S.», «NIT: 900.123.456-7», «Concepto: …», «Valor: $1.500.000») y una por cosa cobrada
(«- Diseño del logo: $500.000», «- 3 x Camiseta: $35.000», o en tabla «| Camiseta | 3 | $35.000 |»).
"""
import datetime
import io
import re
import unicodedata
import zipfile
from decimal import Decimal, InvalidOperation

PLANTILLAS = ("carta_formal", "carta_sencilla", "cotizacion", "cuenta_cobro", "documento")
NOMBRES = {"carta_formal": "carta formal", "carta_sencilla": "carta sencilla", "cotizacion": "cotización",
           "cuenta_cobro": "cuenta de cobro", "documento": "documento"}
_ALIAS = {"carta": "carta_formal", "formal": "carta_formal", "carta_formal": "carta_formal",
          "sencilla": "carta_sencilla", "informal": "carta_sencilla", "personal": "carta_sencilla",
          "carta_sencilla": "carta_sencilla", "carta_informal": "carta_sencilla", "carta_personal": "carta_sencilla",
          "cotizacion": "cotizacion", "presupuesto": "cotizacion", "propuesta_economica": "cotizacion",
          "quote": "cotizacion", "cuenta_cobro": "cuenta_cobro", "cuenta_de_cobro": "cuenta_cobro",
          "cobro": "cuenta_cobro", "cuenta": "cuenta_cobro", "documento": "documento", "libre": "documento",
          "informe": "documento", "texto": "documento", "lista": "documento"}

# ───────────────────────── el aspecto (lo mismo para el .odt y el .docx) ─────────────────────────
LETRA_ODT, LETRA_DOCX = "Carlito", "Calibri"   # LibreOffice pone Carlito donde dice Calibri: miden igual
AZUL, GRIS, TINTA, RAYA, FONDO = "0B1E4A", "5B6472", "1E2430", "D5DAE1", "F4F6F9"
PAPEL = (21.59, 27.94)   # carta, en cm
# márgenes en cm: arriba, abajo, izquierda, derecha (la carta formal, como pide la GTC 185: 3-4 / 2-3 / 3-4 / 2-3)
MARGENES = {"carta_formal": (3.0, 2.5, 3.0, 2.5), "carta_sencilla": (2.5, 2.5, 2.8, 2.5),
            "cotizacion": (2.2, 2.2, 2.4, 2.4), "cuenta_cobro": (2.5, 2.5, 3.0, 2.5), "documento": (2.5, 2.5, 2.5, 2.5)}


def _e(**k):
    base = {"tam": 11.5, "negrita": False, "cursiva": False, "color": TINTA, "alin": "start", "antes": 0.0,
            "despues": 0.0, "linea": 115, "izq": 0.0, "primera": 0.0, "mayus": False, "espacio": 0.0,
            "raya": None, "junto": False}
    base.update(k)
    return base


ESTILOS = {
    "normal": _e(),
    "cuerpo": _e(alin="justify", despues=9),
    "parrafo": _e(despues=7),
    "fecha": _e(),
    "fecha_der": _e(alin="end"),
    "dest_inicio": _e(antes=30),
    "dest": _e(),
    "asunto": _e(antes=20),
    "saludo": _e(antes=20, despues=10),
    "despedida": _e(antes=6, junto=True),
    "firma_nombre": _e(antes=46, negrita=True, junto=True),
    "firma_dato": _e(tam=10.5, color=GRIS, junto=True),
    "linea_firma": _e(antes=40, color=GRIS, junto=True),
    "titulo": _e(tam=20, negrita=True, color=AZUL, despues=8),
    "h2": _e(tam=14, negrita=True, color=AZUL, antes=14, despues=4, junto=True),
    "h3": _e(tam=12, negrita=True, antes=10, despues=3, junto=True),
    "lista": _e(izq=0.65, primera=-0.4, despues=3),
    "regla": _e(despues=10, raya=AZUL),
    "emisor": _e(tam=14, negrita=True, color=AZUL),
    "emisor_dato": _e(tam=10, color=GRIS),
    "doc_titulo": _e(tam=18, negrita=True, color=AZUL, alin="end", mayus=True, espacio=1.5),
    "doc_dato": _e(tam=10, color=GRIS, alin="end"),
    "titulo_centro": _e(tam=16, negrita=True, color=AZUL, alin="center", mayus=True, espacio=1.2, despues=4),
    "centro_dato": _e(tam=10.5, color=GRIS, alin="center", despues=8),
    "etiqueta": _e(tam=8.5, negrita=True, color=GRIS, mayus=True, espacio=0.8, antes=14, despues=2, junto=True),
    "parte": _e(negrita=True),
    "parte_dato": _e(tam=10.5, color=GRIS),
    "suma": _e(tam=12, negrita=True, color=AZUL, despues=2),
    "letras": _e(tam=10, cursiva=True, color=GRIS, despues=4),
    "celda": _e(tam=10.5, linea=105),
    "celda_num": _e(tam=10.5, linea=105, alin="end"),
    "celda_cab": _e(tam=9, negrita=True, color="FFFFFF", mayus=True, espacio=0.5, linea=100),
    "celda_cab_num": _e(tam=9, negrita=True, color="FFFFFF", mayus=True, espacio=0.5, linea=100, alin="end"),
    "total_etiqueta": _e(tam=10.5, color=GRIS, alin="end"),
    "total_valor": _e(tam=10.5, alin="end"),
    "gran_total": _e(tam=12, negrita=True, color=AZUL, alin="end"),
    "nota": _e(tam=10, color=GRIS, izq=0.65, primera=-0.4, despues=2),
}
NOMBRE_ESTILO = {"cuerpo": "Cuerpo de carta", "parrafo": "Párrafo", "titulo": "Título", "h2": "Título 2",
                 "h3": "Título 3", "lista": "Lista", "firma_nombre": "Firma", "saludo": "Saludo",
                 "despedida": "Despedida", "asunto": "Asunto", "fecha": "Fecha"}


VINETA = "•\t"   # la viñeta y un tabulador: el texto queda alineado con la sangría


class P:
    """Un párrafo: su estilo y sus trozos [(texto, negrita, cursiva)]."""
    def __init__(self, estilo, trozos):
        self.estilo = estilo
        self.trozos = [t for t in trozos if t[0]]


class Tabla:
    """Filas de celdas; cada celda: (trozos, estilo del párrafo, clase: cab | celda | alt | limpia | total)."""
    def __init__(self, anchos, filas, cabecera=False):
        self.anchos, self.filas, self.cabecera = anchos, filas, cabecera


# ───────────────────────── el texto: marcas sencillas de la IA → trozos ─────────────────────────
_MARCA = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|__(?=\S)(.+?)(?<=\S)__|(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?!\w)"
                    r"|`{1,3}([^`]*)`{1,3}")
_MALOS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f￾￿\ud800-\udfff]")


def trozos(texto, negrita=False):
    """«Hola **Ana**» → [("Hola ", False, False), ("Ana", True, False)]. Las marcas sueltas que queden, fuera."""
    texto, salida, pos = str(texto), [], 0
    for m in _MARCA.finditer(texto):
        if m.start() > pos:
            salida.append((texto[pos:m.start()], negrita, False))
        if m.group(1) or m.group(2):
            salida.append((m.group(1) or m.group(2), True, False))
        elif m.group(3):
            salida.append((m.group(3), negrita, True))
        else:
            salida.append((m.group(4), negrita, False))
        pos = m.end()
    if pos < len(texto):
        salida.append((texto[pos:], negrita, False))
    return [(t.replace("**", "").replace("__", ""), b, i) for t, b, i in salida if t]


def _plano(texto):
    t = unicodedata.normalize("NFD", str(texto).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _sin_marcas(linea):
    return "".join(t for t, _, _ in trozos(linea)).strip()


def _lineas(texto):
    texto = str(texto or "")
    if "\n" not in texto:   # «\n» escritos como letras (como herramientas._html)
        texto = texto.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\t", " ")
    texto = _MALOS.sub("", texto.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " "))
    return [re.sub(r"^\s*>\s?", "", l).rstrip() for l in texto.split("\n")]


MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")


def hoy_bonito(hoy=None):
    hoy = hoy or datetime.date.today()
    return f"{hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}"


_FECHA = re.compile(r"\b\d{1,2}\s+de\s+(?:" + "|".join(MESES) + r"|setiembre)\s+(?:de|del)\s+\d{4}\b"
                    r"|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b\d{4}-\d{2}-\d{2}\b")


def _lugar_fecha(fecha, ciudad, hoy):
    fecha = (fecha or "").strip()
    if not fecha:
        fecha = hoy_bonito(hoy)
        return f"{ciudad.strip()}, {fecha}" if ciudad and ciudad.strip() else fecha[:1].upper() + fecha[1:]
    return fecha


# ───────────────────────── elegir la plantilla ─────────────────────────
_SALUDO = re.compile(r"^(?:estimad[oa]s?|apreciad[oa]s?|respetad[oa]s?|querid[oa]s?|distinguid[oa]s?|cordial saludo"
                     r"|reciba(?:n)? un (?:cordial|atento) saludo|hola\b|buen(?:os|as) (?:dias|tardes|noches)"
                     r"|a quien (?:corresponda|interese))")
_DESPEDIDA = re.compile(r"^(?:atentamente|cordialmente|sinceramente|respetuosamente|un (?:cordial |afectuoso |fuerte "
                        r"|gran )?(?:saludo|abrazo)|saludos(?: cordiales)?\W*$|con (?:carino|afecto|gratitud|aprecio)"
                        r"|quedo atent[oa]|quedo a (?:su|tu|vuestra) disposicion|un beso|besos\W*$|abrazos\W*$"
                        r"|gracias(?: de antemano| por (?:su|tu) atencion)?\W*$|agradezco (?:de antemano )?su atencion\W*$)")
_TRATAMIENTO = re.compile(r"^(?:senor(?:a|es|as|ita)?|sr[as]?\.?|doctor(?:a|es)?|dra?\.?|ingenier[oa]|ing\.?"
                          r"|licenciad[oa]|lic\.?|profesor(?:a)?|padre|honorable|h\.)(?:\s|:|$)")
_ASUNTO = re.compile(r"^\s*(?:asunto|ref(?:erencia)?\.?|re)\s*:\s*(.*)$", re.I)
_FORMAL = re.compile(r"\b(?:asunto|senor(?:a|es)?|atentamente|cordialmente|respetad|usted|ustedes|doctor|empresa"
                     r"|renuncia|solicit|certific|permiso|reclamo|peticion|derecho de peticion)\b")


def elegir(archivo="", texto="", plantilla=""):
    """La plantilla que se usa: la que dijo la IA (si es una de las de serie) o la que delata el texto."""
    dicha = re.sub(r"[\s\-]+", "_", _plano(plantilla).strip())
    if dicha in _ALIAS:
        return _ALIAS[dicha]
    nombre = _plano(re.sub(r"\.[a-z0-9]{2,4}$", "", str(archivo).rsplit("/", 1)[-1]))
    inicio = _plano(" ".join(_lineas(texto)[:8]))[:400]
    if "cuenta de cobro" in nombre or "cuenta_de_cobro" in nombre or re.search(r"\bcuenta de cobro\b", inicio):
        return "cuenta_cobro"
    if re.search(r"cotizacion|presupuesto", nombre) or re.search(r"^\W*(?:cotizacion|presupuesto)\b", inicio):
        return "cotizacion"
    lineas = [_plano(_sin_marcas(l)).strip() for l in _lineas(texto)]
    es_carta = "carta" in nombre or any(_SALUDO.match(l) for l in lineas) or any(
        _DESPEDIDA.match(l) and len(l) < 60 for l in lineas)
    if es_carta:
        return "carta_formal" if _FORMAL.search(_plano(texto)) or "formal" in nombre else "carta_sencilla"
    return "documento"


# ───────────────────────── cartas ─────────────────────────
def _bloques(lineas):
    """Las líneas no vacías, cada una con el número de su bloque (los bloques los separa una línea en blanco)."""
    salida, bloque, antes_vacia = [], 0, False
    for linea in lineas:
        if not linea.strip():
            antes_vacia = True
            continue
        if antes_vacia and salida:
            bloque += 1
        antes_vacia = False
        salida.append((linea.strip(), bloque))
    return salida


def _es_firma(bloque):
    return 1 <= len(bloque) <= 5 and all(len(l) <= 70 for l in bloque) and not bloque[0].rstrip().endswith(
        (".", ":", "?", "!")) and not _SALUDO.match(_plano(bloque[0]))


def partes_carta(texto):
    """El texto de una carta → {titulo, fecha, destinatario[], asunto, saludo, cuerpo[], despedida, firma[]}."""
    lineas = _bloques(_lineas(texto))
    p = {"titulo": "", "fecha": "", "destinatario": [], "asunto": "", "saludo": "", "cuerpo": [], "despedida": "",
         "firma": []}
    if lineas:   # «# Carta de renuncia» o «CARTA DE RENUNCIA» arriba del todo
        primera = lineas[0][0]
        letras = re.sub(r"[^A-Za-zÁÉÍÓÚÑáéíóúñ]", "", primera)
        if primera.startswith("#") or (letras and letras.isupper() and len(primera) <= 70
                                       and not _FECHA.search(_plano(primera))
                                       and not _TRATAMIENTO.match(_plano(primera))):
            p["titulo"] = _sin_marcas(primera.lstrip("# "))
            lineas = lineas[1:]
    for i, (linea, _) in enumerate(lineas[:5]):   # ciudad y fecha
        if _FECHA.search(_plano(linea)) and len(linea) <= 90 and not _SALUDO.match(_plano(linea)):
            p["fecha"] = _sin_marcas(linea)
            del lineas[i]
            break
    for i, (linea, _) in enumerate(lineas):       # asunto
        m = _ASUNTO.match(_sin_marcas(linea))
        if m:
            p["asunto"] = m.group(1).strip()
            del lineas[i]
            break
    corte = None                                  # despedida (la última) y firma
    for i in range(len(lineas) - 1, -1, -1):
        t = _plano(_sin_marcas(lineas[i][0]))
        if _DESPEDIDA.match(t) and len(t) <= 70:
            corte = i
            break
    if corte is not None:
        p["despedida"] = _sin_marcas(lineas[corte][0])
        p["firma"] = [l for l, _ in lineas[corte + 1:]]
        lineas = lineas[:corte]
    elif lineas and lineas[-1][1] > 0:            # sin despedida: el último bloque corto puede ser la firma
        ultimo = [l for l, b in lineas if b == lineas[-1][1]]
        if _es_firma(ultimo):
            p["firma"] = ultimo
            lineas = lineas[:-len(ultimo)]
    s = next((i for i, (l, _) in enumerate(lineas) if _SALUDO.match(_plano(_sin_marcas(l)))), None)
    if s is None:   # «Señora:» sola tras el bloque del destinatario también es un saludo
        s = next((i for i, (l, b) in enumerate(lineas) if i > 0 and b > lineas[0][1]
                  and re.fullmatch(r"(?:senor(?:a|es|as)?|doctor(?:a)?)\s*:", _plano(_sin_marcas(l)))), None)
    antes = lineas[:s] if s is not None else []
    if s is None and lineas:   # sin saludo: el bloque que empieza como destinatario («Señores …»), entre los 3 primeros
        ids = list(dict.fromkeys(b for _, b in lineas))[:3]
        for n, bloque in enumerate(ids):
            grupo = [l for l, b in lineas if b == bloque]
            hasta = sum(1 for _, b in lineas if b in ids[:n + 1])
            if _TRATAMIENTO.match(_plano(_sin_marcas(grupo[0]))) and len(lineas) > hasta and hasta <= 10 and \
                    all(len(l) <= 80 for l, _ in lineas[:hasta]):
                antes = lineas[:hasta]   # lo de antes (sus datos, como remitente) lo quita _quien_recibe
                break
    if antes and all(len(l) <= 80 for l, _ in antes) and len(antes) <= 10:
        p["destinatario"] = [l for l, _ in antes]
        p["bloques_dest"] = [b for _, b in antes]
        lineas = lineas[len(antes):]
    if s is not None and lineas and _plano(_sin_marcas(lineas[0][0])) and (
            _SALUDO.match(_plano(_sin_marcas(lineas[0][0]))) or lineas[0][0].rstrip().endswith(":")):
        p["saludo"] = lineas[0][0]
        lineas = lineas[1:]
    p["cuerpo"] = [l for l, _ in lineas]
    return p


def _parrafos(lineas, estilo):
    salida = []
    for linea in lineas:
        m = re.match(r"^[-*•]\s+(.*)$", linea)
        if m:
            salida.append(P("lista", [(VINETA, False, False)] + trozos(m.group(1))))
        elif re.match(r"^\d{1,2}[.)]\s+", linea):
            salida.append(P("lista", trozos(linea)))
        elif re.fullmatch(r"#{1,3}\s+.*", linea):
            salida.append(P("h3", trozos(linea.lstrip("# "), negrita=True)))
        else:
            salida.append(P(estilo, trozos(linea)))
    return salida


def _firma_de_ficha(datos, formal):
    firma = []
    if datos.get("nombre"):
        firma.append(datos["nombre"])
        if formal and datos.get("cedula"):
            firma.append(f"C.C. {datos['cedula']}")
        if formal and datos.get("cargo"):
            firma.append(datos["cargo"])
    return firma


# JC 24/11: «carta de renuncia dirigida a Morrison Hotel, firmada por mí» → la IA escribió arriba sus datos (como
# remitente) y luego «Señores / Morrison Hotel»; todo lo de antes del saludo se tomó como destinatario y la carta iba
# dirigida a él mismo («Juan Carlos Ortega, jefe, Morrison Hotel»). Reglas: quien recibe es el bloque que empieza por
# «Señor(es)/Doctor…»; lo de antes es el remitente y no va arriba (quien firma ya va abajo). Si en lo que queda sale el
# nombre de la persona (su ficha), se quita: ella firma, no recibe; sin inventar nombres ni cargos, queda
# «Señores / Morrison Hotel» (lo que dijo ella: `destino`).
_DIRIGIDA = re.compile(r"\b(?:dirigid[ao]s?|dirigirla|dirigirlo|enviad[ao]|que (?:va|vaya) dirigid[ao]|que (?:va|vaya)"
                       r"|para enviar|para mandar)\s+(?:a|al|a la|a los|a las|para|para el|para la)\s+"
                       r"|\b(?:carta|renuncia|solicitud|peticion|reclamo|cotizacion|cuenta de cobro)\b[^,.;]{0,40}?"
                       r"\b(?:para|a nombre de|dirigid[ao] a)\s+(?:el |la |los |las )?")
_FIN_DESTINO = re.compile(r"\s*(?:,|;|\.|:|\s(?:y|e|firmad\w*|que|con|donde|por|diciendo|explicando|porque|pues"
                          r"|desde|el dia|la fecha|ya que|a partir)\b|$)")


def destino_pedido(texto):
    """A quién va, dicho por la persona: «… dirigida a Morrison Hotel, firmada por mí» → «Morrison Hotel». "" si no
    lo dijo (o si es «a mí», «a mi jefe»: eso no es un nombre)."""
    original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(texto or ""))).strip()
    sin = "".join(unicodedata.normalize("NFD", c)[0] for c in original).lower()   # mismas posiciones, sin tildes
    for m in _DIRIGIDA.finditer(sin):
        fin = _FIN_DESTINO.search(sin, m.end())
        dicho = original[m.end():fin.start() if fin else len(original)].strip(" .,:;«»\"'")
        plano = _plano(dicho)
        if not dicho or len(dicho) > 60 or re.match(r"(?:mi|mis|tu|tus|su|sus|el|la|ella|el mismo|nadie|quien|que)\b",
                                                    plano) or plano in ("mi", "ti"):
            continue
        return dicho[:1].upper() + dicho[1:]
    return ""


def _es_suyo(linea, datos):
    """¿La línea es un dato de la persona (su nombre, cédula, cargo, celular, correo o dirección)?"""
    t = _plano(_sin_marcas(linea)).strip(" .,:")
    t = re.sub(r"^(?:senor(?:a|es)?|sr[as]?\.?|doctor(?:a)?|dra?\.?|nombre|remitente|de|cargo|c\.? ?c\.?|cedula)\s*:?\s*",
               "", t).strip()
    if not t:
        return False
    for campo in ("nombre", "cedula", "celular", "correo", "direccion"):
        v = _plano(str(datos.get(campo) or "")).strip()
        if v and len(v) >= 4 and (t == v or (campo == "nombre" and t.startswith(v))):
            return True
    return False


def _quien_recibe(p, datos, destino=""):
    """Las líneas del destinatario, sin el remitente ni la persona misma (ver arriba)."""
    lineas = list(p["destinatario"])
    bloques = p.get("bloques_dest") or [0] * len(lineas)
    grupos = []
    for linea, b in zip(lineas, bloques):
        if grupos and grupos[-1][0] == b:
            grupos[-1][1].append(linea)
        else:
            grupos.append((b, [linea]))
    grupos = [g for _, g in grupos]
    trato = next((i for i, g in enumerate(grupos) if _TRATAMIENTO.match(_plano(_sin_marcas(g[0])))), None)
    if trato:   # lo de antes de «Señores …» es el remitente
        grupos = grupos[trato:]
    if datos.get("nombre") and len(grupos) > 1:
        grupos = [g for g in grupos if not any(_es_suyo(l, datos) for l in g)] or grupos[-1:]
    salida = [l for g in grupos for l in g]
    if datos.get("nombre") and any(_es_suyo(l, datos) for l in salida):
        # la persona puesta como quien recibe: su nombre fuera y, con él, el cargo que venía pegado (no se inventa)
        resto = [l for l in salida if not _es_suyo(l, datos) and not _TRATAMIENTO.match(_plano(_sin_marcas(l)))]
        org = destino or (resto[-1] if resto and not re.match(r"(?:cargo|jefe|jefa)\b", _plano(resto[-1])) else "")
        salida = ["Señores", org] if org else []
    if not salida and destino:
        salida = ["Señores", destino]
    return salida


def carta(texto, formal=True, datos=None, hoy=None, destino=""):
    datos = datos or {}
    p = partes_carta(texto)
    p["destinatario"] = _quien_recibe(p, datos, destino)
    if p["firma"] and datos.get("nombre") and destino and not any(_es_suyo(l, datos) for l in p["firma"]) and \
            any(_plano(destino) in _plano(l) for l in p["firma"]):
        p["firma"] = []   # firmada por quien recibe: no; firma ella (su ficha)
    bloques = []
    fecha = _lugar_fecha(p["fecha"], datos.get("ciudad"), hoy)
    bloques.append(P("fecha" if formal else "fecha_der", trozos(fecha)))
    asunto = p["asunto"]
    if not asunto and formal and p["titulo"]:
        asunto = re.sub(r"^carta (?:de |del |para )?", "", p["titulo"], flags=re.I).strip()
        asunto = asunto[:1].upper() + asunto[1:]
    for i, linea in enumerate(p["destinatario"]):
        # el nombre en negrita: la línea de después de «Señora» (o la primera, si ya trae el nombre)
        solo_trato = bool(_TRATAMIENTO.match(_plano(_sin_marcas(p["destinatario"][0])))) and \
            len(_sin_marcas(p["destinatario"][0]).split()) <= 2
        nombre = i == (1 if solo_trato else 0)
        bloques.append(P("dest_inicio" if i == 0 else "dest", trozos(_sin_marcas(linea), negrita=nombre)))
    if asunto:
        bloques.append(P("asunto", [("Asunto: ", True, False)] + trozos(asunto)))
    if p["saludo"]:
        bloques.append(P("saludo", trozos(p["saludo"])))
    cuerpo = _parrafos(p["cuerpo"], "cuerpo" if formal else "parrafo")
    if not p["saludo"] and cuerpo:   # sin saludo: el aire de arriba lo lleva el primer párrafo
        bloques.append(P("saludo", cuerpo[0].trozos) if cuerpo[0].estilo in ("cuerpo", "parrafo") else cuerpo[0])
        cuerpo = cuerpo[1:]
    bloques += cuerpo
    despedida = p["despedida"] or ("Atentamente," if formal else "Un saludo,")
    bloques.append(P("despedida", trozos(despedida)))
    firma = p["firma"] or _firma_de_ficha(datos, formal)
    for i, linea in enumerate(firma):
        bloques.append(P("firma_nombre" if i == 0 else "firma_dato",
                         trozos(_sin_marcas(linea), negrita=i == 0)))
    return bloques


# ───────────────────────── dinero ─────────────────────────
_NUMERO = r"\d{1,3}(?:[.,  ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
# JC 24/11: «una cotización del software Mía, que cuesta 1.000 euros» → también euros y dólares («€1.000», «1.000
# euros», «USD 500», «500 dólares»), no solo pesos
_DINERO = re.compile(r"(?P<signo>US\$|U\$S|\$|€|\bcop\b|\bcol\$|\busd\b|\beur\b)?\s*(?P<n>" + _NUMERO + r")\s*"
                     r"(?P<escala>millones|millon|mil\b|k\b)?(?:\s*(?:de\s+)?(?:(?:pesos|cop|m/?cte|euros?|eur|usd"
                     r"|d[oó]lares|d[oó]lar)\b|€)\.?)*", re.I)
MONEDAS = ("COP", "EUR", "USD")
_EUR = re.compile(r"€|\beur\b|\beuros?\b", re.I)
_USD = re.compile(r"US\$|U\$S|\busd\b|\bd[oó]lar(?:es)?\b", re.I)


def moneda(texto):
    """«EUR», «USD» o «COP» (lo de siempre) según lo que diga el texto: «1.000 euros», «€», «USD», «dólares»."""
    texto = str(texto or "")
    m = re.search(r"(?im)^\s*(?:[-*•]\s*)?\**\s*(?:moneda|divisa)\s*\**\s*:\s*(.+)$", texto)
    if m:
        texto = m.group(1)
    if _EUR.search(texto):
        return "EUR"
    if _USD.search(texto):
        return "USD"
    return "COP"


def _a_decimal(n):
    n = n.replace(" ", "").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", n) and not re.fullmatch(r"\d{1,3}[.,]\d{3}", n) or \
            re.fullmatch(r"\d{1,3}(?:\.\d{3})+", n) or re.fullmatch(r"\d{1,3}(?:,\d{3})+", n):
        return Decimal(re.sub(r"[.,]", "", n))
    m = re.fullmatch(r"(\d{1,3}(?:[.,]\d{3})+)[.,](\d{1,2})", n)
    if m:
        return Decimal(re.sub(r"[.,]", "", m.group(1)) + "." + m.group(2))
    return Decimal(n.replace(",", "."))


def pesos(texto):
    """El primer valor en pesos de un texto («$1.500.000», «1,5 millones», «500 mil», «35000»), o None. Un número
    pequeño sin «$», sin puntos de mil ni «mil» no cuenta (es una cantidad)."""
    for m in _DINERO.finditer(str(texto)):
        crudo, escala = m.group("n"), (m.group("escala") or "").lower()
        if not (m.group("signo") or escala or re.search(r"[.,  ]\d{3}", crudo) or len(re.sub(r"\D", "", crudo)) >= 4):
            continue
        try:
            valor = _a_decimal(crudo)
        except InvalidOperation:
            continue
        valor *= {"millones": 1_000_000, "millon": 1_000_000, "mil": 1000, "k": 1000}.get(escala, 1)
        return valor
    return None


def en_pesos(valor, moneda_="COP"):
    """1500000 → «$1.500.000»; con centavos, «$1.500.000,50». En euros «€1.000», en dólares «US$1.000»."""
    valor = Decimal(valor).quantize(Decimal("0.01"))
    entero, centavos = divmod(abs(valor), 1)
    texto = f"{int(entero):,}".replace(",", ".")
    if centavos:
        texto += "," + f"{centavos:.2f}"[2:]
    signo = {"EUR": "€", "USD": "US$"}.get(moneda_, "$")
    return ("-" if valor < 0 else "") + signo + texto


_UNIDADES = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis "
             "diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco "
             "veintiséis veintisiete veintiocho veintinueve").split()
_DECENAS = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "ochenta", 9: "noventa"}
_CIENTOS = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos", 6: "seiscientos",
            7: "setecientos", 8: "ochocientos", 9: "novecientos"}


def _hasta_mil(n):
    if n == 100:
        return "cien"
    c, r = divmod(n, 100)
    partes = [_CIENTOS[c]] if c else []
    if r:
        d, u = divmod(r, 10)
        partes.append(_UNIDADES[r] if r < 30 else _DECENAS[d] + (f" y {_UNIDADES[u]}" if u else ""))
    return " ".join(partes)


def _apocope(texto):
    """«veintiuno mil» → «veintiún mil»; «uno millones» → «un millones» (lo arregla quien llama)."""
    return re.sub(r"veintiuno$", "veintiún", re.sub(r"(?<![a-z])uno$|(?<= y )uno$", "un", texto))


def en_letras(n):
    """Un número entero en palabras: 1500000 → «un millón quinientos mil»."""
    n = int(n)
    if n == 0:
        return "cero"
    millones, resto = divmod(n, 1_000_000)
    miles, unidades = divmod(resto, 1000)
    partes = []
    if millones:
        partes.append("un millón" if millones == 1 else _apocope(en_letras(millones)) + " millones")
    if miles:
        partes.append("mil" if miles == 1 else _apocope(_hasta_mil(miles)) + " mil")
    if unidades:
        partes.append(_hasta_mil(unidades))
    return " ".join(partes)


def pesos_en_letras(valor, moneda_="COP"):
    """1500000 → «un millón quinientos mil pesos m/cte»; 2000000 → «dos millones de pesos m/cte». En euros, «mil
    euros»; en dólares, «quinientos dólares» (JC 24/11)."""
    valor = Decimal(valor).quantize(Decimal("0.01"))
    entero = int(valor)
    centavos = int((valor - entero) * 100)
    texto = _apocope(en_letras(entero))
    if entero and entero % 1_000_000 == 0:
        texto += " de"
    nombre = {"EUR": ("euro", "euros"), "USD": ("dólar", "dólares")}.get(moneda_, ("peso", "pesos"))
    texto += " " + (nombre[0] if entero == 1 else nombre[1])
    if centavos:
        texto += f" con {centavos:02d}/100"
    return texto + (" m/cte" if moneda_ not in ("EUR", "USD") else "")


# ───────────────────────── cotización y cuenta de cobro: los datos ─────────────────────────
_CLAVES = [   # (campo, patrón de la etiqueta, ya sin tildes y en minúsculas)
    ("numero", r"(?:numero|no|n|nro|num)\.?|n[°º]|consecutivo|(?:cotizacion|cuenta de cobro) (?:no|n[°º]|numero|nro)\.?"),
    ("fecha", r"fecha(?: de (?:expedicion|elaboracion|emision))?|lugar y fecha|ciudad y fecha"),
    ("ciudad", r"ciudad|lugar"),
    ("cliente", r"cliente|para|senor(?:a|es|as)?|a nombre de|empresa cliente|contratante|pagador|quien paga"
                r"|dirigid[oa] a|destinatari[oa]|razon social(?: del cliente)?|cobrar a|a cargo de"),
    ("emisor", r"de|emisor|proveedor|debe a|quien cobra|beneficiari[oa]|contratista|prestador(?: del servicio)?"
               r"|elaborad[oa] por|remitente|vendedor|mi empresa|mi negocio|cotiza|cotizado por|quien cotiza"),
    ("nit", r"nit"),
    ("cc", r"c\.? ?c\.?|cedula(?: de ciudadania)?|documento(?: de identidad)?|identificacion|numero de cedula"),
    ("direccion", r"direccion"),
    ("telefono", r"telefono|celular|cel\.?|tel\.?|movil|whatsapp"),
    ("correo", r"correo(?: electronico)?|e-?mail"),
    ("concepto", r"concepto|por concepto de|descripcion|objeto|servicio|asunto|referencia|ref\.?"),
    ("valor", r"valor(?: total| a pagar| a cobrar)?|total(?: a pagar)?|la suma de|suma|monto|precio"),
    ("iva", r"iva"),
    ("moneda", r"moneda|divisa"),
    ("validez", r"validez|valid[oa] hasta|vigencia|oferta valida(?: hasta)?|vence"),
    ("pago", r"forma de pago|condiciones de pago|datos de pago|medio de pago|pago|consignar en|banco"
             r"|cuenta(?: bancaria| de ahorros| corriente)?"),
    ("entrega", r"entrega|tiempo de entrega|plazo(?: de entrega)?|duracion"),
    ("notas", r"notas?|observaciones?|condiciones(?: generales| comerciales)?|aclaraciones?|declaracion"),
]
_CLAVE = re.compile(r"^\s*(?:[-*•]\s*)?\**\s*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ°º.\s/]{1,40}?)\s*\**\s*:\s*\**\s*(.*?)\s*\**\s*$")
_DE_PARTE = {"nit", "cc", "direccion", "telefono", "correo"}
_TITULO_DOC = re.compile(r"^\W*(cotizacion|presupuesto|cuenta de cobro)\b(?:.*?(?:n[o°º.]*|numero|nro\.?|#)\s*[:#]?"
                         r"\s*([\w-]+))?", re.I)


def _campo(etiqueta):
    e = re.sub(r"\s+", " ", _plano(etiqueta)).strip(" .")
    for campo, patron in _CLAVES:
        if re.fullmatch(patron, e):
            return campo
    return None


def _item(linea):
    """«- 3 x Camiseta: $35.000» → (descripción, cantidad, valor unitario) o None si no lleva valor."""
    texto = _sin_marcas(re.sub(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+", "", linea))
    cantidad = Decimal(1)
    m = re.match(r"^(\d{1,4})\s*(?:x|×|und\.?|unid(?:ades|ad)?\.?|uds?\.?)?\s+(?=[^\d\s$])", texto, re.I)
    if m and not re.match(r"^\d{1,4}\s*(?:mil|millones|millon)\b", texto, re.I):
        cantidad, texto = Decimal(m.group(1)), texto[m.end():]
    else:
        m = re.search(r"(?:^|\s)[x×]\s*(\d{1,4})\b(?!\s*(?:mil|millones|\.\d{3}))|\((\d{1,4})\s*(?:und|unidades|uds?)\.?\)"
                      r"|\b(\d{1,4})\s+(?:unidades|und\.?|uds?\.?)\b", texto, re.I)
        if m:
            cantidad = Decimal(next(g for g in m.groups() if g))
            texto = texto[:m.start()] + " " + texto[m.end():]
    valores = [v for v in (pesos(t.group(0)) for t in _DINERO.finditer(texto)) if v is not None]
    if not valores:
        return None
    unitario = valores[0]
    if len(valores) >= 2 and cantidad > 1 and valores[-1] == valores[0] * cantidad:
        unitario = valores[0]
    elif len(valores) >= 2 and cantidad > 1 and valores[0] > valores[-1] and valores[0] == valores[-1] * cantidad:
        unitario = valores[-1]
    elif len(valores) == 1 and cantidad > 1 and re.search(r"(?:=|\btotal\b:?)\s*(?:\$|cop\b)?\s*\d", texto, re.I):
        unitario = (valores[0] / cantidad).quantize(Decimal("0.01"))   # «x 4 = $320.000»: es el total de la línea
    descripcion = texto
    for t in _DINERO.finditer(texto):
        if pesos(t.group(0)) is not None:
            descripcion = descripcion.replace(t.group(0).strip(), " ", 1)
    descripcion = re.sub(r"(?<!\w)(?:c/u|cada un[oa]|por unidad)(?!\w)", " ", descripcion, flags=re.I)
    descripcion = re.sub(r"\s+", " ", descripcion).strip()
    while True:   # lo que queda colgando al quitar el valor: «Camiseta a», «Logo:», «Horas por»
        antes = descripcion
        descripcion = re.sub(r"(?:\s*[:=\-–—,(]\s*)+$|^\s*[:=\-–—,]\s*", "", descripcion)
        descripcion = re.sub(r"\s+(?:valor unitario|unitario|total|a|por|de|en|x|×)$", "", descripcion,
                             flags=re.I).strip()
        if descripcion == antes:
            break
    return descripcion or "Servicio", cantidad, unitario


def _fila_tabla(linea):
    celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
    if all(re.fullmatch(r":?-{2,}:?", c) for c in celdas if c):
        return "separador"
    return celdas


def _item_de_celdas(celdas):
    celdas = [_sin_marcas(c) for c in celdas]
    if not celdas or not any(pesos(c) is not None for c in celdas[1:]):
        return None
    if len(celdas) == 2:
        return celdas[0] or "Servicio", Decimal(1), pesos(celdas[1])
    cantidad = re.sub(r"\D", "", celdas[1])
    cantidad = Decimal(cantidad) if cantidad and len(cantidad) <= 4 and pesos(celdas[1]) is None else Decimal(1)
    unitario = pesos(celdas[2]) if len(celdas) > 2 and pesos(celdas[2]) is not None else pesos(celdas[-1])
    if len(celdas) == 3 and pesos(celdas[1]) is not None:   # descripción | unitario | total
        unitario = pesos(celdas[1])
    return celdas[0] or "Servicio", cantidad, unitario


def datos_cobro(texto, plantilla):
    """El texto de una cotización o cuenta de cobro → sus datos. Lo que no se reconoce no se pierde: va a «otros»."""
    d = {"numero": "", "fecha": "", "ciudad": "", "concepto": "", "valor": None, "iva": "", "validez": "",
         "pago": [], "entrega": "", "notas": [], "otros": [], "libre": [], "items": [], "firma": [],
         "cliente": {}, "emisor": {}}
    parte = None
    seccion = None
    tras_despedida = False
    for linea in _lineas(texto):
        limpia = linea.strip()
        if not limpia:
            continue
        plano = _plano(_sin_marcas(limpia))
        if tras_despedida:
            d["firma"].append(_sin_marcas(limpia))
            continue
        if _DESPEDIDA.match(plano) and len(plano) <= 40:
            tras_despedida = True
            continue
        if limpia.startswith("#") or _TITULO_DOC.match(plano):
            m = _TITULO_DOC.match(_plano(limpia.lstrip("# ")))
            if m and m.group(2) and re.search(r"\d", m.group(2)):
                d["numero"] = m.group(2)
            para = re.search(r"\spara\s+(?:(?:el|la|los|las)\s+)?(\S.{1,80})$", _sin_marcas(limpia.lstrip("# ")),
                             re.I)
            if m and para and not d["cliente"].get("nombre"):   # «Cotización para la Panadería La Espiga»
                d["cliente"]["nombre"] = para.group(1).strip(" .:")
            if m or limpia.startswith("#"):
                continue
        if re.fullmatch(r"[-_=*]{3,}", limpia):
            continue
        if limpia.startswith("|"):
            celdas = _fila_tabla(limpia)
            if celdas != "separador":
                item = _item_de_celdas(celdas)
                if item:
                    d["items"].append(item)
            continue
        m = _CLAVE.match(limpia)
        campo = _campo(m.group(1)) if m else None
        if m and campo is None and len(m.group(1).split()) <= 4 and not re.match(r"^[-*•]", limpia) and \
                pesos(m.group(1)) is None:
            etiqueta, valor = _sin_marcas(m.group(1)), _sin_marcas(m.group(2))
            if valor:
                if pesos(valor) is not None and re.match(r"^\s*[-*•]", linea) is None and \
                        re.search(r"[a-z]", _plano(etiqueta)) and seccion not in ("pago", "notas"):
                    item = _item(f"{etiqueta}: {valor}")
                    if item:
                        d["items"].append(item)
                        continue
                d["otros"].append((etiqueta, valor))
            else:
                seccion = ("otra", etiqueta)
                d["notas"].append(etiqueta + ":")
            continue
        if campo:
            valor = _sin_marcas(m.group(2))
            if campo in ("cliente", "emisor"):
                parte = campo
                if valor:
                    d[campo]["nombre"] = valor
                seccion = None
                continue
            if campo in _DE_PARTE:
                quien = parte or ("emisor" if plantilla == "cotizacion" or campo != "nit" else "cliente")
                if valor:
                    d[quien].setdefault(campo, valor)
                continue
            if campo in ("pago", "notas"):
                seccion = campo
                if valor:
                    d[campo].append(valor)
                continue
            seccion = None
            if campo == "valor":
                d["valor"] = pesos(valor) if pesos(valor) is not None else d["valor"]
                if d["valor"] is None and valor:
                    d["otros"].append((_sin_marcas(m.group(1)), valor))
                continue
            if valor:
                d[campo] = valor
            continue
        if re.match(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+", limpia):
            item = _item(limpia) if seccion not in ("pago", "notas") or seccion is None else None
            if item:
                d["items"].append(item)
            elif seccion in ("pago",):
                d["pago"].append(_sin_marcas(re.sub(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+", "", limpia)))
            else:
                d["notas"].append(_sin_marcas(re.sub(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+", "", limpia)))
            continue
        if _FECHA.search(plano) and len(limpia) <= 80 and not d["fecha"]:
            d["fecha"] = _sin_marcas(limpia)
            continue
        if plantilla == "cuenta_cobro" and re.match(r"^debe a\b", plano):
            parte = "emisor"
            resto = _sin_marcas(limpia)[len("debe a"):].strip(" :")
            if resto:
                d["emisor"]["nombre"] = resto
            continue
        if seccion and seccion[0] == "otra" if isinstance(seccion, tuple) else False:
            d["notas"].append(_sin_marcas(limpia))
            continue
        d["libre"].append(limpia)
    d["moneda"] = moneda(texto)
    if d["fecha"] and not d["ciudad"]:
        ciudad = re.match(r"^\s*([A-Za-zÁÉÍÓÚÑáéíóúñ .]{3,40}),\s*\d", d["fecha"])
        if ciudad:
            d["ciudad"] = ciudad.group(1).strip()
    return d


def _con_ficha(d, datos, plantilla):
    """Quien cotiza o cobra: lo que dijo el texto y, si falta, lo suyo (su ficha)."""
    emisor = dict(d["emisor"])
    if datos and (not emisor.get("nombre") or _plano(emisor.get("nombre", "")) == _plano(datos.get("nombre", ""))):
        emisor.setdefault("nombre", datos.get("nombre", ""))
        if not emisor.get("nit"):
            emisor.setdefault("cc", datos.get("cedula", ""))
        emisor.setdefault("telefono", datos.get("celular", ""))
        emisor.setdefault("correo", datos.get("correo", ""))
        emisor.setdefault("direccion", datos.get("direccion", "") if plantilla == "cotizacion" else "")
    return {k: v for k, v in emisor.items() if v}


def faltan(texto, plantilla, datos=None):
    """Lo imprescindible que falta en una cotización o una cuenta de cobro (las cartas las mira herramientas.huecos)."""
    if plantilla not in ("cotizacion", "cuenta_cobro"):
        return []
    d = datos_cobro(texto, plantilla)
    emisor = _con_ficha(d, datos or {}, plantilla)
    falta = []
    if not emisor.get("nombre"):
        falta.append("quién cobra (su nombre o el de su negocio)" if plantilla == "cuenta_cobro"
                     else "quién cotiza (su nombre o el de su negocio)")
    if not d["cliente"].get("nombre"):
        falta.append("a quién va (el cliente)" if plantilla == "cotizacion" else "a quién se le cobra")
    if not d["items"] and d["valor"] is None:
        falta.append("los valores (qué se cobra y cuánto)")
    return falta


def _id(parte):
    """Las líneas de identificación de una parte: «NIT 900.123.456-7», «C.C. 1.020.304.050»."""
    salida = []
    if parte.get("nit"):
        salida.append("NIT " + re.sub(r"^nit\.?\s*:?\s*", "", parte["nit"], flags=re.I))
    if parte.get("cc"):
        salida.append("C.C. " + re.sub(r"^(?:c\.?\s?c\.?|cedula)\s*:?\s*", "", parte["cc"], flags=re.I))
    return salida


def _contacto(parte):
    return [v for v in (parte.get("direccion"), parte.get("telefono"), parte.get("correo")) if v]


def _calcular(d):
    filas = [(desc, cant, unit, cant * unit) for desc, cant, unit in d["items"]]
    subtotal = sum((f[3] for f in filas), Decimal(0)) if filas else (d["valor"] or Decimal(0))
    iva, nota_iva = Decimal(0), ""
    t = _plano(d["iva"])
    porcentaje = re.search(r"(\d{1,2}(?:[.,]\d+)?)\s*%?", t)
    if re.search(r"incluid|incluye", t):
        nota_iva = "Los valores incluyen IVA."
    elif re.search(r"\bno\b|exent|exclu|no responsable|no aplica|sin iva", t):
        nota_iva = "No responsable de IVA." if "responsable" in t else ""
    elif porcentaje or re.search(r"\bsi\b", t):
        p = Decimal(porcentaje.group(1).replace(",", ".")) if porcentaje else Decimal(19)
        iva = (subtotal * p / 100).quantize(Decimal("1"))
        d["iva_pct"] = p
    return filas, subtotal, iva, subtotal + iva, nota_iva


def _num(n):
    n = Decimal(n)
    return str(int(n)) if n == int(n) else f"{n:.2f}".replace(".", ",")


def _ancho_util(plantilla):
    _, _, izq, der = MARGENES[plantilla]
    return round(PAPEL[0] - izq - der, 2)


def _celdas_items(filas, con_cantidad=True, moneda_="COP"):
    if con_cantidad:
        cab = [("Descripción", "celda_cab"), ("Cant.", "celda_cab_num"), ("Valor unitario", "celda_cab_num"),
               ("Valor total", "celda_cab_num")]
    else:
        cab = [("Descripción", "celda_cab"), ("Valor", "celda_cab_num")]
    tabla = [[(trozos(t), e, "cab") for t, e in cab]]
    for i, (desc, cant, unit, total) in enumerate(filas):
        clase = "alt" if i % 2 else "celda"
        fila = [(trozos(desc), "celda", clase)]
        if con_cantidad:
            fila += [([(_num(cant), False, False)], "celda_num", clase),
                     ([(en_pesos(unit, moneda_), False, False)], "celda_num", clase)]
        fila.append(([(en_pesos(total, moneda_), False, False)], "celda_num", clase))
        tabla.append(fila)
    return tabla


def _totales(ancho, filas_tot):
    filas = []
    for i, (etiqueta, valor, grande) in enumerate(filas_tot):
        clase = "total" if grande else "limpia"
        filas.append([([], "normal", "limpia"),
                      ([(etiqueta, grande, False)], "gran_total" if grande else "total_etiqueta", clase),
                      ([(valor, grande, False)], "gran_total" if grande else "total_valor", clase)])
    return Tabla([ancho * 0.52, ancho * 0.26, ancho * 0.22], filas)


def _partes_lista(etiqueta, lineas):
    if not lineas:
        return []
    salida = [P("etiqueta", [(etiqueta, True, False)])]
    for linea in lineas:
        if linea.endswith(":") and len(linea) <= 42:
            salida.append(P("h3", trozos(linea, negrita=True)))
        else:
            salida.append(P("nota", [(VINETA, False, False)] + trozos(linea)))
    return salida


def _firma_cobro(d, emisor, raya):
    bloques = [P("despedida", [("Atentamente,", False, False)])] if not raya else []
    firma = d["firma"] or [emisor.get("nombre", "")] + _id(emisor)
    firma = [f for f in firma if f]
    if raya:
        bloques.append(P("linea_firma", [("_" * 34, False, False)]))
    for i, linea in enumerate(firma):
        estilo = "firma_dato" if i else ("parte" if raya else "firma_nombre")
        bloques.append(P(estilo, trozos(_sin_marcas(linea), negrita=i == 0)))
    return bloques


def cotizacion(texto, datos=None, hoy=None, en_blanco=False):
    plantilla = "cotizacion"
    d = datos_cobro(texto, plantilla)
    mon = d["moneda"]
    emisor = _con_ficha(d, datos or {}, plantilla)
    ancho = _ancho_util(plantilla)
    blanco = "________________" if en_blanco else ""
    izquierda = [P("emisor", trozos(emisor.get("nombre") or blanco))]
    izquierda += [P("emisor_dato", trozos(t)) for t in _id(emisor) + _contacto(emisor)]
    derecha = [P("doc_titulo", [("Cotización", True, False)])]
    if d["numero"]:
        derecha.append(P("doc_dato", [("No. " + d["numero"], True, False)]))
    derecha.append(P("doc_dato", trozos(_lugar_fecha(d["fecha"], d["ciudad"] or (datos or {}).get("ciudad"), hoy))))
    if d["validez"]:
        derecha.append(P("doc_dato", trozos("Válida hasta: " + d["validez"] if not re.search(
            r"\d+\s*d[ií]as", d["validez"]) else "Validez: " + d["validez"])))
    bloques = [Tabla([ancho * 0.56, ancho * 0.44], [[(izquierda, None, "limpia"), (derecha, None, "limpia")]]),
               P("regla", [])]
    cliente = d["cliente"]
    bloques.append(P("etiqueta", [("Cliente", True, False)]))
    bloques.append(P("parte", trozos(cliente.get("nombre") or blanco, negrita=True)))
    bloques += [P("parte_dato", trozos(t)) for t in _id(cliente) + _contacto(cliente)]
    if d["concepto"]:
        bloques.append(P("etiqueta", [("Asunto", True, False)]))
        bloques.append(P("parrafo", trozos(d["concepto"])))
    for linea in d["libre"]:
        bloques.append(P("parrafo", trozos(linea)))
    filas, subtotal, iva, total, nota_iva = _calcular(d)
    if not filas and d["valor"] is not None:
        filas = [(d["concepto"] or "Servicio", Decimal(1), d["valor"], d["valor"])]
    if filas:
        bloques.append(P("etiqueta", [("Detalle", True, False)]))
        bloques.append(Tabla([ancho * 0.49, ancho * 0.1, ancho * 0.205, ancho * 0.205], _celdas_items(filas, moneda_=mon),
                             cabecera=True))
        tot = []
        if iva:
            tot += [("Subtotal", en_pesos(subtotal, mon), False),
                    (f"IVA ({_num(d['iva_pct'])} %)", en_pesos(iva, mon), False)]
        tot.append(("Total", en_pesos(total, mon), True))
        bloques.append(_totales(ancho, tot))
        bloques.append(P("letras", [("Son: " + pesos_en_letras(total, mon) + ".", False, True)]))
    elif en_blanco:
        bloques.append(P("etiqueta", [("Detalle", True, False)]))
        bloques.append(Tabla([ancho * 0.49, ancho * 0.1, ancho * 0.205, ancho * 0.205],
                             _celdas_items([("", Decimal(0), Decimal(0), Decimal(0))] * 0) +
                             [[([], "celda", "celda")] * 4 for _ in range(5)], cabecera=True))
    condiciones = []
    if d["entrega"]:
        condiciones.append("Entrega: " + d["entrega"])
    condiciones += ["Forma de pago: " + p if not re.search(r"^(?:forma de )?pago", _plano(p)) else p for p in d["pago"]]
    condiciones += d["notas"] + [f"{k}: {v}" for k, v in d["otros"]]
    if nota_iva:
        condiciones.append(nota_iva)
    bloques += _partes_lista("Condiciones", condiciones)
    bloques += _firma_cobro(d, emisor, raya=False)
    return bloques


def cuenta_cobro(texto, datos=None, hoy=None, en_blanco=False):
    plantilla = "cuenta_cobro"
    d = datos_cobro(texto, plantilla)
    mon = d["moneda"]
    emisor = _con_ficha(d, datos or {}, plantilla)
    ancho = _ancho_util(plantilla)
    blanco = "________________" if en_blanco else ""
    titulo = "Cuenta de cobro" + (f" No. {d['numero']}" if d["numero"] else "")
    bloques = [P("titulo_centro", [(titulo, True, False)]),
               P("centro_dato", trozos(_lugar_fecha(d["fecha"], d["ciudad"] or (datos or {}).get("ciudad"), hoy))),
               P("regla", [])]
    cliente = d["cliente"]
    bloques.append(P("parte", trozos((cliente.get("nombre") or blanco).upper() if not en_blanco or
                                     cliente.get("nombre") else blanco, negrita=True)))
    bloques += [P("parte_dato", trozos(t)) for t in _id(cliente) + _contacto(cliente)]
    bloques.append(P("etiqueta", [("Debe a", True, False)]))
    bloques.append(P("parte", trozos((emisor.get("nombre") or blanco).upper() if emisor.get("nombre") else blanco,
                                     negrita=True)))
    bloques += [P("parte_dato", trozos(t)) for t in _id(emisor)]
    filas, subtotal, iva, total, nota_iva = _calcular(d)
    bloques.append(P("etiqueta", [("La suma de", True, False)]))
    if filas or d["valor"] is not None:
        bloques.append(P("suma", [(pesos_en_letras(total, mon).upper(), True, False)]))
        bloques.append(P("parte_dato", [(f"({en_pesos(total, mon)})", False, False)]))
    else:
        bloques.append(P("suma", [(blanco or "—", True, False)]))
    solo = filas[0][0] if len(filas) == 1 and filas[0][1] == 1 else ""   # una sola cosa: es el concepto
    concepto = d["concepto"] or solo or " ".join(d["libre"])
    if concepto or en_blanco:
        bloques.append(P("etiqueta", [("Por concepto de", True, False)]))
        bloques.append(P("cuerpo", trozos(concepto or blanco)))
        if d["concepto"] or solo:
            bloques += [P("cuerpo", trozos(l)) for l in d["libre"]]
    if len(filas) > 1 or (filas and filas[0][1] != 1):
        tot = []
        if iva:
            tot += [("Subtotal", en_pesos(subtotal, mon), False),
                    (f"IVA ({_num(d['iva_pct'])} %)", en_pesos(iva, mon), False)]
        tot.append(("Total", en_pesos(total, mon), True))
        bloques.append(P("etiqueta", [("Detalle", True, False)]))
        bloques.append(Tabla([ancho * 0.49, ancho * 0.1, ancho * 0.205, ancho * 0.205], _celdas_items(filas, moneda_=mon),
                             cabecera=True))
        bloques.append(_totales(ancho, tot))
    bloques += _partes_lista("Datos para el pago", d["pago"])
    notas = d["notas"] + [f"{k}: {v}" for k, v in d["otros"]] + ([nota_iva] if nota_iva else [])
    bloques += _partes_lista("Notas", notas)
    contacto = _contacto(emisor)
    firma = _firma_cobro(d, emisor, raya=True)
    if contacto and not d["firma"]:
        firma.append(P("firma_dato", trozos(" · ".join(contacto))))
    bloques += firma
    return bloques


# ───────────────────────── documento libre ─────────────────────────
def documento(texto, plantilla="documento"):
    bloques, tabla, primero = [], [], True
    ancho = _ancho_util(plantilla)

    def cerrar_tabla():
        if tabla:
            n = max(len(f) for f in tabla)
            filas = []
            for i, fila in enumerate(tabla):
                fila = fila + [""] * (n - len(fila))
                cab = i == 0 and len(tabla) > 1
                clase = "cab" if cab else ("alt" if i % 2 == 0 else "celda")
                filas.append([(trozos(c), "celda_cab" if cab else (
                    "celda_num" if pesos(c) is not None and len(c) < 25 else "celda"), clase) for c in fila])
            bloques.append(Tabla([ancho / n] * n, filas, cabecera=len(tabla) > 1))
            tabla.clear()

    for linea in _lineas(texto):
        limpia = linea.strip()
        if limpia.startswith("|") and limpia.count("|") >= 2:
            celdas = _fila_tabla(limpia)
            if celdas != "separador":
                tabla.append(celdas)
            continue
        cerrar_tabla()
        if not limpia:
            continue
        m = re.match(r"^(#{1,3})\s+(.*)$", limpia)
        if m:
            nivel = len(m.group(1))
            estilo = "titulo" if nivel == 1 and primero else "h2" if nivel <= 2 else "h3"
            bloques.append(P(estilo, trozos(_sin_marcas(m.group(2)), negrita=True)))
        elif re.fullmatch(r"[-_*]{3,}", limpia):
            bloques.append(P("regla", []))
        elif re.fullmatch(r"\*\*[^*]{1,80}\*\*:?", limpia):
            bloques.append(P("h3", trozos(_sin_marcas(limpia), negrita=True)))
        else:
            bloques += _parrafos([limpia], "parrafo")
        primero = False
    cerrar_tabla()
    return bloques or [P("parrafo", [])]


def componer(texto, plantilla, datos=None, hoy=None, en_blanco=False, destino=""):
    """Los bloques (párrafos y tablas) del documento con esa plantilla."""
    if plantilla == "carta_formal":
        return carta(texto, True, datos, hoy, destino)
    if plantilla == "carta_sencilla":
        return carta(texto, False, datos, hoy, destino)
    if plantilla == "cotizacion":
        return cotizacion(texto, datos, hoy, en_blanco)
    if plantilla == "cuenta_cobro":
        return cuenta_cobro(texto, datos, hoy, en_blanco)
    return documento(texto)


# ───────────────────────── escribir: ODF (.odt) ─────────────────────────
def _x(texto, atributo=False):
    """Texto → XML seguro: sin caracteres prohibidos y con &, <, > (y comillas en atributos) escapados."""
    t = _MALOS.sub("", str(texto)).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return t.replace('"', "&quot;").replace("'", "&apos;") if atributo else t


NS_ODF = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
          'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
          'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
          'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" '
          'xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0" '
          'xmlns:dc="http://purl.org/dc/elements/1.1/" office:version="1.3"')
_ALIN_ODF = {"start": "start", "end": "end", "center": "center", "justify": "justify"}


def _estilo_odf(nombre, e):
    par = [f'fo:margin-top="{e["antes"]}pt"', f'fo:margin-bottom="{e["despues"]}pt"',
           f'fo:text-align="{_ALIN_ODF[e["alin"]]}"', f'fo:line-height="{e["linea"]}%"']
    if e["alin"] == "justify":
        par.append('style:justify-single-word="false"')
    if e["izq"] or e["primera"]:
        par += [f'fo:margin-left="{e["izq"]}cm"', f'fo:text-indent="{e["primera"]}cm"']
    if e["junto"]:
        par.append('fo:keep-with-next="always"')
    if e["raya"]:
        par += [f'fo:border-bottom="0.75pt solid #{e["raya"]}"', 'fo:padding-bottom="2pt"']
    txt = [f'fo:font-size="{e["tam"]}pt"', f'style:font-size-complex="{e["tam"]}pt"', f'fo:color="#{e["color"]}"']
    if e["negrita"]:
        txt += ['fo:font-weight="bold"', 'style:font-weight-complex="bold"']
    if e["cursiva"]:
        txt += ['fo:font-style="italic"', 'style:font-style-complex="italic"']
    if e["mayus"]:
        txt.append('fo:text-transform="uppercase"')
    if e["espacio"]:
        txt.append(f'fo:letter-spacing="{e["espacio"]}pt"')
    visible = _x(NOMBRE_ESTILO.get(nombre, nombre.replace("_", " ").capitalize()), True)
    return (f'<style:style style:name="m_{nombre}" style:display-name="{visible}" style:family="paragraph" '
            f'style:parent-style-name="Standard"><style:paragraph-properties {" ".join(par)}/>'
            f'<style:text-properties {" ".join(txt)}/></style:style>')


def _estilos_odf(plantilla):
    arriba, abajo, izq, der = MARGENES[plantilla]
    estilos = "".join(_estilo_odf(n, e) for n, e in ESTILOS.items())
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            f'<office:document-styles {NS_ODF}>'
            f'<office:font-face-decls><style:font-face style:name="{LETRA_ODT}" svg:font-family="{LETRA_ODT}" '
            'style:font-family-generic="swiss" style:font-pitch="variable"/></office:font-face-decls>'
            '<office:styles><style:default-style style:family="paragraph">'
            '<style:paragraph-properties fo:orphans="2" fo:widows="2" style:writing-mode="lr-tb"/>'
            f'<style:text-properties style:font-name="{LETRA_ODT}" style:font-name-complex="{LETRA_ODT}" '
            f'fo:font-size="11.5pt" fo:color="#{TINTA}" fo:language="es" fo:country="CO" fo:hyphenate="false"/>'
            '</style:default-style>'
            '<style:style style:name="Standard" style:family="paragraph" style:class="text"/>'
            f'{estilos}</office:styles>'
            '<office:automatic-styles><style:page-layout style:name="pm1"><style:page-layout-properties '
            f'fo:page-width="{PAPEL[0]}cm" fo:page-height="{PAPEL[1]}cm" style:print-orientation="portrait" '
            f'fo:margin-top="{arriba}cm" fo:margin-bottom="{abajo}cm" fo:margin-left="{izq}cm" '
            f'fo:margin-right="{der}cm"/></style:page-layout></office:automatic-styles>'
            '<office:master-styles><style:master-page style:name="Standard" style:page-layout-name="pm1"/>'
            '</office:master-styles></office:document-styles>')


_SPAN = {(True, False): "T_b", (False, True): "T_i", (True, True): "T_bi"}
def _bordes_odf(arriba="none", abajo="none"):
    return f'fo:border-top="{arriba}" fo:border-left="none" fo:border-right="none" fo:border-bottom="{abajo}"'


_CELDA_ODF = {
    "cab": f'fo:background-color="#{AZUL}" ' + _bordes_odf(),
    "celda": 'fo:background-color="transparent" ' + _bordes_odf(abajo=f"0.5pt solid #{RAYA}"),
    "alt": f'fo:background-color="#{FONDO}" ' + _bordes_odf(abajo=f"0.5pt solid #{RAYA}"),
    "limpia": 'fo:background-color="transparent" ' + _bordes_odf(),
    "total": 'fo:background-color="transparent" ' + _bordes_odf(arriba=f"1pt solid #{AZUL}"),
}


def _p_odf(p):
    dentro = []
    for texto, negrita, cursiva in p.trozos:
        t = "<text:tab/>".join(_x(trozo) for trozo in texto.split("\t"))   # el tabulador de las viñetas
        dentro.append(f'<text:span text:style-name="{_SPAN[(negrita, cursiva)]}">{t}</text:span>'
                      if negrita or cursiva else t)
    return f'<text:p text:style-name="m_{p.estilo}">{"".join(dentro)}</text:p>'


def _bloques_odf(bloques, tablas):
    salida = []
    for b in bloques:
        if isinstance(b, P):
            salida.append(_p_odf(b))
            continue
        tablas.append(b)
        n = len(tablas)
        filas = []
        for i, fila in enumerate(b.filas):
            celdas = []
            for contenido, estilo, clase in fila:
                if contenido and isinstance(contenido[0], (P, Tabla)):
                    dentro = _bloques_odf(contenido, tablas)
                else:
                    dentro = _p_odf(P(estilo or "normal", contenido))
                celdas.append(f'<table:table-cell table:style-name="c_{clase}" office:value-type="string">'
                              f'{dentro}</table:table-cell>')
            fila_xml = f'<table:table-row>{"".join(celdas)}</table:table-row>'
            filas.append(f"<table:table-header-rows>{fila_xml}</table:table-header-rows>"
                         if i == 0 and b.cabecera else fila_xml)
        columnas = "".join(f'<table:table-column table:style-name="Tabla{n}.C{j}"/>' for j in range(len(b.anchos)))
        salida.append(f'<table:table table:name="Tabla{n}" table:style-name="Tabla{n}">{columnas}{"".join(filas)}'
                      '</table:table>')
    return "".join(salida)


def odt(bloques, plantilla="documento", titulo=""):
    """Los bloques → los bytes de un .odt (ODF 1.3)."""
    tablas = []
    cuerpo = _bloques_odf(bloques, tablas)
    auto = ['<style:style style:name="T_b" style:family="text"><style:text-properties fo:font-weight="bold" '
            'style:font-weight-complex="bold"/></style:style>',
            '<style:style style:name="T_i" style:family="text"><style:text-properties fo:font-style="italic" '
            'style:font-style-complex="italic"/></style:style>',
            '<style:style style:name="T_bi" style:family="text"><style:text-properties fo:font-weight="bold" '
            'style:font-weight-complex="bold" fo:font-style="italic" style:font-style-complex="italic"/></style:style>']
    for clase, props in _CELDA_ODF.items():
        relleno = "0.05cm" if clase == "limpia" else "0.13cm"
        auto.append(f'<style:style style:name="c_{clase}" style:family="table-cell"><style:table-cell-properties '
                    f'{props} fo:padding-top="{relleno}" fo:padding-bottom="{relleno}" fo:padding-left="0.18cm" '
                    'fo:padding-right="0.18cm" style:vertical-align="middle"/></style:style>')
    for n, t in enumerate(tablas, 1):
        auto.append(f'<style:style style:name="Tabla{n}" style:family="table"><style:table-properties '
                    f'style:width="{sum(t.anchos):.2f}cm" table:align="left" fo:margin-top="3pt" '
                    'fo:margin-bottom="6pt"/></style:style>')
        for j, a in enumerate(t.anchos):
            auto.append(f'<style:style style:name="Tabla{n}.C{j}" style:family="table-column">'
                        f'<style:table-column-properties style:column-width="{a:.2f}cm"/></style:style>')
    contenido = ('<?xml version="1.0" encoding="UTF-8"?>'
                 f'<office:document-content {NS_ODF}>'
                 f'<office:font-face-decls><style:font-face style:name="{LETRA_ODT}" svg:font-family="{LETRA_ODT}" '
                 'style:font-family-generic="swiss" style:font-pitch="variable"/></office:font-face-decls>'
                 f'<office:automatic-styles>{"".join(auto)}</office:automatic-styles>'
                 f'<office:body><office:text>{cuerpo}</office:text></office:body></office:document-content>')
    ahora = datetime.datetime.now().replace(microsecond=0).isoformat()
    meta = ('<?xml version="1.0" encoding="UTF-8"?>'
            f'<office:document-meta {NS_ODF}><office:meta><meta:generator>Markai OS</meta:generator>'
            f'<dc:title>{_x(titulo)}</dc:title><meta:creation-date>{ahora}</meta:creation-date>'
            f'<dc:date>{ahora}</dc:date><dc:language>es-CO</dc:language></office:meta></office:document-meta>')
    manifiesto = ('<?xml version="1.0" encoding="UTF-8"?>'
                  '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" '
                  'manifest:version="1.3">'
                  '<manifest:file-entry manifest:full-path="/" manifest:version="1.3" '
                  'manifest:media-type="application/vnd.oasis.opendocument.text"/>'
                  '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                  '<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>'
                  '<manifest:file-entry manifest:full-path="meta.xml" manifest:media-type="text/xml"/>'
                  '</manifest:manifest>')
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w") as z:
        # el «mimetype» va primero y sin comprimir: así reconoce el tipo cualquier programa (ODF 1.3, 3.3)
        z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.text",
                   compress_type=zipfile.ZIP_STORED)
        for nombre, datos in (("content.xml", contenido), ("styles.xml", _estilos_odf(plantilla)),
                              ("meta.xml", meta), ("META-INF/manifest.xml", manifiesto)):
            z.writestr(nombre, datos.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
    return salida.getvalue()


# ───────────────────────── escribir: Office Open XML (.docx) ─────────────────────────
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_ALIN_DOCX = {"start": "left", "end": "right", "center": "center", "justify": "both"}


def _tw(cm):
    return int(round(cm * 566.93))


def _rpr(e=None, negrita=False, cursiva=False):
    """Las propiedades de letra, en el orden que exige Word (rFonts, b, i, caps, color, spacing, sz, lang)."""
    partes = []
    if e is not None:
        partes.append(f'<w:rFonts w:ascii="{LETRA_DOCX}" w:hAnsi="{LETRA_DOCX}" w:cs="{LETRA_DOCX}"/>')
    if negrita or (e and e["negrita"]):
        partes += ["<w:b/>", "<w:bCs/>"]
    if cursiva or (e and e["cursiva"]):
        partes += ["<w:i/>", "<w:iCs/>"]
    if e is not None:
        if e["mayus"]:
            partes.append("<w:caps/>")
        partes.append(f'<w:color w:val="{e["color"]}"/>')
        if e["espacio"]:
            partes.append(f'<w:spacing w:val="{int(e["espacio"] * 20)}"/>')
        mitad = int(round(e["tam"] * 2))
        partes += [f'<w:sz w:val="{mitad}"/>', f'<w:szCs w:val="{mitad}"/>', '<w:lang w:val="es-CO"/>']
    return f"<w:rPr>{''.join(partes)}</w:rPr>" if partes else ""


def _ppr(e):
    partes = []
    if e["junto"]:
        partes.append("<w:keepNext/>")
    if e["raya"]:
        partes.append(f'<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="2" w:color="{e["raya"]}"/></w:pBdr>')
    partes.append(f'<w:spacing w:before="{int(e["antes"] * 20)}" w:after="{int(e["despues"] * 20)}" '
                  f'w:line="{int(240 * e["linea"] / 100)}" w:lineRule="auto"/>')
    if e["izq"] or e["primera"]:
        sangria = (f'w:hanging="{_tw(-e["primera"])}"' if e["primera"] < 0 else f'w:firstLine="{_tw(e["primera"])}"')
        partes.append(f'<w:ind w:left="{_tw(e["izq"])}" {sangria}/>')
    partes.append(f'<w:jc w:val="{_ALIN_DOCX[e["alin"]]}"/>')
    return "".join(partes)


def _estilos_docx():
    estilos = []
    for nombre, e in ESTILOS.items():
        visible = _x(NOMBRE_ESTILO.get(nombre, nombre.replace("_", " ").capitalize()), True)
        estilos.append(f'<w:style w:type="paragraph" w:customStyle="1" w:styleId="m{nombre.replace("_", "")}">'
                       f'<w:name w:val="{visible}"/><w:basedOn w:val="Normal"/><w:qFormat/>'
                       f'<w:pPr>{_ppr(e)}</w:pPr>{_rpr(e)}</w:style>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr>'
            f'<w:rFonts w:ascii="{LETRA_DOCX}" w:hAnsi="{LETRA_DOCX}" w:eastAsia="{LETRA_DOCX}" w:cs="{LETRA_DOCX}"/>'
            f'<w:color w:val="{TINTA}"/><w:sz w:val="23"/><w:szCs w:val="23"/><w:lang w:val="es-CO"/>'
            '</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="276" w:lineRule="auto"/>'
            '</w:pPr></w:pPrDefault></w:docDefaults>'
            '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/>'
            '</w:style>'
            '<w:style w:type="table" w:default="1" w:styleId="TablaNormal"><w:name w:val="Normal Table"/>'
            '<w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/>'
            '<w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/>'
            '</w:tblCellMar></w:tblPr></w:style>'
            f'{"".join(estilos)}</w:styles>')


_BORDES_DOCX = {
    "cab": "", "limpia": "",
    "celda": f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{RAYA}"/>',
    "alt": f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{RAYA}"/>',
    "total": f'<w:top w:val="single" w:sz="8" w:space="0" w:color="{AZUL}"/>',
}
_FONDO_DOCX = {"cab": AZUL, "alt": FONDO}


def _p_docx(p):
    corridas = "".join(f'<w:r>{_rpr(None, negrita, cursiva)}' + "<w:tab/>".join(
        f'<w:t xml:space="preserve">{_x(trozo)}</w:t>' for trozo in texto.split("\t")) + "</w:r>"
        for texto, negrita, cursiva in p.trozos)
    return f'<w:p><w:pPr><w:pStyle w:val="m{p.estilo.replace("_", "")}"/></w:pPr>{corridas}</w:p>'


def _bloques_docx(bloques):
    salida = []
    for b in bloques:
        if isinstance(b, P):
            salida.append(_p_docx(b))
            continue
        anchos = [_tw(a) for a in b.anchos]
        filas = []
        for i, fila in enumerate(b.filas):
            celdas = []
            for j, (contenido, estilo, clase) in enumerate(fila):
                if contenido and isinstance(contenido[0], (P, Tabla)):
                    dentro = _bloques_docx(contenido)
                    if not dentro.endswith("</w:p>"):
                        dentro += "<w:p/>"
                else:
                    dentro = _p_docx(P(estilo or "normal", contenido))
                bordes = _BORDES_DOCX[clase]
                fondo = (f'<w:shd w:val="clear" w:color="auto" w:fill="{_FONDO_DOCX[clase]}"/>'
                         if clase in _FONDO_DOCX else "")
                relleno = 30 if clase == "limpia" else 75
                celdas.append(f'<w:tc><w:tcPr><w:tcW w:w="{anchos[j]}" w:type="dxa"/>'
                              f'{"<w:tcBorders>" + bordes + "</w:tcBorders>" if bordes else ""}{fondo}'
                              f'<w:tcMar><w:top w:w="{relleno}" w:type="dxa"/><w:bottom w:w="{relleno}" w:type="dxa"/>'
                              f'</w:tcMar><w:vAlign w:val="center"/></w:tcPr>{dentro}</w:tc>')
            cabecera = "<w:trPr><w:tblHeader/></w:trPr>" if i == 0 and b.cabecera else ""
            filas.append(f"<w:tr>{cabecera}{''.join(celdas)}</w:tr>")
        nada = "".join(f'<w:{lado} w:val="nil"/>' for lado in ("top", "left", "bottom", "right", "insideH", "insideV"))
        salida.append(f'<w:tbl><w:tblPr><w:tblW w:w="{sum(anchos)}" w:type="dxa"/><w:tblBorders>{nada}'
                      '</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="102" w:type="dxa"/>'
                      '<w:right w:w="102" w:type="dxa"/></w:tblCellMar><w:tblLook w:val="0000"/></w:tblPr>'
                      f'<w:tblGrid>{"".join(f"<w:gridCol w:w={chr(34)}{a}{chr(34)}/>" for a in anchos)}</w:tblGrid>'
                      f'{"".join(filas)}</w:tbl>')
    return "".join(salida)


def docx(bloques, plantilla="documento", titulo=""):
    """Los bloques → los bytes de un .docx (se abre igual en Word y en LibreOffice)."""
    arriba, abajo, izq, der = MARGENES[plantilla]
    cuerpo = _bloques_docx(bloques)
    if not cuerpo.endswith("</w:p>"):
        cuerpo += "<w:p/>"   # Word quiere un párrafo antes del final de la sección
    documento_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     f'<w:document {W}><w:body>{cuerpo}<w:sectPr>'
                     f'<w:pgSz w:w="{_tw(PAPEL[0])}" w:h="{_tw(PAPEL[1])}"/>'
                     f'<w:pgMar w:top="{_tw(arriba)}" w:right="{_tw(der)}" w:bottom="{_tw(abajo)}" '
                     f'w:left="{_tw(izq)}" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body>'
                     '</w:document>')
    ahora = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tipos = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
             'wordprocessingml.document.main+xml"/>'
             '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
             'wordprocessingml.styles+xml"/>'
             '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.'
             'core-properties+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'officeDocument" Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/'
            'core-properties" Target="docProps/core.xml"/></Relationships>')
    rels_doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                'styles" Target="styles.xml"/></Relationships>')
    nucleo = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
              'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
              'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
              f'<dc:title>{_x(titulo)}</dc:title><dc:language>es-CO</dc:language>'
              f'<dcterms:created xsi:type="dcterms:W3CDTF">{ahora}</dcterms:created></cp:coreProperties>')
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, datos in (("[Content_Types].xml", tipos), ("_rels/.rels", rels),
                              ("word/_rels/document.xml.rels", rels_doc), ("word/document.xml", documento_xml),
                              ("word/styles.xml", _estilos_docx()), ("docProps/core.xml", nucleo)):
            z.writestr(nombre, datos.encode("utf-8"))
    return salida.getvalue()


def hacer(texto, formato, plantilla="documento", datos=None, titulo="", hoy=None, en_blanco=False, destino=""):
    """El documento entero (bytes) en «odt» o «docx» con esa plantilla. `destino`: a quién va, dicho por la persona
    (destino_pedido)."""
    plantilla = plantilla if plantilla in PLANTILLAS else "documento"
    bloques = componer(texto, plantilla, datos or {}, hoy, en_blanco, destino)
    return (docx if formato == "docx" else odt)(bloques, plantilla, titulo)
