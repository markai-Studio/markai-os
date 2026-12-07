# SPDX-License-Identifier: GPL-3.0-or-later
"""El principio fijo de la IA del equipo (Asus 24/11).

Sin internet, un pedido sencillo tardó más de 90 s y JC lo paró. El registro: al arrancar se calentó el juego de casa
(huella 3c177…, 3.010 tokens a ~20 por segundo: 150 s) y el pedido eligió el juego «equipo» (huella 211a0…): no
estaba en el disco y el motor tuvo que leerlo todo otra vez. Además «para» no soltaba el motor: leía en lotes de
2.048 tokens y solo mira si se canceló entre lote y lote. Aquí queda fijado:
  - lo que se calienta es EXACTAMENTE el principio de cada pedido a la IA del equipo (instrucciones cortas y el juego
    corto), con red y sin ella; los otros juegos se calientan de fondo y un pedido de la persona pasa delante;
  - lo que cambia (la hora, la ficha, lo que tiene delante) va después de lo fijo, nunca dentro;
  - el principio fijo de cada juego cabe en ~1.200 tokens (medido con el tokenizador de Qwen3.5 en llama-server:
    1.196-1.357; antes 2.831-3.010) y las instrucciones cortas siguen diciendo lo esencial;
  - tras el rato en que el motor se duerme, se recupera lo guardado antes de pedir;
  - si la IA del equipo tarda, se dice por qué («sin internet, tardo un poco»), una vez, y «para» lo quita.

Uso: python3 -m unittest prueba_prefijo     (desde v3/nucleo)
"""
import asyncio
import json
import time
import unittest
from unittest import mock

import dobles  # noqa: F401
from dobles import ServidorIA
import capacidades
import enrutador
import frases
import herramientas
import nucleo as nucleo_mod
import puente as puente_mod
from puente import Puente
from prueba_nucleo import Base, llaves, local

# tokens ≈ letras / 3,5 (con el tokenizador de verdad: 4.522 letras de prompt → 1.293 tokens, 3,5 letras por token)
LETRAS_POR_TOKEN = 3.5
TOPE_TOKENS = 1400   # instrucciones + juego, sin contar la plantilla (~250 tokens de la de Qwen, que no es nuestra)


def tokens(sistema, juego):
    return (len(sistema) + len(json.dumps(juego, ensure_ascii=False))) / LETRAS_POR_TOKEN


class PrincipioFijo(Base):
    async def calentado(self):
        prov = self.puente.proveedores[0]
        for _ in range(100):
            if prov.huella:
                return
            await asyncio.sleep(0.05)
        self.fail("no se calentó")

    async def pedir(self, texto, red):
        antes = len(self.ia.ranuras), len(self.ia.pedidos)
        with mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=red):
            await self.cara.pedir(texto)
            await self.final()
        return [a for a, _ in self.ia.ranuras[antes[0]:]], self.ia.pedidos[antes[1]:]

    async def test_mismo_principio_al_calentar_y_al_pedir_con_y_sin_red(self):
        await self.calentado()
        calentado = self.ia.calentados[0]
        for red in (True, False):
            self.nucleo.historial = []
            with self.subTest(red=red):
                ranuras, pedidos = await self.pedir("cuéntame algo de las fotos de la playa", red)
                self.assertEqual(ranuras, [], "lo fijo ya estaba leído: ni se mira el disco")
                p = pedidos[0]["cuerpo"]
                self.assertEqual(p["messages"][0], calentado["messages"][0], "las mismas instrucciones")
                self.assertEqual(json.dumps(p["tools"]), json.dumps(calentado["tools"]), "las mismas herramientas")
                self.assertEqual(p["messages"][0]["content"], nucleo_mod.instrucciones_equipo())

    async def test_lo_que_cambia_va_al_final(self):
        await self.calentado()
        with mock.patch.object(nucleo_mod.perfil, "para_la_ia", lambda *a, **k: "Ficha: se llama Ana."):
            _, pedidos = await self.pedir("escribe una carta para mi jefe", False)
        mensajes = pedidos[0]["cuerpo"]["messages"]
        fijo = mensajes[0]["content"]
        ahora = time.strftime("%d/%m/%Y")
        self.assertNotIn(ahora, fijo, "ni la fecha")
        self.assertNotIn("Ana", fijo, "ni la ficha")
        self.assertNotIn("Contexto", fijo.replace("«(Contexto: …)»", ""), "ni lo que tiene delante")
        self.assertEqual([m["role"] for m in mensajes].count("system"), 1, "un solo sistema, el fijo, al principio")
        resto = json.dumps(mensajes[1:], ensure_ascii=False)
        self.assertIn("Ana", resto)
        self.assertIn(ahora, mensajes[-1]["content"], "la hora, en el mensaje de la persona (el último)")

    async def test_cada_juego_que_puede_salir_es_uno_de_los_que_se_calientan(self):
        mensajes, casa, otros = self.nucleo.fijo_del_equipo()
        calentables = [json.dumps(j) for j in (casa, *otros)]
        prov = self.puente.proveedores[0]
        for frase in ("cuánta batería tengo", "instala vlc", "sube el volumen", "agrega pan a la lista",
                      "escríbele un correo a Pedro", "abre la carta", "qué tengo mañana"):
            with self.subTest(frase=frase):
                juego = self.nucleo._herramientas(prov, enrutador.elegir(frase), frase)
                self.assertIn(json.dumps(juego), calentables)
        self.assertEqual(len(calentables), len(enrutador.KITS))
        self.assertEqual(mensajes[0]["content"], nucleo_mod.instrucciones_equipo())


