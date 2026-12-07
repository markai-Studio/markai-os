# SPDX-License-Identifier: GPL-3.0-or-later
"""dobles · piezas falsas para probar sin red, sin micrófono y sin root.

- ServidorIA: un servidor compatible con OpenAI (solo biblioteca estándar) que puede ir bien, ir lento, dar 429,
  503, basura, cortar la conexión a medias o pedir una herramienta.
- BrazoFalso: apunta cada llamada; exige ficha válida y de un solo uso para lo que pide permiso.
- ClientePrueba: se conecta al socket del núcleo como «cara», «voz», «oido» o «prueba» y guarda lo que recibe.
"""
import asyncio
import json
import logging
import os
import secrets
import socket
import tempfile
import threading
import time
os.environ.setdefault("MARKAI_CLIENTES_SIN_COMPROBAR", "1")   # revisión 28/11 (C1): en las pruebas, sin SO_PEERCRED
os.environ.setdefault("MARKAI_TERMINAL_CAJA_FALSA", "1")      # y sin bubblewrap (el Mac no lo tiene)
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Las pruebas nunca tocan los datos de verdad de la persona.
os.environ.setdefault("MARKAI_DATOS", tempfile.mkdtemp(prefix="markai-datos-"))
os.environ.setdefault("MARKAI_TRABAJO", tempfile.mkdtemp(prefix="markai-trabajo-"))
os.environ.setdefault("MARKAI_SIN_VOZ", "1")  # las pruebas no suenan (voz pregrabada)
os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp(prefix="markai-config-"))  # ni cuenta.json ni llaves reales
os.environ.setdefault("XDG_STATE_HOME", tempfile.mkdtemp(prefix="markai-estado-"))  # ni las apps más usadas
os.environ.setdefault("XDG_DATA_HOME", tempfile.mkdtemp(prefix="markai-compartido-"))  # ni las llaves propias
os.environ.setdefault("MARKAI_SIN_APT", "1")  # ni la lista de programas del equipo (catalogo.en_repos: «no se sabe»)
os.environ.setdefault("MARKAI_SIN_FLATHUB", "1")  # ni la API de Flathub (catalogo.resolver): las pruebas, sin red
# El registro técnico no ensucia la salida de las pruebas (MARKAI_REGISTRO=1 para verlo).
if not os.environ.get("MARKAI_REGISTRO"):
    logging.getLogger("markai.nucleo").setLevel(logging.CRITICAL)


def puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def trozo_sse(delta=None, fin=None, llamadas=None):
    d = {}
    if delta:
        d["content"] = delta
    if llamadas:
        d["tool_calls"] = llamadas
    return {"choices": [{"index": 0, "delta": d, "finish_reason": fin}]}


