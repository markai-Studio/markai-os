# SPDX-License-Identifier: GPL-3.0-or-later
"""impresion · encontrar y poner la impresora sin que la persona sepa nada del sistema de impresión (Fase 1, 16/11).

Todo como la persona, sin root: está en el grupo lpadmin desde el instalador. Lo usan archivos.imprimir («imprime
esto» sin impresora puesta: se busca, se pone y se imprime) y equipo.impresora («pon la impresora»).

Qué se encuentra:
  - las colas que ya hay (lpstat -e): las puestas y las temporales que CUPS crea solo para las impresoras de la red
    que funcionan sin controlador (IPP Everywhere / AirPrint);
  - lo que se ve conectado o en la red (lpinfo): USB (con ipp-usb sale también como impresora de red sin
    controlador) y red (dnssd, ipp).
Con una sola, se pone y ya. Con varias, NUNCA se ponen todas (en una oficina saldría la del vecino): se pregunta cuál.
Las órdenes, siempre en inglés (LC_ALL=C), para entender lo que contestan.
"""
import os
import re
import shutil
import subprocess
import unicodedata

# lo que se prueba primero al poner una impresora: sin controlador (red y USB modernas) y, si no, el de su marca
PREFERENCIA = {"dnssd": 0, "ipps": 1, "ipp": 2, "usb": 3}


def _correr(argv, espera=30):
    """(código, salida) de una orden sin shell; (None, "") si no está instalada; (-1, "") si falla o tarda."""
    if not shutil.which(argv[0]):
        return None, ""
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=espera, stdin=subprocess.DEVNULL,
                           env={**os.environ, "LC_ALL": "C", "LANG": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return -1, ""
    return r.returncode, r.stdout or ""


def hay_sistema():
    return bool(shutil.which("lp") and shutil.which("lpstat"))


def _clave(texto):
    """«EPSON_L3250_Series», «EPSON L3250 Series @ oficina» → «epsonl3250series» (para no repetir la misma)."""
    texto = re.split(r"\s+@\s+", str(texto))[0]
    sin = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", sin)


def bonito(texto):
    """El nombre para la persona: «EPSON_L3250_Series» → «EPSON L3250 Series»."""
    texto = re.split(r"\s+@\s+", str(texto))[0]
    return re.sub(r"\s+", " ", texto.replace("_", " ").replace("-", " ")).strip()[:60] or "Impresora"


# Impresoras que no son de papel (Asus 19/11: «enviado a la impresora» y no salió nada): «imprimir en PDF» y
# parecidas. Nunca cuentan como «la de siempre» ni como la única que hay.
VIRTUAL_URI = re.compile(r"^(?:cups-pdf|file|pdf|virtual|cups-brf|implicitclass-pdf):", re.I)
VIRTUAL_NOMBRE = re.compile(r"^(?:pdf|cups-pdf|print[-_]?to[-_]?pdf|imprimir[-_]?(?:a|en)[-_]?pdf|virtual[-_]?pdf)$", re.I)


def virtual(cola, uri=None):
    """¿Es una impresora de mentira (a PDF, a un archivo)?"""
    if VIRTUAL_NOMBRE.match(str(cola or "")):
        return True
    uri = uri if uri is not None else _puestas().get(cola)
    return bool(uri and VIRTUAL_URI.match(uri))


def predeterminada():
    """La de siempre, si es de verdad (una «a PDF» como predeterminada no vale: no saca papel)."""
    codigo, salida = _correr(["lpstat", "-d"], 10)
    m = re.search(r"system default destination:\s*(\S+)", salida) if codigo == 0 else None
    if not m or virtual(m.group(1)):
        return None
    return m.group(1)


def colas():
    """Las colas que se pueden usar ya (puestas o temporales de la red)."""
    codigo, salida = _correr(["lpstat", "-e"], 15)
    if codigo != 0:
        return []
    return [l.strip() for l in salida.splitlines() if l.strip() and " " not in l.strip()]


def _puestas():
    """{cola: uri} de las colas puestas de verdad (lpstat -v)."""
    _, salida = _correr(["lpstat", "-v"], 15)
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"device for ([^:\s]+):\s*(\S+)", salida)}


