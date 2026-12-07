# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de Claude por su puerta propia (claude.py) y del gasto de la IA de pago (gasto.py), con un servidor falso
de Anthropic en 127.0.0.1. Nunca la API de verdad ni llaves de verdad.

Uso: python3 -m unittest prueba_claude     (desde v3/nucleo)
"""
import asyncio
import json
import logging
import pathlib
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import dobles  # noqa: F401
from dobles import ServidorIA

import claude
import frases
import gasto
import puente as puente_mod
import rutas
from claude import ProveedorClaude
from puente import Proveedor, Puente

LLAVE = "llave-falsa-de-prueba-123456"
HERRAMIENTAS = [{"type": "function", "function": {"name": "apps", "description": "Abrir programas",
                                                  "parameters": {"type": "object", "properties": {
                                                      "accion": {"type": "string", "enum": ["abrir"]},
                                                      "nombre": {"type": "string"}}}}},
                {"type": "function", "function": {"name": "web", "description": "La web",
                                                  "parameters": {"type": "object", "properties": {}}}}]


async def llaves(nombre):
    return LLAVE


def sse(*eventos):
    return ("sse", list(eventos))


def texto_sse(texto, entra=100, sale=10, lee=0, escribe=0, fin="end_turn"):
    """Una respuesta de texto como la manda Anthropic (con el pensar delante, que no se ve)."""
    return sse({"type": "message_start", "message": {"usage": {"input_tokens": entra, "output_tokens": 1,
                                                               "cache_read_input_tokens": lee,
                                                               "cache_creation_input_tokens": escribe}}},
               {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}},
               {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "f1"}},
               {"type": "content_block_stop", "index": 0},
               {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
               *[{"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": t}}
                 for t in (texto[:3], texto[3:])],
               {"type": "content_block_stop", "index": 1},
               {"type": "message_delta", "delta": {"stop_reason": fin}, "usage": {"output_tokens": sale}},
               {"type": "message_stop"})


def llamada_sse(nombre, args, id_="toolu_1", texto="Vale. "):
    js = json.dumps(args)
    return sse({"type": "message_start", "message": {"usage": {"input_tokens": 50, "output_tokens": 1}}},
               {"type": "ping"},
               {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}},
               {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "pienso"}},
               {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "FIRMA"}},
               {"type": "content_block_stop", "index": 0},
               {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
               {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": texto}},
               {"type": "content_block_stop", "index": 1},
               {"type": "content_block_start", "index": 2,
                "content_block": {"type": "tool_use", "id": id_, "name": nombre, "input": {}}},
               {"type": "content_block_delta", "index": 2, "delta": {"type": "input_json_delta", "partial_json": js[:7]}},
               {"type": "content_block_delta", "index": 2, "delta": {"type": "input_json_delta", "partial_json": js[7:]}},
               {"type": "content_block_stop", "index": 2},
               {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 30}},
               {"type": "message_stop"})


class Anthropic:
    """Servidor falso con la forma de api.anthropic.com/v1: guion de respuestas, una por petición."""

    def __init__(self):
        self.guion, self.pedidos, self.salud = [], [], []
        dueño = self

        class Manejador(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                dueño.salud.append({"ruta": self.path, "cabeceras": dict(self.headers)})
                self._todo(200, {"data": [{"id": "claude-haiku-5-5"}]})

            def do_POST(self):
                cuerpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                dueño.pedidos.append({"ruta": self.path, "cabeceras": dict(self.headers), "cuerpo": cuerpo})
                paso = dueño.guion.pop(0) if dueño.guion else texto_sse("Hola.")
                if paso[0] == "sse":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    for ev in paso[1]:
                        self.wfile.write(f"event: {ev['type']}\ndata: {json.dumps(ev)}\n\n".encode())
                        self.wfile.flush()
                    self.close_connection = True
                elif paso[0] == "json":
                    self._todo(200, paso[1])
                else:   # ("estado", código, cuerpo, cabeceras)
                    self._todo(paso[1], paso[2], paso[3] if len(paso) > 3 else {})

            def _todo(self, codigo, datos, extra=None):
                crudo = json.dumps(datos).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(crudo)))
                self.send_header("Connection", "close")
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(crudo)
                self.close_connection = True

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.url = f"http://127.0.0.1:{self.servidor.server_address[1]}/v1"
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def parar(self):
        self.servidor.shutdown()
        self.servidor.server_close()


def gratis(s):
    return Proveedor("groq", s.url, ["g1"], llave="groq")


async def todo(p, mensajes=None, herramientas=None, fuerte=False):
    return [ev async for ev in p.responder(mensajes or [{"role": "system", "content": "Eres Markai."},
                                                        {"role": "user", "content": "hola"}],
                                           herramientas or [], fuerte=fuerte) if ev[0] != "intento"]


def dicho(eventos):
    return "".join(e[1] for e in eventos if e[0] == "texto")


class Base(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.api = Anthropic()
        self.otra = ServidorIA(texto="Gratis.").arrancar()
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="markai-claude-"))
        self.cuenta = self.dir / "cuenta.json"
        self.cuenta.write_text(json.dumps({"tope_mes": 20}))

    def tearDown(self):
        self.api.parar()
        self.otra.parar()

    def claude(self, modelos=("claude-haiku-5-5", "claude-sonnet-5-5")):
        return ProveedorClaude("propia", self.api.url, list(modelos), llave="propia")

    def puente(self, *extra):
        return Puente([self.claude(), gratis(self.otra), *extra], leer_llave=llaves, datos=self.dir / "datos",
                      cuenta=self.cuenta)


class FormatoDeLaPeticion(Base):
    async def test_cabeceras_cache_y_herramientas(self):
        p = self.puente()
        mensajes = [{"role": "system", "content": "Instrucciones fijas de Markai." * 40},
                    {"role": "system", "content": "Ficha: Ana."},
                    {"role": "user", "content": "abre la calculadora"},
                    {"role": "assistant", "content": None, "tool_calls": [
                        {"id": "l1", "type": "function", "function": {"name": "apps",
                                                                      "arguments": '{"accion": "abrir"}'}}]},
                    {"role": "tool", "tool_call_id": "l1", "content": "Abierta."},
                    {"role": "system", "content": "Ojo: «x» no es una herramienta."}]
        eventos = await todo(p, mensajes, HERRAMIENTAS)
        self.assertEqual(dicho(eventos), "Hola.")
        pedido = self.api.pedidos[0]
        c, cab = pedido["cuerpo"], {k.lower(): v for k, v in pedido["cabeceras"].items()}
        self.assertEqual(pedido["ruta"], "/v1/messages")
        self.assertEqual(cab["x-api-key"], LLAVE)
        self.assertEqual(cab["anthropic-version"], "2023-06-01")
        self.assertNotIn("authorization", cab, "la llave va solo en x-api-key")
        self.assertEqual(c["model"], "claude-haiku-5-5")
        self.assertTrue(c["stream"])
        self.assertGreaterEqual(c["max_tokens"], claude.TOPE_MINIMO, "pensar gasta del mismo tope")
        self.assertNotIn("temperature", c, "Haiku/Sonnet 5.5 dan 400 con temperature")
        self.assertEqual(c["output_config"], {"effort": "low"})
        # lo fijo, con la marca de caché: las herramientas (la última) y las instrucciones
        self.assertEqual([t["name"] for t in c["tools"]], ["apps", "web"])
        self.assertIn("input_schema", c["tools"][0])
        self.assertNotIn("cache_control", c["tools"][0])
        self.assertEqual(c["tools"][-1]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(c["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(c["system"][1], {"type": "text", "text": "Ficha: Ana."})
        marcas = json.dumps(c).count('"cache_control"')
        self.assertLessEqual(marcas, 4, "la API acepta 4 marcas como mucho")
        # llamadas y resultados nativos; el sistema de a mitad, como nota; lo último también se guarda
        roles = [m["role"] for m in c["messages"]]
        self.assertEqual(roles, ["user", "assistant", "user"])
        uso = c["messages"][1]["content"][-1]
        self.assertEqual(uso, {"type": "tool_use", "id": "l1", "name": "apps", "input": {"accion": "abrir"}})
        res = c["messages"][2]["content"]
        self.assertEqual(res[0], {"type": "tool_result", "tool_use_id": "l1", "content": "Abierta."})
        self.assertIn("Nota del sistema", res[1]["text"])
        self.assertEqual(res[-1]["cache_control"], {"type": "ephemeral"})

    def test_llamada_sin_resultado_y_resultado_huerfano(self):
        _, m = claude.mensajes_nativos([
            {"role": "user", "content": "hola"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "a", "type": "function", "function": {"name": "web", "arguments": "no es json"}}]},
            {"role": "user", "content": "¿y?"},
            {"role": "tool", "tool_call_id": "zzz", "content": "viejo"}])
        self.assertEqual(m[1]["content"][0]["input"], {})
        self.assertEqual(m[2]["content"][0]["tool_use_id"], "a")
        self.assertTrue(m[2]["content"][0]["is_error"])
        self.assertFalse(any(b.get("tool_use_id") == "zzz" for b in m[2]["content"]))
        self.assertTrue(any("viejo" in b.get("text", "") for b in m[2]["content"]))

    async def test_salud_con_su_cabecera(self):
        p = self.puente()
        await p.comprobar(p.proveedores[0])
        cab = {k.lower(): v for k, v in self.api.salud[0]["cabeceras"].items()}
        self.assertEqual(self.api.salud[0]["ruta"], "/v1/models")
        self.assertEqual(cab["x-api-key"], LLAVE)
        self.assertEqual(p.proveedores[0].estado, "listo")

    def test_la_lista_de_la_persona_crea_el_nativo(self):
        ruta = self.dir / "proveedores.json"
        ruta.write_text(json.dumps([{"nombre": "propia", "url": "https://api.anthropic.com/v1", "llave": "propia",
                                     "modelos": ["claude-haiku-5-5", "claude-sonnet-5-5"],
                                     "extra": {"temperature": 0.3}}]))
        lista = puente_mod.cargar_proveedores(ruta)
        self.assertIsInstance(lista[0], ProveedorClaude)
        self.assertEqual(lista[0].nombre, "propia")
        self.assertEqual(lista[0].extra, {})
        self.assertFalse(any(isinstance(p, ProveedorClaude) for p in lista[1:]))


class Respuestas(Base):
    async def test_llamada_en_trozos_y_el_pensar_vuelve(self):
        self.api.guion = [llamada_sse("apps", {"accion": "abrir", "nombre": "calculadora"}), texto_sse("Listo.")]
        p = self.puente()
        ev = await todo(p, None, HERRAMIENTAS)
        llamadas = [e[1] for e in ev if e[0] == "llamada"]
        self.assertEqual(len(llamadas), 1)
        self.assertEqual(llamadas[0]["nombre"], "apps")
        self.assertEqual(json.loads(llamadas[0]["args"]), {"accion": "abrir", "nombre": "calculadora"})
        self.assertIn(("fin", "tool_calls"), ev)
        self.assertEqual(dicho(ev), "Vale. ")
        # el paso siguiente, como lo arma el núcleo: el pensar (con su firma) vuelve delante de la llamada
        l = llamadas[0]
        mensajes = [{"role": "system", "content": "Eres Markai."}, {"role": "user", "content": "abre la calculadora"},
                    {"role": "assistant", "content": "Vale. ", "tool_calls": [
                        {"id": l["id"], "type": "function", "function": {"name": l["nombre"], "arguments": l["args"]},
                         "extra_content": l["extra"]}]},
                    {"role": "tool", "tool_call_id": l["id"], "content": "Abierta."}]
        ev2 = await todo(p, mensajes, HERRAMIENTAS)
        self.assertEqual(dicho(ev2), "Listo.")
        asistente = self.api.pedidos[1]["cuerpo"]["messages"][1]["content"]
        self.assertEqual([b["type"] for b in asistente], ["thinking", "text", "tool_use"])
        self.assertEqual(asistente[0]["signature"], "FIRMA")
        self.assertEqual(asistente[2]["id"], "toolu_1")

    async def test_sin_streaming_tambien(self):
        self.api.guion = [("json", {"content": [{"type": "text", "text": "Entero."}], "stop_reason": "end_turn",
                                    "usage": {"input_tokens": 10, "output_tokens": 2}})]
        self.assertEqual(dicho(await todo(self.puente())), "Entero.")

    async def test_se_queda_sin_tokens_pensando(self):
        self.api.guion = [sse({"type": "message_start", "message": {"usage": {"input_tokens": 5}}},
                              {"type": "message_delta", "delta": {"stop_reason": "max_tokens"},
                               "usage": {"output_tokens": 1024}}, {"type": "message_stop"})]
        ev = await todo(self.puente())
        self.assertEqual(dicho(ev), "Gratis.", "pasa a la siguiente sin decir nada técnico")


class ErroresYCaida(Base):
    async def caer(self, paso):
        self.api.guion = [paso]
        with self.assertLogs("markai.nucleo", level="INFO") as registro:
            ev = await todo(self.puente())
            logging.getLogger("markai.nucleo").info("fin")
        self.assertEqual(dicho(ev), "Gratis.")
        self.assertFalse(any(frases.tiene_prohibido(e[1]) for e in ev if e[0] == "texto"))
        self.assertNotIn(LLAVE, "\n".join(registro.output), "la llave nunca al registro")
        return ev

    async def test_401_llave_mala(self):
        await self.caer(("estado", 401, {"type": "error", "error": {"type": "authentication_error"}}))

    async def test_429_sin_cupo(self):
        await self.caer(("estado", 429, {"type": "error", "error": {"type": "rate_limit_error"}},
                         {"retry-after": "20"}))

    async def test_529_saturada(self):
        await self.caer(("estado", 529, {"type": "error", "error": {"type": "overloaded_error"}}))

    async def test_overloaded_dentro_del_stream(self):
        await self.caer(sse({"type": "message_start", "message": {"usage": {"input_tokens": 5}}},
                            {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}))

    async def test_400_no_salta_a_sonnet_sin_permiso(self):
        await self.caer(("estado", 400, {"type": "error", "error": {"type": "invalid_request_error"}}))
        self.assertEqual([x["cuerpo"]["model"] for x in self.api.pedidos], ["claude-haiku-5-5"])


class ElegirModelo(Base):
    async def test_haiku_por_defecto_aunque_sea_el_modo_agente(self):
        await todo(self.puente(), fuerte=True)
        self.assertEqual(self.api.pedidos[0]["cuerpo"]["model"], "claude-haiku-5-5")

    async def test_sonnet_para_lo_dificil_si_lo_permite(self):
        gasto.guardar_cuenta(self.cuenta, claude_modelo="auto")
        p = self.puente()
        await todo(p)
        await todo(p, fuerte=True)
        largo = [{"role": "user", "content": "organiza todo"}] + [
            m for i in range(4) for m in (
                {"role": "assistant", "content": "", "tool_calls": [
                    {"id": f"x{i}", "type": "function", "function": {"name": "web", "arguments": "{}"}}]},
                {"role": "tool", "tool_call_id": f"x{i}", "content": "ok"})]
        await todo(p, largo)
        modelos = [x["cuerpo"]["model"] for x in self.api.pedidos]
        self.assertEqual(modelos, ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-sonnet-5-5"])
        self.assertEqual(self.api.pedidos[1]["cuerpo"]["output_config"], {"effort": "medium"})

    async def test_siempre_sonnet(self):
        gasto.guardar_cuenta(self.cuenta, claude_modelo="sonnet")
        await todo(self.puente())
        self.assertEqual(self.api.pedidos[0]["cuerpo"]["model"], "claude-sonnet-5-5")


class Gasto(Base):
    def test_precios_con_cache(self):
        # Haiku, por millón: entrada normal 0,10 · salida 0,50 · leído de la caché 0,01 · escrito en ella 0,125
        self.assertAlmostEqual(gasto.costo("claude-haiku-5-5", 10_000, 10_000, 10_000, 10_000), 0.00735)
        self.assertAlmostEqual(gasto.costo("claude-sonnet-5-5", 1e6, 0, 1e6, 0), 2.20)
        self.assertEqual(gasto.precio("claude-haiku-5-5", 150_000).entra, 0.50, "más de 100K: la otra tarifa")
        self.assertEqual(gasto.precio("modelo-raro"), gasto.PRECIO_DESCONOCIDO)

    async def test_cuenta_tokens_y_cache_por_proveedor(self):
        self.api.guion = [texto_sse("Hola.", entra=1000, sale=500, lee=10_000, escribe=2000)]
        p = self.puente()
        await todo(p)
        g = p.contador.estado()
        esperado = (1000 * 0.10 + 500 * 0.50 + 10_000 * 0.01 + 2000 * 0.125) / 1e6
        self.assertAlmostEqual(g["usd"], esperado)
        self.assertAlmostEqual(g["usd_dia"], esperado)
        self.assertEqual(g["proveedores"]["propia"], {"entra": 1000, "sale": 500, "cache_lee": 10_000,
                                                      "cache_escribe": 2000, "usd": round(esperado, 6)})
        otro = Puente([self.claude()], leer_llave=llaves, datos=self.dir / "datos", cuenta=self.cuenta)
        self.assertAlmostEqual(otro.gastado_mes(), esperado, msg="sobrevive a un reinicio")

    async def test_avisos_al_50_y_80_y_al_tope_pasa_a_la_gratis(self):
        gasto.guardar_cuenta(self.cuenta, tope_mes=0.001)   # 1 décima de centavo
        paso = lambda: texto_sse("Pago.", entra=3000, sale=0)   # 0,0003 US$ cada vez  # noqa: E731
        self.api.guion = [paso() for _ in range(5)]
        p = self.puente()
        avisos = []
        for _ in range(5):
            ev = await todo(p)
            avisos += [e[1] for e in ev if e[0] == "aviso_gasto"]
        self.assertEqual(len(avisos), 2, avisos)
        self.assertIn("50 %", avisos[0])
        self.assertIn("80 %", avisos[1])
        self.assertEqual(len(self.api.pedidos), 4, "al llegar al tope deja la de pago")
        ev = await todo(p)
        self.assertEqual(dicho(ev), "Gratis.")
        self.assertNotIn("tope_mes", [e[0] for e in ev], "el tope se dice una vez")
        self.assertFalse(any(frases.tiene_prohibido(a) for a in avisos))

    def test_resumen_en_dolares_y_pesos(self):
        c = gasto.Contador(self.dir / "d")
        c.apuntar("propia", "claude-sonnet-5-5", 1_000_000, 100_000)   # 2 + 1 = 3 US$
        texto = gasto.resumen(c, self.cuenta)
        self.assertIn("3 dólares", texto)
        self.assertIn("13.500 pesos", texto)   # 4.500 pesos por dólar por defecto
        self.assertIn("20 dólares", texto)
        self.assertIn("15 %", texto)
        gasto.guardar_cuenta(self.cuenta, tasa_cop=4000)
        self.assertIn("12.000 pesos", gasto.resumen(c, self.cuenta))
        self.assertFalse(frases.tiene_prohibido(texto))
        vacio = gasto.Contador(self.dir / "otro")
        self.assertIn("gratis", gasto.resumen(vacio, self.cuenta, de_pago=False))

    def test_lee_el_archivo_de_antes(self):
        d = self.dir / "viejo"
        d.mkdir()
        import datetime
        (d / "gasto_mes.json").write_text(json.dumps({"mes": datetime.date.today().strftime("%Y-%m"),
                                                      "euros": 4.5, "avisado": False}))
        self.assertEqual(gasto.Contador(d).mes(), 4.5)


class Frases(Base):
    def entender(self, f):
        return gasto.entender(rutas.normal(f))

    def test_lo_que_dice_la_persona(self):
        casos = {"¿Cuánto llevo gastado en la IA?": ("cuanto", None),
                 "cuánto me cuesta Claude": ("cuanto", None),
                 "Ponle un tope de 20 dólares al mes": ("tope", (20.0, "usd")),
                 "ponle un tope de 80.000 pesos": ("tope", (80000.0, "cop")),
                 "ponle un tope de 80 mil pesos a la IA": ("tope", (80000.0, "cop")),
                 "pon un tope de 12,5 dólares": ("tope", (12.5, "usd")),
                 "que no gaste más de 30 dólares al mes en la IA": ("tope", (30.0, "usd")),
                 "quita el tope": ("sin_tope", None),
                 "usa Sonnet para lo difícil": ("modelo", "auto"),
                 "puedes usar sonnet cuando haga falta": ("modelo", "auto"),
                 "usa siempre sonnet": ("modelo", "sonnet"),
                 "usa solo haiku": ("modelo", "haiku"),
                 "no uses sonnet": ("modelo", "haiku")}
        for f, (accion, valor) in casos.items():
            self.assertEqual(self.entender(f), ("gasto_ia", accion, valor), f)
        for f in ("cuánto llevo gastado este mes", "gasté 20 mil en almuerzo", "qué modelo tienes", "abre claude"):
            self.assertIsNone(self.entender(f), f)

    def test_rapido_lo_manda_aqui(self):
        import rapido
        self.assertEqual(rapido.buscar("¿Cuánto llevo gastado en la IA?"), ("gasto_ia", "cuanto", None))
        self.assertEqual(rapido.buscar("cuánto llevo gastado este mes")[:2], ("hacer", "secretaria"))

    def test_subir_pide_el_boton_y_bajar_no(self):
        c = gasto.Contador(None)
        o = gasto.orden("tope", (50, "usd"), c, self.cuenta)
        self.assertTrue(o.preguntar, "subir el tope cuesta dinero: botón")
        self.assertEqual(gasto.tope_mes(self.cuenta), 20, "nada cambia antes del sí")
        self.assertIn("50 dólares", o.aplicar())
        self.assertEqual(gasto.tope_mes(self.cuenta), 50)
        o = gasto.orden("tope", (40_000, "cop"), c, self.cuenta)   # 40.000 / 4.500 = 8,89 US$: baja, directo
        self.assertFalse(o.preguntar)
        self.assertAlmostEqual(gasto.tope_mes(self.cuenta), 8.89)
        self.assertTrue(gasto.orden("modelo", "auto", c, self.cuenta).preguntar)
        self.assertEqual(gasto.modo_modelo(self.cuenta), "haiku")
        self.assertFalse(gasto.orden("modelo", "haiku", c, self.cuenta).preguntar)
        self.assertFalse(gasto.orden("sin_tope", None, c, self.cuenta).preguntar)
        self.assertEqual(gasto.tope_mes(self.cuenta), 8.89, "el tope no se quita")



import prueba_nucleo as pn   # noqa: E402  (el núcleo de verdad con sus dobles)


class EnElNucleo(pn.Base):
    def proveedores(self):
        self.api = Anthropic()
        self.ia = ServidorIA(texto="Gratis.").arrancar()
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="markai-claude-n-"))
        self.cuenta = self.dir / "cuenta.json"
        self.cuenta.write_text(json.dumps({"tope_mes": 0.001}))
        return [ProveedorClaude("propia", self.api.url, ["claude-haiku-5-5"], llave="propia"), pn.local(self.ia)]

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.puente.cuenta = self.cuenta
        self.puente.datos = self.dir / "datos"

    def tearDown(self):
        super().tearDown()
        self.api.parar()

    async def test_cuanto_llevo_y_el_aviso(self):
        self.api.guion = [texto_sse("Pago.", entra=6000, sale=0)]   # 0,0006 de 0,001 US$: el 50 %
        await self.cara.pedir("cuéntame algo del mar")
        aviso = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso")
        self.assertIn("50 %", aviso["texto"])
        await self.final()
        await self.cara.pedir("¿Cuánto llevo gastado en la IA?")
        m = await self.final()
        self.assertIn("menos de un centavo de dólar", m["texto"])
        self.assertIn("pesos", m["texto"])
        self.assertEqual(len(self.api.pedidos), 1, "contestarlo no gasta IA")
        self.sin_crudos()

    async def test_subir_el_tope_solo_con_el_boton(self):
        await self.cara.pedir("ponle un tope de 20 dólares al mes")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("20 dólares", p["texto"])
        self.assertEqual(gasto.tope_mes(self.cuenta), 0.001)
        await self.cara.pedir("sí", origen="voz")   # cuesta dinero: un «sí» hablado no basta
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("texto") == frases.frase("boton"))
        self.assertEqual(gasto.tope_mes(self.cuenta), 0.001)
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho" and m["id"] == p["id"])
        self.assertEqual(gasto.tope_mes(self.cuenta), 20)
        self.sin_crudos()


if __name__ == "__main__":
    unittest.main()