class ServidorIA:
    """Modos (uno por petición, del guion; si se acaba, `modo`):
    ok · lento · 429 · 503 · 500 · basura · cortar · herramienta:<json de llamada> · json · troceado · callado ·
    errorsse:<json del error> (200 y el error dentro del stream, como el «tool_use_failed» de Groq)
    solo_un_sistema: como Qwen en llama.cpp, un 500 «System message must be at the beginning» si hay otro sistema."""

    def __init__(self, modo="ok", texto="Hola. Soy la IA de prueba.", puerto=None, pausa=0.0, primera_espera=0.0,
                 listo_en=0.0, uso=None):
        self.uso = uso  # (tokens de entrada, de salida) que manda al final, como hace OpenAI con include_usage
        self.modo, self.texto, self.pausa, self.primera_espera = modo, texto, pausa, primera_espera
        self.guion, self.pedidos, self.cortes = [], [], 0
        self.solo_un_sistema = False
        self.reintentar = 30  # el Retry-After de un 429
        self.calentados = []  # los «lee esto y guárdalo» del arranque (max_tokens 1): no son preguntas de nadie
        self.ranuras, self.guardadas = [], set()  # /slots/0?action=save|restore
        self.listo_desde = time.monotonic() + listo_en
        self.puerto = puerto or puerto_libre()
        dueño = self

        class Manejador(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                if time.monotonic() < dueño.listo_desde:
                    return self._todo(503, {"error": {"message": "Loading model"}})
                self._todo(200, {"status": "ok", "data": []})

            def do_POST(self):
                largo = int(self.headers.get("Content-Length", 0))
                cuerpo = json.loads(self.rfile.read(largo) or b"{}")
                if self.path.startswith("/slots/"):  # guardar / recuperar lo ya leído (llama-server)
                    dueño.ranuras.append((self.path.split("action=")[-1], cuerpo.get("filename")))
                    if "restore" in self.path and cuerpo.get("filename") not in dueño.guardadas:
                        return self._todo(400, {"error": {"message": "no existe"}})
                    dueño.guardadas.add(cuerpo.get("filename"))
                    return self._todo(200, {"ok": True})
                if cuerpo.get("max_tokens") == 1 and time.monotonic() >= dueño.listo_desde:
                    dueño.calentados.append(cuerpo)
                    try:
                        return self._sse([trozo_sse("ok"), trozo_sse(fin="length"), "[DONE]"])   # 1 token, sin pausas
                    except (BrokenPipeError, ConnectionResetError):
                        return
                dueño.pedidos.append({"cuerpo": cuerpo, "llave": self.headers.get("Authorization"),
                                      "ruta": self.path})
                if time.monotonic() < dueño.listo_desde:
                    return self._todo(503, {"error": {"message": "Loading model"}})
                if dueño.solo_un_sistema and any(m.get("role") == "system" for m in cuerpo.get("messages", [])[1:]):
                    return self._todo(500, {"error": {"code": 500, "type": "server_error", "message":
                                                      "Jinja Exception: System message must be at the beginning."}})
                modo = dueño.guion.pop(0) if dueño.guion else dueño.modo
                try:
                    self._responder(modo)
                except (BrokenPipeError, ConnectionResetError):
                    dueño.cortes += 1

            def _todo(self, codigo, datos, tipo="application/json"):
                crudo = json.dumps(datos).encode() if not isinstance(datos, bytes) else datos
                self.send_response(codigo)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(crudo)))
                self.send_header("Connection", "close")
                if codigo == 429:
                    self.send_header("Retry-After", str(dueño.reintentar))
                self.end_headers()
                self.wfile.write(crudo)

            def _sse(self, eventos, troceado=False, cortar_tras=None):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                if troceado:
                    self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                time.sleep(dueño.primera_espera)
                for n, ev in enumerate(eventos):
                    if cortar_tras is not None and n >= cortar_tras:
                        self.wfile.flush()
                        self.connection.shutdown(socket.SHUT_RDWR)
                        return
                    linea = f"data: {ev if isinstance(ev, str) else json.dumps(ev)}\n\n".encode()
                    if troceado:  # a propósito, cada línea partida en dos trozos
                        for parte in (linea[:7], linea[7:]):
                            self.wfile.write(f"{len(parte):x}\r\n".encode() + parte + b"\r\n")
                    else:
                        self.wfile.write(linea)
                    self.wfile.flush()
                    time.sleep(dueño.pausa)
                if troceado:
                    self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()

            def _palabras(self):
                palabras = dueño.texto.split(" ")
                return [trozo_sse(p + (" " if i < len(palabras) - 1 else "")) for i, p in enumerate(palabras)]

            def _responder(self, modo):
                uso = [{"choices": [], "usage": {"prompt_tokens": dueño.uso[0], "completion_tokens": dueño.uso[1]}}
                       ] if dueño.uso else []
                if modo in ("ok", "lento"):
                    return self._sse(self._palabras() + [trozo_sse(fin="stop")] + uso + ["[DONE]"])
                if modo == "troceado":
                    return self._sse(self._palabras() + [trozo_sse(fin="stop"), "[DONE]"], troceado=True)
                if modo == "cortar":
                    return self._sse(self._palabras() + [trozo_sse(fin="stop")], cortar_tras=2)
                if modo in ("429", "503", "500", "400"):
                    return self._todo(int(modo), {"error": {"message": f"HTTP {modo} Too Many Requests"}})
                if modo.startswith("error400:"):   # un 400 con su cuerpo (p. ej. «tool_use_failed» de Groq)
                    return self._todo(400, json.loads(modo.split(":", 1)[1]))
                if modo.startswith("errorsse:"):
                    return self._sse([{"error": json.loads(modo.split(":", 1)[1])}])
                if modo == "basura":
                    return self._todo(200, b"<html>Traceback: Errno 111</html>", "text/event-stream")
                if modo == "json":
                    return self._todo(200, {"choices": [{"message": {"content": dueño.texto},
                                                         "finish_reason": "stop"}]})
                if modo == "callado":
                    time.sleep(30)
                    return
                if modo.startswith("herramientas:"):   # varias llamadas en la misma respuesta (JC 23/11)
                    eventos = []
                    for i, llamada in enumerate(json.loads(modo.split(":", 1)[1])):
                        eventos.append(trozo_sse(llamadas=[{"index": i, "id": f"c{i + 1}", "type": "function",
                                                            "function": {"name": llamada["nombre"],
                                                                         "arguments": json.dumps(llamada["args"])}}]))
                    return self._sse(eventos + [trozo_sse(fin="tool_calls"), "[DONE]"])
                if modo.startswith("herramienta:"):
                    llamada = json.loads(modo.split(":", 1)[1])
                    args = json.dumps(llamada["args"])
                    eventos = [trozo_sse(llamadas=[{"index": 0, "id": "c1", "type": "function",
                                                    "function": {"name": llamada["nombre"], "arguments": ""}}])]
                    if llamada.get("extra"):   # Gemini: la firma del pensamiento («extra_content») va con la llamada
                        eventos[0]["choices"][0]["delta"]["tool_calls"][0]["extra_content"] = llamada["extra"]
                    eventos += [trozo_sse(llamadas=[{"index": 0, "function": {"arguments": args[i:i + 10]}}])
                                for i in range(0, len(args), 10)]
                    if llamada.get("texto"):
                        eventos.insert(0, trozo_sse(llamada["texto"]))
                    return self._sse(eventos + [trozo_sse(fin="tool_calls"), "[DONE]"])
                raise ValueError(modo)

        self._manejador = Manejador
        self.servidor = None

    @property
    def url(self):
        return f"http://127.0.0.1:{self.puerto}/v1"

    @property
    def salud(self):
        return f"http://127.0.0.1:{self.puerto}/health"

    def arrancar(self):
        self.servidor = ThreadingHTTPServer(("127.0.0.1", self.puerto), self._manejador)
        self.servidor.daemon_threads = True
        threading.Thread(target=self.servidor.serve_forever, args=(0.05,), daemon=True).start()
        return self

    def parar(self):
        if self.servidor:
            self.servidor.shutdown()
            self.servidor.server_close()


