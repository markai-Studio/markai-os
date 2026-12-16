# SPDX-License-Identifier: GPL-3.0-or-later
"""Robustez de la IA con el registro del Asus del 19/11 (JC esperaba ~40 s y oía «no lo sé hacer»).

  1. Gemini saturado (cabecera que no llega, 503 «high demand»): no se prueba su otro modelo en el mismo pedido;
     Gemini entero descansa (5 min, luego más) y los pedidos van directos a Groq. Con Groq de reserva, Gemini espera
     su cabecera 10 s y no 20.
  2. Groq inventa nombres («communicar», «exec», «web.run») y lo dice DENTRO del stream: «communicar» → comunicar;
     «exec» y «web.run» nunca hacen nada (se le dice una vez cuáles tiene) y no apartan a Groq 5 minutos.
  3. Si la IA falla tras hacer algo en el pedido, se dice lo hecho («Lo que sí hice: …»), no «no lo sé hacer».
  4. La IA del equipo (Qwen en llama.cpp) solo acepta un sistema al principio: el resto va como nota.
  5. Plan B: antes de aceptar un «no puedo», una vez, las acciones más parecidas de la lista cerrada (nunca graves).

Uso: python3 -m unittest prueba_robustez1911     (desde v3/nucleo)
"""
import json
import time
import unittest
from unittest import mock

import dobles  # noqa: F401
from dobles import ServidorIA
import enrutador
import frases
import herramientas
import puente as puente_mod
from puente import NadieDisponible, Proveedor, Puente
from prueba_nucleo import Base, herramienta, nube


async def llaves(nombre):
    return f"llave-de-{nombre}"


def _local(s):
    return Proveedor("local", s.url, ["local"], local=True, salud=s.salud)


def _gemini(s, **k):
    return Proveedor("gemini", s.url, ["lite", "flash"], llave="gemini", **k)


def _groq(s):
    return Proveedor("groq", s.url, ["gpt-oss"], llave="groq")


def _error_groq(nombre, generada=None):
    error = {"message": "Tool call validation failed: tool call validation failed: attempted to call tool "
                        f"'{nombre}' which was not in request.tools",
             "type": "invalid_request_error", "code": "tool_use_failed"}
    if generada is not None:
        error["failed_generation"] = generada
    return error


def texto(eventos):
    return "".join(e[1] for e in eventos if e[0] == "texto")


