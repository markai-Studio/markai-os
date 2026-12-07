# SPDX-License-Identifier: GPL-3.0-or-later
"""enrutador · qué herramientas ve la IA en cada pedido (paso 6 de la capa de herramientas, 17/11). Sin IA: 0 ms.

Por qué: con todas las herramientas a la vez cada pedido pesaba ~6.500 tokens en Groq (tope gratis: 8.000 por minuto;
un pedido por minuto y «cuota agotada») y la IA pequeña del equipo se perdía entre tantas. Ahora:
  - elegir(texto, …) puntúa cada vista de capacidades.VISTAS con BM25 sobre palabras y trozos de 3 letras (aguanta
    faltas: «instalame el gim», «guifi») contra sus claves, sus acciones, sus alias y sus frases de ejemplo;
    se queda con 2-4 vistas (con duda, más; nunca ninguna) + siempre markai. Lo que tiene delante (una foto abierta,
    una lista en pantalla) y lo del turno anterior («sí», «la segunda», «y ahora ábrelo») también cuentan.
  - kit(vistas): para el motor del equipo (llama.cpp), uno de unos pocos juegos FIJOS de vistas. Cambiar las
    herramientas obliga a releer todo el principio del pedido (minutos en el Asus); con juegos fijos, lo ya leído de
    cada uno se guarda en el disco del motor y se recupera en un segundo (puente._ranura).
Si la IA pide una herramienta que existe pero no se le mandó, el núcleo la entiende igual (capacidades.par) y pasa
por los frenos como todo: elegir mal aquí cuesta un turno más, nunca seguridad.
"""
import math
import re
import unicodedata
from collections import Counter

import capacidades

# palabras que no dicen nada de qué herramienta hace falta
VACIAS = set("""a al algo ahi ahora alla aqui asi bien bueno como con cual de del el ella en es esa ese eso esta
este esto estas estos favor gracias ha hay la las le les lo los me mas mi mis muy no nos o oye para pero por porfa
porfavor puedes podrias que quiero quisiera se si sin su sus te ti tu tus un una uno unos unas y ya yo dale vale
necesito ayudame hola markai porque cuando donde""".split())

MAX_NUBE = 5        # vistas como mucho (sin contar markai) en un pedido a la nube
MAX_AGENTE = 7      # en el modo agente (tareas de varios pasos), alguna más
MIN = 2             # nunca menos
SEGURO = 4.0        # con una puntuación así, la primera vista está clara
RELATIVO = 0.5      # las que llegan a la mitad de la primera también entran
POR_DEFECTO = ("archivos", "apps", "web")   # si no se entiende nada: lo más pedido

# Juegos fijos para el motor del equipo (cada uno con markai, ≤ ~6.500 letras). Toda vista está en alguno; se elige
# el que más puntúa con lo pedido (y si empatan, el de arriba). A la IA del equipo le llegan en corto
# (herramientas.para_equipo, ~800 tokens) y se calientan todos al arrancar: casa primero, los demás de fondo (Asus 24/11).
KITS = {
    "casa": ("archivos", "fotos", "impresora", "apps", "web"),
    "dia": ("medios", "pantalla_sonido", "recordatorios", "energia", "apps", "web"),
    "equipo": ("equipo", "paquetes", "red", "energia", "pantalla_sonido"),
    "oficina": ("archivos", "comunicar", "libreta", "impresora"),
    "agenda": ("agenda", "recordatorios", "cuentas", "listas", "libreta"),
    "internet": ("web", "comunicar", "medios", "red", "apps", "paquetes"),
    "respaldo": ("copias", "celular", "equipo", "archivos"),   # JC 24/11: copias, celular y foto del sistema
}
KIT_INICIAL = "casa"   # el que se calienta al arrancar

IMAGENES = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".bmp", ".gif", ".tif", ".tiff")