class BrazoFalso:
    """Apunta lo que le piden. Lo que necesita permiso solo se hace con una ficha válida, y una sola vez."""
    CON_PERMISO = {"paquetes.instalar", "paquetes.quitar", "paquetes.actualizar", "equipo.controladores",
                   "paquetes.instalar_oficial",
                   "comunicar.enviar"}

    REVISION = {"instalables": ["firmware-realtek"], "con_llave": ["nvidia-driver"], "no_disponibles": ["firmware-raro"],
                "sin_controlador": ["Broadcom BCM4360 (red)"], "arranque_seguro": True}
    CON_CLAVE = {"Casa": "buena-clave-123"}  # redes que piden contraseña → la buena

    def __init__(self, falla=None):
        self.llamadas, self.fichas, self.falla = [], {}, falla
        self.revision = json.loads(json.dumps(self.REVISION))
        self.al_paso = None
        self.claves = []  # (red, clave) que llegaron a conectar_wifi: solo para comprobarlo en las pruebas

    async def conectar_wifi(self, red, clave):
        self.claves.append((red, clave))
        self.llamadas.append(("red.conectar+clave", {"red": red}, None))
        if self.CON_CLAVE.get(red) == clave:
            return {"ok": True, "texto": f"Conectado a «{red}».", "deshacer": {"herramienta": "red", "accion": "conectar",
                                                                               "args": {"red": "Oficina"}}}
        return {"ok": False, "motivo": "clave", "texto": f"La contraseña de «{red}» no vale. Escríbela otra vez."}

    async def permiso(self, verbo, args):
        ficha = secrets.token_hex(8)
        self.fichas[ficha] = (verbo, json.dumps(args, sort_keys=True))
        return ficha

    async def hacer(self, verbo, args, ficha=None):
        if self.falla:
            raise self.falla
        # bajar una IA necesita el «sí»; cancelarla, no
        if verbo in self.CON_PERMISO or (verbo == "equipo.mejorar_ia" and args.get("que") != "cancelar"):
            if self.fichas.pop(ficha, None) != (verbo, json.dumps(args, sort_keys=True)):
                self.llamadas.append(("RECHAZADO", verbo, args))
                return {"ok": False, "texto": "Sin permiso no lo hago."}
        self.llamadas.append((verbo, args, ficha))
        if verbo == "equipo.mejorar_ia":
            return {"ok": True, "texto": "Hecho.", "datos": {"vigilar": args.get("que") != "cancelar"}}
        if verbo == "equipo.diagnosticar" and "controlador" in str(args.get("que", "")):
            return {"ok": True, "texto": "He revisado el equipo.", "datos": self.revision}
        if verbo == "red.conectar" and args.get("red") in self.CON_CLAVE:
            return {"ok": False, "motivo": "clave", "texto": "Esa red pide contraseña."}
        if self.al_paso and verbo in self.CON_PERMISO:
            self.al_paso(f"Trabajando en {verbo}…", 0.5)
            await asyncio.sleep(0)
        textos = {"apps.abrir": f"Abierto {args.get('nombre')}.", "sistema.volumen": "Volumen más alto.",
                  "paquetes.instalar": f"Instalado {args.get('nombre')}.", "paquetes.quitar": f"Quitado {args.get('nombre')}.",
                  "red.apagar": "Wifi apagado.", "red.encender": "Wifi encendido."}
        respuesta = {"ok": True, "texto": textos.get(verbo, "Hecho.")}
        if verbo == "red.apagar":
            respuesta["deshacer"] = {"herramienta": "red", "accion": "encender", "args": {}}
        return respuesta

    def hechas(self, verbo=None):
        return [l for l in self.llamadas if l[0] != "RECHAZADO" and (verbo is None or l[0] == verbo)]

    # ── la terminal con permiso (JC 27/11): como el brazo de verdad, el permiso de root solo con el código de esa orden
    tiene_root = True
    salidas_root = None   # [(código de salida, lo que salió), …] para las órdenes de root, por orden

    async def terminal_reto(self, orden, codigo):
        self.retos = getattr(self, "retos", {})
        self.retos[orden] = codigo
        self.llamadas.append(("terminal.reto", {"orden": orden}, None))
        return True

    async def terminal_root(self, orden, codigo):
        retos = getattr(self, "retos", {})
        if retos.pop(orden, None) != codigo:
            self.llamadas.append(("RECHAZADO", "terminal.root", {"orden": orden}))
            return {"ok": False, "motivo": "codigo", "texto": "El código no coincide."}
        self.llamadas.append(("terminal.root", {"orden": orden}, None))
        codigo_salida, salida = (self.salidas_root or [(0, "hecho")]).pop(0) if self.salidas_root != [] else (0, "")
        return {"ok": codigo_salida == 0, "texto": "Orden ejecutada.",
                "datos": {"codigo_salida": codigo_salida, "salida": salida}}

    async def terminal_parar(self):
        self.llamadas.append(("terminal.parar", {}, None))
        return {"ok": True, "texto": ""}

    # ── el nivel de una cuenta estándar (JC 29/11): como el brazo de verdad, solo con el código que se dejó antes
    async def cuenta_reto(self, cuenta, nivel, codigo):
        self.retos = getattr(self, "retos", {})
        self.retos[("cuentas", cuenta, nivel)] = codigo
        self.llamadas.append(("cuentas.reto", {"cuenta": cuenta, "nivel": nivel}, None))
        return True

    async def cuenta_nivel(self, cuenta, nivel, codigo):
        if getattr(self, "retos", {}).pop(("cuentas", cuenta, nivel), None) != codigo:
            self.llamadas.append(("RECHAZADO", "cuentas.nivel", {"cuenta": cuenta, "nivel": nivel}))
            return {"ok": False, "motivo": "cuenta_codigo", "texto": "El código no coincide."}
        self.llamadas.append(("cuentas.nivel", {"cuenta": cuenta, "nivel": nivel}, None))
        return {"ok": True, "texto": "Listo."}