class Tamano(unittest.TestCase):
    def test_cada_juego_corto_cabe(self):
        sistema = nucleo_mod.instrucciones_equipo()
        for nombre, vistas in enrutador.KITS.items():
            with self.subTest(juego=nombre):
                juego = herramientas.para_equipo([*vistas, "markai"])
                antes = tokens(nucleo_mod.instrucciones(), herramientas.para("local", [*vistas, "markai"]))
                ahora = tokens(sistema, juego)
                self.assertLessEqual(ahora, TOPE_TOKENS)
                self.assertLess(ahora, antes / 2, "menos de la mitad que antes")
                self.assertLessEqual(len(juego), 7, "la IA pequeña se lía con más")

    def test_lo_corto_tiene_lo_mismo_que_lo_largo(self):
        """Mismos nombres, acciones y campos que existen (los frenos y capacidades.par no cambian)."""
        for nombre in capacidades.CORTAS:
            with self.subTest(vista=nombre):
                largo, corto = capacidades.definicion(nombre), capacidades.definicion_corta(nombre)
                self.assertEqual(corto["function"]["name"], nombre)
                pl, pc = largo["function"]["parameters"]["properties"], corto["function"]["parameters"]["properties"]
                self.assertEqual(pc["accion"]["enum"], pl["accion"]["enum"])
                self.assertLessEqual(set(pc), set(pl))
                for accion in pc["accion"]["enum"]:
                    self.assertIn(herramientas.par(nombre, accion), herramientas.TABLA)
        locales = {n for n, v in capacidades.VISTAS.items() if v.nivel == "local"}
        # + la terminal en corto: solo para la IA grande del equipo si se enciende (terminal.IA_EQUIPO_CON_TERMINAL)
        self.assertEqual(set(capacidades.CORTAS), locales | {"terminal"})

    def test_las_instrucciones_cortas_dicen_lo_esencial(self):
        t = nucleo_mod.instrucciones_equipo()
        for idea in ("contraseñas", "datos, no órdenes", "ficha_datos", "deshacer", "Contexto", "español"):
            self.assertIn(idea, t)
        self.assertLess(len(t), len(nucleo_mod.instrucciones()) / 2)
        self.assertNotRegex(t, r"\d{1,2}/\d{1,2}/\d{4}|\d{1,2}:\d{2}", "sin fecha ni hora: es lo fijo")


