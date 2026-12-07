# SPDX-License-Identifier: GPL-3.0-or-later
"""secretaria · lo que una secretaria lleva para la persona, sin IA y sin cuentas de fuera (JC, 07/11; Mia contó qué
le sirve más a JC: agenda con aviso el día antes y el mismo día, pagos y trámites con plazo que salen cada día hasta
que dice «hecho», y gastos dictados con su categoría y el saldo).

  agenda      citas con día y hora («el 20 a las 10 médico»): suena a la hora (la alarma) y salen en el resumen
              de la mañana el día antes («Mañana tienes…») y el mismo día («Hoy tienes…»).
  pendientes  pagos y trámites («tengo que pagar el colegio antes del 15»): salen cada mañana hasta «ya pagué…».
  cuentas     gastos e ingresos dictados («gasté 20 mil en gasolina»): categoría sola, lo del mes y el saldo.
              Solo apunta y cuenta: nunca mueve dinero. Una cifra que no se entiende se pregunta, no se inventa.
  listas      «agrega huevos a la lista del mercado».
  turnos      «empecé turno» / «terminé turno» / «¿cuántas horas llevo esta semana?».

Todo vive en un archivo de la persona (~/.local/share/markai/secretaria.json, 0600). Es privado: no va a una IA que
entrena (nucleo.PRIVADO).
"""
import datetime
import json
import os
import pathlib
import re
import unicodedata

RUTA = pathlib.Path(os.environ.get("XDG_DATA_HOME", pathlib.Path.home() / ".local" / "share")) / "markai" / "secretaria.json"
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
CATEGORIAS = [  # (categoría, palabras) — la primera que aparece manda
    ("Transporte", "gasolina tanqueo tanquear moto carro bus buseta taxi uber didi indriver peaje parqueadero pasaje "
                   "transmilenio metro bicicleta"),
    ("Comida", "almuerzo desayuno comida cena mercado restaurante domicilio cafe pan tienda rappi frutas onces"),
    ("Casa y servicios", "arriendo luz agua gas internet celular plan factura administracion servicios"),
    ("Salud", "medico farmacia drogueria droga remedio cita odontologo eps examen"),
    ("Educación", "colegio universidad matricula libros cuadernos curso pension"),
    ("Ropa", "ropa zapatos camisa pantalon tenis"),
    ("Ocio", "cine salida fiesta netflix spotify juego cerveza bar"),
]


