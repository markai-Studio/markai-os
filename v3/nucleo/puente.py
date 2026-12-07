# SPDX-License-Identifier: GPL-3.0-or-later
"""puente · una sola interfaz para todos los cerebros (formato OpenAI: chat + herramientas + streaming SSE).

Orden: la llave propia de la persona (si la hay, con tope de gasto) → Gemini gratis (JC 17/11: la primera; en el banco
acierta el 77 % frente al 49 % de Groq; entrena con lo que recibe) → Groq (de reserva: su cupo gratis es de 8.000 tokens
por minuto) → la IA del equipo (llama.cpp en 127.0.0.1:8090). Sin OpenRouter (JC, 01/11).
Si uno falla, se agota (429) o tarda, se pasa al siguiente sin decir nada técnico. Los fallos son tipados; el núcleo
los convierte en frases del catálogo. Las llaves se leen del llavero del sistema (Secret Service) y nunca se apuntan.
Solo biblioteca estándar: un cliente HTTP/1.1 mínimo sobre asyncio, cancelable en cualquier momento.
"""
import asyncio
import datetime
import hashlib
import json
import logging
import os
import re
import pathlib
import shutil
import ssl
import time
import urllib.parse
import urllib.request

import capacidades
import gasto

registro = logging.getLogger("markai.nucleo")
_RED = {"hasta": 0.0, "hay": True}


# modelos pequeños y rápidos: buenos para la barra; en el modo agente van detrás del grande del mismo proveedor
DEBILES = ("haiku", "mini", "nano", "lite", "20b", "flash-lite", "8b", "small")


def debil(modelo):
    """¿Modelo pequeño? Lupa 2: «gemini» lleva «mini» dentro y todo Gemini contaba como pequeño (el orden no cambiaba)."""
    nombre = str(modelo).lower().replace("gemini", "")
    return any(p in nombre for p in DEBILES)


def hay_internet():
    """¿Hay internet? Lo que dice NetworkManager, guardado 5 s. Solo «none» cuenta como sin red (con «limited» o
    sin NetworkManager se intenta igual). Asus 10/11: sin wifi se quedaba pensando hasta «me está costando»."""
    ahora = time.monotonic()
    if ahora < _RED["hasta"]:
        return _RED["hay"]
    hay = True
    if shutil.which("nmcli"):
        import subprocess
        try:
            r = subprocess.run(["nmcli", "-t", "-f", "CONNECTIVITY", "general"], capture_output=True, text=True,
                               timeout=2)
            hay = r.stdout.strip() != "none"
        except (OSError, subprocess.SubprocessError):
            pass
    _RED.update(hasta=ahora + 5, hay=hay)
    return hay


def sin_red(segundos=30):
    """Ningún sitio de internet contestó (NetworkManager decía que sí: wifi «limitado», portal, DNS roto). Durante un
    rato se da por hecho que no hay, para no buscar en un sitio tras otro (JC 19/11)."""
    _RED.update(hasta=time.monotonic() + segundos, hay=False)


# ---------- fallos tipados ----------
ESPERA_NUBE = 6.0     # segundos hasta la cabecera de la nube (Asus 10/11: con 1,5 s Groq desde Colombia se daba
                      # por perdido y pensaba la IA del equipo, lenta y torpe)
ESPERA_GEMINI = 20.0  # Gemini no manda la cabecera hasta tener el primer trozo: con un pedido de verdad de Markai,
                      # 8,3-9 s (revisión 17/11). Con 6 s se cortaba siempre, no probaba su otro modelo y a los tres
                      # «fallos» quedaba fuera 5 minutos
DESCANSO_LENTO = 60.0  # un modelo de la nube que no contestó a tiempo descansa esto (no cuenta como roto)
# Asus 19/11: Gemini gratis saturado toda la tarde: 13 «la cabecera no llegó a tiempo» (20 s cada modelo: lite y luego
# 3.6, hasta 40 s antes de Groq) y 8 «503 high demand». Los dos modelos caían a la vez: es el servicio, no un modelo.
# Con otra nube de reserva (Groq):
#  - la espera de la cabecera baja a ESPERA_GEMINI_RESERVA. Banco 17/11 con pedidos de verdad de Markai: Gemini lite
#    tarda p50 7,1-7,5 s y p95 9,9-13,8 s hasta la primera acción (la cabecera llega con el primer trozo). Con 8 s se
#    cortaría casi la mitad de los pedidos sanos (y Groq acierta menos: 49 % frente a 77 %); con 10 s se pierde poco
#    y la peor espera antes de Groq pasa de 40 s a 10 s, una sola vez por descanso;
#  - un «no llegó a tiempo» o un 5xx no prueba el otro modelo de Gemini en el mismo pedido (mismo servicio
#    saturado): todo Gemini descansa DESCANSO_SATURADA (5 min, 10, 15 como mucho si sigue igual) y los pedidos van
#    directos a Groq. Sin reserva, como antes (la del equipo es mucho más lenta que esperar a Gemini).
ESPERA_GEMINI_RESERVA = 10.0
DESCANSO_SATURADA = 300.0
DESCANSO_SATURADA_MAX = 900.0
TOPE_GEMINI = 2048    # Gemini 3 piensa antes de contestar y eso gasta del mismo tope: con 700 podía quedarse sin nada
FIRMA_COMODIN = "skip_thought_signature_validator"   # la que documenta Google para llamadas que no hizo ese modelo
ESPERA_CUOTA = 12.0   # un «espera N s» corto de la cuota por minuto se espera, no se cambia a la IA del equipo
# Asus 04/12 (registro de JC, solo con Groq): sin cupo por minuto, Groq pedía «otra vez en 24 s» y se pasaba a la IA
# del equipo, que en un procesador sin AVX2 tardó 163 s en contestar. En un equipo lento, esperar a la nube sale mucho
# más a cuenta: se espera hasta ESPERA_CUOTA_LENTO cada vez y ESPERA_CUOTA_LENTO_TOTAL en el pedido (con su aviso).
ESPERA_CUOTA_LENTO, ESPERA_CUOTA_LENTO_TOTAL = 30.0, 45.0
_RAPIDO = {}


def equipo_rapido():
    """¿La IA del equipo contesta a buen ritmo? (procesador con AVX2; ver equipo.procesador_rapido). Se mira una vez."""
    if "si" not in _RAPIDO:
        try:
            import equipo
            _RAPIDO["si"] = equipo.procesador_rapido()
        except Exception:   # noqa: BLE001 — sin saberlo, como antes
            _RAPIDO["si"] = True
    return _RAPIDO["si"]


def puede_esperar_cuota(segundos, esperas, esperado, rapido):
    """¿Se espera a que la nube recupere el cupo (en vez de pasar a la IA del equipo)?"""
    if rapido:
        return segundos <= ESPERA_CUOTA and esperas < 2
    # revisión 05/12: también un máximo de esperas (un «vuelve en 0 s» repetido no da vueltas sin fin)
    return esperas < 4 and segundos <= ESPERA_CUOTA_LENTO and esperado + segundos <= ESPERA_CUOTA_LENTO_TOTAL
# El motor del equipo duerme tras 600 s sin pedidos (v3/sistema/ia, DORMIR_S): pasado este rato sin usarlo, lo ya
# leído se recupera del disco antes de pedir, diga lo que diga /props (Asus 24/11)
DORMIR_LOCAL = 540
# Calentar de fondo otro juego de herramientas (~60 s de procesador cada uno en el Asus): solo tras este rato sin
# pedidos y con el equipo libre. Asus 25/11: con 20 s se calentaba entre dos preguntas de la misma conversación; la
# siguiente esperaba a que lo soltara y tenía que releer la conversación entera (prueba_fatiga: 2.653 → 2.120
# tokens en 11 turnos), y los 7 juegos seguidos al arrancar dejaron el equipo pesado 7 minutos.
CALMA_DE_FONDO = 300
PAUSA_FONDO = 5.0      # cada cuánto se vuelve a mirar si ya hay calma
OCUPADO = 0.30         # con más de esto del procesador ocupado en otra cosa, el equipo no está libre
PUERTO_ARRANQUE = 15  # segundos en que un motor local sin puerto abierto aún cuenta como «arrancando»
PUERTO_REINICIO = 90  # tras un reinicio con el equipo en marcha (systemd para el viejo, carga el nuevo modelo)


def _leer_stat():
    """La primera línea de /proc/stat (lo que lleva hecho el procesador entero) o None si no hay (otro sistema)."""
    try:
        with open("/proc/stat") as f:
            return f.readline()
    except OSError:
        return None


def _equipo_ocupado(muestra=1.0):
    """¿El procesador está ocupado en otra cosa (la persona trabaja, una actualización…)? Se mira un segundo. Sin
    /proc/stat no se sabe: False (no frena)."""
    def cifras():
        linea = _leer_stat()
        if not linea or not linea.startswith("cpu "):
            return None
        n = [int(x) for x in linea.split()[1:]]
        return sum(n), n[3] + (n[4] if len(n) > 4 else 0)   # total, quieto (idle + iowait)
    antes = cifras()
    if antes is None:
        return False
    time.sleep(muestra)
    despues = cifras()
    if despues is None:
        return False
    total, quieto = despues[0] - antes[0], despues[1] - antes[1]
    return total > 0 and 1 - quieto / total > OCUPADO


class FalloProveedor(Exception):
    motivo = "caido"


class SinRed(FalloProveedor):
    motivo = "sin_red"


class CuotaAgotada(FalloProveedor):
    motivo = "cuota"

    def __init__(self, reintentar_en=60.0):
        super().__init__(f"cuota agotada; otra vez en {reintentar_en:.0f} s")
        self.reintentar_en = reintentar_en


class LlaveMala(FalloProveedor):
    motivo = "llave"


class MotorArrancando(FalloProveedor):
    motivo = "arrancando"

    def __init__(self, texto="", cargando=False):
        super().__init__(texto)
        self.cargando = cargando  # True: contesta «cargando el modelo» (503); False: nadie escucha aún


class Tiempo(FalloProveedor):
    motivo = "tiempo"


class RespuestaMala(FalloProveedor):
    motivo = "mala"


def es_gemini(nombre, url):
    return nombre == "gemini" or "generativelanguage.googleapis.com" in str(url)


# Firma del pensamiento de Gemini → el modelo que la dio. Gemini 3 firma cada paso con llamadas
# (tool_calls[].extra_content.google.thought_signature) y exige que vuelva tal cual en el paso siguiente: sin ella,
# 400 «Function call is missing a thought_signature» (revisión 17/11: el paso 2 de todo pedido de varios pasos).
_FIRMAS = {}


def _firma(extra):
    return ((extra.get("google") or {}).get("thought_signature")) if isinstance(extra, dict) else None


def _apuntar_firma(extra, modelo):
    firma = _firma(extra)
    if firma:
        if len(_FIRMAS) > 500:
            _FIRMAS.clear()
        _FIRMAS[firma] = modelo


def con_firmas(mensajes, gemini, modelo=None):
    """Los mensajes como los quiere cada cerebro. Gemini: la firma de cada llamada que hizo ese mismo modelo; si la
    hizo otro (Groq, el equipo, otro modelo de Gemini), la comodín en la primera llamada de cada paso. Los demás:
    sin extra_content (no es suyo)."""
    salida = []
    for m in mensajes:
        tcs = m.get("tool_calls") if isinstance(m, dict) and m.get("role") == "assistant" else None
        if not tcs:
            salida.append(m)
            continue
        nuevas = []
        for i, tc in enumerate(tcs):
            extra = tc.get("extra_content")
            limpia = {k: v for k, v in tc.items() if k != "extra_content"}
            if gemini:
                firma = _firma(extra)
                if firma and _FIRMAS.get(firma) == modelo:
                    limpia["extra_content"] = extra
                elif i == 0:
                    limpia["extra_content"] = {"google": {"thought_signature": FIRMA_COMODIN}}
            nuevas.append(limpia)
        salida.append({**m, "tool_calls": nuevas})
    return salida