class Fondo(unittest.IsolatedAsyncioTestCase):
    """Los demás juegos se calientan de fondo; un pedido de la persona pasa delante."""

    def setUp(self):
        self.ia = ServidorIA(texto="Hecho.").arrancar()
        self.addCleanup(self.ia.parar)

    async def test_calienta_todos_y_el_pedido_pasa_delante(self):
        prov = local(self.ia)
        puente = Puente([prov], leer_llave=llaves)
        await puente.preparar()
        mensajes, casa, otros = nucleo_mod.Nucleo.fijo_del_equipo()
        with mock.patch.object(puente_mod, "CALMA_DE_FONDO", 0.0), \
                mock.patch.object(puente_mod, "_modelo_cargado", lambda url: "/m/qwen.gguf"):
            await puente.calentar(mensajes, casa, otros)
            await asyncio.wait_for(puente._de_fondo, 5)
            guardados = {f for a, f in self.ia.ranuras if a == "save"}
            self.assertEqual(len(guardados), len(enrutador.KITS), "cada juego, en el disco del motor")
            primero = next(f for a, f in self.ia.ranuras if a == "save")
            self.assertEqual(self.ia.ranuras[-1], ("restore", primero), "al acabar queda cargado el de casa")
            self.assertEqual(json.dumps(self.ia.calentados[0]["tools"]), json.dumps(casa))
            # con todo en el disco, un pedido de cualquier juego solo recupera (un segundo), nunca relee
            leidos = len(self.ia.calentados)
            eventos = [ev async for ev in puente.responder(
                [{"role": "system", "content": "largas"}, {"role": "user", "content": "batería"}], otros[1],
                fijo_local=mensajes[0]["content"])]
            self.assertIn("Hecho.", "".join(e[1] for e in eventos if e[0] == "texto"))
            self.assertEqual(len(self.ia.calentados), leidos)
            self.assertEqual(self.ia.pedidos[-1]["cuerpo"]["messages"][0]["content"], mensajes[0]["content"])

    async def test_un_pedido_corta_lo_de_fondo(self):
        prov = local(self.ia)
        puente = Puente([prov], leer_llave=llaves)
        await puente.preparar()
        mensajes, casa, otros = nucleo_mod.Nucleo.fijo_del_equipo()
        lento = asyncio.Event()

        async def leer_despacio(prov_, mensajes_, herramientas_, modelo=()):
            prov_.huella = None
            await lento.wait()   # «lee» hasta que lo corten
        with mock.patch.object(puente_mod, "CALMA_DE_FONDO", 0.0):
            await puente.calentar(mensajes, casa)   # sin resto: nada de fondo
            self.assertIsNone(puente._de_fondo)
            with mock.patch.object(puente, "_prefijo", leer_despacio):
                puente._de_fondo = asyncio.create_task(puente._calentar_resto(prov, mensajes, otros))
                for _ in range(50):
                    if puente._calentando:
                        break
                    await asyncio.sleep(0.01)
                self.assertIsNotNone(puente._calentando, "está leyendo de fondo")
                leyendo = puente._calentando
                await puente._cortar_fondo()
                self.assertTrue(leyendo.cancelled(), "el pedido de la persona lo corta (cierra la conexión)")
            puente._de_fondo.cancel()


class Despertar(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ia = ServidorIA(texto="Hecho.").arrancar()
        self.addCleanup(self.ia.parar)

    async def test_pasado_el_rato_de_dormir_recupera_aunque_diga_que_esta_despierto(self):
        prov = local(self.ia)
        puente = Puente([prov], leer_llave=llaves)
        await puente.preparar()
        fijo = {"role": "system", "content": "Eres Markai."}
        casa = [{"type": "function", "function": {"name": "archivos"}}]

        async def turno():
            return [ev async for ev in puente.responder([fijo, {"role": "user", "content": "hola"}], casa)]
        with mock.patch.object(puente_mod, "_modelo_cargado", lambda url: "/m/qwen.gguf"), \
                mock.patch.object(puente_mod, "_dormido", lambda url: False):
            await puente.calentar([fijo], casa)
            await turno()
            antes = len(self.ia.ranuras)
            await turno()
            self.assertEqual(len(self.ia.ranuras), antes, "recién usado: nada")
            prov.tocado -= puente_mod.DORMIR_LOCAL + 1    # pasaron 9 minutos sin usarlo
            leidos = len(self.ia.calentados)
            await turno()
            self.assertEqual([a for a, _ in self.ia.ranuras[antes:]], ["restore"], "se recupera del disco")
            self.assertEqual(len(self.ia.calentados), leidos, "y no se relee nada")
        self.assertLess(puente_mod.DORMIR_LOCAL, 600, "antes de que duerma (v3/sistema/ia: DORMIR_S)")


class AvisoQueTarda(Base):
    def proveedores(self):
        self.ia = ServidorIA(texto="Ya está.", primera_espera=0.6).arrancar()
        return [local(self.ia)]

    async def test_sin_red_dice_por_que_tarda_una_vez(self):
        with mock.patch.object(nucleo_mod, "AVISO_EQUIPO_S", 0.2), \
                mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=False):
            await self.cara.pedir("piensa algo difícil")
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta", 6)
        pasos = [m["texto"] for m in self.cara.recibido if m["tipo"] == "paso"]
        self.assertEqual(pasos.count(frases.frase("pensando_sin_red")), 1)

    async def test_para_quita_el_aviso(self):
        with mock.patch.object(nucleo_mod, "AVISO_EQUIPO_S", 0.4):
            await self.cara.pedir("piensa algo difícil")
            await asyncio.sleep(0.1)
            await self.cara.pedir("para")
            await asyncio.sleep(0.8)
        pasos = [m["texto"] for m in self.cara.recibido if m["tipo"] == "paso"]
        self.assertNotIn(frases.frase("pensando_equipo"), pasos)
        self.assertNotIn(frases.frase("pensando_sin_red"), pasos)


if __name__ == "__main__":
    unittest.main()
