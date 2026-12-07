# SPDX-License-Identifier: GPL-3.0-or-later
"""gasto · lo que cuesta la IA de pago de la persona (su llave de Claude u OpenAI), en dólares y en pesos.

Nada se cobra a escondidas (JC): cada respuesta de pago se cuenta con los tokens que dice el proveedor (entrada,
salida, lo leído de la caché y lo escrito en ella), por proveedor, por día y por mes. La persona fija un tope al mes
(«ponle un tope de 20 dólares al mes»); al 50 % y al 80 % se le avisa y al llegar al tope el puente deja la de pago y
sigue con la gratis o la del equipo, diciéndolo una vez. «¿Cuánto llevo gastado en la IA?» lo contesta este módulo.

Subir el tope o dejar usar un modelo más caro cuesta dinero: solo con el botón «Sí» (CLAUDE.md). Bajarlo, directo.
Solo biblioteca estándar. Sin llaves: aquí no entra ninguna.
"""
import datetime
import json
import pathlib
import re
import threading
from dataclasses import dataclass

# ---------- precios: la tabla, en un solo sitio ----------
# US$ por millón de tokens. Fuente: tabla de precios de Anthropic (platform.claude.com/docs/en/about-claude/pricing),
# tal como la trae la guía de la API de Claude con fecha 06/10/2026 y comprobada en la auditoría del 22/11/2026
# (rumbo.md). Escribir en la caché (5 min) cuesta 1,25 × la entrada; leer de ella, 0,1 × (Sonnet: la auditoría vio
# 0,05 ×; se deja el más alto, para no quedarse corto nunca). Cuando cambien, se cambia SOLO esta tabla.
FECHA_PRECIOS = "2026-11-24"


@dataclass(frozen=True)
class Precio:
    entra: float           # entrada normal
    sale: float            # salida (pensar cuenta como salida)
    lee: float = None      # leído de la caché (None: 0,1 × entrada)
    escribe: float = None  # escrito en la caché de 5 min (None: 1,25 × entrada)

    def cache_lee(self):
        return self.entra * 0.1 if self.lee is None else self.lee

    def cache_escribe(self):
        return self.entra * 1.25 if self.escribe is None else self.escribe


PRECIOS = {
    "claude-haiku-5-5": Precio(0.10, 0.50, 0.01, 0.125),      # pedidos de hasta 100K tokens (ver LARGOS)
    "claude-sonnet-5-5": Precio(2.00, 10.00, 0.20, 2.50),
    "claude-opus-5-5": Precio(4.00, 20.00, 0.20, 5.00),
    "gpt-5-mini": Precio(0.25, 2.00),                         # OpenAI [comprobar precio]
}
# Haiku 5.5 cobra otra tarifa si el pedido entero (entrada + caché) pasa de 100K tokens
LARGOS = {"claude-haiku-5-5": (100_000, Precio(0.50, 2.50, 0.05, 0.625))}
# Un modelo que no está en la tabla cuenta caro: así nunca se pasa del tope por no saber su precio
PRECIO_DESCONOCIDO = Precio(20.00, 100.00, 20.00, 25.00)

TASA_COP = 4500.0   # pesos por dólar si la persona no puso otra (cuenta.json → tasa_cop). Alta a propósito: el gasto
                    # en pesos nunca se queda corto (el dólar anduvo entre 3.900 y 4.400 en 2025-2026)
AVISOS = (50, 80)   # % del tope en que se avisa (una vez cada uno al mes)


def precio(modelo, pedido=0):
    """El precio de ese modelo para un pedido de `pedido` tokens de entrada (contando la caché)."""
    modelo = str(modelo or "")
    largo = LARGOS.get(modelo)
    if largo and pedido > largo[0]:
        return largo[1]
    return PRECIOS.get(modelo, PRECIO_DESCONOCIDO)


def costo(modelo, entra=0, sale=0, lee=0, escribe=0):
    """US$ de una respuesta. `entra`: la entrada que no vino de la caché (como la cuenta Anthropic)."""
    entra, sale, lee, escribe = (max(0, int(x or 0)) for x in (entra, sale, lee, escribe))
    p = precio(modelo, entra + lee + escribe)
    return (entra * p.entra + sale * p.sale + lee * p.cache_lee() + escribe * p.cache_escribe()) / 1e6


# ---------- la cuenta de la persona (cuenta.json: tope_mes en US$, tasa_cop, claude_modelo) ----------
MODOS = ("haiku", "auto", "sonnet")   # solo el barato · el barato y Sonnet para lo largo o difícil · siempre Sonnet


def leer_cuenta(ruta):
    try:
        datos = json.loads(pathlib.Path(ruta).read_text())
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def guardar_cuenta(ruta, **cambios):
    ruta = pathlib.Path(ruta)
    datos = leer_cuenta(ruta)
    datos.update(cambios)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False))
    return datos