class Cortado(Exception):
    """Falló a mitad de una respuesta que ya se estaba viendo."""


def saturada(fallo):
    """¿Fallo de un servicio saturado (no llegó a tiempo, 5xx) y no de este pedido ni de la llave?"""
    return isinstance(fallo, Tiempo) or 500 <= (getattr(fallo, "codigo", 0) or 0) < 600


class NadieDisponible(Exception):
    def __init__(self, motivo):
        super().__init__(motivo)
        self.motivo = motivo  # arrancando | sin_red | cuota | lenta | nadie


# ---------- HTTP mínimo ----------
async def _abrir(url, cuerpo=None, cabeceras=None, espera=8.0, local=False):
    """Abre la petición y lee la cabecera de la respuesta. Devuelve (código, cabeceras, lector, escritor)."""
    u = urllib.parse.urlsplit(url)
    https = u.scheme == "https"
    contexto = ssl.create_default_context() if https else None
    try:
        lector, escritor = await asyncio.wait_for(asyncio.open_connection(
            u.hostname, u.port or (443 if https else 80), ssl=contexto,
            server_hostname=u.hostname if https else None, limit=2 ** 20), max(espera, 4.0))  # DNS y cifrado aparte
    except TimeoutError as e:
        raise Tiempo("sin conexión a tiempo") from e
    except ConnectionRefusedError as e:  # nadie escucha: el motor local aún no ha abierto el puerto
        raise (MotorArrancando if local else SinRed)(repr(e)) from e
    except OSError as e:  # sin red, sin DNS, certificado…
        raise SinRed(repr(e)) from e
    datos = json.dumps(cuerpo, ensure_ascii=False).encode() if cuerpo is not None else b""
    lineas = [f"{'POST' if cuerpo is not None else 'GET'} {u.path or '/'}{'?' + u.query if u.query else ''} HTTP/1.1",
              f"Host: {u.netloc}", "User-Agent: markai", "Accept: text/event-stream, application/json",
              "Connection: close"]
    if cuerpo is not None:
        lineas += ["Content-Type: application/json", f"Content-Length: {len(datos)}"]
    lineas += [f"{k}: {v}" for k, v in (cabeceras or {}).items()]
    try:
        escritor.write(("\r\n".join(lineas) + "\r\n\r\n").encode() + datos)
        await asyncio.wait_for(escritor.drain(), espera)
        primera = await asyncio.wait_for(lector.readline(), espera)
        partes = primera.decode("latin-1").split()
        if len(partes) < 2 or not partes[0].startswith("HTTP/") or not partes[1].isdigit():
            raise RespuestaMala(f"primera línea rara: {primera[:80]!r}")
        resp = {}
        while True:
            linea = await asyncio.wait_for(lector.readline(), espera)
            if linea in (b"\r\n", b"\n", b""):
                break
            clave, _, valor = linea.decode("latin-1").partition(":")
            resp[clave.strip().lower()] = valor.strip()
        return int(partes[1]), resp, lector, escritor
    except BaseException as e:
        escritor.close()
        if isinstance(e, TimeoutError):
            raise Tiempo("la cabecera no llegó a tiempo") from e
        if isinstance(e, (ConnectionError, OSError)):
            raise (MotorArrancando if local else SinRed)(repr(e)) from e
        raise


async def _lineas(lector, cabeceras, espera, primera=None):
    """Las líneas del cuerpo (con o sin «chunked»). Un corte de conexión se trata como fin.
    `primera`: lo que se espera al primer trozo (el motor del equipo puede mandar la cabecera y leer después)."""
    troceado = "chunked" in cabeceras.get("transfer-encoding", "").lower()
    resto, normal, espera = b"", espera, max(espera, primera or 0)
    while True:
        try:
            if troceado:
                tam = await asyncio.wait_for(lector.readline(), espera)
                n = int(tam.split(b";")[0].strip() or b"0", 16) if tam.strip() else 0
                dato = (await asyncio.wait_for(lector.readexactly(n + 2), espera))[:-2] if n else b""
            else:
                dato = await asyncio.wait_for(lector.read(65536), espera)
        except TimeoutError as e:
            raise Tiempo("dejó de responder") from e
        except ValueError as e:
            raise RespuestaMala("trozo mal hecho") from e
        except (asyncio.IncompleteReadError, ConnectionError, OSError):
            dato = b""
        # llama-server manda «:» (comentario SSE) cada 30 s mientras lee las instrucciones: eso no es el primer
        # trozo. Antes la espera larga se gastaba con él y a los 60 s se daba por muerto (Asus 08/11: cualquier
        # lectura de más de un minuto fallaba con «Esto me está costando…»).
        if not all(l.startswith(b":") for l in dato.splitlines() if l.strip()) or not dato.strip():
            espera = normal
        if not dato:
            break
        resto += dato
        while b"\n" in resto:
            linea, resto = resto.split(b"\n", 1)
            yield linea.decode(errors="replace").rstrip("\r")
    if resto:
        yield resto.decode(errors="replace")


# ---------- la llave de la IA del equipo (auditoría 22/11) ----------
# llama-server pide una llave (v3/sistema/ia llave): sin ella, cualquier página abierta en el navegador podía mandarle
# trabajo a 127.0.0.1:8090 y leer lo que contesta. La deja el sistema en un archivo que pueden leer el servicio y las
# personas del equipo (grupo markai-llave-ia); nunca va al registro.
LLAVE_IA = pathlib.Path(os.environ.get("MARKAI_IA_LLAVE", "/etc/markai/ia.llave"))


def llave_ia(ruta=None):
    try:
        return pathlib.Path(ruta or LLAVE_IA).read_text().strip() or None
    except (OSError, ValueError):
        return None


def _con_llave_ia(cabeceras=None):
    c = dict(cabeceras or {})
    llave = llave_ia()
    if llave:
        c["Authorization"] = f"Bearer {llave}"
    return c


# ---------- proveedores ----------
class Proveedor:
    def __init__(self, nombre, url, modelos, llave=None, local=False, entrena=False, salud=None,
                 tope_tokens_dia=None, espera_primer=None, espera_trozo=None, extra=None, tope_minimo=None):
        self.nombre, self.url, self.modelos = nombre, url.rstrip("/"), list(modelos)
        self.llave, self.local, self.entrena = llave, local, entrena  # llave: su nombre en el llavero, no la llave
        self.salud = salud or (self.url + "/models")
        self.tope_tokens_dia = tope_tokens_dia
        # La nube tiene que empezar a contestar en ESPERA_NUBE (el contrato pide el primer trozo en ≤ 2 s);
        # si no, se pasa al siguiente sin decir nada.
        # El equipo: en un portátil de 2 núcleos la primera lectura de las instrucciones pasa del minuto (Asus, 06/11).
        # Con los latidos «:» de llama-server se sabe que sigue vivo: se le deja leer hasta 10 min (en la máquina de
        # pruebas con un solo hilo, 2.581 tokens tardaron 177 s; el tope del pedido sigue mandando).
        self.gemini = es_gemini(nombre, url)
        self.espera_primer = espera_primer or (600.0 if local else ESPERA_GEMINI if self.gemini else ESPERA_NUBE)
        # con otra nube detrás (Groq), Gemini espera menos su cabecera: el puente pone hay_reserva en cada pedido
        self.espera_reserva = min(self.espera_primer, ESPERA_GEMINI_RESERVA) if self.gemini else None
        self.hay_reserva = False
        self.racha = 0   # veces seguidas que la nube estaba saturada (el descanso crece con ella)
        self.tope_minimo = tope_minimo or (TOPE_GEMINI if self.gemini else 0)
        self.espera_trozo = espera_trozo or (45.0 if local else 15.0)  # más que el «:» de llama-server (30 s)
        self.extra = extra or {}
        self.estado = "desconocido"  # listo | arrancando | sin_red | sin_llave | caido
        self.fallos = 0
        self.fuera_hasta = 0.0
        self.modelo_fuera = {}
        # el motor del equipo (paso 6): qué juego de herramientas tiene leído ahora y cuáles están guardados en disco
        self.huella, self.guardadas, self.cargado = None, set(), ()   # (): aún no se preguntó qué modelo tiene
        self.ranura_viva = None   # el guardar/recuperar del disco que sigue en marcha (no se corta a medias)
        self.tocado = time.monotonic()   # la última vez que se le pidió algo (para saber si ya se durmió)

    def __repr__(self):
        return f"Proveedor({self.nombre})"

    def cabeceras(self, llave):
        """Las de la llave para mirar su salud (Claude por su puerta propia usa otras: claude.py)."""
        return {"Authorization": f"Bearer {llave}"} if llave else {}

    def modelos_para(self, fuerte=False, mensajes=None, cuenta=None):
        """Qué modelos probar, en orden. En el modo agente, primero el grande (claude.py decide los de Claude)."""
        modelos = list(self.modelos)
        # modo agente (JC 14/11: «con mi Claude debería ser muy capaz»): primero el modelo grande. Gemini gratis, siempre
        # (lupa 2, JC 30/11): la barra empezaba por flash-lite, el más flojo; ahora gemini-3.6-flash primero y el lite
        # detrás, para cuando el grande se queda sin cupo del día (429, cada modelo tiene el suyo) o da un 4xx. Un
        # servicio saturado (5xx, no llega a tiempo) sigue yendo a Groq sin probar el otro (ver ESPERA_GEMINI_RESERVA)
        if fuerte or self.gemini:
            modelos.sort(key=debil)
        return modelos

    async def chat(self, modelo, mensajes, herramientas, llave=None, tope=700):
        """Eventos: ("texto", trozo) · ("llamada", {id, nombre, args}) · ("uso", entra, sale) · ("fin", motivo)."""
        if llave is None and self.local:
            llave = llave_ia()
        mensajes = con_firmas(mensajes, self.gemini, modelo)
        if self.local:
            mensajes = para_el_equipo(mensajes)
        cuerpo = {"model": modelo, "messages": mensajes, "stream": True, "temperature": 0.3, "max_tokens": tope,
                  "stream_options": {"include_usage": True}, **self.extra}
        if herramientas:
            cuerpo["tools"] = herramientas
        if self.local:
            cuerpo["cache_prompt"] = True
            cuerpo["chat_template_kwargs"] = {"enable_thinking": False}  # sin «pensar en voz baja»: tokens que no se ven
        cabeceras = {"Authorization": f"Bearer {llave}"} if llave else {}
        # Claude: su cabecera propia también, por si la otra no vale (por el host exacto: revisión 24/11)
        if llave and (urllib.parse.urlsplit(self.url).hostname or "").lower() == "api.anthropic.com":
            cabeceras.update({"x-api-key": llave, "anthropic-version": "2023-06-01"})
        espera = self.espera_reserva if self.hay_reserva and self.espera_reserva else self.espera_primer
        codigo, cab, lector, escritor = await _abrir(self.url + "/chat/completions", cuerpo, cabeceras,
                                                    espera, self.local)
        try:
            if codigo == 429:
                raise CuotaAgotada(espera_de_cuota(cab, await _cuerpo_de_error(lector)))
            if codigo in (401, 403):
                raise LlaveMala(f"código {codigo}")
            if codigo == 503 and self.local:
                raise MotorArrancando("cargando el modelo", cargando=True)
            if codigo != 200:  # lo que dijo el proveedor, al registro (sin la llave): «tool_use_failed», modelo…
                dijo = await _cuerpo_de_error(lector)
                rescate, pista = rescatar_llamada(dijo, herramientas) if codigo == 400 else (None, None)
                if rescate:
                    # Asus 17/11: Groq rechazaba «ficha_dato» (una ACCIÓN de secretaria) como si fuera una herramienta
                    # y la ficha no se guardaba. La llamada se arregla aquí y sigue el camino de siempre (los frenos
                    # la miran igual que a cualquier otra).
                    registro.info("llamada rescatada: %s → %s", pista, rescate["nombre"])
                    yield ("llamada", rescate)
                    yield ("fin", "tool_calls")
                    return
                fallo = FalloProveedor(f"código {codigo}: {' '.join(dijo.split())[:300]}")
                fallo.codigo = codigo
                fallo.pista = pista
                raise fallo
            llamadas, fin, ultima, dicho = {}, None, None, False
            if "application/json" in cab.get("content-type", ""):  # sin streaming: todo de una vez
                cuerpo = "".join([l async for l in _lineas(lector, cab, self.espera_trozo)])
                lineas = ["data: " + cuerpo.replace("\n", " "), "data: [DONE]"]
            else:
                lineas = _lineas(lector, cab, self.espera_trozo, self.espera_primer if self.local else None)
            async for linea in _iterar(lineas):
                if not linea.startswith("data:"):
                    continue
                dato = linea[5:].strip()
                if dato == "[DONE]":
                    fin = fin or "stop"
                    break
                try:
                    j = json.loads(dato)
                except ValueError as e:
                    raise RespuestaMala("no es JSON") from e
                if not isinstance(j, dict):
                    raise RespuestaMala("no es un objeto")
                if j.get("error"):
                    # Asus 19/11: Groq manda «tool_use_failed» DENTRO del stream (código 200), no como 400: el rescate
                    # no se miraba y contaba como proveedor roto. Ahora, igual que un 400
                    error = j["error"] if isinstance(j["error"], dict) else {"message": str(j["error"])}
                    rescate, pista = rescatar_llamada(json.dumps({"error": error}), herramientas)
                    if rescate:
                        registro.info("llamada rescatada: %s → %s", pista, rescate["nombre"])
                        yield ("llamada", rescate)
                        yield ("fin", "tool_calls")
                        return
                    fallo = FalloProveedor(str(error)[:200])
                    if es_de_herramienta(error):
                        fallo.codigo, fallo.pista = 400, pista   # culpa de este pedido, no del proveedor
                    raise fallo
                if j.get("usage"):
                    yield ("uso", j["usage"].get("prompt_tokens", 0), j["usage"].get("completion_tokens", 0))
                for opcion in j.get("choices") or []:
                    d = opcion.get("delta") or opcion.get("message") or {}
                    if d.get("content"):
                        dicho = True
                        yield ("texto", d["content"])
                    for tc in d.get("tool_calls") or []:
                        f = tc.get("function") or {}
                        clave = tc.get("index")
                        if clave is None:  # Gemini a veces no numera: cada nombre nuevo es otra llamada
                            clave = len(llamadas) if f.get("name") else ultima
                        ultima = clave
                        llamada = llamadas.setdefault(clave, {"id": "", "nombre": "", "args": ""})
                        llamada["id"] = tc.get("id") or llamada["id"] or f"l{clave}"
                        llamada["nombre"] = f.get("name") or llamada["nombre"]
                        llamada["args"] += f.get("arguments") or ""
                        if isinstance(tc.get("extra_content"), dict):   # la firma de Gemini: vuelve en el paso 2
                            llamada["extra"] = {**llamada.get("extra", {}), **tc["extra_content"]}
                            _apuntar_firma(tc["extra_content"], modelo)
                    if opcion.get("finish_reason"):
                        fin = opcion["finish_reason"]
            if fin is None:
                raise RespuestaMala("se cortó sin terminar")
            if fin == "length" and tope > 1:   # (calentar pide 1 token a propósito)
                # Gemini 3 piensa con el mismo tope: si se lo come, no queda nada que decir (revisión 17/11)
                registro.warning("%s/%s se quedó sin tokens (finish_reason=length, tope %s)", self.nombre, modelo, tope)
                if not dicho and not llamadas:
                    fallo = RespuestaMala("sin tokens para contestar (finish_reason=length)")
                    fallo.otro_modelo = True
                    raise fallo
            for clave in sorted(llamadas, key=str):
                yield ("llamada", llamadas[clave])
            yield ("fin", fin)
        finally:
            escritor.close()