def normal(texto):
    t = unicodedata.normalize("NFD", str(texto or "").lower().replace("ñ", "\0"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").replace("\0", "ñ")
    return re.sub(r"[^a-z0-9ñ]+", " ", t).strip()


def palabras(texto):
    return [p for p in normal(texto).split() if p not in VACIAS and len(p) > 1]


def rasgos(texto):
    """Las palabras (peso entero) y sus trozos de 3 letras con bordes (para las faltas)."""
    r = Counter()
    for p in palabras(texto):
        r["w:" + p] += 1
        if len(p) >= 3:
            b = f"<{p}>"
            for i in range(len(b) - 2):
                r["t:" + b[i:i + 3]] += 1
    return r


PESO = {"w": 1.0, "t": 0.25}
K1, B = 1.2, 0.75


class _Indice:
    """BM25: un documento por acción (su línea, nombre, alias y ejemplos, más las claves de su vista)."""

    def __init__(self):
        self.docs = []   # (vista, Counter, largo, (grupo, acción))
        for v, vista in capacidades.VISTAS.items():
            claves = " ".join(vista.claves) + " " + v.replace("_", " ")
            for h, a in vista.pares:
                c = capacidades.POR_PAR[(h, a)]
                if not c.visible:
                    continue
                texto = " ".join([c.linea, a.replace("_", " "), " ".join(x.replace("_", " ") for x in c.alias),
                                  " ".join(c.claves), " ".join(c.ejemplos), claves])
                r = rasgos(texto)
                self.docs.append((v, r, sum(r.values()), (h, a)))
        self.media = sum(d[2] for d in self.docs) / max(1, len(self.docs))
        df = Counter()
        for _, r, _, _ in self.docs:
            df.update(r.keys())
        n = len(self.docs)
        self.idf = {f: math.log(1 + (n - k + 0.5) / (k + 0.5)) for f, k in df.items()}

    def por_accion(self, texto):
        """[(puntuación, vista, (grupo, acción))] de cada acción visible."""
        q = rasgos(texto)
        salida = []
        for v, r, largo, par in self.docs:
            s = 0.0
            for f in q:
                tf = r.get(f)
                if tf:
                    s += PESO[f[0]] * self.idf[f] * tf * (K1 + 1) / (tf + K1 * (1 - B + B * largo / self.media))
            salida.append((s, v, par))
        return salida

    def puntos(self, texto):
        """{vista: puntuación} (la de su mejor acción)."""
        salida = {}
        for s, v, _ in self.por_accion(texto):
            if s > salida.get(v, 0.0):
                salida[v] = s
        return salida


_INDICE = None


def indice():
    global _INDICE
    if _INDICE is None:
        _INDICE = _Indice()
    return _INDICE


def puntuar(texto):
    return indice().puntos(texto)


def elegir(texto, delante=None, antes=None, nivel="nube", tope=MAX_NUBE):
    """Las vistas para este pedido (en el orden de VISTAS, con markai). delante: lo que tiene la persona delante
    ({"archivo": ruta, "lista": bool, "app": bool}); antes: las vistas del turno anterior (si sigue la conversación)."""
    delante, antes = delante or {}, [v for v in (antes or []) if v in capacidades.VISTAS]
    puntos = puntuar(texto)
    orden = sorted((v for v in puntos if v != "markai"), key=lambda v: -puntos[v])
    primera = puntos[orden[0]] if orden else 0.0
    archivo = str(delante.get("archivo") or "")
    cerca = (["fotos" if archivo.lower().endswith(IMAGENES) else "archivos"] if archivo else []) + \
        (["archivos"] if delante.get("lista") else [])
    antes = [v for v in antes if v != "markai"]
    if primera >= SEGURO:   # claro: lo nuevo primero, después lo que tiene delante y lo del turno anterior
        elegidas = [v for v in orden[:4] if puntos[v] >= RELATIVO * primera]
        elegidas = elegidas[:1] + cerca + elegidas[1:] + antes
    else:   # con duda («sí», «la segunda», «hazla más grande»): lo de antes y lo que tiene delante, y más
        elegidas = cerca + antes + orden[:4]
    for v in [*orden, *POR_DEFECTO]:   # nunca menos de dos
        if len(dict.fromkeys(elegidas)) >= MIN:
            break
        elegidas.append(v)
    elegidas = [v for v in dict.fromkeys(elegidas) if v != "markai"]
    if nivel == "local":
        elegidas = [v for v in elegidas if capacidades.VISTAS[v].nivel == "local"]
    elegidas = elegidas[:tope] + ["markai"]
    return [v for v in capacidades.VISTAS if v in elegidas]


def por_partes(partes, delante=None, antes=None, nivel="nube", tope=MAX_NUBE):
    """Lupa 2 (JC 30/11): varias órdenes en una frase. La frase entera puntúa como una sola y la herramienta de la 2.ª
    o la 3.ª orden se podía quedar fuera (solo pasan las que llegan al 50 % de la mejor). Aquí cada orden elige las
    suyas (con su tope: MAX_NUBE por orden) y se juntan, en el orden de VISTAS, con markai."""
    partes = [p for p in partes if str(p).strip()]
    if len(partes) < 2:
        return elegir(" ".join(partes), delante, antes, nivel, tope)
    elegidas = set(elegir(" ".join(partes), delante, antes, nivel, tope))
    for p in partes:
        elegidas |= set(elegir(p, None, None, nivel, tope))
    return [v for v in capacidades.VISTAS if v in elegidas]


def kit(vistas, texto="", antes=None):
    """El juego fijo (nombre, vistas con markai) que mejor cubre el pedido: lo que puntúa con el texto cada vista que
    tiene (la que más puntúa, el doble más) y medio punto por cada vista elegida (lo de antes, lo que tiene delante).
    Si empatan, el de arriba.
    `antes`: el juego del turno anterior de la misma conversación (solo la IA del equipo). Se sigue con él si tiene la
    vista que más puntúa con lo pedido (si no nombra nada, la vista principal) o si ninguna pasa de SEGURO (charla
    como «y qué más me recomiendas»). Un pedido que necesita otra herramienta cambia de juego aunque puntúe poco
    («búscame un vuelo», «ahora ponlo en la usb»).
    Cambiar de juego a mitad de conversación obliga al motor a releer la conversación entera (Asus 25/11: ~250
    tokens, 12 s, en prueba_fatiga); seguir con el mismo, no."""
    vistas = [v for v in vistas if v != "markai"]
    puntos = puntuar(texto) if texto else {}
    primera = max(puntos, key=puntos.get, default=None)
    fuertes = [v for v, p in puntos.items() if p >= RELATIVO * puntos[primera]] if primera else vistas[:1]
    # Revisión 25/11: con «por debajo de SIGUE se sigue» se quedaban sin la herramienta pedidos de verdad que puntúan
    # poco («búscame un vuelo» 6,1 o «quién ganó el partido» 7,8 sin web tras «qué tengo mañana»; «ahora ponlo en la
    # usb» 4,8 sin equipo ni copias). Ahora se sigue solo si la vista más fuerte está en el juego de antes, o si
    # ninguna pasa de SEGURO (charla de verdad: «y qué más me recomiendas»).
    if antes in KITS:
        if primera is None:   # no nombra nada («gracias»): charla; sin texto, lo que tiene delante
            sigue = bool(texto) or all(v in KITS[antes] for v in fuertes)
        else:
            sigue = primera == "markai" or primera in KITS[antes] or puntos[primera] < SEGURO
        if sigue:
            return antes, [*KITS[antes], "markai"]

    def nota(k):
        return (sum(puntos.get(v, 0.0) for v in KITS[k]) + (2 * puntos[primera] if primera in KITS[k] else 0)
                + 0.5 * sum(1 for v in vistas if v in KITS[k]))
    nombre = max(KITS, key=lambda k: (nota(k), -list(KITS).index(k)))
    return nombre, [*KITS[nombre], "markai"]


NEGATIVA = re.compile(
    r"\bno (?:puedo|podr[ií]a|s[eé] (?:c[oó]mo )?hacer|s[eé] c[oó]mo|tengo (?:acceso|(?:una |la |esa |ninguna )?"
    r"(?:herramienta|funci[oó]n|forma|manera|capacidad|opci[oó]n|permiso))|dispongo|cuento con|me es posible|"
    r"es posible|est[aá] (?:a mi alcance|entre mis))", re.IGNORECASE)


# Plan B: lo que nunca se sugiere (y, si es lo más parecido a lo pedido, no hay plan B): borrar, vaciar, olvidar, quitar
# programas, apagar o reiniciar, enviar o compartir, tocar el sistema. Los frenos lo frenarían igual; aquí ni se ofrece
GRAVES = {"borrar", "vaciar_papelera", "vaciar_carpeta", "olvidar", "olvidar_todo", "quitar_app", "apagar_equipo", "reiniciar_equipo",
          "suspender", "enviar_correo", "compartir", "actualizar_sistema", "instalar_controladores", "mejorar_ia",
          "apagar_wifi", "quitar_recordatorio", "bloquear",
          "terminal"}   # JC 27/11: el plan B nunca empuja a la terminal


def grave(par):
    c = capacidades.POR_PAR[par]
    return c.freno in GRAVES or capacidades.ORDEN[c.piso] >= capacidades.ORDEN[capacidades.CON_OK]


def cercanas(texto, nivel="nube", n=3, taller=False):
    """Plan B (JC 20/11: «antes de decir que no puede, que busque otra forma»): las acciones de la lista cerrada que
    más se parecen a lo pedido, [(vista, acción, línea)], para decírselas a la IA una vez antes de aceptar un «no
    puedo». Cuenta la frase entera y, aparte, su primera palabra (el verbo: «abre la imagen…» → abrir, no solo
    «imagen»). Vacía si lo más parecido es algo grave (lo que pide el botón): ahí un «no» se queda en «no»; y nunca
    se sugiere algo grave. El taller (la caja para programar) solo con taller=True: fuera del modo agente no existe
    (revisión 20/11: el plan B lo colaba)."""
    def normalizados(t):
        filas = indice().por_accion(t)
        tope = max((f[0] for f in filas), default=0) or 1.0
        return [f[0] / tope for f in filas]
    filas = indice().por_accion(texto)
    dichas = palabras(texto)
    verbo = normalizados(dichas[0]) if dichas else [0.0] * len(filas)
    puntos = sorted(((s / (max(f[0] for f in filas) or 1.0) + vb, v, par) for (s, v, par), vb in zip(filas, verbo)
                     if s > 0 and (nivel != "local" or capacidades.VISTAS[v].nivel == "local")), reverse=True)

    frase_entera = max(filas, default=(0, None, None))
    if not puntos or grave(puntos[0][2]) or (frase_entera[0] > 0 and grave(frase_entera[2])):
        return []
    salida, por_vista = [], Counter()
    for _, v, (h, a) in puntos:
        if len(salida) >= n:
            break
        if grave((h, a)) or v == "markai" or (v == "taller" and not taller) or por_vista[v] >= 2:
            continue
        por_vista[v] += 1
        accion = next(x for (vv, x), par in capacidades.DE_VISTA.items() if vv == v and par == (h, a))
        salida.append((v, accion, capacidades.POR_PAR[(h, a)].linea))
    return salida


def negativa(texto):
    """¿La respuesta suena a «no puedo / no tengo herramienta / no sé hacerlo»? (revisión 17/11: si la vista buena no
    se mandó, la IA dice que no; el núcleo vuelve a preguntar una vez con todas)."""
    return bool(NEGATIVA.search(str(texto or "")[:400]))


__all__ = ["elegir", "kit", "puntuar", "negativa", "cercanas", "KITS", "KIT_INICIAL"]