def tope_mes(ruta):
    """US$ al mes que puso la persona para su IA de pago, o None."""
    try:
        tope = leer_cuenta(ruta).get("tope_mes")
        return float(tope) if tope is not None and float(tope) >= 0 else None
    except (TypeError, ValueError):
        return None


def tasa_cop(ruta=None):
    try:
        tasa = float(leer_cuenta(ruta).get("tasa_cop")) if ruta else TASA_COP
        return tasa if 1000 <= tasa <= 20000 else TASA_COP
    except (TypeError, ValueError):
        return TASA_COP


def modo_modelo(ruta):
    """«haiku» (por defecto: lo barato para todo), «auto» (Sonnet para lo largo o difícil, si lo permitió) o «sonnet»."""
    modo = leer_cuenta(ruta).get("claude_modelo") if ruta else None
    return modo if modo in MODOS else "haiku"


# ---------- el contador ----------
class Contador:
    """Lo gastado este mes y hoy, por proveedor. Vive en `datos`/gasto_mes.json (sin carpeta: en memoria).
    Lee también el gasto_mes.json de antes («euros», que ya eran dólares 1:1)."""

    def __init__(self, datos=None):
        self.datos = pathlib.Path(datos) if datos else None
        self._memoria = {}
        self._cerrojo = threading.Lock()

    def _archivo(self):
        return self.datos / "gasto_mes.json" if self.datos else None

    def estado(self):
        hoy = datetime.date.today()
        mes, dia = hoy.strftime("%Y-%m"), hoy.isoformat()
        archivo = self._archivo()
        try:
            g = json.loads(archivo.read_text()) if archivo else dict(self._memoria)
            g = g if isinstance(g, dict) else {}
        except (OSError, ValueError):
            g = {}
        if g.get("mes") != mes:
            g = {"mes": mes}
        try:
            usd = float(g.get("usd", g.get("euros", 0.0)) or 0.0)
        except (TypeError, ValueError):
            usd = 0.0
        nuevo = {"mes": mes, "usd": usd, "avisado": bool(g.get("avisado")),
                 "avisos": [a for a in g.get("avisos", []) if a in AVISOS],
                 "proveedores": g.get("proveedores") if isinstance(g.get("proveedores"), dict) else {},
                 "dia": g.get("dia") if g.get("dia") == dia else dia,
                 "usd_dia": float(g.get("usd_dia", 0.0) or 0.0) if g.get("dia") == dia else 0.0}
        return nuevo

    def guardar(self, g):
        g = {k: v for k, v in g.items() if k != "euros"}
        archivo = self._archivo()
        if not archivo:
            self._memoria = dict(g)
            return
        archivo.parent.mkdir(parents=True, exist_ok=True)
        provisional = archivo.with_suffix(".tmp")
        provisional.write_text(json.dumps(g))
        provisional.replace(archivo)

    def apuntar(self, proveedor, modelo, entra=0, sale=0, lee=0, escribe=0, de_pago=True):
        """Suma una respuesta. Devuelve los US$ que costó (0 si no es de pago: solo se cuentan sus tokens)."""
        usd = costo(modelo, entra, sale, lee, escribe) if de_pago else 0.0
        with self._cerrojo:
            g = self.estado()
            p = g["proveedores"].setdefault(str(proveedor), {})
            for clave, n in (("entra", entra), ("sale", sale), ("cache_lee", lee), ("cache_escribe", escribe)):
                p[clave] = int(p.get(clave, 0)) + max(0, int(n or 0))
            p["usd"] = round(float(p.get("usd", 0.0)) + usd, 6)
            g["usd"] = round(g["usd"] + usd, 6)
            g["usd_dia"] = round(g["usd_dia"] + usd, 6)
            self.guardar(g)
        return usd

    def mes(self):
        return self.estado()["usd"]

    def hoy(self):
        return self.estado()["usd_dia"]

    def tope_pasado(self, tope):
        return tope is not None and self.mes() >= tope

    def avisos_nuevos(self, tope):
        """Los % del tope (50, 80) que se acaban de pasar y aún no se dijeron este mes; quedan marcados."""
        if not tope:
            return []
        with self._cerrojo:
            g = self.estado()
            if g["usd"] >= tope:
                return []   # el tope lo dice el puente al saltar a la gratis (una vez)
            nuevos = [a for a in AVISOS if g["usd"] >= tope * a / 100 and a not in g["avisos"]]
            if nuevos:
                g["avisos"] = sorted(set(g["avisos"]) | set(nuevos))
                self.guardar(g)
        return nuevos[-1:]   # si saltó del 40 al 85 %, se dice solo el 80