def dispositivos():
    """Lo que se ve conectado o en la red y aún no tiene cola: [{"uri", "modelo"}], lo sin controlador primero."""
    _, salida = _correr(["lpinfo", "-l", "-v", "--include-schemes", "usb,dnssd,ipp,ipps"], 45)
    vistos, actual = [], {}
    for linea in salida.splitlines() + ["Device:"]:
        linea = linea.strip()
        if linea.startswith("Device:"):
            if actual.get("uri") and actual.get("modelo", "").lower() not in ("", "unknown"):
                vistos.append(actual)
            actual = {"uri": linea.split("uri =", 1)[-1].strip()} if "uri =" in linea else {}
        elif linea.startswith("make-and-model ="):
            actual["modelo"] = linea.split("=", 1)[1].strip()
        elif linea.startswith("info =") and not actual.get("info"):
            actual["info"] = linea.split("=", 1)[1].strip()
    return sorted(vistos, key=lambda d: PREFERENCIA.get(d["uri"].split(":", 1)[0], 9))


def candidatas():
    """Todas las impresoras que se pueden usar, sin repetir: [{"nombre", "cola", "uri", "modelo", "puesta"}].
    Una cola que ya existe vale más que el aparato que la creó (no se pone dos veces)."""
    puestas = _puestas()
    lista, claves = [], set()
    for cola in colas():
        clave = _clave(cola)
        if virtual(cola, puestas.get(cola)):
            continue
        if clave and clave not in claves:
            claves.add(clave)
            lista.append({"nombre": bonito(cola), "cola": cola, "uri": puestas.get(cola), "modelo": bonito(cola),
                          "puesta": cola in puestas})
    usadas = set(puestas.values())
    for d in dispositivos():
        clave = _clave(d["modelo"])
        if d["uri"] in usadas or not clave or clave in claves or any(clave in c or c in clave for c in claves if c):
            continue
        claves.add(clave)
        lista.append({"nombre": bonito(d["modelo"]), "cola": None, "uri": d["uri"], "modelo": d["modelo"],
                      "puesta": False})
    return lista


def elegir(lista, dicho):
    """Las de la lista que nombra la persona («la Epson», «EPSON L3250»)."""
    buscado = _clave(dicho)
    palabras = {_clave(p) for p in str(dicho).split() if len(_clave(p)) >= 3} - {"impresora", "printer", "series"}
    if not buscado:
        return []
    exactas = [c for c in lista if _clave(c["nombre"]) == buscado]
    if exactas:
        return exactas
    return [c for c in lista if buscado in _clave(c["nombre"]) or
            any(p in _clave(c["nombre"]) for p in palabras)]


# Asus 23/11 (JC: «que cualquier persona con una impresora la pueda instalar fácil»). Lo que llega a lpadmin lo
# escriben otros (el nombre y la dirección que anuncia una impresora de la red): se valida antes, estricto.
# Nombre de cola: lo que CUPS acepta sin sorpresas (sin espacios, «/», «#», ni empezar por «-», que sería una opción).
COLA = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}")
# Dirección: solo las de impresoras de verdad (USB, HPLIP, red sin controlador, IPP, puerto 9100, LPD); nunca file:,
# nada de espacios, comillas ni caracteres que la shell o CUPS entiendan de otra forma.
URI = re.compile(r"(?:usb|hp|hpfax|dnssd|ipp|ipps|socket|lpd)://?[A-Za-z0-9._~%:@/?=&\[\]+,-]{1,480}")


def cola_valida(nombre):
    return bool(COLA.fullmatch(str(nombre or "")))


def uri_valida(uri):
    return bool(URI.fullmatch(str(uri or "")))


def nombre_de_cola(modelo):
    cola = re.sub(r"[^A-Za-z0-9_-]+", "-", str(modelo)).strip("-_")[:40].rstrip("-_")
    return cola if cola_valida(cola) else "Impresora"