def _duracion(texto):
    """«7m12.5s», «1h2m3s», «850ms» → segundos (o None)."""
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m(?!s))?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?",
                     texto or "")
    if not m or not any(m.groups()):
        return None
    h, mi, s, ms = (float(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000


def espera_de_cuota(cabeceras, cuerpo="", ahora=None):
    """Segundos hasta poder volver a pedir, tras un 429. Groq lo dice en Retry-After y en el texto («try again in
    7m12.5s», también con su cupo del día, TPD); Gemini, en el cuerpo («retryDelay»: «36s») y, si es su cupo del día
    (quotaId «…PerDay…»), hasta la medianoche del Pacífico, cuando Google lo renueva. Sin dato, 60 s.
    Revisión 17/11: «per day» del texto de Groq dejaba a Groq fuera hasta la medianoche del Pacífico."""
    if re.search(r'"quotaId"\s*:\s*"[^"]*PerDay', cuerpo or ""):
        ahora = ahora or datetime.datetime.now(datetime.timezone.utc)
        pacifico = ahora - datetime.timedelta(hours=8)   # sin zona exacta: una hora de más en verano, nunca de menos
        manana = (pacifico + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return max(60.0, (manana - pacifico).total_seconds() + 60)
    try:
        return float(cabeceras.get("retry-after"))
    except (TypeError, ValueError):
        pass
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', cuerpo or "")
    if m:
        return float(m.group(1))
    m = re.search(r"try again in ((?:\d+(?:\.\d+)?(?:ms|h|m|s))+)", cuerpo or "", re.IGNORECASE)
    duracion = _duracion(m.group(1)) if m else None
    return duracion if duracion is not None else 60.0


async def _cuerpo_de_error(lector, tope=65536):
    trozos, total = [], 0
    try:
        while total < tope:
            dato = await asyncio.wait_for(lector.read(tope - total), 3)
            if not dato:
                break
            trozos.append(dato)
            total += len(dato)
    except Exception:
        pass
    return b"".join(trozos).decode("utf-8", errors="replace")


def _acciones_de(herramientas):
    """{acción: [herramientas que la tienen]} y el conjunto de herramientas de la lista que se mandó."""
    acciones, nombres = {}, set()
    for d in herramientas or []:
        f = (d or {}).get("function") or {}
        nombre = f.get("name")
        if not nombre:
            continue
        nombres.add(nombre)
        enum = (((f.get("parameters") or {}).get("properties") or {}).get("accion") or {}).get("enum") or []
        for a in enum:
            acciones.setdefault(a, []).append(nombre)
    return acciones, nombres


def _generada(texto):
    """(nombre, args) de lo que el modelo intentó llamar (failed_generation de Groq, en sus varias formas)."""
    texto = str(texto or "").strip()
    try:
        j = json.loads(texto)
    except ValueError:
        j = None
    if isinstance(j, list) and j:
        j = j[0]
    if isinstance(j, dict):
        j = j.get("function") if isinstance(j.get("function"), dict) else j
        nombre = j.get("name") or j.get("tool") or ""
        args = j.get("arguments", j.get("parameters", {}))
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {}
        return str(nombre), args if isinstance(args, dict) else {}
    m = re.search(r"<function=([\w.-]+)>?\s*(\{.*\})?", texto, re.S) or \
        re.search(r'"name"\s*:\s*"([\w.-]+)".*?"(?:arguments|parameters)"\s*:\s*(\{.*\})', texto, re.S)
    if not m:
        return "", {}
    try:
        args = json.loads(m.group(2) or "{}")
    except ValueError:
        args = {}
    return m.group(1), args if isinstance(args, dict) else {}


def _error_de(dijo):
    """El objeto «error» de lo que contestó el proveedor: JSON tal cual, en una lista (Gemini) o con los tamaños del
    «chunked» alrededor («c8 [{…}] 0», como sale de _cuerpo_de_error). {} si no hay."""
    texto = str(dijo or "")
    candidatos = [texto]
    for a, b in (("{", "}"), ("[", "]")):
        i, j = texto.find(a), texto.rfind(b)
        if 0 <= i < j:
            candidatos.append(texto[i:j + 1])
    for c in candidatos:
        try:
            j = json.loads(c)
        except ValueError:
            continue
        if isinstance(j, list) and j:
            j = j[0]
        if isinstance(j, dict):
            error = j.get("error", {})
            return error if isinstance(error, dict) else {"message": str(error)}
    return {}


def es_de_herramienta(error):
    """¿El proveedor rechazó la llamada a una herramienta («tool_use_failed», «Tool call validation failed»)?"""
    return isinstance(error, dict) and "tool" in f"{error.get('code', '')} {error.get('message', '')}".lower()


def para_el_equipo(mensajes):
    """Qwen en llama.cpp solo acepta UN mensaje de sistema y al principio («System message must be at the
    beginning»): con la ficha, el modo agente o la pista de un reintento, la IA del equipo fallaba siempre con un
    500 justo cuando hacía falta de reserva (Asus 19/11). El primero se queda (lo fijo que se guarda en su memoria);
    los demás pasan a una nota de la persona, en su sitio."""
    salida = []
    for i, m in enumerate(mensajes):
        if i and isinstance(m, dict) and m.get("role") == "system":
            m = {"role": "user", "content": f"(Nota del sistema: {m.get('content') or ''})"}
        salida.append(m)
    return salida


def rescatar_llamada(dijo, herramientas):
    """Un 400 «tool_use_failed» porque el modelo llamó a una ACCIÓN como si fuera herramienta («ficha_dato» en vez de
    secretaria con accion=ficha_dato). Devuelve (llamada arreglada o None, pista para reintentar o None)."""
    error = _error_de(dijo)
    if not es_de_herramienta(error):
        return None, None
    de_las_enviadas, enviadas = _acciones_de(herramientas)
    if not enviadas:
        return None, None
    # Paso 6 (17/11): a la nube solo van las vistas que eligió el enrutador. Una herramienta que existe pero no se
    # mandó (Groq la rechaza con este 400) se rescata igual: el núcleo la entiende por el registro y pasan los frenos.
    # La dueña de una acción se busca primero entre las enviadas y, si no está, entre todas.
    de_todas, nombres = _acciones_de(capacidades.definiciones("nube"))
    nombres |= enviadas | capacidades.nombres()
    acciones = {a: de_las_enviadas.get(a) or de_todas.get(a, []) for a in {*de_las_enviadas, *de_todas}}
    nombre, args = _generada(error.get("failed_generation"))
    m = re.search(r"tool '([\w.-]+)'", str(error.get("message", "")))
    dicho = nombre or (m.group(1) if m else "")
    if nombre and nombre in nombres:
        return {"id": "rescate", "nombre": nombre, "args": json.dumps(args, ensure_ascii=False)}, nombre
    # Asus 19/11: «communicar» (una letra de más) → comunicar. Solo si hay UNA casi igual (las dos primeras letras
    # iguales: «pagar» no es «apagar»); lo rescatado pasa por los frenos como cualquier otra llamada
    casi = capacidades.parecida(capacidades.simple(nombre), sorted(nombres)) if nombre else None
    if casi:
        return {"id": "rescate", "nombre": casi, "args": json.dumps(args, ensure_ascii=False)}, nombre
    # «secretaria.ficha_dato» / «secretaria_ficha_dato» (paso 4, 17/11): la herramienta y su acción pegadas
    m = re.match(r"^([a-z]+)[._/:]+(\w+)$", nombre or "")
    if m and m.group(1) in nombres and (m.group(1) in acciones.get(m.group(2), ())
                                        or capacidades.par(m.group(1), m.group(2))):
        return {"id": "rescate", "nombre": m.group(1),
                "args": json.dumps({**args, "accion": m.group(2)}, ensure_ascii=False)}, nombre
    # Revisión 17/11: solo si la acción es de UNA herramienta («apagar», «abrir», «leer»… son de varias: no se adivina)
    if nombre and len(acciones.get(nombre, ())) == 1:
        return {"id": "rescate", "nombre": acciones[nombre][0],
                "args": json.dumps({**args, "accion": nombre}, ensure_ascii=False)}, nombre
    if not dicho:
        return None, None
    duenas = acciones.get(dicho, [])
    if len(duenas) == 1:
        sobre = f". «{dicho}» es una acción de «{duenas[0]}»: llama a «{duenas[0]}» con accion=«{dicho}»."
    elif duenas:
        sobre = (f". «{dicho}» es una acción de varias: {', '.join(f'«{d}»' for d in duenas)}. Elige la que va con lo "
                 f"que pide y llámala con accion=«{dicho}».")
    else:
        sobre = "."
    pista = f"Ojo: «{dicho}» no es una herramienta. Tus herramientas son: {', '.join(sorted(enviadas))}{sobre}"
    return None, pista


async def _iterar(lineas):
    if isinstance(lineas, list):
        for linea in lineas:
            yield linea
    else:
        async for linea in lineas:
            yield linea


def _modelo_cargado(url):
    """El modelo que tiene cargado el motor del equipo ahora: el archivo (/props de llama-server, model_path) o, si
    no lo dice, los nombres de /v1/models. None si no contesta."""
    base = url.rsplit("/v1", 1)[0]
    try:
        with urllib.request.urlopen(urllib.request.Request(base + "/props", headers=_con_llave_ia()), timeout=5) as r:
            ruta = json.loads(r.read(200_000)).get("model_path")
            if ruta:
                return str(ruta)
    except (OSError, ValueError, AttributeError):
        pass
    try:
        with urllib.request.urlopen(urllib.request.Request(url + "/models", headers=_con_llave_ia()), timeout=5) as r:
            return ",".join(str(m.get("id")) for m in json.loads(r.read(200_000)).get("data", []))
    except (OSError, ValueError, AttributeError):
        return None


def _dormido(url):
    """¿Soltó el modelo tras un rato sin pedidos? (llama-server --sleep-idle-seconds; /props lo dice sin despertarlo).
    Al volver no recuerda nada de lo leído. False si no contesta o no lo dice (otro motor)."""
    base = url.rsplit("/v1", 1)[0]
    try:
        with urllib.request.urlopen(urllib.request.Request(base + "/props", headers=_con_llave_ia()), timeout=5) as r:
            return json.loads(r.read(200_000)).get("is_sleeping") is True
    except (OSError, ValueError, AttributeError):
        return False


def _archivo_ranura(modelo, huella):
    """markai-<modelo>-<huella>.bin: con el nombre del modelo a la vista (v3/sistema/ia borra los viejos markai-*)."""
    nombre = re.sub(r"\.gguf$", "", pathlib.PurePosixPath(str(modelo or "").split(",")[0]).name, flags=re.I)
    nombre = re.sub(r"[^A-Za-z0-9._-]+", "_", nombre)[:48] or "modelo"
    return f"markai-{nombre}-{huella}.bin"


def _huella(mensajes, herramientas, modelo):
    """Lo que identifica lo ya leído por el motor del equipo: las instrucciones, las herramientas y el modelo."""
    return hashlib.sha256(json.dumps([mensajes[:1], herramientas, modelo], sort_keys=True,
                                     ensure_ascii=False).encode()).hexdigest()[:16]


def _ranura(url, accion, archivo):
    """Guarda o recupera la memoria del motor del equipo (llama-server /slots/0?action=save|restore). True si fue
    bien; sin ruta de guardado, otro motor o cualquier fallo: False (y se lee como siempre)."""
    base = url.rsplit("/v1", 1)[0]
    pedido = urllib.request.Request(f"{base}/slots/0?action={accion}", json.dumps({"filename": archivo}).encode(),
                                    _con_llave_ia({"Content-Type": "application/json"}))
    try:
        # al despertar (--sleep-idle-seconds) primero vuelve a cargar el modelo: se le da más rato
        with urllib.request.urlopen(pedido, timeout=180) as r:
            return 200 <= r.status < 300
    except (OSError, ValueError):
        return False


async def _ranura_entera(prov, accion, archivo):
    """_ranura sin dejar trabajo suelto (revisión 24/11). Un hilo no se puede cancelar: si un pedido de la persona
    corta el calentar de fondo a mitad de un «restore», el motor (-np 1) lo acaba igual y podía pisar lo que el pedido
    ya había cargado (y prov.huella decía otro juego). Ahora: antes de pedir otro guardar/recuperar se espera a que
    acabe el que quedó en marcha; y si cortan este, sigue hasta acabar (blindado) y el siguiente lo espera."""
    antes = getattr(prov, "ranura_viva", None)
    if antes is not None and not antes.done():
        try:
            await asyncio.shield(antes)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
    tarea = asyncio.ensure_future(asyncio.to_thread(_ranura, prov.url, accion, archivo))
    prov.ranura_viva = tarea
    return await asyncio.shield(tarea)


PENDIENTES = (pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "markai"
              / "llaves-pendientes.json")


SECRETOS = "org.freedesktop.secrets"
POR_DEFECTO_LLAVERO = "/org/freedesktop/secrets/aliases/default"


async def _busctl(*argv, espera=5):
    """busctl --user ... → (código, salida). (1, "") si no está o no contesta a tiempo."""
    if not shutil.which("busctl"):
        return 1, ""
    try:
        proceso = await asyncio.create_subprocess_exec(
            "busctl", "--user", *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            salida, _ = await asyncio.wait_for(proceso.communicate(), espera)
        except (TimeoutError, asyncio.TimeoutError):
            proceso.kill()
            return 1, ""
        return proceso.returncode, salida.decode(errors="replace").strip()
    except OSError:
        return 1, ""


async def estado_llavero():
    """«abierto», «cerrado» (la cartera existe y está bloqueada) o «no_hay» (sin Secret Service, sin cartera o sin
    contestar aún: al entrar, la cartera tarda un poco en estar). Solo mira: nunca saca ninguna ventana."""
    codigo, salida = await _busctl("get-property", SECRETOS, POR_DEFECTO_LLAVERO, "org.freedesktop.Secret.Collection",
                                   "Locked")
    if codigo != 0:
        return "no_hay"
    return {"b false": "abierto", "b true": "cerrado"}.get(salida, "no_hay")


async def llavero_abierto():
    """¿Está abierto el llavero por defecto (Secret Service, propiedad Locked)? Si está cerrado o no hay, no se le
    pregunta nada: abrirlo sacaría una ventana pidiendo contraseña."""
    return await estado_llavero() == "abierto"


async def esperar_llavero(espera=30.0, cada=2.0, estado=None):
    """Asus 30/11: al entrar, la cartera se abre sola (pam_kwallet5) un momento DESPUÉS de que arranca el núcleo. Se
    mira unas veces antes de dar el llavero por cerrado. → el estado al final («abierto» en cuanto lo esté)."""
    estado = estado or estado_llavero
    fin = time.monotonic() + espera
    while True:
        ahora = await estado()
        if ahora == "abierto" or time.monotonic() >= fin:
            return ahora
        await asyncio.sleep(cada)


def sal_de_la_entrada():
    """La «sal» con la que pam_kwallet5 abre la cartera con la contraseña de entrar (~/.local/share/kwalletd)."""
    return pathlib.Path(os.environ.get("XDG_DATA_HOME", pathlib.Path.home() / ".local" / "share")) \
        / "kwalletd" / "kdewallet.salt"


ESPERA_SILENCIOSA = 4.0   # s: el intento de abrirlo sin preguntar (en el Asus se abre al instante)


async def abrir_llavero(espera=120.0, cada=1.0, busctl=None, estado=None, silencioso=False):
    """La persona dijo que sí: se le pide al llavero que se abra (Secret Service, Unlock). El sistema saca SU ventana
    pidiendo la contraseña (Markai nunca la ve). → True si quedó abierto antes de `espera` s.
    Asus 01/12 (silencioso): con contraseña al entrar, pam_kwallet5 ya le dio a la cartera lo que necesita, pero la
    colección dice «Locked» hasta que alguien la pide; al pedirla se abre al instante, sin ventana. Se prueba eso
    mismo sin preguntar (solo si está la sal de la entrada: lo decide quien llama) y con poco tiempo; si no se abrió,
    se retira la petición (Prompt.Dismiss) para que ninguna ventana de contraseña se quede a la vista sin contexto."""
    busctl = busctl or _busctl
    estado = estado or estado_llavero
    if await estado() == "abierto":
        return True
    # el nombre de verdad de la cartera (algunas no aceptan el alias); si no lo dice, el alias
    codigo, salida = await busctl("--json=short", "call", SECRETOS, "/org/freedesktop/secrets",
                                  "org.freedesktop.Secret.Service", "ReadAlias", "s", "default")
    cartera = POR_DEFECTO_LLAVERO
    try:
        dato = json.loads(salida)["data"][0] if codigo == 0 else ""
        if isinstance(dato, str) and dato.startswith("/org/freedesktop/secrets/") and dato != "/":
            cartera = dato
    except (ValueError, KeyError, IndexError, TypeError):
        pass
    codigo, salida = await busctl("--json=short", "call", SECRETOS, "/org/freedesktop/secrets",
                                  "org.freedesktop.Secret.Service", "Unlock", "ao", "1", cartera)
    if codigo != 0:
        return False
    try:
        aviso = json.loads(salida)["data"][1]
    except (ValueError, KeyError, IndexError, TypeError):
        aviso = "/"
    hay_aviso = isinstance(aviso, str) and aviso.startswith("/org/freedesktop/secrets/") and aviso != "/"
    if hay_aviso:
        # la ventana del sistema: se enseña y se espera a que la persona escriba su contraseña (o la cierre). Con la
        # contraseña de entrar ya dada (pam_kwallet5), kwalletd la abre aquí mismo sin sacar nada
        await busctl("call", SECRETOS, aviso, "org.freedesktop.Secret.Prompt", "Prompt", "s", "", espera=10)
    fin = time.monotonic() + espera
    while time.monotonic() < fin:
        ahora = await estado()
        if ahora == "abierto":
            return True
        await asyncio.sleep(cada)
    if silencioso and hay_aviso:   # no se abrió solo: que no quede una ventana de contraseña sin que nadie la pidiera
        await busctl("call", SECRETOS, aviso, "org.freedesktop.Secret.Prompt", "Dismiss", espera=3)
    return False


def llave_pendiente(nombre, archivo=None):
    """La llave que dejó el instalador (~/.config/markai/llaves-pendientes.json, solo de esta persona: 0600),
    mientras markai-llavero no la ha pasado al llavero."""
    archivo = pathlib.Path(archivo or PENDIENTES)
    try:
        info = archivo.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            registro.warning("llaves pendientes con permisos abiertos: no se usan")
            return None
        for l in json.loads(archivo.read_text()).get("llaves", []):
            if l.get("proveedor") == nombre and isinstance(l.get("llave"), str) and l["llave"].strip():
                return l["llave"].strip()
    except (OSError, ValueError, AttributeError):
        pass
    return None


# Sin llavero abierto (entrada automática, sin contraseña: KDE sacaría su asistente de «crear cartera» con GPG,
# visto en el Asus el 07/11), la llave va aquí: archivo solo de la persona (carpeta 0700, archivo 0600), como guardan
# sus claves gh o las herramientas de la nube. Con contraseña al entrar, el llavero se abre solo y se usa el llavero.
PROPIAS = pathlib.Path(os.environ.get("XDG_DATA_HOME", pathlib.Path.home() / ".local" / "share")) / "markai" / "llaves.json"


def llave_propia(nombre, archivo=None):
    return llave_pendiente(nombre, archivo or PROPIAS)


def guardar_propia(nombre, llave, archivo=None):
    """Escribe (o cambia) la llave en el archivo propio, sin dejarlo nunca abierto a otros. → True si se lee igual."""
    archivo = pathlib.Path(archivo or PROPIAS)
    archivo.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(archivo.parent, 0o700)
    try:
        llaves = [l for l in json.loads(archivo.read_text()).get("llaves", []) if l.get("proveedor") != nombre]
    except (OSError, ValueError, AttributeError):
        llaves = []
    llaves.append({"proveedor": nombre, "llave": llave})
    nuevo = archivo.with_suffix(".nuevo")
    fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"llaves": llaves}, f)
    os.replace(nuevo, archivo)
    return llave_propia(nombre, archivo) == llave


# Revisión 22/11 (M3): los proveedores cuyas llaves están en el llavero (solo nombres; lo apuntan markai-llavero y
# conectar al guardarlas allí). Si el llavero no está abierto y no hay otra copia, la llave «falta» sin que la persona
# sepa por qué: se apunta en LLAVERO_CERRADO y el núcleo se lo dice una vez (nucleo._avisar_llavero_cerrado)
EN_LLAVERO = PROPIAS.with_name("llaves-en-llavero.json")
LLAVERO_CERRADO = set()


def en_llavero(marca=None):
    try:
        nombres = json.loads(pathlib.Path(marca or EN_LLAVERO).read_text()).get("proveedores", [])
        return {n for n in nombres if isinstance(n, str)}
    except (OSError, ValueError, AttributeError):
        return set()


def apuntar_en_llavero(nombre, marca=None):
    """Apunta (sin la llave) que la llave de `nombre` está en el llavero. Archivo 0600 en una carpeta 0700."""
    marca = pathlib.Path(marca or EN_LLAVERO)
    nombres = en_llavero(marca) | {nombre}
    try:
        marca.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(marca.parent, 0o700)
        nuevo = marca.with_suffix(".nuevo")
        fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"proveedores": sorted(nombres)}, f)
        os.replace(nuevo, marca)
    except OSError:
        pass