# ---------- en palabras ----------
def _frase(clave, **datos):
    from idioma import frase
    return frase(clave, **datos)


def dolares(usd):
    """0.0042 → «menos de un centavo de dólar»; 1.5 → «1,50 dólares»; 20 → «20 dólares»."""
    if usd < 0.005:
        return "menos de un centavo de dólar" if usd > 0 else "nada"
    if abs(usd - round(usd)) < 0.005:
        n = int(round(usd))
        return f"{n:,}".replace(",", ".") + (" dólar" if n == 1 else " dólares")
    return f"{usd:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".") + " dólares"


def pesos(usd, tasa=TASA_COP):
    """En pesos colombianos, redondeado a la centena (o «menos de 100 pesos»)."""
    cop = usd * tasa
    if cop < 100:
        return "menos de 100 pesos" if cop > 0 else "0 pesos"
    return f"{int(round(cop, -2)):,}".replace(",", ".") + " pesos"


def resumen(contador, cuenta, de_pago=True):
    """«¿Cuánto llevo gastado en la IA?»: este mes y hoy, en dólares y en pesos, y el tope."""
    tasa = tasa_cop(cuenta)
    g = contador.estado()
    tope = tope_mes(cuenta)
    if not de_pago and g["usd"] <= 0:
        return _frase("gasto_ia_gratis")
    texto = _frase("gasto_ia_mes", usd=dolares(g["usd"]), cop=pesos(g["usd"], tasa),
                   hoy=dolares(g["usd_dia"]))
    if tope is not None:
        texto += " " + _frase("gasto_ia_tope", tope=dolares(tope),
                              pct=min(100, int(g["usd"] / tope * 100)) if tope else 100)
    if not de_pago:
        texto += " " + _frase("gasto_ia_ya_no")
    return texto


def aviso(pct, contador, cuenta):
    tope = tope_mes(cuenta) or 0
    return _frase("gasto_ia_aviso", pct=pct, usd=dolares(contador.mes()), tope=dolares(tope))


# ---------- lo que dice la persona ----------
_IA = r"(?:la |mi |tu |el |las )?(?:ia|ias|inteligencia artificial|claude|anthropic|ia de pago|nube|chatgpt|openai)"
CUANTO = re.compile(
    r"(?:y |oye |dime )?(?:cuanto|que tanto|cuanta plata|cuanto dinero)(?: (?:llevo|llevamos|he|hemos|has|me ha|me has"
    r"|va|van|me va|se ha|se lleva|me lleva|me sale|me esta))?(?: (?:gastado|gastando|costado|cobrado|consumido"
    r"|gastando|gasto|cuesta|costando|cobrando))? (?:en|con|de|por) " + _IA +
    r"(?: (?:de pago|este mes|hoy|en el mes|en este mes))*"
    r"|(?:cuanto|que) (?:me )?(?:cuesta|cobra|gasta|gasto) " + _IA + r"(?: (?:al mes|este mes|hoy))?"
    r"|(?:el |mi )?gasto (?:de|en) " + _IA + r"(?: (?:de pago|este mes|hoy))?")
_NUM = r"(?P<n>\d+(?:[.,]\d+)*)(?: (?P<mil>mil))?"
_MONEDA = r"(?: (?:de )?(?P<mon>dolares|dolar|usd|us|verdes|pesos|cop|lucas|barras|euros))?"
TOPE = re.compile(
    r"(?:oye |markai,? )?(?:ponle|ponme|pon|ponga|fija|fijale|cambia|cambiale|sube|subele|baja|bajale|deja|dejale"
    r"|establece|quiero|configura|que tenga|que el tope sea|que sea)(?: (?:un|el|mi|de|a|al|la))*"
    r" (?:tope|limite|maximo|techo)(?: de gasto)?(?: (?:de|a|en|para) " + _IA + r")?"
    r"(?: (?:de|a|en|hasta))? " + _NUM + _MONEDA +
    r"(?: (?:al|por|cada|en el) mes| mensuales?)?(?: (?:de|a|en|para) " + _IA + r")?")
NO_MAS = re.compile(r"(?:que )?no (?:gastes|gaste|me gastes|cobre|cobres) mas de " + _NUM + _MONEDA +
                    r"(?: (?:al|por|cada|en el) mes)?(?: (?:en|con) " + _IA + r")?")
SIN_TOPE = re.compile(r"(?:quita|quitale|borra|elimina|sin)(?: (?:el|un|los))? (?:tope|limite)(?: de gasto)?"
                      r"(?: (?:de|a|en) " + _IA + r")?")