# Qué controlador gana entre los de su modelo (lpinfo -m, en el orden de CUPS, que ya pone primero lo más parecido):
# sin controlador (driverless) > hpcups (HPLIP) > el de la marca (Epson ESC/P-R, brlaser…) > Gutenprint > hpijs >
# Foomatic. Uno que no nombra su modelo (el «Generic PCL») no vale: saca hojas de basura, mejor decir que falta.
def _rango_controlador(descripcion):
    d = descripcion.lower()
    for i, marca in enumerate(("driverless", "hpcups")):
        if marca in d:
            return i
    for i, marca in enumerate(("gutenprint", "hpijs", "foomatic"), start=3):
        if marca in d:
            return i
    return 2


def elegir_controlador(salida_lpinfo, modelo):
    """El controlador para `modelo` entre lo que dice «lpinfo --make-and-model MODELO -m» («nombre descripción» por
    línea); None si ninguno es de su modelo (las piezas con números del modelo, «M1120n», «L3250», tienen que estar)."""
    piezas = [_clave(p) for p in re.split(r"[^A-Za-z0-9]+", str(modelo)) if re.search(r"\d", p)]
    if not piezas:
        return None
    buenos = []
    for orden, linea in enumerate(str(salida_lpinfo or "").splitlines()):
        partes = linea.strip().split(None, 1)
        if len(partes) != 2 or partes[0].startswith("-") or any(ord(c) < 33 for c in partes[0]):
            continue
        nombre, descripcion = partes
        if "generic" in descripcion.lower() or not all(p in _clave(descripcion) for p in piezas):
            continue
        buenos.append((_rango_controlador(descripcion), orden, nombre))
    return min(buenos)[2] if buenos else None


def poner(c):
    """Deja lista la impresora `c` (de candidatas): su cola (la que ya había, o una nueva). None si no se pudo.
    Primero sin controlador (IPP Everywhere: casi todas las de red y las USB modernas con ipp-usb); si no, el de su
    marca y modelo que traiga el sistema (HPLIP, Gutenprint…)."""
    if c.get("cola"):
        return c["cola"]
    if not uri_valida(c.get("uri")):
        return None
    cola = nombre_de_cola(c["modelo"])
    codigo, _ = _correr(["lpadmin", "-p", cola, "-E", "-v", c["uri"], "-m", "everywhere"], 60)
    if codigo != 0:   # USB antigua: el controlador de su marca y modelo (HP, Epson, Brother…), si viene en el sistema
        _, modelos = _correr(["lpinfo", "--make-and-model", str(c["modelo"])[:120], "-m"], 30)
        controlador = elegir_controlador(modelos, c["modelo"])
        if controlador:
            codigo, _ = _correr(["lpadmin", "-p", cola, "-E", "-v", c["uri"], "-m", controlador], 60)
    return cola if codigo == 0 else None


def por_defecto(cola):
    """La deja como la de siempre (para todos; si no deja, solo para esta persona)."""
    codigo, _ = _correr(["lpadmin", "-d", cola], 15)
    if codigo != 0:
        codigo, _ = _correr(["lpoptions", "-d", cola], 15)
    return codigo == 0


def es_usb(c):
    """¿Está conectada por cable a este equipo? (usb:, o ipp-usb, que la sirve en este mismo equipo)."""
    import urllib.parse
    uri = str(c.get("uri") or "")
    if uri.startswith("usb:"):
        return True
    try:
        host = urllib.parse.urlsplit(uri).hostname or ""
    except ValueError:
        return False
    return host in ("localhost", "127.0.0.1", "::1")


def donde(c):
    """De dónde es, para la persona: «192.168.1.77» o «la red»."""
    import urllib.parse
    uri = str(c.get("uri") or "")
    try:
        host = urllib.parse.urlsplit(uri).hostname or ""
    except ValueError:
        host = ""
    return host if host and not uri.startswith("dnssd:") else "la red"