async def llave_del_llavero(nombre, abierto=llavero_abierto, archivo=None, propias=None, marca=None):
    """La llave guardada en el llavero (secret-tool) si está abierto; si no, la del archivo propio o la que espera
    del instalador. Nunca va al registro y nunca hace saltar la ventana de desbloqueo."""
    reserva = lambda: llave_propia(nombre, propias) or llave_pendiente(nombre, archivo)  # noqa: E731
    if not shutil.which("secret-tool") or not await abierto():
        llave = reserva()
        if not llave and nombre in en_llavero(marca):   # está en el llavero, y hoy no se abrió: avisar (M3)
            LLAVERO_CERRADO.add(nombre)
        return llave
    try:
        proceso = await asyncio.create_subprocess_exec(
            "secret-tool", "lookup", "servicio", "markai", "proveedor", nombre,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        salida, _ = await asyncio.wait_for(proceso.communicate(), 5)
        llave = salida.decode().strip()
        if llave:
            LLAVERO_CERRADO.discard(nombre)   # ya se abrió: nada que avisar
        return llave or reserva()
    except (OSError, TimeoutError):
        return reserva()


CONFIG = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "markai" / "proveedores.json"
# Los modelos gratis cambian a menudo: la lista se puede cambiar en CONFIG sin sacar otra ISO.
POR_DEFECTO = [
    # JC 17/11: Gemini gratis, la primera (lupa 2, 30/11: de sus modelos, el grande primero; ver modelos_para).
    # En el banco de frases, gemini-3.5-flash-lite acierta el 77 % y gpt-oss-120b
    # de Groq el 49 %; y el cupo gratis de Groq es de 8.000 tokens por minuto. El de Gemini es sobre todo por día
    # (unos cientos de pedidos): cuando se acaba (429), sigue Groq sin decir nada y Gemini vuelve cuando se renueva.
    {"nombre": "gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai", "llave": "gemini",
     # 2.5 ya no se abre a cuentas nuevas y gemini-2.5-flash se retira el 01/12/2026 (aistudio.google.com, 06/11)
     "modelos": ["gemini-3.5-flash-lite", "gemini-3.6-flash"], "entrena": True,
     # revisión 17/11: pensar gasta del mismo tope (con «high», 120 tokens se iban en pensar y no decía nada); con
     # «low» no piensa en lo de Markai (medido: 0 tokens de pensar). «none» da 400 en Gemini 3.
     "extra": {"reasoning_effort": "low"}},
    {"nombre": "groq", "url": "https://api.groq.com/openai/v1", "llave": "groq",
     # Asus 14/11 («la IA es muy bruta»): primero el grande (120b), mucho más listo y gratis igual; el pequeño, de
     # reserva cuando el grande se queda sin cupo
     "modelos": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"], "extra": {"reasoning_effort": "low"}},
    {"nombre": "local", "url": "http://127.0.0.1:8090/v1", "modelos": ["local"], "local": True,
     "salud": "http://127.0.0.1:8090/health"},
]


def mezclar(instalada, de_serie=None):
    """La lista que dejó el instalador manda en el orden; lo que traiga de nuevo la de serie (otro proveedor u otro
    modelo) se añade, para que una actualización pueda sumar modelos sin pisar lo que eligió la persona."""
    de_serie = [dict(p) for p in (POR_DEFECTO if de_serie is None else de_serie)]
    lista, nombres = [], set()
    for p in instalada:
        if not isinstance(p, dict) or not p.get("nombre") or p["nombre"] in nombres:
            continue
        p = dict(p)
        serie = next((d for d in de_serie if d["nombre"] == p["nombre"]), None)
        if serie:
            p = {**serie, **p}
            p["modelos"] = list(p.get("modelos") or []) + [m for m in serie.get("modelos", [])
                                                           if m not in (p.get("modelos") or [])]
        lista.append(p)
        nombres.add(p["nombre"])
    for d in de_serie:
        if d["nombre"] not in nombres:  # lo nuevo de serie, antes de la IA del equipo
            sitio = next((i for i, p in enumerate(lista) if p.get("local")), len(lista))
            lista.insert(sitio if not d.get("local") else len(lista), d)
    return lista


def cargar_proveedores(ruta=CONFIG):
    """Lista de la persona (CONFIG) mezclada con la de serie. Una «propia» (su llave de pago) va siempre la primera."""
    try:
        instalada = json.loads(pathlib.Path(ruta).read_text())
        lista = mezclar(instalada if isinstance(instalada, list) else [])
    except (OSError, ValueError):
        lista = [dict(p) for p in POR_DEFECTO]
    # La de pago de la persona, siempre la primera; luego las gratis en el orden de serie (JC 17/11: Gemini antes que
    # Groq, también en las listas que dejó un instalador de antes); el motor del equipo, siempre el último
    serie = [d["nombre"] for d in POR_DEFECTO]
    lista = sorted(lista, key=lambda p: (p.get("nombre") != "propia", bool(p.get("local")),
                                         serie.index(p["nombre"]) if p.get("nombre") in serie else len(serie)))
    validos = set(Proveedor.__init__.__code__.co_varnames)
    lista = [{k: v for k, v in p.items() if k in validos} for p in lista if p.get("url")]
    if tope_del_mes() is None:  # sin tope en euros, un tope de tokens al día para la llave de pago
        for p in lista:
            if p.get("nombre") == "propia":
                p.setdefault("tope_tokens_dia", 200_000)
    import claude   # aquí: claude.py importa el puente
    return [(claude.ProveedorClaude if claude.es_anthropic(p.get("url")) else Proveedor)(**p) for p in lista]


# ---------- tope de gasto al mes (solo la llave de pago de la persona) ----------
CUENTA = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "markai" / "cuenta.json"
# Los precios (US$ por millón de tokens, con la caché) viven en gasto.py: una sola tabla, fácil de cambiar.
PRECIOS = gasto.PRECIOS
PRECIO_DESCONOCIDO = gasto.PRECIO_DESCONOCIDO
precio = gasto.precio


def tope_del_mes(cuenta=None):
    """Dólares al mes que puso la persona para su llave de pago (cuenta.json → tope_mes), o None."""
    return gasto.tope_mes(cuenta or CUENTA)


# ---------- «¿qué modelo tienes?» (JC 19/11: contestó vaguedades; se dice el de verdad, desde aquí, no la IA) ----------
def nombre_modelo(modelo):
    """«gemini-3.5-flash-lite» → «Gemini 3.5 Flash Lite»; «openai/gpt-oss-120b» → «GPT OSS 120B»; la ruta del motor
    del equipo «…/Qwen3.5-2B-Q4_K_M.gguf» → «Qwen 3.5 2B»; «claude-sonnet-5-5» → «Claude Sonnet 5.5»."""
    m = pathlib.PurePosixPath(str(modelo or "").split(",")[0].strip()).name
    m = re.sub(r"\.gguf$", "", m, flags=re.I)
    m = re.sub(r"-(?:UD-)?I?Q\d\w*(?:-\w+)*$", "", m)   # el formato del archivo (Q4_K_M, UD-IQ4_XS) no dice nada
    m = re.sub(r"^(qwen)(\d)", r"\1-\2", m, flags=re.I)
    if not m or m.lower() == "local":
        return ""
    trozos = []
    for t in m.split("-"):
        if t.isdigit() and trozos and trozos[-1].replace(".", "").isdigit():
            trozos[-1] += "." + t   # «5-5» → «5.5»
        elif t.lower() in ("gpt", "oss", "llm") or re.fullmatch(r"\d+(?:\.\d+)?[bm]|a\d+b", t, re.I):
            trozos.append(t.upper())
        else:
            trozos.append(t[:1].upper() + t[1:])
    return " ".join(trozos)


def _descansan(lista):
    """« Gemini descansa: …» para las IAs con llave que ahora no contestan (cupo gratis gastado o saturada)."""
    partes = []
    for prov, falta, saturada in lista:
        nombre = "tu cuenta" if prov.nombre == "propia" else prov.nombre.capitalize()
        if saturada and falta < 3600:
            partes.append(f"{nombre} está saturada; vuelve en unos {max(1, round(falta / 60))} minutos")
        elif falta >= 3600:
            partes.append(f"a {nombre} se le acabó el cupo gratis de hoy; vuelve sola cuando se renueve "
                          f"(en unas {max(1, round(falta / 3600))} horas)")
        else:
            partes.append(f"{nombre} gastó su cupo por ahora; vuelve en unos {max(1, round(falta / 60))} minutos")
    return (" " + "; ".join(partes)[0].upper() + "; ".join(partes)[1:] + ".") if partes else ""


def _de_quien(prov):
    """De qué empresa es y dónde corre, en pocas palabras."""
    if prov.local:
        return "en este equipo, sin internet"
    if prov.nombre == "propia":
        empresa = "Anthropic" if "anthropic" in prov.url else "OpenAI" if "openai.com" in prov.url else ""
        return f"de {empresa}, con tu cuenta" if empresa else "con tu cuenta"
    if prov.gemini:
        return "de Google"
    if "groq" in prov.url:
        return "en Groq"
    return f"en {prov.nombre.capitalize()}"


def entrena_avisado_de(datos, config=None):
    """¿Se le avisó ya de que Gemini gratis aprende con lo que recibe? Sí si contestó a la pregunta de sus datos
    (privacidad.json, también «no»), si lo vio en el instalador (privacidad.json → «aviso_entrena») o si la pregunta ya
    salió (avisos.json → «entrena», en los datos del núcleo). Sin
    carpeta de datos (pruebas sueltas del puente): como avisado, igual que antes."""
    if datos is None:
        return True
    try:
        privacidad = json.loads((pathlib.Path(config or CONFIG.parent) / "privacidad.json").read_text())
        # «aviso_entrena»: lo vio en el instalador al elegir Gemini (el paso markai lo apunta)
        if isinstance(privacidad.get("datos_a_gemini"), bool) or privacidad.get("aviso_entrena") is True:
            return True
    except (OSError, ValueError, AttributeError):
        pass
    try:
        return bool(json.loads((pathlib.Path(datos) / "avisos.json").read_text()).get("entrena"))
    except (OSError, ValueError, AttributeError):
        return False


# ---------- el puente ----------
class Puente:
    def __init__(self, proveedores=None, leer_llave=llave_del_llavero, al_cambiar=None, datos=None, cuenta=None,
                 entrena_avisado=None):
        self.proveedores = proveedores if proveedores is not None else cargar_proveedores()
        # ¿Ya se le dijo a la persona que la IA gratis de Google aprende con lo que recibe? (auditoría 22/11). Hasta
        # entonces no le llega nada suyo: va otra IA (Groq) y, si no hay otra, la del equipo.
        self.entrena_avisado = entrena_avisado or (lambda: entrena_avisado_de(self.datos))
        self._leer_llave = leer_llave
        self._llaves = {}
        self._mirado_llavero = {}   # cuándo se volvió a mirar una llave que faltaba con el llavero cerrado
        self.al_cambiar = al_cambiar or (lambda: None)
        self.datos = pathlib.Path(datos) if datos else None
        self._antes = None
        self._esperas = set()
        self.cuenta = cuenta  # ruta de cuenta.json (en las pruebas, otra)
        self._contador = None
        self._arranque_hasta = None  # hasta cuándo un motor local que no contesta cuenta como «arrancando»
        self._puerto_hasta = None  # el motor abre su puerto en un segundo: si tras esto nadie escucha, no está
        # el motor del equipo: lo que se calienta de fondo y si la persona lo está usando (pasa delante)
        self._de_fondo = self._calentando = None
        self._en_uso, self._ultimo_uso = 0, time.monotonic()
        self._usos = {}   # cuántas veces se usó cada juego de herramientas (el más usado se calienta antes)
        self.sin_red = False   # cómo estaba la red en el último pedido (el núcleo lo dice: «sin internet, tardo»)

    # --- qué hay listo ---
    def nube_lista(self):
        return any(p.estado == "listo" for p in self.proveedores if not p.local)

    def de_pago(self):
        """¿Tiene conectada su IA de pago (Claude u OpenAI)?"""
        return any(p.nombre == "propia" for p in self.proveedores)

    def local_listo(self):
        return any(p.estado == "listo" for p in self.proveedores if p.local)

    def arrancando(self):
        """¿Merece la pena esperar al motor del equipo? Sí si está cargando (503) o si aún estamos en el rato
        de arranque; pasado ese rato, si nadie escucha en su puerto es que no está («apagado»)."""
        return any(p.estado in ("arrancando", "desconocido") for p in self.proveedores if p.local)

    def _en_arranque(self, cargando=True):
        """«Cargando» (503) se espera los 3 minutos; «nadie escucha en el puerto», solo los primeros segundos."""
        hasta = self._arranque_hasta if cargando else self._puerto_hasta
        return hasta is None or time.monotonic() < hasta

    def _poner(self, prov, estado):
        if prov.local and estado == "listo" and prov.estado != "listo":
            # vuelve (tras arrancar o reiniciarse, quizá con otro modelo: «ia mejorar»): su memoria está vacía y lo
            # guardado en disco puede ser de otro modelo. Se vuelve a preguntar qué modelo tiene (revisión 17/11)
            prov.cargado, prov.huella, prov.guardadas = (), None, set()
        prov.estado = estado
        ahora = (self.nube_lista(), self.local_listo())
        if ahora != self._antes:
            self._antes = ahora
            self.al_cambiar()

    async def modelo_local(self, prov):
        """El nombre bonito de la IA del equipo: la que tiene cargada el motor o, si no contesta, la instalada."""
        # Amigo de JC 27/11: tras cambiar de IA se preguntó «¿qué modelo tienes?». Se mira al motor ahora mismo (lo
        # guardado puede ser de antes del cambio); si no contesta, lo guardado, la que eligió el sistema (ia.conf) y,
        # por último, la mejor instalada.
        cargado = await asyncio.to_thread(_modelo_cargado, prov.url)
        nombre = nombre_modelo(cargado) if cargado else ""
        if not nombre and prov.cargado not in ((), None, ""):
            nombre = nombre_modelo(prov.cargado)
        if not nombre:
            try:
                import equipo
                elegida = next((l.split("=", 1)[1].strip() for l in equipo.IA_CONF.read_text().splitlines()
                                if l.startswith("MODELO=")), "")
                nombre = nombre_modelo(elegida)
            except Exception:   # noqa: BLE001 — sin ia.conf (fuera de Markai OS)
                nombre = ""
        if not nombre:
            try:
                import equipo
                hay = equipo.instaladas()
                nombre = nombre_modelo(hay[0]) if hay else ""
            except Exception:   # sin poder mirar el equipo: se dice sin nombre
                nombre = ""
        return nombre

    async def describir(self):
        """«¿Qué modelo tienes?»: la IA de verdad que contesta ahora y las de reserva, en una o dos frases. Sale del
        estado del puente (llaves, cupos, descansos), no de lo que la IA crea de sí misma (JC 19/11)."""
        ahora = time.monotonic()
        nube, descansan = [], []
        for prov in self.proveedores:
            if prov.local or prov.estado == "sin_llave" or not self._dentro_del_tope(prov):
                continue
            if prov.llave and not await self.llave(prov):
                continue
            libres = [m for m in prov.modelos if ahora >= prov.modelo_fuera.get(m, 0)]
            if libres and ahora >= prov.fuera_hasta:
                nube.append((prov, libres[0]))
            else:
                # JC 03/12: «no nombra Gemini; ¿se acabó?». Tiene llave pero descansa: se dice por qué y hasta cuándo
                hasta = max(prov.fuera_hasta, min((prov.modelo_fuera.get(m, 0) for m in prov.modelos), default=0))
                descansan.append((prov, hasta - ahora, ahora < prov.fuera_hasta))
        local = next((p for p in self.proveedores if p.local), None)
        nombre_local = await self.modelo_local(local) if local else ""
        de_equipo = (f"{nombre_local}, en este equipo" if nombre_local else "la IA de este equipo")
        if not nube:
            if not local:
                return "Ahora no tengo ninguna IA lista."
            if descansan:
                return f"Ahora uso {de_equipo}.{_descansan(descansan)}"
            return (f"Ahora uso {de_equipo} (sin internet ni cuentas). Con Gemini gratis iría más rápido: dime "
                    "«conecta Gemini».")
        primero, modelo = nube[0]
        texto = f"Ahora uso {nombre_modelo(modelo) or primero.nombre.capitalize()}, {_de_quien(primero)}."
        reserva = [f"{prov.nombre.capitalize()} ({nombre_modelo(m)})" if prov.nombre != "propia" else nombre_modelo(m)
                   for prov, m in nube[1:] if prov is not primero]
        if reserva:
            texto += f" Si se agota, {' y luego '.join(reserva)}."
        if local:
            texto += f" Sin internet, {de_equipo}."
        return texto + _descansan(descansan)

    async def llave(self, prov):
        if prov.local and not prov.llave:   # la del motor del equipo, del archivo del sistema (no del llavero)
            return llave_ia()
        if not prov.llave:
            return None
        if prov.llave not in self._llaves:
            self._llaves[prov.llave] = await self._leer_llave(prov.llave)
            self._mirado_llavero[prov.llave] = time.monotonic()
        elif self._volver_a_mirar(prov.llave):
            self._llaves[prov.llave] = await self._leer_llave(prov.llave)
            if self._llaves[prov.llave]:
                self._ya_con_llave([prov.llave])
        return self._llaves[prov.llave]

    def _ya_con_llave(self, nombres):
        """Las que estaban «sin llave» porque el llavero estaba cerrado vuelven a contar (se mirarán al usarlas)."""
        for p in self.proveedores:
            if p.llave in nombres and p.estado == "sin_llave":
                p.estado = "desconocido"

    MIRAR_LLAVERO = 15.0   # s: con el llavero cerrado, cada cuánto se vuelve a mirar si ya se abrió

    def _volver_a_mirar(self, nombre):
        """Asus 30/11: la llave no se leyó porque el llavero estaba cerrado (al entrar aún no se había abierto, o la
        persona lo abre luego). Antes se quedaba «sin llave» hasta reiniciar; ahora se vuelve a mirar, sin agobiar."""
        if self._llaves.get(nombre) or nombre not in LLAVERO_CERRADO:
            return False
        ahora = time.monotonic()
        if ahora - self._mirado_llavero.get(nombre, -1e9) < self.MIRAR_LLAVERO:
            return False
        self._mirado_llavero[nombre] = ahora
        return True

    def olvidar_llaves(self, nombres=None):
        """Que se vuelvan a leer (se abrió el llavero): todas o las de `nombres`."""
        nombres = list(self._llaves) if nombres is None else list(nombres)
        for n in nombres:
            self._llaves.pop(n, None)
            self._mirado_llavero.pop(n, None)
        self._ya_con_llave(nombres)

    async def comprobar(self, prov):
        """Una mirada a la salud: /health en el motor local, /models en la nube (no gasta cuota)."""
        llave = await self.llave(prov)
        if prov.llave and not llave:
            return self._poner(prov, "sin_llave")
        try:
            codigo, _, _, escritor = await _abrir(prov.salud, None, prov.cabeceras(llave), 4.0, prov.local)
            escritor.close()
        except MotorArrancando as e:
            return self._poner(prov, "arrancando" if self._en_arranque(e.cargando) else "apagado")
        except SinRed:
            return self._poner(prov, "sin_red")
        except FalloProveedor:
            return self._poner(prov, "caido")
        if codigo in (200, 429):
            self._poner(prov, "listo")
        elif codigo == 503 and prov.local:
            self._poner(prov, "arrancando")
        elif codigo in (401, 403):
            self._poner(prov, "sin_llave")
        else:
            self._poner(prov, "caido")

    async def preparar(self, espera_maxima=180.0):
        """Al arrancar: mira a todos a la vez. Si el motor local está cargando, lo vuelve a mirar con esperas
        crecientes hasta que esté (o hasta `espera_maxima`); después ya no pregunta más."""
        self._arranque_hasta = time.monotonic() + espera_maxima
        self._puerto_hasta = time.monotonic() + min(PUERTO_ARRANQUE, espera_maxima)
        await asyncio.gather(*(self.comprobar(p) for p in self.proveedores), return_exceptions=True)
        for prov in self.proveedores:
            if prov.local and prov.estado == "arrancando":
                tarea = asyncio.create_task(self._esperar_local(prov, espera_maxima))
                self._esperas.add(tarea)
                tarea.add_done_callback(self._esperas.discard)

    async def calentar(self, mensajes, herramientas, resto=()):
        """Hace leer al motor del equipo las instrucciones y las herramientas una vez, en cuanto está listo: se
        quedan en su memoria (cache_prompt) y la primera pregunta de la persona ya no espera ese minuto.
        `resto`: los otros juegos de herramientas (enrutador.KITS). Asus 24/11: solo se calentaba el de casa y un
        pedido del juego «equipo» tuvo que leerlo todo (huella 211a0… en vez de 3c177…: 150 s y JC lo canceló).
        Ahora se leen de fondo, uno a uno, cuando nadie está pidiendo nada; cada uno queda en el disco del motor y se
        recupera en un segundo para siempre (hasta que cambie el modelo o el texto fijo)."""
        for prov in self.proveedores:
            if not (prov.local and prov.estado == "listo"):
                continue
            # Lo ya leído se guarda en el disco del motor (--slot-save-path) con una huella de las instrucciones,
            # las herramientas y el modelo: al arrancar otra vez se recupera en un segundo en vez de releerlo todo
            # (2-3 min de procesador en un portátil de 2 núcleos; revisión 08/11). Si cambia algo, otra huella.
            try:
                recuperado = await self._prefijo(prov, mensajes, herramientas)
            except FalloProveedor as e:
                registro.info("no se pudo calentar %s: %s", prov.nombre, e)
                continue
            registro.info("motor del equipo calentado (%s)", "recuperado del disco" if recuperado else "leído y guardado")
            if resto and not (self._de_fondo and not self._de_fondo.done()):
                self._de_fondo = asyncio.create_task(self._calentar_resto(prov, mensajes, [*resto, herramientas]))

    def toca_calentar(self, quieto):
        """¿Se puede calentar de fondo? Tras CALMA_DE_FONDO segundos sin pedidos (no entre dos preguntas de la misma
        conversación) y con el procesador libre (la persona no está trabajando en otra cosa). Mira un segundo el
        procesador: llamarlo fuera del bucle de asyncio."""
        return quieto >= CALMA_DE_FONDO and not _equipo_ocupado()

    @staticmethod
    def _clave(juego):
        return json.dumps(juego, sort_keys=True, ensure_ascii=False)

    def _apuntar_uso(self, juego):
        clave = self._clave(juego)
        self._usos[clave] = self._usos.get(clave, 0) + 1

    def _por_uso(self, juegos):
        """Los juegos por calentar, el más usado primero; el último (casa) sigue el último: queda cargado al acabar."""
        if len(juegos) < 2:
            return list(juegos)
        resto = sorted(juegos[:-1], key=lambda j: -self._usos.get(self._clave(j), 0))   # estable: si no, su orden
        return [*resto, juegos[-1]]

    async def _calentar_resto(self, prov, mensajes, juegos):
        """De fondo: cada juego, uno a uno y el más usado primero, solo con calma (toca_calentar). Si llega un pedido
        mientras lee, se corta (responder) y ese juego se intenta en la próxima calma. El último es el de casa: queda
        cargado al acabar. (La prioridad del motor ya es baja para el sistema: markai-ia-ceder.conf, Nice=10 y poco
        peso; dentro del motor un pedido no tiene prioridad propia, por eso se espera la calma y se corta.)"""
        pendientes = list(juegos)
        while pendientes and prov.estado == "listo":
            quieto = time.monotonic() - self._ultimo_uso
            if self._en_uso or quieto < CALMA_DE_FONDO or not await asyncio.to_thread(self.toca_calentar, quieto) \
                    or self._en_uso:
                await asyncio.sleep(PAUSA_FONDO)
                continue
            juego = self._por_uso(pendientes)[0]
            self._calentando = asyncio.create_task(self._prefijo(prov, mensajes, juego))
            try:
                await self._calentando
                pendientes.remove(juego)
            except asyncio.CancelledError:
                if asyncio.current_task().cancelling():
                    raise
                registro.info("calentar de fondo: lo cortó un pedido; sigo luego")
            except FalloProveedor as e:
                registro.info("calentar de fondo: %s", e)
                return
            finally:
                self._calentando = None
        registro.info("motor del equipo: todos los juegos leídos y guardados")

    async def _cortar_fondo(self):
        """Un pedido de la persona pasa delante de lo que se calienta de fondo (llama-server, -np 1: uno a la vez).
        Cerrar la conexión hace que el motor lo deje en el siguiente lote (ia: -b pequeño en el procesador)."""
        tarea = self._calentando
        if tarea and not tarea.done():
            tarea.cancel()
            try:
                await tarea
            except (asyncio.CancelledError, FalloProveedor):
                pass

    async def _prefijo(self, prov, mensajes, herramientas, modelo=()):
        """Deja en la memoria del motor del equipo SOLO lo fijo (las instrucciones y las herramientas): lo recupera
        del disco si ya se guardó con este modelo; si no, se lo hace leer aparte (un pedido de 1 token) y guarda eso.
        Nunca se guarda la memoria tras un turno: tendría la conversación (correos, datos de la persona) en
        /var/lib/private/markai-ia (revisión 17/11). → True si se recuperó del disco."""
        if modelo == ():
            modelo = await asyncio.to_thread(_modelo_cargado, prov.url)   # cada vez: tras «ia mejorar» puede ser otro
        if modelo != prov.cargado:
            prov.cargado, prov.huella, prov.guardadas = modelo, None, set()
        # las instrucciones y un «hola» fijo (algunas plantillas no aceptan un pedido sin mensaje de la persona)
        fijo = [*mensajes[:1], {"role": "user", "content": "hola"}]
        huella = _huella(mensajes, herramientas, modelo)
        archivo = _archivo_ranura(modelo, huella)
        prov.huella = None   # si esto se corta a medias, en la memoria del motor no queda nada fiable
        recuperado = await _ranura_entera(prov, "restore", archivo)
        if not recuperado:
            async for _ in prov.chat(prov.modelos[0], fijo, herramientas, tope=1):
                pass
            if await _ranura_entera(prov, "save", archivo):
                prov.guardadas.add(huella)
        else:
            prov.guardadas.add(huella)
        prov.huella, prov.tocado = huella, time.monotonic()
        return recuperado

    async def _juego(self, prov, mensajes, herramientas):
        """Paso 6: el motor del equipo usa unos pocos juegos fijos de herramientas (enrutador.KITS). Al cambiar de
        juego (o de modelo) se recupera del disco lo fijo del nuevo (si ya se leyó alguna vez) o se lee aparte y se
        guarda: un segundo en vez de releer todo el principio del pedido. Sin llama-server, no pasa nada."""
        modelo = await asyncio.to_thread(_modelo_cargado, prov.url)
        quieto = time.monotonic() - prov.tocado
        if prov.huella and (quieto >= DORMIR_LOCAL or await asyncio.to_thread(_dormido, prov.url)):
            # Soltó el modelo tras un rato sin pedidos (auditoría 22/11: así no ocupa 1,7 GB mientras contesta la
            # nube): al despertar no tiene nada leído. Se recupera del disco lo guardado (segundos), no se relee todo.
            # Con el rato de dormir ya pasado se recupera igual aunque /props diga que está despierto (lo pudo
            # despertar otro y ya no tiene lo nuestro): recuperar sin hacer falta cuesta un segundo; no hacerlo, minutos
            prov.huella = None
            registro.info("el motor del equipo dormía: recupero lo ya leído del disco")
        self._apuntar_uso(herramientas)
        if modelo == prov.cargado and _huella(mensajes[:1], herramientas, modelo) == prov.huella:
            return
        try:
            await self._prefijo(prov, mensajes, herramientas, modelo)
        except FalloProveedor as e:   # el pedido de verdad dirá lo que pasa
            registro.info("no se pudo preparar el juego: %s", e)

    def _reinicio(self, prov, espera_maxima=180.0):
        ahora = time.monotonic()
        self._arranque_hasta = max(self._arranque_hasta or 0, ahora + espera_maxima)
        self._puerto_hasta = max(self._puerto_hasta or 0, ahora + PUERTO_REINICIO)
        if not any(not t.done() for t in self._esperas):
            tarea = asyncio.create_task(self._esperar_local(prov, espera_maxima))
            self._esperas.add(tarea)
            tarea.add_done_callback(self._esperas.discard)

    async def _esperar_local(self, prov, espera_maxima):
        limite, pausa = time.monotonic() + espera_maxima, 0.25
        while prov.estado != "listo" and time.monotonic() < limite:
            await asyncio.sleep(max(0.0, min(pausa, limite - time.monotonic())))
            pausa = min(pausa * 2, 5.0)
            if prov.estado != "listo":
                await self.comprobar(prov)
        if prov.estado != "listo":
            self._poner(prov, "apagado")

    # --- gasto (solo para la llave propia) ---
    @property
    def contador(self):
        """Lo gastado en la IA de pago, en US$ (gasto.py), en la carpeta de datos de ahora."""
        if self._contador is None or self._contador.datos != self.datos:
            self._contador = gasto.Contador(self.datos)
        return self._contador

    def _gasto(self):
        hoy = datetime.date.today().isoformat()
        try:
            g = json.loads((self.datos / "gasto.json").read_text()) if self.datos else {}
        except (OSError, ValueError):
            g = {}
        return g if g.get("fecha") == hoy else {"fecha": hoy, "tokens": {}}

    def _mes(self):
        """Lo del mes como antes ({"mes", "euros", "avisado"}; «euros» son dólares: gasto.py lleva la cuenta)."""
        g = self.contador.estado()
        return {**g, "euros": g["usd"]}

    def _guardar_mes(self, g):
        g = dict(g)
        g["usd"] = float(g.pop("euros", g.get("usd", 0.0)) or 0.0)
        self.contador.guardar({**self.contador.estado(), **g})

    def gastado_mes(self):
        """US$ gastados este mes en la IA de pago."""
        return self.contador.mes()

    def _tope_mes_pasado(self, prov):
        if prov.nombre != "propia":
            return False
        return self.contador.tope_pasado(tope_del_mes(self.cuenta))

    def _gastar_euros(self, prov, modelo, entra, sale, lee=0, escribe=0):
        """Apunta lo que costó (US$, con la caché a su precio). Los tokens de las gratis también se cuentan."""
        self.contador.apuntar(prov.nombre, modelo, entra, sale, lee, escribe, de_pago=prov.nombre == "propia")

    def _dentro_del_tope(self, prov):
        if self._tope_mes_pasado(prov):
            return False
        if not prov.tope_tokens_dia:
            return True
        return self._gasto()["tokens"].get(prov.nombre, 0) < prov.tope_tokens_dia

    def _gastar(self, prov, entra, sale):
        if not prov.tope_tokens_dia or not self.datos:
            return
        g = self._gasto()
        g["tokens"][prov.nombre] = g["tokens"].get(prov.nombre, 0) + int(entra or 0) + int(sale or 0)
        self.datos.mkdir(parents=True, exist_ok=True)
        (self.datos / "gasto.json").write_text(json.dumps(g))

    # --- fusible: quien falla mucho descansa un rato ---
    def _mal(self, prov, fallo):
        ahora = time.monotonic()
        if isinstance(fallo, SinRed):
            prov.fuera_hasta = ahora + 5
            self._poner(prov, "sin_red")
        elif isinstance(fallo, LlaveMala):
            prov.fuera_hasta = ahora + 3600
            self._poner(prov, "sin_llave")
        elif isinstance(fallo, MotorArrancando):
            if prov.local and prov.estado == "listo":
                # Iba bien y ahora no contesta: se está reiniciando (tras «ia mejorar», una actualización…). Otro rato
                # de arranque, como al encender: «estoy arrancando», no «no sé hacerlo» (revisión 17/11)
                self._reinicio(prov)
            self._poner(prov, "arrancando" if self._en_arranque(fallo.cargando) else "apagado")
        elif isinstance(fallo, Tiempo) and prov.local:
            pass  # el equipo va lento, no está roto: dejarlo fuera 5 min sería contestar «no sé» a todo (Asus, 06/11)
        else:
            prov.fallos += 1
            if prov.fallos >= 3:
                prov.fuera_hasta, prov.fallos = ahora + 300, 0
                self._poner(prov, "caido")

    async def _otra_nube(self, orden, prov, privado=False, sin_red=False):
        """¿Hay detrás de `prov` otra IA de internet que podría contestar ya (con su llave, sin descanso, dentro de
        su tope)? Para no esperar el cupo de una si la siguiente está libre."""
        if sin_red:
            return False
        ahora = time.monotonic()
        for p in (orden[orden.index(prov) + 1:] if prov in orden else []):
            if p.local or p.estado in ("sin_llave", "caido", "sin_red") or ahora < p.fuera_hasta \
                    or (privado and p.entrena) or not self._dentro_del_tope(p) \
                    or not any(ahora >= p.modelo_fuera.get(m, 0) for m in p.modelos):
                continue
            if not p.llave or await self.llave(p):
                return True
        return False

    def _saturada(self, prov, fallo):
        """La nube no contestó a tiempo o dijo 5xx («high demand»): descansa entera, más cuanto más se repite."""
        prov.racha += 1
        descanso = min(DESCANSO_SATURADA * prov.racha, DESCANSO_SATURADA_MAX)
        if isinstance(fallo, Tiempo):
            # Asus 04/12 (registro de JC): el primer pedido tras instalar no llegó a tiempo (el primero tras reiniciar
            # tardó 29 s): una sola tardanza dejaba a Gemini fuera 5 min, todo iba a Groq, Groq se quedó sin cupo y
            # contestó la IA del equipo en 163 s. Una tardanza no es «saturada»: la primera descansa 1 min; si se
            # repite, como siempre (5, 10, 15 min). Un 5xx («high demand») sí es el servicio: 5 min desde la primera
            descanso = DESCANSO_LENTO if prov.racha == 1 else min(DESCANSO_SATURADA * (prov.racha - 1),
                                                                   DESCANSO_SATURADA_MAX)
        prov.fuera_hasta = max(prov.fuera_hasta, time.monotonic() + descanso)
        registro.info("%s saturada (%s, vez %d): descansa %d min y sigue la siguiente nube", prov.nombre,
                      getattr(fallo, "codigo", None) or fallo.motivo, prov.racha, round(descanso / 60))

    def _bien(self, prov):
        prov.fallos = 0
        prov.racha = 0
        self._poner(prov, "listo")

    async def _antes_del_aviso(self, orden, prov, privado, sin_red):
        """Una IA que entrena, aún sin el aviso a la persona: se salta si hay con qué contestar sin ella (otra nube
        que no entrena o la del equipo lista). Sin nada más, sí va (como antes): el aviso sale al acabar."""
        if not prov.entrena or self.entrena_avisado():
            return False
        return await self._otra_nube(orden, prov, True, sin_red) or self.local_listo()

    async def responder(self, mensajes, herramientas=None, privado=False, primero=None, fuerte=False, publico=None,
                        fijo_local=None):
        """Pide la respuesta al primero que pueda. Eventos: los de Proveedor.chat y además
        ("proveedor", prov) al empezar y ("cambio_local", motivo) si la nube falló y sigue el equipo.
        publico(mensajes): los mismos sin los datos de la persona, para un proveedor que entrena con lo que recibe.
        fijo_local: las instrucciones cortas para la IA del equipo (en vez de las del primer mensaje)."""
        fallos, emitido = [], False
        sin_red = not await asyncio.to_thread(hay_internet)
        self.sin_red = sin_red
        # «primero»: el modo agente prueba antes la IA de pago de la persona (si la tiene); el resto, en su orden
        orden = sorted(self.proveedores, key=lambda p: p.nombre != primero) if primero else self.proveedores
        for prov in orden:
            if sin_red and not prov.local:  # sin red, ni se intenta la nube (sin esperas ni tiempos muertos)
                fallos.append((prov, SinRed("sin internet")))
                continue
            if self._tope_mes_pasado(prov):
                g = self._mes()
                if not g.get("avisado"):  # se dice una vez al mes, con palabras sencillas
                    g["avisado"] = True
                    self._guardar_mes(g)
                    yield ("tope_mes", tope_del_mes(self.cuenta))
                continue
            if (privado and prov.entrena) or time.monotonic() < prov.fuera_hasta or not self._dentro_del_tope(prov):
                if prov.racha and time.monotonic() < prov.fuera_hasta:
                    registro.info("%s descansa (saturada) %d s más: sigue la siguiente", prov.nombre,
                                  prov.fuera_hasta - time.monotonic())
                continue
            llave = await self.llave(prov)
            if prov.llave and not llave:
                continue
            if await self._antes_del_aviso(orden, prov, privado, sin_red):
                # Auditoría 22/11: lo primero que se decía ya llegaba a Gemini antes del aviso. Ahora contesta otra y
                # el núcleo da el aviso al acabar: desde entonces ya va Gemini (sin datos suyos si no dijo que sí)
                registro.info("%s entrena y aún no se avisó: contesta otra", prov.nombre)
                yield ("entrena_pendiente", prov)
                continue
            esperas, esperado, pistas = 0, 0.0, {}
            # Claude (claude.py): Haiku y, solo si la persona lo permitió, Sonnet para lo largo o difícil
            modelos = prov.modelos_para(fuerte, mensajes, self.cuenta or CUENTA)
            # Gemini con Groq detrás: espera menos su cabecera (ESPERA_GEMINI_RESERVA)
            prov.hay_reserva = bool(prov.espera_reserva) and await self._otra_nube(orden, prov, privado, sin_red)
            while modelos:
                modelo = modelos.pop(0)
                if time.monotonic() < prov.modelo_fuera.get(modelo, 0):
                    continue
                usando = False
                try:
                    primero, con_uso, escrito = True, False, 0
                    if prov.local:  # antes de leer: el motor del equipo puede tardar minutos en la primera lectura y
                        yield ("intento", prov)  # el núcleo alarga ya el tope del pedido (revisión 08/11)
                    # las herramientas pueden depender de quién piensa (el taller, solo para las IAs potentes)
                    lista = herramientas(prov) if callable(herramientas) else herramientas
                    # en el modo agente, respuestas largas (un plan, un texto, código); en la barra, cortas
                    envio = publico(mensajes) if publico and prov.entrena else mensajes
                    if prov.local:
                        if fijo_local and envio and envio[0].get("role") == "system":
                            envio = [{"role": "system", "content": fijo_local}, *envio[1:]]
                        self._en_uso += 1
                        usando = True
                        await self._cortar_fondo()
                        await self._juego(prov, envio, lista)
                    tope = max(4000 if fuerte and not prov.local else 700, prov.tope_minimo)
                    async for ev in prov.chat(modelo, envio, lista, llave, tope=tope):
                        if primero:
                            primero = False
                            yield ("proveedor", prov)
                            if prov.local and any(not f[0].local for f in fallos):
                                yield ("cambio_local", fallos[-1][1].motivo)
                        if ev[0] == "uso":   # ("uso", entra, sale[, {"lee": n, "escribe": n}]): la caché, aparte
                            con_uso = True
                            cache = ev[3] if len(ev) > 3 and isinstance(ev[3], dict) else {}
                            self._gastar(prov, ev[1] + cache.get("lee", 0) + cache.get("escribe", 0), ev[2])
                            self._gastar_euros(prov, modelo, ev[1], ev[2], cache.get("lee", 0), cache.get("escribe", 0))
                            continue
                        if ev[0] in ("texto", "llamada"):
                            escrito += len(ev[1] if ev[0] == "texto" else ev[1].get("args", ""))
                        emitido = emitido or ev[0] in ("texto", "llamada")
                        yield ev
                    if not con_uso:  # sin la cuenta del proveedor: se estima por lo alto (3 letras por token)
                        self._gastar_euros(prov, modelo, len(json.dumps(mensajes)) // 3 + 1, escrito // 3 + 1)
                    if prov.nombre == "propia":   # al 50 % y al 80 % del tope se avisa (una vez cada uno al mes)
                        for pct in self.contador.avisos_nuevos(tope_del_mes(self.cuenta)):
                            yield ("aviso_gasto", gasto.aviso(pct, self.contador, self.cuenta or CUENTA))
                    self._bien(prov)
                    return
                except CuotaAgotada as e:
                    registro.info("%s/%s sin cuota: %s", prov.nombre, modelo, e)
                    if emitido:
                        raise Cortado() from e
                    # JC 17/11: si queda otra IA de internet que puede contestar (Gemini sin cupo → Groq), se pasa a
                    # ella sin esperar ni decir nada; solo se espera si no hay otra
                    if not prov.local and puede_esperar_cuota(e.reintentar_en, esperas, esperado, equipo_rapido()) \
                            and not await self._otra_nube(orden, prov, privado, sin_red):
                        # Asus 10/11: el tope por minuto de Groq gratis pide unos segundos; se esperan (con aviso)
                        esperas += 1
                        esperado += e.reintentar_en + 0.5
                        yield ("espera_cuota", e.reintentar_en)
                        await asyncio.sleep(e.reintentar_en + 0.5)
                        modelos.insert(0, modelo)
                        continue
                    prov.modelo_fuera[modelo] = time.monotonic() + e.reintentar_en
                    fallos.append((prov, e))
                except FalloProveedor as e:
                    registro.info("%s/%s falló (%s): %s", prov.nombre, modelo, e.motivo, e)
                    if emitido:
                        fallos.append((prov, e))
                        raise Cortado() from e
                    if getattr(e, "pista", None) and not pistas.get(modelo):
                        # llamó a una acción como si fuera herramienta y no se pudo arreglar: otra vez el mismo modelo,
                        # una sola, diciéndole cuáles son sus herramientas
                        pistas[modelo] = True
                        mensajes = [*mensajes, {"role": "system", "content": e.pista}]
                        modelos.insert(0, modelo)
                        continue
                    fallos.append((prov, e))
                    if 400 <= getattr(e, "codigo", 0) < 500:  # un 4xx de este pedido con este modelo (tool_use_failed,
                        if modelos:                              # modelo retirado…): el siguiente modelo, y no cuenta
                            continue                             # para apagar el proveedor 5 min (revisión 10/11)
                        break
                    if prov.gemini and not prov.local and saturada(e) and \
                            await self._otra_nube(orden, prov, privado, sin_red):
                        # Asus 19/11: no se prueba el otro modelo (mismo servicio saturado): Gemini descansa y sigue
                        # Groq ya; los pedidos que vienen van directos a Groq hasta que pase el descanso
                        self._saturada(prov, e)
                        break
                    if not prov.local and (isinstance(e, Tiempo) or getattr(e, "otro_modelo", False)):
                        # Revisión 17/11: un modelo de la nube que tarda o se quedó sin tokens pensando: se prueba el
                        # otro modelo del mismo proveedor. Tardar no es estar roto: ese modelo descansa un minuto y no
                        # cuenta para apartar al proveedor 5 minutos (un 503 sigue como antes: el siguiente proveedor)
                        if isinstance(e, Tiempo):
                            prov.modelo_fuera[modelo] = time.monotonic() + DESCANSO_LENTO
                        if modelos:
                            continue
                        break
                    self._mal(prov, e)
                    break
                finally:
                    if usando:
                        self._en_uso -= 1
                        self._ultimo_uso = prov.tocado = time.monotonic()
        motivos = [f.motivo if p.estado != "apagado" else "nadie" for p, f in fallos]
        if "arrancando" in motivos or (not fallos and self.arrancando()):
            raise NadieDisponible("arrancando")
        if motivos and all(m == "sin_red" for m in motivos):
            raise NadieDisponible("sin_red")
        if "cuota" in motivos:
            raise NadieDisponible("cuota")
        if "tiempo" in motivos:  # contestó, pero no a tiempo: va lenta, no es que no sepa (06/11)
            raise NadieDisponible("lenta")
        raise NadieDisponible("nadie")


__all__ = ["Puente", "Proveedor", "NadieDisponible", "Cortado", "cargar_proveedores"]