_SONNET = r"(?:sonnet|sonet|sonne|el (?:modelo )?(?:mas )?(?:potente|listo|inteligente|caro|bueno|grande))"
_HAIKU = r"(?:haiku|haiku|jaiku|el (?:modelo )?(?:mas )?(?:barato|economico|rapido|sencillo|pequeno))"
_DIFICIL = (r"(?: (?:para|en|con) (?:lo|las|los|tareas?|cosas|trabajos?)(?: (?:mas|muy))? (?:dificil(?:es)?|largas?"
            r"|largos?|complicad[ao]s?|dificil|pesad[ao]s?|grandes?)| cuando (?:haga falta|sea dificil|lo necesites))")
MODELO = [
    (re.compile(r"(?:usa|utiliza|usar|puedes usar|permite|permito|deja usar|te dejo usar|activa)(?: el| a)? " + _SONNET
                + r"(?: de claude)?" + _DIFICIL + r"?(?: (?:si|cuando) (?:hace falta|lo necesitas))?"), "auto"),
    (re.compile(r"(?:usa|utiliza)(?: siempre| solo| solamente)? " + _SONNET + r"(?: siempre| para todo)"
                r"|(?:usa|utiliza) siempre " + _SONNET), "sonnet"),
    (re.compile(r"(?:usa|utiliza)(?: solo| solamente| siempre)? " + _HAIKU + r"(?: (?:para todo|siempre|nada mas))?"
                r"|no (?:uses|utilices) " + _SONNET + r"(?: nunca| mas)?|(?:quita|prohibe|desactiva)(?: el)? " + _SONNET),
     "haiku"),
]


def _numero(texto, mil):
    t = texto
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t):        # 80.000
        t = t.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+", t) and not mil:   # 80,000
        t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    try:
        n = float(t)
    except ValueError:
        return None
    return n * 1000 if mil else n


def entender(t):
    """Lo que dijo la persona (ya en rutas.normal) → ("gasto_ia", accion, valor) o None.
    accion: «cuanto» · «tope» (valor: (cifra, moneda)) · «sin_tope» · «modelo» (valor: haiku | auto | sonnet)."""
    if CUANTO.fullmatch(t):
        return ("gasto_ia", "cuanto", None)
    m = TOPE.fullmatch(t) or NO_MAS.fullmatch(t)
    if m:
        n = _numero(m.group("n"), m.group("mil"))
        if n is not None:
            mon = m.group("mon") or ""
            pesos_ = mon in ("pesos", "cop", "lucas", "barras") or (not mon and n >= 1000)
            return ("gasto_ia", "tope", (n, "cop" if pesos_ else "usd"))
    if SIN_TOPE.fullmatch(t):
        return ("gasto_ia", "sin_tope", None)
    for patron, modo in MODELO:
        if patron.fullmatch(t):
            return ("gasto_ia", "modelo", modo)
    return None


@dataclass
class Orden:
    texto: str
    preguntar: bool = False     # True: pide el botón «Sí» (cuesta dinero) y `aplicar` se llama solo con él
    nota: str = ""
    aplicar: object = None


def orden(accion, valor, contador, cuenta, de_pago=True):
    """Lo que se le contesta a la persona (y, si cuesta dinero, la pregunta con el botón)."""
    tasa = tasa_cop(cuenta)
    if accion == "cuanto":
        return Orden(resumen(contador, cuenta, de_pago))
    if accion == "sin_tope":
        return Orden(_frase("gasto_ia_sin_tope_no"))
    if accion == "tope":
        n, moneda = valor
        usd = round(n / tasa, 2) if moneda == "cop" else round(float(n), 2)
        if usd <= 0:
            return Orden(_frase("gasto_ia_tope_cero"))
        nuevo = _frase("gasto_ia_tope_puesto", tope=dolares(usd), cop=pesos(usd, tasa))

        def aplicar():
            guardar_cuenta(cuenta, tope_mes=usd)
            return nuevo
        actual = tope_mes(cuenta)
        if actual is not None and usd <= actual:   # bajar el tope ahorra: directo
            return Orden(aplicar())
        return Orden(_frase("gasto_ia_tope_subir", tope=dolares(usd), cop=pesos(usd, tasa)), preguntar=True,
                     nota=_frase("gasto_ia_boton"), aplicar=aplicar)
    if accion == "modelo":
        modo = valor if valor in MODOS else "haiku"
        hecho = _frase(f"gasto_ia_modelo_{modo}")

        def aplicar():
            guardar_cuenta(cuenta, claude_modelo=modo)
            return hecho
        if modo == "haiku" or modo_modelo(cuenta) == modo:   # lo barato (o lo que ya tenía): directo
            return Orden(aplicar())
        return Orden(_frase(f"gasto_ia_modelo_{modo}_pregunta"), preguntar=True, nota=_frase("gasto_ia_boton"),
                     aplicar=aplicar)
    return Orden(_frase("sin_herramienta"))