def permiso(impresora=""):
    """Revisión 16/11: None si se puede imprimir sin preguntar; si no, el motivo del «¿lo hago?». En un café, la
    impresora «única» de la red puede ser de cualquiera: la primera vez que se pone una de la red se pregunta (con su
    nombre y de dónde es); una por cable (USB) se pone sola. Imprimir en otra que no es la de siempre, también se
    pregunta."""
    if not hay_sistema():
        return None
    defecto = predeterminada()
    if impresora:
        if defecto and _clave(impresora) and (_clave(impresora) in _clave(defecto) or elegir(
                [{"nombre": bonito(defecto)}], impresora)):
            return None
        lista = elegir(candidatas(), impresora)
        c = lista[0] if len(lista) == 1 else None
        if defecto:
            return f"imprime en «{c['nombre'] if c else impresora}», que no es la de siempre"
        if c is None:
            return None   # no se sabe cuál: la herramienta pregunta
    else:
        if defecto:
            return None
        lista = candidatas()
        if len(lista) != 1:
            return None   # ninguna (lo dice) o varias (pregunta cuál)
        c = lista[0]
    if c.get("puesta") or es_usb(c):
        return None
    return f"pone la impresora «{c['nombre']}» de {donde(c)} y la deja como la de siempre"


def permiso_agregar(nombre=""):
    """«Pon la impresora» (equipo.impresora agregar): None si se puede sin preguntar; si no, el motivo del «¿lo hago?».
    Lo mismo que hace el brazo: la que nombra o, si hay una sola sin poner, esa. Una de la red que aún no está puesta
    pregunta enseñando su nombre y de dónde es (revisión pre-ISO 17/11: en un café se ponía sola como la de siempre).
    Varias: el brazo pregunta cuál (y la elegida vuelve a pasar por aquí). Por cable: sola."""
    if not hay_sistema():
        return None
    lista = candidatas()
    nuevas = [c for c in lista if not c["puesta"]]
    if str(nombre).strip():
        elegidas = elegir(lista, nombre)
        if len(elegidas) == 1:
            nuevas = elegidas
    if len(nuevas) != 1:
        return None
    c = nuevas[0]
    if c.get("puesta") or es_usb(c):
        return None
    return f"pone la impresora «{c['nombre']}» de {donde(c)}" + ("" if predeterminada() else
                                                                  " y la deja como la de siempre")


def en_pausa(cola):
    """Revisión pre-ISO 17/11: una cola en pausa (o que no acepta trabajos) se tragaba el documento sin decir nada.
    True si está en pausa y no se pudo reanudar (cupsenable / cupsaccept, como la persona: está en lpadmin); False si
    está lista (o se reanudó); None si no se sabe (se manda como siempre)."""
    codigo_p, estado = _correr(["lpstat", "-p", cola], 10)
    codigo_a, acepta = _correr(["lpstat", "-a", cola], 10)
    parada = codigo_p == 0 and bool(re.search(r"\bdisabled\b", estado))
    no_acepta = codigo_a == 0 and bool(re.search(r"not accepting", acepta))
    if codigo_p != 0 and codigo_a != 0:
        return None
    if not parada and not no_acepta:
        return False
    if parada:
        _correr(["cupsenable", cola], 15)
    if no_acepta:
        _correr(["cupsaccept", cola], 15)
    codigo_p, estado = _correr(["lpstat", "-p", cola], 10)
    codigo_a, acepta = _correr(["lpstat", "-a", cola], 10)
    return bool((codigo_p == 0 and re.search(r"\bdisabled\b", estado))
                or (codigo_a == 0 and re.search(r"not accepting", acepta)))


def mandar(cola, archivo):
    """lp -d cola -- archivo → el número del trabajo («Epson-12») si CUPS lo aceptó (o "?" si no lo dijo); None si
    no. Aceptado NO es impreso: eso lo dice seguir()."""
    codigo, salida = _correr(["lp", "-d", cola, "--", str(archivo)], 30)
    if codigo != 0:
        return None
    m = re.search(r"request id is (\S+)", salida or "")
    return m.group(1) if m else "?"