def _sin_tildes(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def _celda(texto):
    return str(texto).replace("|", "/").replace("\n", " ").strip()


def _formas(cosa):
    """«Tomates» = «tomate», «limones» = «limón»: para no repetir en una lista."""
    k = re.sub(r"\s+", " ", _sin_tildes(str(cosa)).strip())
    formas = {k}
    if k.endswith("s"):
        formas.add(k[:-1])
    if k.endswith("es"):
        formas.add(k[:-2])
    return formas


MONEDAS = [  # (código, cómo se dice) — la primera que aparece manda; sin moneda dicha, pesos colombianos
    ("EUR", r"\beuros?\b|€|\beur\b"),
    ("USD", r"\bd[oó]lar(?:es)?\b|\busd\b|us\$|u\$s"),
    ("COP", r"\bpesos?\b|\bcop\b|\$"),
]
# Lo que falta para apuntar un gasto o un ingreso (la cifra no estaba clara): la siguiente respuesta lo cierra sin IA
# (Asus 10/11: preguntaba «¿cuánto fue?» y la respuesta volvía a empezar de cero → bucle)
ESPERA = None   # {"tipo", "que", "numero", "hasta"}


def moneda_dicha(texto):
    """La moneda que se nombra en el texto («EUR», «USD», «COP») o None."""
    t = _sin_tildes(str(texto or ""))
    return next((cod for cod, pat in MONEDAS if re.search(pat, t)), None)


# JC 01/12 (2912d): «agrega 1.000» → preguntó la moneda muchas veces; «de ahora en adelante todo en euros» no lo
# recordó. La moneda de la persona se guarda en su libreta (en disco) y vale para todo lo que no diga moneda.
def moneda_guardada(libreta=None):
    m = (libreta or Libreta()).leer().get("moneda")
    return m if m in ("COP", "EUR", "USD") else None


def guardar_moneda(moneda, libreta=None):
    lib = libreta or Libreta()
    d = lib.leer()
    d["moneda"] = moneda
    lib.guardar(d)


NOMBRE_MONEDA = {"COP": "pesos", "EUR": "euros", "USD": "dólares"}


def sin_unidad(texto):
    """Una cifra sin «mil», «millones», «lucas», «palos» ni «$»: «1.000», «2500». Sin moneda guardada, esa es la que
    no se sabe en qué moneda va («20 mil» o «$35.000» son pesos, como siempre)."""
    return not re.search(r"mil|millon|lucas|palos|\d\s*k\b|\$|€", _sin_tildes(str(texto or "")))


def dinero(texto, preferida=None):
    """«20 mil», «$50.000», «1,5 millones», «200 lucas», «50 euros», «500 €», «15 dólares», «500 pesos» →
    (valor, moneda), o None si no queda claro. Sin moneda ni «mil», un número de menos de 1000 no se adivina
    (¿20 pesos o 20 mil?): None. Con la moneda dicha vale tal cual («500 pesos» son 500). «preferida»: la moneda
    guardada de la persona (moneda_guardada), para lo que no la dice; en euros o dólares, «20» son 20."""
    t = _sin_tildes(texto)
    moneda = next((cod for cod, pat in MONEDAS if re.search(pat, t)), None)
    m = re.search(r"(\d+(?:[.,]\d+)*)\s*(millones|millon|palos|mil|lucas|k)?\b", t.replace("$", " ").replace("€", " "))
    if not m:
        return None
    numero, unidad = m.group(1), m.group(2)
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", numero):          # 50.000 · 1.200.000
        valor = float(numero.replace(".", ""))
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+", numero) and not unidad:  # 50,000 (a la inglesa)
        valor = float(numero.replace(",", ""))
    else:                                                   # 1,5 · 12.50 · 35000
        try:
            valor = float(numero.replace(",", "."))
        except ValueError:  # «30.10.300» (Asus 10/11: rompía la herramienta): no se adivina, se pregunta
            return None
    if unidad in ("millones", "millon", "palos"):
        valor *= 1_000_000
        resto = _resto(t[m.end():], mil=True)
        valor += resto
    elif unidad in ("mil", "lucas", "k"):
        valor *= 1000
        if unidad == "mil":
            valor += _resto(t[m.end():], mil=False)
    elif valor < 1000 and not moneda and preferida in (None, "COP"):
        return None
    moneda = moneda or preferida or "COP"
    return (int(round(valor)) if moneda == "COP" else round(valor, 2)), moneda


_CIENTOS = {"cien": 100, "ciento": 100, "doscientos": 200, "trescientos": 300, "cuatrocientos": 400,
            "quinientos": 500, "seiscientos": 600, "setecientos": 700, "ochocientos": 800, "novecientos": 900}


def _resto(t, mil):
    """Lo que va detrás de «mil» o «millones» al decir una cifra: «3 mil quinientos» → 500; «2 millones 500 mil» →
    500.000; «1 millón doscientos mil» → 200.000 (revisión pre-ISO 17/11: «3 mil quinientos» eran 3.000). Un número
    de otra cosa («20 mil 3 veces») no cuenta."""
    m = re.match(r"\s*(?:y\s+)?(?:(?P<c>" + "|".join(_CIENTOS) + r")(?:\s+(?P<cn>\d{1,2}))?|(?P<n>\d{1,3}))"
                 r"(?:\s+(?P<mil>mil)\b)?(?!\s*(?:veces|dias|horas|unidades|personas|cuotas|meses|anos|x\b|%|kilos?|kg))"
                 r"(?=\s|$|[,.;!?])", t)
    if not m:
        return 0
    n = _CIENTOS[m.group("c")] + int(m.group("cn") or 0) if m.group("c") else int(m.group("n"))
    if mil:
        return n * 1000 if m.group("mil") else 0   # «2 millones 500» no se adivina
    return 0 if m.group("mil") else n


def plata(texto):
    """Solo la cifra (para lo de antes): «20 mil» → 20000."""
    d = dinero(texto)
    return d[0] if d else None


def pesos(n):
    return "$" + f"{int(n):,}".replace(",", ".")


def cifra(n, moneda="COP"):
    """$1.500.000 · 500 € · 12,50 € · US$15"""
    if moneda == "COP":
        return pesos(n)
    entero = float(n) == int(n)
    texto = f"{int(n):,}".replace(",", ".") if entero else f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{texto} €" if moneda == "EUR" else f"US${texto}"


def _y(montos):
    """{«COP»: 20000, «EUR»: 50} → «$20.000 y 50 €» (solo lo que no es cero)."""
    partes = [cifra(v, mo) for mo, v in montos.items() if v]
    return " y ".join(partes) if partes else pesos(0)


def falta_cifra(tipo, que, dicho=""):
    """Se anota lo que falta y se pregunta una sola vez, claro."""
    global ESPERA
    numero = re.search(r"\d+(?:[.,]\d+)?", dicho or "")
    ESPERA = {"tipo": tipo, "que": que, "numero": numero.group(0) if numero else "",
              "hasta": datetime.datetime.now() + datetime.timedelta(minutes=3)}
    if numero:
        n = numero.group(0)
        return f"¿{n} mil pesos, {n} pesos o {n} euros? Dímelo así y lo apunto."
    return ("¿Cuánto " + ("entró" if tipo == "ingreso" else "fue") + "? Dímelo con la cifra, por ejemplo: «20 mil», "
            "«50 euros» o «$35.000».")


def falta_moneda(tipo, que, dicho):
    """JC 01/12: sin moneda dicha ni guardada, se pregunta UNA vez; la respuesta la apunta y la guarda para siempre."""
    global ESPERA
    ESPERA = {"tipo": tipo, "que": que, "numero": str(dicho).strip(), "moneda": True,
              "hasta": datetime.datetime.now() + datetime.timedelta(minutes=3)}
    return (f"¿{str(dicho).strip()} en pesos, euros o dólares? Dímelo una vez y lo guardo: las próximas veces ya no te "
            "lo pregunto.")


# «euros», «en euros», «de ahora en adelante en euros», «todo en dólares», «pesos colombianos», «usa pesos»
_SOLO_MONEDA = re.compile(r"(?:(?:si|en|son|eran|fueron|todo|todos|de ahora en adelante|desde ahora|siempre|usa|ponlo|"
                          r"ponlos|apuntalo|anotalo|guardalo|mejor|pues|en|de|las cuentas|mis cuentas|la moneda es|"
                          r"por favor|gracias)\s*,?\s*)*(?:pesos?(?: colombianos?)?|euros?|eur|€|d[oó]lares|d[oó]lar|usd"
                          r"|cop)(?:\s*,?\s*(?:por favor|gracias|de ahora en adelante|siempre|desde ahora|todo))*")


def completar(texto):
    """La respuesta a «¿cuánto fue?»: («gasto», cifra dicha, concepto) o None si no es eso (y se olvida la espera)."""
    global ESPERA
    e, ESPERA = ESPERA, None
    if not e or datetime.datetime.now() > e["hasta"]:
        return None
    t = _sin_tildes(texto).strip(" .,!¿?")
    if e.get("moneda"):   # «¿1.000 en pesos, euros o dólares?» → «euros»: se apunta y se guarda como la suya
        moneda = moneda_dicha(t) if _SOLO_MONEDA.fullmatch(t) else None
        if not moneda:
            return None
        guardar_moneda(moneda)
        return e["tipo"], f"{e['numero']} {NOMBRE_MONEDA[moneda]}", e["que"]
    if e["numero"] and not re.search(r"\d", t):          # «mil» · «pesos» · «euros» → con el número de antes
        if not re.fullmatch(r"(?:(?:en |son |eran |fueron )?(?:mil|lucas|pesos?|euros?|dolares?|€|\$)\s*(?:pesos)?)", t):
            return None
        t = f"{e['numero']} {t}"
    # Solo una respuesta que sea la cifra («50 mil», «son 300 mil del arriendo»): cualquier otra frase con un número
    # («me pagaron 2 millones», «llama al 300…») sigue su camino (revisión 10/11)
    m = re.fullmatch(r"(?:(?:son|fueron|eran|era|fue|en total|total|unos|como)\s+)?(?P<cifra>(?:(?:us\$|\$|€)\s*)?"
                     r"\d[\d.,]*\s*(?:mil|millones|millon|lucas|palos|k)?\s*(?:de )?(?:pesos?|euros?|eur|dolares?|usd|cop"
                     r"|€)?)(?:\s+(?:de|del|en|por|para|pa)\s+(?P<resto>[^\d]{1,40}))?", t)
    d = dinero(m.group("cifra")) if m else None
    if not d:
        ESPERA = e if re.fullmatch(r"[\d.,\s]+", t) else None   # otro número suelto: se sigue esperando
        return None
    return e["tipo"], m.group("cifra").strip(), e["que"] or (m.group("resto") or "").strip()


def _mayuscula(texto):
    return texto[:1].upper() + texto[1:]


def _plural(cosa):
    return _sin_tildes(str(cosa)).strip().endswith("s")


def _sin_articulo(cosa):
    """«la leche» → «leche», «unos tomates» → «tomates» (para buscar en una lista)."""
    return re.sub(r"(?i)^(?:(?:el|la|los|las|lo|un|una|unos|unas|mi|mis|del|de)\s+)+", "", str(cosa).strip(" .,")).strip()


def _con_articulo(cosa):
    """«papa» → «la papa», «tomates» → «los tomates»; si ya lleva artículo o es raro, tal cual."""
    c = str(cosa).strip()
    if re.match(r"(?i)(?:el|la|los|las|un|una|unos|unas|mi|mis)\s", c) or not re.fullmatch(r"[A-Za-zÁÉÍÓÚáéíóúÑñÜü]+", c):
        return c
    k = _sin_tildes(c)
    c = c if c[1:] != c[1:].lower() else c.lower()   # «Tomates» → «los tomates» (siglas y nombres raros, tal cual)
    if k.endswith("s"):
        return ("las " if k.endswith("as") else "los ") + c
    return ("la " if k.endswith(("a", "cion", "sion", "dad")) else "el ") + c


def categoria(concepto):
    t = _sin_tildes(concepto)
    for nombre, palabras in CATEGORIAS:
        if any(re.search(rf"\b{p}", t) for p in palabras.split()):
            return nombre
    return "Otros"


# JC 30/11 (Asus, 2912): «¿cuál es mi saldo?» → «no tienes ningún saldo». La IA llamaba a las cuentas con que=«saldo»
# y eso se tomaba como una categoría («no tienes gastos anotados en saldo»). Estas palabras no son una categoría:
# piden el saldo o las cuentas enteras.
PIDE_SALDO = re.compile(r"\b(?:saldo|balance|cuanto (?:tengo|me queda|queda|hay)|cuanta plata (?:tengo|me queda|hay)"
                        r"|cuanto dinero (?:tengo|me queda|hay)|lo que (?:tengo|me queda)|disponible)\b")
_SIN_CATEGORIA = re.compile(r"(?:(?:mis|los|las|el|la|de|del|y|e|todo|todos|todas|este|esta|mes|total|totales|tabla"
                            r"|resumen|cuentas?|gastos?|ingresos?|movimientos?|finanzas|plata|dinero|registros?"
                            r"|anotad[oa]s?|hoy|semana|general)\b\s*)+")


PIDE_ANTERIORES = re.compile(r"\b(?:anterior(?:es)?|archivad[oa]s?|de antes|viej[oa]s|guardad[oa]s)\b")


def pide_saldo(texto):
    return bool(PIDE_SALDO.search(_sin_tildes(texto)))


def es_categoria(texto):
    """«comida», «taxi» sí; «saldo», «gastos e ingresos», «todo el mes» o vacío no (son las cuentas sin filtro)."""
    t = _sin_tildes(texto).strip(" .,¿?¡!")
    return bool(t) and not pide_saldo(t) and not _SIN_CATEGORIA.fullmatch(t)


# Una cosa de una lista que es plata («20 mil de taxi», «$50.000 almuerzo»): eso es un gasto, no va a la lista del
# mercado (JC 30/11: alarma, mercado y gastos en una frase; luego la lista y los gastos salían mezclados)
_PLATA_EN_COSA = re.compile(r"(?:\$|us\$|€)\s*\d|\d[\d.,]*\s*(?:mil|millon(?:es)?|lucas|palos|k|pesos|euros?|dolares"
                            r"|usd|cop)\b|\b\d{4,}\b")
LISTAS_DE_PLATA = {"gasto", "gastos", "ingreso", "ingresos", "cuentas", "cuenta", "saldo", "finanzas", "plata", "dinero",
                   "movimientos", "pagos", "egresos"}


def es_plata(cosa):
    return bool(_PLATA_EN_COSA.search(_sin_tildes(cosa)))


def fecha_bonita(d, con_hora=True):
    hoy = datetime.date.today()
    dia = d.date() if isinstance(d, datetime.datetime) else d
    nombre = {0: "hoy", 1: "mañana"}.get((dia - hoy).days) or f"el {DIAS[dia.weekday()]} {dia.day} de {MESES[dia.month - 1]}"
    if con_hora and isinstance(d, datetime.datetime):
        return f"{nombre} a las {d.hour % 12 or 12}:{d:%M} {'a. m.' if d.hour < 12 else 'p. m.'}"
    return nombre


def _del(fecha):
    """«antes» + «el domingo 15» → «antes del domingo 15» (y «antes de hoy/mañana»)."""
    return "del " + fecha[3:] if fecha.startswith("el ") else "de " + fecha


class Libreta:
    def __init__(self, ruta=None):
        self.ruta = pathlib.Path(ruta or RUTA)

    def leer(self):
        try:
            d = json.loads(self.ruta.read_text())
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def guardar(self, d):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        nuevo = self.ruta.with_suffix(".nuevo")
        fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(nuevo, self.ruta)

    # ── cuentas ──
    def movimiento(self, tipo, monto, concepto, ahora=None, moneda="COP"):
        ahora = ahora or datetime.datetime.now()
        d = self.leer()
        concepto = concepto.strip(" .,") or ("gasto" if tipo == "gasto" else "ingreso")
        cat = categoria(concepto) if tipo == "gasto" else "Ingresos"
        mov = {"tipo": tipo, "monto": monto, "concepto": concepto, "categoria": cat,
               "fecha": ahora.isoformat(timespec="minutes")}
        if moneda != "COP":
            mov["moneda"] = moneda
        d.setdefault("cuentas", []).append(mov)
        self.guardar(d)
        mes = self._del_mes(d, ahora).get(moneda, {"gasto": 0, "ingreso": 0})
        if tipo == "gasto":
            texto = (f"Anotado: {cifra(monto, moneda)} en {cat.lower()} ({concepto}). Este mes llevas "
                     f"{cifra(mes['gasto'], moneda)} en gastos")
            if mes["ingreso"]:  # el saldo solo si hay ingresos anotados (si no, sería un número sin sentido)
                saldo = mes["ingreso"] - mes["gasto"]
                texto += (f"; te quedan {cifra(saldo, moneda)}" if saldo >= 0
                          else f"; vas {cifra(-saldo, moneda)} por encima de lo que entró")
            return texto + "."
        return (f"Anotado: entraron {cifra(monto, moneda)} ({concepto}). Este mes te quedan "
                f"{cifra(mes['ingreso'] - mes['gasto'], moneda)}.")

    # JC 01/12 (2912e): «olvida esta lista de gastos y crea una nueva, todo en euros» → se lió (no había cómo) y luego
    # preguntaba «¿es otro?» por lo dictado de nuevo. Empezar unas cuentas nuevas no borra nada: lo de antes pasa a
    # «cuentas_archivadas» (con la fecha del corte) y se puede volver a ver o recuperar. Saldo, resumen y «¿es otro?»
    # miran solo las cuentas activas (lo posterior al corte).
    def cuentas_nueva(self, moneda=None, ahora=None):
        """Guarda los movimientos activos aparte y empieza de cero. → (cuántos se guardaron, clave del corte)."""
        ahora = ahora or datetime.datetime.now()
        d = self.leer()
        movs = [m for m in d.get("cuentas", []) if isinstance(m, dict)]
        clave = ahora.isoformat(timespec="seconds")
        if movs:
            d.setdefault("cuentas_archivadas", {}).setdefault(clave, []).extend(movs)   # nunca se pisa lo guardado
        d["cuentas"] = []
        d["corte_cuentas"] = clave
        if moneda in ("COP", "EUR", "USD"):
            d["moneda"] = moneda
        self.guardar(d)
        return len(movs), clave

    def cuentas_recuperar(self, corte=None):
        """«Deshaz» tras empezar de cero: lo guardado en ese corte (o el último) vuelve delante de lo activo."""
        d = self.leer()
        arch = d.get("cuentas_archivadas", {})
        clave = corte if corte else (max(arch) if arch else None)
        if clave not in arch:
            return 0
        if not clave:
            return 0
        movs = arch.pop(clave)
        d["cuentas"] = movs + d.get("cuentas", [])
        d["corte_cuentas"] = max(arch) if arch else ""
        self.guardar(d)
        return len(movs)

    def cuentas_anteriores(self):
        """Lo de las cuentas guardadas al empezar de cero (la última vez), en una frase."""
        arch = self.leer().get("cuentas_archivadas", {})
        if not arch:
            return "No tienes cuentas guardadas de antes."
        clave = max(arch)
        movs = [m for m in arch[clave] if isinstance(m, dict) and isinstance(m.get("monto"), (int, float))]
        suma = {}
        for m in movs:
            s = suma.setdefault(m.get("moneda", "COP"), {"gasto": 0, "ingreso": 0})
            s[m.get("tipo", "gasto")] = s.get(m.get("tipo", "gasto"), 0) + m["monto"]
        try:
            cuando = fecha_bonita(datetime.datetime.fromisoformat(clave).date(), False)
        except ValueError:
            cuando = "antes"
        partes = []
        for moneda, s in suma.items():
            trozo = " y ".join(([f"salieron {cifra(s['gasto'], moneda)}"] if s["gasto"] else [])
                               + ([f"entraron {cifra(s['ingreso'], moneda)}"] if s["ingreso"] else []))
            if trozo:
                partes.append(trozo)
        texto = (f"Las cuentas que guardé {cuando} ({len(movs)} movimiento{'s' if len(movs) != 1 else ''}): "
                 + ("; ".join(partes) if partes else "sin cifras") + ".")
        if len(arch) > 1:
            texto += f" Tengo {len(arch)} cuentas guardadas en total."
        return texto

    def repetido_hoy(self, tipo, monto, concepto, moneda="COP", ahora=None):
        """JC 22/11: el mismo gasto (o ingreso) con la misma cifra y lo mismo, ya anotado hoy → ese movimiento, o None.
        Así un pedido repetido (lo dijo dos veces porque no vio que se guardó) no cuenta doble sin preguntar."""
        ahora = ahora or datetime.datetime.now()
        def igual(c):
            c = re.sub(r"^(?:(?:el|la|los|las|un|una|mi|mis|de|del|en|por|para)\s+)+", "", _sin_tildes(str(c)).strip(" .,"))
            return c or tipo
        for m in reversed(self.leer().get("cuentas", [])):
            if (m.get("tipo") == tipo and m.get("monto") == monto and m.get("moneda", "COP") == moneda
                    and m.get("fecha", "")[:10] == f"{ahora:%Y-%m-%d}" and igual(m.get("concepto", "")) == igual(concepto)):
                return m
        return None

    @staticmethod
    def _del_mes(d, ahora):
        """{moneda: {«gasto»: …, «ingreso»: …}} del mes (lo de antes, sin moneda, son pesos)."""
        suma = {}
        for m in d.get("cuentas", []):
            if m.get("fecha", "")[:7] == f"{ahora:%Y-%m}":
                s = suma.setdefault(m.get("moneda", "COP"), {"gasto": 0, "ingreso": 0})
                s[m["tipo"]] = s.get(m["tipo"], 0) + m["monto"]
        return suma

    def cuentas(self, ahora=None, cat=None):
        """Lo del mes: lo que entró, lo que salió, lo que queda, en qué se fue más y lo último anotado.
        Con cat («comida»): solo lo de esa categoría o lo que lleve esa palabra."""
        ahora = ahora or datetime.datetime.now()
        if cat and PIDE_ANTERIORES.search(_sin_tildes(cat)):   # «las cuentas de antes», «las archivadas»
            return self.cuentas_anteriores()
        if cat and pide_saldo(cat):
            return self.saldo(ahora)
        if cat and not es_categoria(cat):   # «gastos e ingresos», «todo»: las cuentas sin filtro
            cat = None
        d = self.leer()
        del_mes = [m for m in d.get("cuentas", []) if m.get("fecha", "")[:7] == f"{ahora:%Y-%m}"]
        mes_nombre = MESES[ahora.month - 1]
        if cat:
            c = categoria(cat)
            palabra = _sin_tildes(cat).strip()
            elegidos = [m for m in del_mes if m["tipo"] == "gasto" and (
                (c != "Otros" and m["categoria"] == c) or palabra in _sin_tildes(m["concepto"]))]
            nombre = c.lower() if c != "Otros" else cat
            if not elegidos:
                return f"En {mes_nombre} no tienes gastos anotados en {nombre}."
            total = {}
            for m in elegidos:
                total[m.get("moneda", "COP")] = total.get(m.get("moneda", "COP"), 0) + m["monto"]
            return (f"En {mes_nombre} llevas {_y(total)} en {nombre}: " + "; ".join(
                f"{cifra(m['monto'], m.get('moneda', 'COP'))} {m['concepto']}" for m in elegidos[-8:]) + ".")
        if not del_mes:
            return "Este mes todavía no tienes nada anotado. Dime, por ejemplo: «gasté 20 mil en gasolina»."
        partes, sumas = [], self._del_mes(d, ahora)
        nombres = {"COP": "en pesos", "EUR": "en euros", "USD": "en dólares"}
        for moneda, mes in sumas.items():
            saldo = mes["ingreso"] - mes["gasto"]
            texto = " y ".join(([f"entraron {cifra(mes['ingreso'], moneda)}"] if mes["ingreso"] else [])
                               + ([f"salieron {cifra(mes['gasto'], moneda)}"] if mes["gasto"] or not mes["ingreso"] else []))
            if mes["ingreso"]:
                texto += (f"; te quedan {cifra(saldo, moneda)}" if saldo >= 0
                          else f"; vas {cifra(-saldo, moneda)} por encima de lo que entró")
            partes.append((nombres[moneda] + " " if len(sumas) > 1 else "") + texto)
        texto = f"En {mes_nombre}: " + "; ".join(partes) + "."
        por_cat = {}
        for m in del_mes:
            if m["tipo"] == "gasto" and m.get("moneda", "COP") == "COP":
                por_cat[m["categoria"]] = por_cat.get(m["categoria"], 0) + m["monto"]
        top = sorted(por_cat.items(), key=lambda x: -x[1])[:3]
        if top:
            texto += " Lo que más: " + ", ".join(f"{c.lower()} {pesos(v)}" for c, v in top) + "."
        # JC 14/11: «que ya tenga su tabla predeterminada»: lo último, en filas (la tarjeta la dibuja; no se lee en voz)
        filas = [f"| {int(m['fecha'][8:10])} {MESES[int(m['fecha'][5:7]) - 1][:3]} · {_celda(m['concepto'])} | "
                 f"{'+' if m['tipo'] == 'ingreso' else '−'}{cifra(m['monto'], m.get('moneda', 'COP'))} |"
                 for m in reversed(del_mes[-8:])]
        return texto + "\n\n| Lo último | |\n|---|---:|\n" + "\n".join(filas)

    def saldo(self, ahora=None):
        """JC 30/11: «¿cuál es mi saldo?»: lo que entró menos lo que salió, de todo lo anotado (cada moneda aparte),
        en una frase corta para decirla en voz. Sin ingresos anotados no hay saldo que inventar: se dice lo gastado."""
        ahora = ahora or datetime.datetime.now()
        movs = [m for m in self.leer().get("cuentas", []) if m.get("tipo") in ("gasto", "ingreso")
                and isinstance(m.get("monto"), (int, float))]
        if not movs:
            return ("No tienes gastos ni ingresos anotados todavía. Dime, por ejemplo: «me pagaron 2 millones» o "
                    "«gasté 20 mil en gasolina».")
        suma = {}
        for m in movs:
            s = suma.setdefault(m.get("moneda", "COP"), {"gasto": 0, "ingreso": 0})
            s[m["tipo"]] += m["monto"]
        nombres = {"COP": "en pesos", "EUR": "en euros", "USD": "en dólares"}
        partes = []
        for moneda, s in suma.items():
            delante = nombres.get(moneda, moneda) + ": " if len(suma) > 1 else ""
            if not s["ingreso"]:
                partes.append(f"{delante}llevas {cifra(s['gasto'], moneda)} en gastos y no tienes ingresos anotados")
                continue
            neto = s["ingreso"] - s["gasto"]
            cuanto = (f"te quedan {cifra(neto, moneda)}" if neto >= 0
                      else f"vas {cifra(-neto, moneda)} por encima de lo que entró")
            partes.append(f"{delante}{cuanto} (entraron {cifra(s['ingreso'], moneda)} y salieron "
                          f"{cifra(s['gasto'], moneda)})")
        texto = "Tu saldo: " + "; ".join(partes) + "."
        if all(not s["ingreso"] for s in suma.values()):
            texto += " Cuando te paguen, dímelo («me pagaron 2 millones») y te calculo el saldo."
        return texto

    # ── agenda ──
    def cita(self, cuando, que, avisos=()):
        """Lupa 30/11: antes decía siempre «te lo recuerdo el día antes» aunque ese aviso no se pusiera. Aquí solo se
        apunta; lo que se avisa lo dice quien pone los avisos (herramientas: solo los que quedaron puestos).
        `avisos`: los nombres de sus recordatorios (para quitarlos o moverlos con la cita)."""
        d = self.leer()
        d.setdefault("agenda", []).append({"cuando": cuando.isoformat(timespec="minutes"), "que": que,
                                           **({"avisos": list(avisos)} if avisos else {})})
        d["agenda"].sort(key=lambda c: c["cuando"])
        self.guardar(d)
        return f"Apuntado: {fecha_bonita(cuando)}, {que}."

    def poner_avisos(self, cuando, que, avisos):
        """Guarda en la cita (la de ese momento y ese qué) los nombres de sus recordatorios."""
        d = self.leer()
        for c in d.get("agenda", []):
            if c.get("cuando") == cuando.isoformat(timespec="minutes") and c.get("que") == que:
                c["avisos"] = list(avisos)
                break
        self.guardar(d)

    def buscar_citas(self, dicho, hoy=None):
        """Las citas que mejor encajan con lo dicho («la del médico», «la reunión del lunes», «la del 20»), de hoy en
        adelante. Por día si lo dice y por palabras si las hay. [(cita, cuando)]."""
        import fechas
        hoy = hoy or datetime.date.today()
        t = re.sub(r"\b(?:del|al) (?=\d|dia \d)", "el ", _sin_tildes(str(dicho)))   # «la del 20» → «el 20»
        dia = fechas.resolver(t, hoy) if re.search(r"\d|hoy|manana|lunes|martes|miercoles|jueves|viernes|sabado"
                                                   r"|domingo|dentro de", t) else None
        palabras = {w for w in re.findall(r"[a-zñ]{3,}", t)} - {
            "cita", "citas", "del", "las", "los", "que", "con", "para", "una", "tengo", "cancela", "quita", "borra",
            "mueve", "cambia", "pasa", "agenda", "hoy", "manana", "lunes", "martes", "miercoles", "jueves", "viernes",
            "sabado", "domingo", "dia", "proximo", "proxima", "esta", "este", "semana", "mia", "mio"}
        candidatas = []
        for c in self.leer().get("agenda", []):
            try:
                cuando = datetime.datetime.fromisoformat(c["cuando"])
            except (KeyError, ValueError):
                continue
            if cuando.date() < hoy or (dia and cuando.date() != dia):
                continue
            comun = len(palabras & {w for p in re.findall(r"[a-zñ]{3,}", _sin_tildes(c.get("que", "")))
                                    for w in (p, p[:-1] if p.endswith("s") else p)})
            if palabras and not comun and not dia:
                continue
            candidatas.append((comun, c, cuando))
        if not candidatas:
            return []
        mejor = max(p for p, _, _ in candidatas)
        return [(c, cuando) for p, c, cuando in sorted(candidatas, key=lambda x: x[2]) if p == mejor]

    def quitar_cita(self, cita):
        """Quita esa cita (la de buscar_citas) de la agenda. Devuelve si estaba."""
        d = self.leer()
        antes = len(d.get("agenda", []))
        d["agenda"] = [c for c in d.get("agenda", []) if not (c.get("cuando") == cita.get("cuando")
                                                                and c.get("que") == cita.get("que"))]
        self.guardar(d)
        return len(d["agenda"]) < antes

    def agenda(self, desde, hasta):
        """Las citas entre dos fechas (incluidas)."""
        out = []
        for c in self.leer().get("agenda", []):
            try:
                cuando = datetime.datetime.fromisoformat(c["cuando"])
            except (KeyError, ValueError):
                continue
            if desde <= cuando.date() <= hasta:
                out.append((cuando, c["que"]))
        return out

    def ver_agenda(self, desde, hasta, nombre):
        citas = self.agenda(desde, hasta)
        if not citas:
            return f"No tienes nada en la agenda {nombre}."
        if desde == hasta:
            return f"{nombre.capitalize()} tienes: " + "; ".join(
                f"a las {c.hour % 12 or 12}:{c:%M} {'a. m.' if c.hour < 12 else 'p. m.'}, {q}" for c, q in citas) + "."
        return f"{nombre.capitalize()} tienes: " + "; ".join(f"{fecha_bonita(c)}, {q}" for c, q in citas) + "."

    # ── pendientes (pagos y trámites con plazo) ──
    def pendiente(self, que, plazo=None):
        d = self.leer()
        d.setdefault("pendientes", []).append({"que": que, "plazo": plazo.isoformat() if plazo else "",
                                               "hecho": False})
        self.guardar(d)
        hasta = f" (antes {_del(fecha_bonita(plazo, False))})" if plazo else ""
        return f"Apuntado como pendiente{hasta}: {que}. Te lo recuerdo cada mañana hasta que me digas que ya está."

    def pendientes(self):
        out = []
        for p in self.leer().get("pendientes", []):
            if not p.get("hecho"):
                try:
                    plazo = datetime.date.fromisoformat(p["plazo"]) if p.get("plazo") else None
                except ValueError:
                    plazo = None
                out.append((p["que"], plazo))
        return sorted(out, key=lambda x: (x[1] is None, x[1] or datetime.date.max))

    def ver_pendientes(self):
        lista = self.pendientes()
        if not lista:
            return "No tienes pendientes."
        return "Pendientes: " + "; ".join(
            f"{q}{' (antes ' + _del(fecha_bonita(p, False)) + ')' if p else ''}" for q, p in lista) + "."

    def hecho(self, que):
        """Cierra el pendiente que más se parece a lo dicho («ya pagué el colegio» → «pagar el colegio»)."""
        d = self.leer()
        palabras = {w for w in re.findall(r"\w{3,}", _sin_tildes(que))} - {"pague", "hice", "ya", "lo", "del", "las",
                                                                          "los", "que", "con"}
        mejor, puntos = None, 0
        for p in d.get("pendientes", []):
            if p.get("hecho"):
                continue
            comun = len(palabras & set(re.findall(r"\w{3,}", _sin_tildes(p["que"]))))
            if comun > puntos:
                mejor, puntos = p, comun
        if not mejor:
            return None
        mejor["hecho"] = True
        self.guardar(d)
        return f"Listo, quito de pendientes: {mejor['que']}."

    # ── listas ──
    @staticmethod
    def nombre_lista(lista):
        """«la lista del mercado», «mi lista», «Mercado» → «mercado»; sin nombre → «» (Asus 14/11: cada vez la IA le
        ponía un nombre distinto y «déjame ver la lista» no encontraba lo guardado)."""
        n = _sin_tildes(str(lista or "")).lower().strip(" .")
        n = re.sub(r"^(?:(?:la|las|el|mi|mis|una|tu)\s+)*(?:listas?\s*)?(?:(?:para el|para la|para los|para las|de la|del|de|para)\s+)?", "", n)
        return "" if n in ("", "general", "lista", "listas") else n

    def _cual(self, lista, d):
        """La lista que se quiere: la nombrada; sin nombre, la única que hay (o la última que se usó)."""
        listas = d.get("listas", {})
        nombre = self.nombre_lista(lista)
        if nombre:
            for clave in listas:   # «Mercado» y «mercado» son la misma
                if _sin_tildes(clave).lower() == nombre:
                    return clave
            return nombre
        llenas = [k for k, v in listas.items() if v]
        if len(llenas) == 1:
            return llenas[0]
        return d.get("ultima_lista") if d.get("ultima_lista") in listas else "general"

    def lista_agregar(self, lista, cosas):
        d = self.leer()
        lista = self._cual(lista, d)
        l = d.setdefault("listas", {}).setdefault(lista, [])
        ya, nuevas, repetidas = set().union(*map(_formas, l)), [], []
        for c in cosas:
            if c and not _formas(c) & ya:
                nuevas.append(c)
                ya |= _formas(c)
            elif c:
                repetidas.append(c)
        l.extend(nuevas)
        d["ultima_lista"] = lista
        self.guardar(d)
        # JC 22/11: lo que ya está no se agrega otra vez y se dice cuál («La papa ya está en la lista.»), sin preguntar
        ya_estaba = ""
        if repetidas:
            uno = _con_articulo(repetidas[0])
            ya_estaba = (f"{_mayuscula(uno)} ya {'están' if _plural(repetidas[0]) else 'está'} en la lista"
                         if len(repetidas) == 1 else
                         f"{_mayuscula(', '.join(repetidas[:-1]) + ' y ' + repetidas[-1])} ya están en la lista")
        if not nuevas:
            return f"{ya_estaba}{' ' + lista if lista != 'general' else ''}."
        texto = f"Agregado a la lista {lista}: {', '.join(nuevas)}. Ahora tiene {len(l)}."
        return f"{texto} {ya_estaba}." if ya_estaba else texto

    def lista_ver(self, lista):
        d = self.leer()
        listas = {k: v for k, v in d.get("listas", {}).items() if v}
        if not self.nombre_lista(lista) and len(listas) > 1:   # «déjame ver la lista» con varias: todas
            return "Tus listas: " + " · ".join(f"{k}: {', '.join(v)}" for k, v in listas.items()) + "."
        nombre = self._cual(lista, d)
        l = d.get("listas", {}).get(nombre, [])
        if l:   # JC 14/11: la lista como tabla, no como párrafo
            return (f"En la lista {nombre} hay {len(l)} cosa{'s' if len(l) != 1 else ''}.\n\n"
                    f"| Lista {_celda(nombre)} | {len(l)} |\n|---|---:|\n" + "\n".join(f"| {_celda(x)} | |" for x in l))
        if listas:
            return f"La lista {nombre} está vacía. Tienes: " + ", ".join(listas) + "."
        return "No tienes ninguna lista todavía. Dime, por ejemplo, «agrega leche a la lista del mercado»."

    @staticmethod
    def _de_la_lista(lista):
        """«mercado» → «la lista del mercado»; «general» → «la lista»."""
        if lista == "general":
            return "la lista"
        k = _sin_tildes(lista)
        if " " in k or not re.fullmatch(r"[a-zñ]+", k):
            return f"la lista «{lista}»"
        return ("la lista de las " if k.endswith("as") else "la lista de los " if k.endswith("s")
                else "la lista de la " if k.endswith(("a", "cion", "sion", "dad")) else "la lista del ") + lista

    def _archivar_lista(self, d, lista, ahora=None):
        """Vaciar una lista no borra nada para siempre: lo que tenía pasa a «listas_archivadas»."""
        l = d.get("listas", {}).get(lista, [])
        if l:
            ahora = ahora or datetime.datetime.now()
            d.setdefault("listas_archivadas", {}).setdefault(lista, []).append(
                {"fecha": ahora.isoformat(timespec="seconds"), "cosas": list(l)})
        n = len(l)
        l.clear()
        return n

    def lista_quitar(self, lista, cosa):
        """JC 01/12 (2912e): «quita la leche de la lista» decía «Quitado» sin quitar nada (comparaba «la leche» con
        «leche»). Ahora sin artículo, sin tildes y sin plural; y nunca «quitado» si no cambió nada."""
        d = self.leer()
        lista = self._cual(lista, d)
        l = d.get("listas", {}).get(lista, [])
        donde = self._de_la_lista(lista)
        if _sin_tildes(cosa).strip(" .") in ("todo", "todas", "todos", "toda", "todo lo que hay", "la lista", "todas las cosas"):
            if not l:
                return f"{_mayuscula(donde)} ya estaba vacía."
            n = self._archivar_lista(d, lista)
            self.guardar(d)
            return (f"Vacié {donde} ({n} cosa{'s' if n != 1 else ''}). La guardo aparte por si la quieres de vuelta: "
                    "dime «deshaz».")
        if re.fullmatch(r"(?:las |los )?(?:repetid[ao]s|duplicad[ao]s|que se repiten)", _sin_tildes(cosa)):
            # Asus 14/11: «quita las repetidas y dame la lista completa» → no había cómo. Iguales sin tildes ni plural.
            vistas, unicas = set(), []
            for x in l:
                formas = _formas(x)
                if not formas & vistas:
                    unicas.append(x)
                vistas |= formas
            quitadas = len(l) - len(unicas)
            if quitadas:
                l[:] = unicas
                self.guardar(d)
            return (f"Quité {quitadas} repetida{'s' if quitadas != 1 else ''}. " if quitadas else "No había repetidas. ") \
                + f"En la lista {lista}: {', '.join(l)}."
        pedidas = [c for c in re.split(r",|\s+y\s+|\s+e\s+", str(cosa)) if c.strip(" .")]
        quitadas, no_estan = [], []
        for c in pedidas:
            buscadas = _formas(_sin_articulo(c))
            antes = len(l)
            l[:] = [x for x in l if not _formas(_sin_articulo(x)) & buscadas]
            (quitadas if len(l) < antes else no_estan).append(c.strip(" ."))   # como lo dijo («la leche»)
        if quitadas:
            self.guardar(d)
        if not quitadas:
            cosas = " ni ".join(no_estan) or "eso"
            return f"No tengo {cosas} en {donde}." + (f" Tiene: {', '.join(l)}." if l else " Está vacía.")
        texto = f"Quité {', '.join(quitadas)} de {donde}. "
        texto += f"Ahora tiene {len(l)}." if l else "Ya está vacía."
        if no_estan:
            texto += f" No tenía {' ni '.join(no_estan)}."
        return texto

    def lista_renombrar(self, lista, nuevo):
        """«Cambia el nombre de la lista del mercado a compras»."""
        d = self.leer()
        listas = d.setdefault("listas", {})
        viejo = self._cual(lista, d)
        nuevo_n = self.nombre_lista(nuevo)
        if not nuevo_n:
            return "¿Cómo quieres que se llame la lista?"
        if viejo not in listas:
            return f"No tengo {self._de_la_lista(viejo)}." + (f" Tienes: {', '.join(listas)}." if listas else "")
        if _sin_tildes(viejo) == nuevo_n:
            return f"{_mayuscula(self._de_la_lista(viejo))} ya se llama así."
        if any(_sin_tildes(k) == nuevo_n and v for k, v in listas.items()):
            return f"Ya tienes una lista que se llama {nuevo_n}. Dime otro nombre."
        listas[nuevo_n] = listas.pop(viejo)
        if d.get("ultima_lista") == viejo:
            d["ultima_lista"] = nuevo_n
        self.guardar(d)
        return f"Listo: {self._de_la_lista(viejo)} ahora se llama {nuevo_n}."

    def lista_recuperar(self, lista):
        """«Deshaz» tras vaciar una lista: lo último guardado vuelve (sin repetir lo que ya esté)."""
        d = self.leer()
        guardadas = d.get("listas_archivadas", {}).get(lista) or []
        if not guardadas:
            return 0
        ultima = guardadas.pop()
        l = d.setdefault("listas", {}).setdefault(lista, [])
        ya = set().union(*map(_formas, l)) if l else set()
        vuelven = [c for c in ultima.get("cosas", []) if not _formas(c) & ya]
        l[:0] = vuelven
        self.guardar(d)
        return len(vuelven)

    # ── turnos y horas ──
    def turno(self, accion, ahora=None):
        ahora = ahora or datetime.datetime.now()
        d = self.leer()
        turnos = d.setdefault("turnos", [])
        abierto = turnos[-1] if turnos and not turnos[-1].get("fin") else None
        hora = f"{ahora.hour % 12 or 12}:{ahora:%M} {'a. m.' if ahora.hour < 12 else 'p. m.'}"
        if accion == "entrar":
            if abierto:
                return f"Ya tenías un turno abierto desde las {abierto['inicio'][11:16]}. Cuando acabes, dime «terminé»."
            turnos.append({"inicio": ahora.isoformat(timespec="minutes")})
            self.guardar(d)
            return f"Turno empezado a las {hora}"
        if not abierto:
            return "No tenías un turno abierto. Cuando empieces, dime «empecé turno»."
        abierto["fin"] = ahora.isoformat(timespec="minutes")
        self.guardar(d)
        dur = ahora - datetime.datetime.fromisoformat(abierto["inicio"])
        return f"Turno terminado a las {hora}: llevas {self._duracion(dur.total_seconds())}."

    @staticmethod
    def _duracion(segundos):
        h, m = divmod(int(segundos // 60), 60)
        return f"{h} h {m:02d} min" if h else f"{m} min"

    def horas(self, periodo="semana", ahora=None):
        ahora = ahora or datetime.datetime.now()
        desde = (ahora - datetime.timedelta(days=ahora.weekday())).date() if periodo == "semana" else \
            ahora.date().replace(day=1) if periodo == "mes" else ahora.date()
        total = 0
        for t in self.leer().get("turnos", []):
            ini = datetime.datetime.fromisoformat(t["inicio"])
            fin = datetime.datetime.fromisoformat(t["fin"]) if t.get("fin") else ahora
            if ini.date() >= desde:
                total += (fin - ini).total_seconds()
        nombre = {"semana": "esta semana", "mes": "este mes"}.get(periodo, "hoy")
        return f"Llevas {self._duracion(total)} {nombre}." if total else f"No tienes horas anotadas {nombre}."


def para_el_resumen(hoy=None, libreta=None):
    """Lo de la secretaria para el resumen de la mañana: hoy, mañana y los pendientes (los vencidos primero)."""
    hoy = hoy or datetime.date.today()
    lib = libreta or Libreta()
    partes = []
    for dia, nombre in ((hoy, "Hoy tienes"), (hoy + datetime.timedelta(1), "Mañana tienes")):
        citas = lib.agenda(dia, dia)
        if citas:
            partes.append(f"{nombre}: " + "; ".join(
                f"a las {c.hour % 12 or 12}:{c:%M} {'a. m.' if c.hour < 12 else 'p. m.'}, {q}" for c, q in citas) + ".")
    pend = lib.pendientes()
    if pend:
        def uno(q, p):
            if not p:
                return q
            dias = (p - hoy).days
            return f"{q} ({'vencido' if dias < 0 else 'vence hoy' if dias == 0 else 'vence mañana' if dias == 1 else 'antes ' + _del(fecha_bonita(p, False))})"
        partes.append("Pendientes: " + "; ".join(uno(q, p) for q, p in pend[:5]) + ".")
    return " ".join(partes)