class ClientePrueba:
    def __init__(self, ruta, soy="prueba"):
        self.ruta, self.soy, self.recibido = ruta, soy, []
        self._nuevo = asyncio.Event()

    async def __aenter__(self):
        self.lector, self.escritor = await asyncio.open_unix_connection(self.ruta)
        self._tarea = asyncio.create_task(self._leer())
        await self.mandar({"tipo": "hola", "soy": self.soy})
        await self.esperar(lambda m: m["tipo"] == "estado")
        return self

    async def __aexit__(self, *a):
        self._tarea.cancel()
        self.escritor.close()

    async def _leer(self):
        while linea := await self.lector.readline():
            m = json.loads(linea)
            m["_t"] = time.monotonic()
            self.recibido.append(m)
            self._nuevo.set()

    async def mandar(self, msg):
        self.escritor.write((json.dumps(msg) + "\n").encode())
        await self.escritor.drain()

    async def pedir(self, texto, origen="texto"):
        self.recibido.clear()
        await self.mandar({"tipo": "pedido", "texto": texto, "origen": origen})

    async def esperar(self, cond, espera=5.0, desde=0):
        """Espera el primer mensaje (desde la posición `desde`) que cumple `cond`. Falla la prueba si no llega."""
        limite = time.monotonic() + espera
        while True:
            for m in self.recibido[desde:]:
                if cond(m):
                    return m
            falta = limite - time.monotonic()
            if falta <= 0:
                raise AssertionError(f"no llegó a tiempo; recibido: {[ (m['tipo'], m.get('texto', m.get('estado'))) for m in self.recibido]}")
            self._nuevo.clear()
            try:
                await asyncio.wait_for(self._nuevo.wait(), falta)
            except TimeoutError:
                pass

    def tarjetas(self, clase=None):
        return [m for m in self.recibido if m["tipo"] == "tarjeta" and (clase is None or m["clase"] == clase)]

    def textos(self):
        """Todo lo que una persona leería u oiría (sin el eco de su propia frase)."""
        salida = []
        for m in self.recibido:
            if m["tipo"] in ("tarjeta", "paso", "trozo", "decir"):
                salida.append(m.get("texto", ""))
                salida.extend(m.get("detalle") or [])
        return salida