# Lo que dice CUPS de una impresora que no responde (USB desenchufada, apagada, sin red) o sin papel
NO_RESPONDE = re.compile(r"not (?:connected|responding|available)|is offline|offline-report|unable to (?:open|locate|"
                         r"connect)|connection (?:refused|timed out)|waiting for printer to become available"
                         r"|no route to host|host is down|backend (?:failed|error|stopped)|printer-stopped"
                         r"|turned off|unplugged|no such device", re.I)
SIN_PAPEL = re.compile(r"out of paper|media-empty|media empty|paper jam|media-jam|media-needed|load paper", re.I)
ESPERA_TRABAJO, PAUSA_TRABAJO = 20, 1.5   # cuánto se mira si el trabajo sale (segundos)


def _estado_trabajo(cola, trabajo):
    """«hecho» (ya salió de la cola), «parada» (CUPS paró la impresora por un error), «no_responde», «sin_papel»,
    «en_cola» (sigue imprimiendo o esperando) o None (no se sabe)."""
    codigo, pendientes = _correr(["lpstat", "-o", cola], 10)
    if codigo != 0:
        return None
    _, impresora = _correr(["lpstat", "-l", "-p", cola], 10)
    if not re.search(rf"^{re.escape(trabajo)}\s", pendientes or "", re.M):
        # ya no está en la cola: salió (o CUPS lo descartó por un error que se ve en la impresora)
        return "no_responde" if NO_RESPONDE.search(impresora or "") else "hecho"
    if SIN_PAPEL.search(impresora or ""):
        return "sin_papel"
    if re.search(r"\bdisabled\b", impresora or ""):
        return "parada"
    if NO_RESPONDE.search(impresora or ""):
        return "no_responde"
    return "en_cola"


def seguir(cola, trabajo, espera=None, pausa=None):
    """Mira unos segundos qué pasa con el trabajo: «hecho», «en_cola» (aún imprimiendo, sin error), «no_responde»,
    «sin_papel», «parada» o None (CUPS no dice nada). Un aviso de «no responde» tiene que verse dos veces seguidas."""
    import time
    espera = ESPERA_TRABAJO if espera is None else espera
    pausa = PAUSA_TRABAJO if pausa is None else pausa
    if not trabajo or trabajo == "?":
        return None
    fin, avisos = time.monotonic() + espera, 0
    while True:
        e = _estado_trabajo(cola, trabajo)
        if e in (None, "hecho", "parada"):
            return e
        avisos = avisos + 1 if e in ("no_responde", "sin_papel") else 0
        if avisos >= 2 or time.monotonic() >= fin:
            return e
        time.sleep(pausa)


def cancelar(cola, trabajo):
    """Quita el trabajo que no salió (si no, saldría solo horas después) y deja la impresora lista para otro."""
    if trabajo and trabajo != "?":
        _correr(["cancel", trabajo], 10)
    _correr(["cupsenable", cola], 15)


def otras(cola):
    """Las otras impresoras de verdad que hay puestas (para decir «también tienes…»)."""
    return [bonito(c) for c in colas() if c != cola and not virtual(c)]


# ───────────── el complemento de HP (JC 20/11) ─────────────
# La HP LaserJet M1120n MFP del Asus (hp:/usb/HP_LaserJet_M1120n_MFP?serial=…) «imprimía» y no salía nada: hpcups
# fallaba con «Plugin version is not matching» / «m_Job initialization failed with error = 48» y los trabajos se
# quedaban en la cola. Algunas HP necesitan el complemento de HP (no libre, gratuito): HPLIP lo dice en su lista de
# modelos (models.dat, «plugin=1»: obligatorio) y apunta en hplip.state si ya está puesto. Todo se lee como la persona.
# Por qué el complemento y no foo2zjs (foo2xqx, libre y sin internet, sí lista la M1120 MFP): la cola que pone Ubuntu
# al enchufarla ya es de HPLIP (hp:/usb/…, hpcups), el complemento es el controlador de HP para ese modelo (imprime y
# escanea; foo2xqx solo imprime) y va con la versión de HPLIP del sistema; foo2zjs casi no se mantiene desde 2017 y
# cambiar de controlador obliga a rehacer la cola. foo2xqx queda como plan B sin internet (no se pone solo).
MODELOS_HP = "/usr/share/hplip/data/models/models.dat"
ESTADO_HP = "/var/lib/hp/hplip.state"
CONF_HP = "/etc/hp/hplip.conf"
URI_HP = re.compile(r"^hp(?:fax)?:/(?:usb|net|par)/([A-Za-z0-9_.+-]+)")