class ConServidores(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.servidores = []

    def tearDown(self):
        for s in self.servidores:
            s.parar()

    def ia(self, *a, **k):
        s = ServidorIA(*a, **k).arrancar()
        self.servidores.append(s)
        return s

    async def pedir(self, puente, mensajes=None, lista=None):
        mensajes = mensajes or [{"role": "user", "content": "hola"}]
        return [ev async for ev in puente.responder(mensajes, lista if lista is not None else [])
                if ev[0] != "intento"]


# ───────────────── 1. Gemini saturado: descanso y directo a Groq ─────────────────
class GeminiSaturada(ConServidores):
    async def test_503_no_prueba_el_otro_modelo_y_descansa(self):
        g, q = self.ia(modo="503"), self.ia(texto="De Groq.")
        gem = _gemini(g)
        puente = Puente([gem, _groq(q)], leer_llave=llaves)
        with self.assertLogs("markai.nucleo", "INFO") as reg:
            self.assertEqual(texto(await self.pedir(puente)), "De Groq.")
        self.assertEqual([p["cuerpo"]["model"] for p in g.pedidos], ["flash"], "el otro modelo no se prueba (lupa 2: el grande va primero)")
        self.assertTrue(any("saturada" in l and "5 min" in l for l in reg.output), reg.output)
        self.assertAlmostEqual(gem.fuera_hasta - time.monotonic(), puente_mod.DESCANSO_SATURADA, delta=5)
        # los pedidos siguientes, directos a Groq (cero esperas con Gemini)
        for _ in range(3):
            self.assertEqual(texto(await self.pedir(puente)), "De Groq.")
        self.assertEqual(len(g.pedidos), 1)
        self.assertEqual(len(q.pedidos), 4)
        self.assertEqual(gem.estado, "desconocido", "descansar no es «caída» (la nube sigue lista para la cara)")

    async def test_el_descanso_crece_y_se_olvida_al_ir_bien(self):
        g, q = self.ia(modo="503"), self.ia(texto="De Groq.")
        gem = _gemini(g)
        puente = Puente([gem, _groq(q)], leer_llave=llaves)
        descansos = []
        for _ in range(4):
            await self.pedir(puente)
            descansos.append(round(gem.fuera_hasta - time.monotonic()))
            gem.fuera_hasta = 0.0   # pasó el descanso
        self.assertEqual([round(d / 60) for d in descansos], [5, 10, 15, 15], "crece y tiene techo")
        g.modo, g.texto = "ok", "De Gemini."
        self.assertEqual(texto(await self.pedir(puente)), "De Gemini.")
        self.assertEqual(gem.racha, 0)

    async def test_cabecera_que_no_llega_va_a_groq_sin_probar_el_otro(self):
        g, q = self.ia(modo="callado"), self.ia(texto="De Groq.")
        gem = _gemini(g, espera_primer=0.3)
        puente = Puente([gem, _groq(q)], leer_llave=llaves)
        inicio = time.monotonic()
        self.assertEqual(texto(await self.pedir(puente)), "De Groq.")
        self.assertLess(time.monotonic() - inicio, 3)
        self.assertEqual(len(g.pedidos), 1, "lite no llegó a tiempo: 3.6 no se prueba (mismo servicio)")
        # Asus 04/12: una tardanza sola descansa 1 min (no 5); si se repite, 5, 10, 15
        self.assertAlmostEqual(gem.fuera_hasta - time.monotonic(), puente_mod.DESCANSO_LENTO, delta=5)
        descansos = []
        for _ in range(3):
            gem.fuera_hasta = 0.0
            await self.pedir(puente)
            descansos.append(round((gem.fuera_hasta - time.monotonic()) / 60))
        self.assertEqual(descansos, [5, 10, 15])

    async def test_sin_groq_sigue_como_antes(self):
        """Sin otra nube, Gemini no descansa 5 min (la del equipo es mucho más lenta que esperarla)."""
        g, eq = self.ia(modo="503"), self.ia(texto="Del equipo.")
        gem = _gemini(g)
        puente = Puente([gem, _local(eq)], leer_llave=llaves)
        self.assertEqual(texto(await self.pedir(puente)), "Del equipo.")
        self.assertEqual((gem.racha, gem.fuera_hasta), (0, 0.0))

    async def test_con_groq_espera_menos_la_cabecera(self):
        g, q = self.ia(texto="De Gemini."), self.ia(texto="De Groq.")
        gem = Proveedor("gemini", g.url, ["lite"], llave="gemini")
        self.assertEqual(gem.espera_primer, puente_mod.ESPERA_GEMINI)
        esperas = []
        abrir = puente_mod._abrir

        async def espia(url, cuerpo=None, cabeceras=None, espera=8.0, local=False):
            esperas.append(espera)
            return await abrir(url, cuerpo, cabeceras, espera, local)
        with mock.patch.object(puente_mod, "_abrir", espia):
            await self.pedir(Puente([gem, _groq(q)], leer_llave=llaves))
            await self.pedir(Puente([gem], leer_llave=llaves))
        self.assertEqual(esperas, [puente_mod.ESPERA_GEMINI_RESERVA, puente_mod.ESPERA_GEMINI])
        self.assertLessEqual(puente_mod.ESPERA_GEMINI_RESERVA, 10)


# ───────────────── 2. Nombres inventados por Groq ─────────────────
class NombresInventados(ConServidores):
    LISTA = None

    def setUp(self):
        super().setUp()
        self.lista = herramientas.para("nube", ["comunicar", "archivos", "markai"])

    async def test_communicar_dentro_del_stream_se_rescata(self):
        q = self.ia()
        q.guion = ["errorsse:" + json.dumps(_error_groq("communicar", json.dumps(
            {"name": "communicar", "arguments": {"accion": "whatsapp", "para": "Amores", "texto": "ya voy"}})))]
        eventos = await self.pedir(Puente([_groq(q)], leer_llave=llaves), lista=self.lista)
        llamadas = [e[1] for e in eventos if e[0] == "llamada"]
        self.assertEqual(len(llamadas), 1)
        self.assertEqual(llamadas[0]["nombre"], "comunicar")
        self.assertEqual(json.loads(llamadas[0]["args"])["accion"], "whatsapp")
        self.assertEqual(len(q.pedidos), 1)

    def test_genericos_nunca_se_rescatan(self):
        for nombre, generada in (("exec", '{"name": "exec", "arguments": {"cmd": "rm -rf ~"}}'),
                                 ("web.run", '{"name": "web.run", "arguments": {"q": "x"}}'),
                                 ("python", None), ("bash", None)):
            with self.subTest(nombre=nombre):
                llamada, pista = puente_mod.rescatar_llamada(json.dumps({"error": _error_groq(nombre, generada)}),
                                                             self.lista)
                self.assertIsNone(llamada)
                self.assertIn(f"«{nombre}» no es una herramienta", pista)

    def test_cuerpo_troceado_tambien_se_lee(self):
        """El 400 llega con los tamaños del «chunked» alrededor («c8 {…} 0»): antes no se entendía y no se rescataba."""
        cuerpo = json.dumps({"error": _error_groq("communicar", '{"name": "communicar", "arguments": {}}')})
        llamada, _ = puente_mod.rescatar_llamada(f"{len(cuerpo):x}\r\n{cuerpo}\r\n0\r\n\r\n", self.lista)
        self.assertEqual(llamada["nombre"], "comunicar")

    async def test_exec_no_hace_nada_ni_aparta_a_groq(self):
        q, eq = self.ia(texto="Listo."), self.ia(texto="Del equipo.")
        q.guion = ["errorsse:" + json.dumps(_error_groq("exec")), "errorsse:" + json.dumps(_error_groq("exec"))]
        groq = _groq(q)
        eventos = await self.pedir(Puente([groq, _local(eq)], leer_llave=llaves), lista=self.lista)
        self.assertEqual([e for e in eventos if e[0] == "llamada"], [])
        self.assertEqual(len(q.pedidos), 2, "una vez se le dice cuáles tiene; la segunda, a otra")
        self.assertIn("«exec» no es una herramienta", json.dumps(q.pedidos[1]["cuerpo"]["messages"][-1],
                                                                 ensure_ascii=False))
        self.assertEqual(texto(eventos), "Del equipo.")
        self.assertEqual((groq.fallos, groq.fuera_hasta), (0, 0.0), "culpa del pedido, no de Groq")


# ───────────────── 4. La IA del equipo: un solo sistema, al principio ─────────────────
class UnSoloSistema(ConServidores):
    def test_los_demas_sistemas_pasan_a_nota(self):
        mensajes = [{"role": "system", "content": "fijo"}, {"role": "system", "content": "ficha"},
                    {"role": "user", "content": "hola"}, {"role": "system", "content": "pista"}]
        normal = puente_mod.para_el_equipo(mensajes)
        self.assertEqual([m["role"] for m in normal], ["system", "user", "user", "user"])
        self.assertEqual(normal[0], mensajes[0], "lo fijo no cambia (sigue guardado en su memoria)")
        self.assertIn("ficha", normal[1]["content"])

    async def test_reserva_a_mitad_de_pedido_con_ficha_y_pista(self):
        """Asus 19/11 16:31: Gemini lenta, Groq «exec» (con su pista como sistema) y la del equipo 500 Jinja."""
        q, eq = self.ia(), self.ia(texto="Del equipo.")
        eq.solo_un_sistema = True
        q.guion = ["errorsse:" + json.dumps(_error_groq("exec"))] * 2
        mensajes = [{"role": "system", "content": "Eres Markai."}, {"role": "system", "content": "Ficha: Juan."},
                    {"role": "user", "content": "baja una foto de Michael Jordan y ábrela"},
                    {"role": "assistant", "content": None, "tool_calls": [
                        {"id": "c1", "type": "function", "function": {"name": "web", "arguments": "{}"}}]},
                    {"role": "tool", "tool_call_id": "c1", "content": "Guardada en Imágenes."}]
        lista = herramientas.para("nube", ["web", "archivos", "markai"])
        eventos = await self.pedir(Puente([_groq(q), _local(eq)], leer_llave=llaves), mensajes, lista)
        self.assertEqual(texto(eventos), "Del equipo.")
        enviados = eq.pedidos[-1]["cuerpo"]["messages"]
        self.assertEqual([i for i, m in enumerate(enviados) if m["role"] == "system"], [0])


# ───────────────── 3. Lo hecho se dice aunque la IA falle después ─────────────────
class LoHechoSeDice(Base):
    def proveedores(self):
        self.ia = ServidorIA(texto="Listo.").arrancar()
        return [nube("groq", self.ia)]

    async def test_si_la_ia_falla_tras_hacer_algo_se_dice_lo_hecho(self):
        self.ia.guion = [herramienta("apps", {"accion": "abrir", "nombre": "firefox"}), "503"]
        await self.cara.pedir("me preparas lo del navegador para trabajar")
        m = await self.final()
        self.assertEqual([h[0] for h in self.brazo.hechas()], ["apps.abrir"])
        self.assertEqual(m["clase"], "respuesta")
        self.assertTrue(m["texto"].startswith("Lo que sí hice:"), m["texto"])
        self.assertNotIn(frases.frase("sin_cerebro"), m["texto"])

    async def test_sin_hacer_nada_sigue_el_aviso_de_siempre(self):
        self.ia.guion = ["503"]
        await self.cara.pedir("me preparas lo del navegador para trabajar")
        m = await self.final()
        self.assertEqual(m["clase"], "no_entendi")


# ───────────────── 5. Plan B ─────────────────
class PlanB(Base):
    def proveedores(self):
        self.ia = ServidorIA(texto="Lo siento, no puedo abrir archivos de tu equipo.").arrancar()
        return [nube("groq", self.ia)]

    def notas(self):
        return list(dict.fromkeys(m["content"] for p in self.ia.pedidos for m in p["cuerpo"]["messages"]
                                  if m["role"] == "user" and "antes de decir que no" in str(m["content"])))

    async def test_un_no_puedo_recibe_las_acciones_parecidas_una_vez(self):
        pedido = "muéstrame la imagen del basquetbolista que bajaste"
        cerca = enrutador.cercanas(pedido)
        self.assertTrue(cerca)
        await self.cara.pedir(pedido)
        await self.final()
        self.assertEqual(len(self.ia.pedidos), 2, "una sola vuelta más")
        self.assertEqual(len(self.notas()), 1)
        for v, a, _ in cerca:
            self.assertIn(f"{v} accion={a}", self.notas()[0])
            self.assertIn(v, [d["function"]["name"] for d in self.ia.pedidos[1]["cuerpo"]["tools"]])

    async def test_con_plan_b_hace_la_accion(self):
        self.ia.guion = ["ok", herramienta("apps", {"accion": "abrir", "nombre": "firefox"}), "ok"]
        self.ia.texto = "No puedo abrir eso."
        await self.cara.pedir("ponme delante el navegador de internet")
        await self.final()
        self.assertEqual([h[0] for h in self.brazo.hechas()], ["apps.abrir"])
        self.assertEqual(len(self.notas()), 1)

    def test_lo_grave_no_tiene_plan_b(self):
        for pedido in ("vacía la papelera", "borra el archivo de la carta", "apaga el equipo", "olvida todo lo mío"):
            with self.subTest(pedido=pedido):
                self.assertEqual(enrutador.cercanas(pedido), [])

    def test_nunca_sugiere_algo_grave(self):
        import capacidades
        vistos = 0
        for c in capacidades.CAPS:
            for ejemplo in (c.ejemplos[:2] if c.visible else ()):
                for v, a, _ in enrutador.cercanas(ejemplo):
                    vistos += 1
                    self.assertFalse(enrutador.grave(capacidades.DE_VISTA[(v, a)]), (ejemplo, v, a))
        self.assertGreater(vistos, 100)

    def test_el_taller_solo_en_modo_agente(self):
        # revisión 20/11: el plan B colaba la caja del taller fuera del modo agente
        for pedido in ("ejecuta el script suma.py", "escribe un programa que sume", "calcula la suma con un programa"):
            with self.subTest(pedido=pedido):
                self.assertNotIn("taller", [v for v, _, _ in enrutador.cercanas(pedido)])
                self.assertIn("taller", [v for v, _, _ in enrutador.cercanas(pedido, taller=True)])

    async def test_el_plan_b_no_manda_el_taller_fuera_del_modo_agente(self):
        self.assertFalse(self.nucleo.modo_agente)
        await self.cara.pedir("ejecuta el script suma.py")
        await self.final()
        self.assertEqual(len(self.ia.pedidos), 2, "hubo plan B")
        for p in self.ia.pedidos:
            self.assertNotIn("taller", [d["function"]["name"] for d in p["cuerpo"].get("tools", [])])
        self.assertNotIn("taller accion=", " ".join(self.notas()))

if __name__ == "__main__":
    unittest.main()