def _leer(ruta, tope=4_000_000):
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            return f.read(tope)
    except OSError:
        return ""


def _ini(texto, seccion):
    valores, dentro = {}, False
    for linea in texto.splitlines():
        linea = linea.strip()
        if linea.startswith("[") and linea.endswith("]"):
            if dentro:
                break
            dentro = linea[1:-1].strip().lower() == seccion
        elif dentro and "=" in linea and not linea.startswith(("#", ";")):
            k, v = linea.split("=", 1)
            valores[k.strip().lower()] = v.strip()
    return valores


# La misma HP puesta por la dirección USB de CUPS en vez de la de HPLIP (Asus 23/11: así también se sabe si le falta
# el complemento): «usb://HP/LaserJet%20M1120n%20MFP?serial=…»
URI_USB_HP = re.compile(r"^usb://(?:HP|Hewlett-Packard)/([^?/]+)", re.I)


def modelo_hp(uri):
    """«hp:/usb/HP_LaserJet_M1120n_MFP?serial=…» o «usb://HP/LaserJet%20M1120n%20MFP?…» → «hp_laserjet_m1120n_mfp» (la
    clave de models.dat); o None."""
    import urllib.parse
    m = URI_HP.match(str(uri or ""))
    if m:
        return m.group(1).lower()
    m = URI_USB_HP.match(str(uri or ""))
    if not m:
        return None
    resto = re.sub(r"[^a-z0-9]+", "_", urllib.parse.unquote(m.group(1)).lower()).strip("_")
    return f"hp_{resto}" if resto else None


def complemento_hp_puesto(estado=None, conf=None):
    """¿hplip.state dice que el complemento está puesto y es de la misma versión de HPLIP?"""
    p = _ini(_leer(ESTADO_HP) if estado is None else estado, "plugin")
    version = _ini(_leer(CONF_HP) if conf is None else conf, "hplip").get("version", "")
    return p.get("installed") == "1" and bool(version) and p.get("version") == version


def pide_complemento(modelo, modelos=None):
    """¿Ese modelo necesita el complemento de HP para imprimir? (models.dat: plugin=1)"""
    if not modelo:
        return False
    texto = _leer(MODELOS_HP) if modelos is None else modelos
    return _ini(texto, modelo.lower()).get("plugin") == "1"


def falta_complemento(cola, uri=None, modelos=None, estado=None, conf=None):
    """El nombre de la impresora HP si esa cola necesita el complemento y no está puesto; si no, None."""
    uri = uri if uri is not None else _puestas().get(cola)
    modelo = modelo_hp(uri)
    if not modelo or not pide_complemento(modelo, modelos) or complemento_hp_puesto(estado, conf):
        return None
    import urllib.parse
    nombre = bonito(urllib.parse.unquote(re.split(r"[?]", str(uri).split("/")[-1])[0]))
    return nombre if nombre.lower().startswith("hp") else f"HP {nombre}"


def trabajos(cola):
    """Los trabajos que siguen en la cola (sin salir): ["HP-12", …]."""
    codigo, salida = _correr(["lpstat", "-o", cola], 10)
    if codigo != 0:
        return []
    return [l.split()[0] for l in salida.splitlines() if l.strip() and l.split()[0].startswith(cola + "-")]


def cancelar_todos(cola):
    """Quita los trabajos atascados de esa cola (los de la persona: está en lpadmin) y la deja lista. Cuántos quitó."""
    antes = trabajos(cola)
    for t in antes:
        _correr(["cancel", t], 10)
    _correr(["cupsenable", cola], 15)
    return len(antes) - len(trabajos(cola))
