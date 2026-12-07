# SPDX-License-Identifier: GPL-3.0-or-later
"""El modo conversación (JC 30/11; diseño de la lupa «2-conversacion»): se enciende por código, el micro se reabre solo
tras cada respuesta (del flujo de fondo del oído), se acaba con «para», con dos silencios, a los 5 minutos, al
bloquear la pantalla o con la ✕ de la píldora, y lo oído así cuenta como tras «Markai» (pudo ser la tele).
Sin micrófono: el oído es un cliente de prueba.

Uso: python3 -m unittest prueba_conversacion     (desde v3/nucleo)
"""
import asyncio
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: pone los datos en una carpeta temporal)
from dobles import ClientePrueba
import conversacion
import frenos
import herramientas
import rapido
import rutas
from prueba_nucleo import Base


class Frases(unittest.TestCase):
    def test_lo_enciende(self):
        for f in ("Markai, modo conversación", "Activa el modo conversación", "Markai, activa modo conversación",
                  "Hablemos", "Oye Markai, hablemos un rato", "Entra en modo de conversación", "Quiero hablar contigo"):
            self.assertTrue(conversacion.empieza(rutas.normal(f)), f)
        for f in ("abre firefox", "¿qué hora es?", "conversación con Ana", "busca modo conversación en internet"):
            self.assertFalse(conversacion.empieza(rutas.normal(f)), f)

    def test_lo_termina(self):
        for f in ("para", "Markai, para", "termina", "eso es todo", "Eso es todo, gracias", "salir del modo conversación",
                  "gracias, Markai", "adiós", "cancela", "basta", "deja de escuchar"):
            self.assertTrue(conversacion.termina(rutas.normal(f), rapido.PARAR), f)
        for f in ("abre firefox", "¿qué hora es?", "termina el documento", "para qué sirve esto", "gracias"):
            self.assertFalse(conversacion.termina(rutas.normal(f), rapido.PARAR), f)

    def test_pregunta(self):
        self.assertTrue(conversacion.es_pregunta("¿Quieres que lo abra?"))
        self.assertTrue(conversacion.es_pregunta("¿Lo hago?»"))
        self.assertFalse(conversacion.es_pregunta("Hecho."))


class Estado(unittest.TestCase):
    def setUp(self):
        self.t = 1000.0
        self.c = conversacion.Conversacion(reloj=lambda: self.t)

    def test_vueltas_y_silencios(self):
        self.assertTrue(self.c.empezar())
        self.assertFalse(self.c.empezar(), "dos veces no")
        self.assertEqual(self.c.abrir("Hecho."), 7.0)
        self.assertTrue(self.c.oyendo)
        self.assertFalse(self.c.oyo(voz=False), "un silencio no basta")
        self.assertEqual(self.c.abrir("¿Te lo leo?"), 10.0, "si preguntó, 10 s")
        self.assertFalse(self.c.oyo(voz=True), "habló: la cuenta vuelve a cero")
        self.c.abrir()
        self.assertFalse(self.c.oyo(voz=False))
        self.c.abrir()
        self.assertTrue(self.c.oyo(voz=False), "dos silencios seguidos lo terminan")

    def test_tope_de_5_minutos(self):
        self.c.empezar()
        self.t += 299
        self.assertFalse(self.c.caducada())
        self.assertAlmostEqual(self.c.restante(), 1)
        self.t += 1
        self.assertTrue(self.c.caducada())

    def test_terminar(self):
        self.assertFalse(self.c.terminar("x"), "no estaba")
        self.c.empezar()
        self.c.abrir()
        self.assertTrue(self.c.terminar("pedido"))
        self.assertFalse(self.c.activa or self.c.oyendo)
        self.assertEqual(self.c.motivo_fin, "pedido")


class EnElNucleo(Base):
    async def asyncSetUp(self):
        (frenos.DATOS / "ajustes.json").unlink(missing_ok=True)   # de fábrica (la palabra encendida)
        await super().asyncSetUp()
        self.tines = 0

        async def calla(texto):   # la voz «calla» al momento (sin voz en las pruebas)
            await asyncio.sleep(0.01)

        async def tin(local=False):
            self.tines += 1
            return True
        async def callo(texto, desde, ultimo=None):
            await asyncio.sleep(0.01)
            return None
        self.nucleo._esperar_que_calle = calla
        self.nucleo._conv_esperar_fin = callo
        self.nucleo._sonar_tin = tin
        self.oido = await ClientePrueba(self.ruta, "oido").__aenter__()

    async def asyncTearDown(self):
        await self.oido.__aexit__()
        await super().asyncTearDown()

    def abiertas(self):
        return [m for m in self.oido.recibido if m["tipo"] == "escucha" and m["accion"] == "empieza"
                and m.get("por") == "conversacion"]

    async def vuelta(self, n):
        """Espera a que se abra la vuelta n (1, 2…) y devuelve su orden."""
        for _ in range(100):
            if len(self.abiertas()) >= n:
                return self.abiertas()[n - 1]
            await asyncio.sleep(0.05)
        self.fail(f"no se abrió la vuelta {n}: {self.oido.recibido}")

    async def empezar(self, frase="Markai, activa el modo conversación"):
        await self.cara.pedir(frase, origen="voz")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == conversacion.EMPEZADO)
        self.assertEqual(m["clase"], "hecho")
        await self.cara.esperar(lambda m: m["tipo"] == "conversacion" and m["activa"] is True)
        self.assertTrue(self.nucleo.conversacion.activa)

    async def test_es_de_verdad_y_sin_ia(self):
        # honestidad: antes iba a la IA, que decía «modo conversación activo» sin que nada cambiara
        for frase in ("Markai, modo conversación", "hablemos"):
            await self.empezar(frase)
            self.assertEqual(self.ia.pedidos, [], "por código, sin la IA")
            o = await self.vuelta(1)
            self.assertEqual(o["espera"], conversacion.ESPERA)
            self.assertGreaterEqual(self.tines, 1, "el pitido antes de abrir el micro")
            self.nucleo._fin_conversacion("prueba", decir=False)
            self.oido.recibido.clear()

    async def test_ya_estaba_y_no_estaba(self):
        await self.cara.pedir("salir del modo conversación")
        m = await self.final()
        self.assertEqual(m["texto"], conversacion.NO_ESTABA)
        await self.empezar()
        await self.cara.pedir("modo conversación")
        m = await self.final()
        self.assertEqual(m["texto"], conversacion.YA_ESTABA)
        self.assertEqual(self.ia.pedidos, [])

    async def test_una_vuelta_con_voz_y_la_siguiente(self):
        await self.empezar()
        await self.vuelta(1)
        await self.oido.mandar({"tipo": "oido.despierto"})
        d = await self.cara.esperar(lambda m: m["tipo"] == "oido.despierto")
        self.assertFalse(d["persona"], "la barra sale como aviso: no le quita el teclado a lo que esté haciendo")
        self.cara.recibido.clear()
        await self.oido.mandar({"tipo": "pedido", "texto": "¿Qué hora es?", "origen": "palabra"})
        m = await self.final()
        self.assertTrue(m["texto"].startswith("Son las"))
        o = await self.vuelta(2)
        self.assertEqual(o["espera"], conversacion.ESPERA)
        self.assertEqual(self.nucleo.conversacion.silencios, 0)

    async def test_dos_silencios_lo_terminan(self):
        await self.empezar()
        await self.vuelta(1)
        await self.oido.mandar({"tipo": "oido.nada"})
        n = await self.cara.esperar(lambda m: m["tipo"] == "oido.nada")
        self.assertTrue(n.get("conversacion"), "su vuelta callada: la barra no dice «No te oí»")
        await self.vuelta(2)
        self.assertTrue(self.nucleo.conversacion.activa, "un silencio no basta")
        await self.oido.mandar({"tipo": "oido.nada"})
        await self.cara.esperar(lambda m: m["tipo"] == "conversacion" and m["activa"] is False)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == conversacion.FIN_PALABRA)
        self.assertFalse(self.nucleo.conversacion.activa)
        await asyncio.sleep(0.3)
        self.assertEqual(len(self.abiertas()), 2, "no se vuelve a abrir")

    async def test_para_lo_termina(self):
        await self.empezar()
        await self.vuelta(1)
        await self.oido.mandar({"tipo": "pedido", "texto": "Eso es todo", "origen": "palabra"})
        await self.cara.esperar(lambda m: m["tipo"] == "conversacion" and m["activa"] is False)
        self.assertFalse(self.nucleo.conversacion.activa)
        await self.empezar()
        await self.vuelta(2)
        await self.oido.mandar({"tipo": "pedido", "texto": "para", "origen": "palabra"})
        await self.cara.esperar(lambda m: m["tipo"] == "conversacion" and m["activa"] is False)
        self.assertEqual(self.ia.pedidos, [])
        await asyncio.sleep(0.3)
        self.assertEqual(len(self.abiertas()), 2)

    async def test_tope_de_5_minutos(self):
        reloj = [1000.0]
        self.nucleo.conversacion.reloj = lambda: reloj[0]
        await self.empezar()
        await self.vuelta(1)
        reloj[0] += conversacion.TOPE
        await self.oido.mandar({"tipo": "pedido", "texto": "¿Qué hora es?", "origen": "palabra"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == conversacion.FIN_TOPE)
        self.assertEqual(self.nucleo.conversacion.motivo_fin, "tope")
        await asyncio.sleep(0.3)
        self.assertEqual(len(self.abiertas()), 1)

    async def test_al_bloquear_se_acaba(self):
        await self.empezar()
        await self.vuelta(1)
        self.bloqueada = True
        await self.nucleo.bloqueada()   # logind avisa (_vigilar_bloqueo): con el micro abierto, se cierra ya
        self.assertFalse(self.nucleo.conversacion.activa)
        await self.oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "para" and m.get("descarta"))
        await self.cara.esperar(lambda m: m["tipo"] == "conversacion" and m["activa"] is False)
        await self.oido.mandar({"tipo": "pedido", "texto": "abre la calculadora", "origen": "palabra"})
        await asyncio.sleep(0.3)
        self.assertEqual(self.brazo.hechas(), [], "lo que ya oyó no se hace")

    async def test_no_empieza_con_la_pantalla_bloqueada(self):
        self.bloqueada = True
        await self.cara.pedir("hablemos", origen="voz")
        await self.final()
        self.assertFalse(self.nucleo.conversacion.activa)

    async def test_la_x_lo_termina(self):
        await self.empezar()
        await self.vuelta(1)
        await self.cara.mandar({"tipo": "conversacion", "activa": False})
        await self.oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "para" and m.get("descarta"))
        await self.cara.esperar(lambda m: m["tipo"] == "conversacion" and m["activa"] is False)
        self.assertFalse(self.nucleo.conversacion.activa)

    async def test_sin_oido_no_empieza_y_si_se_va_se_acaba(self):
        await self.oido.__aexit__()
        await asyncio.sleep(0.1)
        await self.cara.pedir("hablemos", origen="voz")
        m = await self.final()
        self.assertEqual(m["texto"], conversacion.SIN_MICRO)
        self.assertFalse(self.nucleo.conversacion.activa)
        self.oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        await self.empezar()
        await self.oido.__aexit__()
        await asyncio.sleep(0.2)
        self.assertFalse(self.nucleo.conversacion.activa)
        self.oido = await ClientePrueba(self.ruta, "oido").__aenter__()

    async def test_lo_oido_cuenta_como_tras_markai(self):
        # pudo ser la tele: todo lo oído en el modo (también un «sí» de la escucha del sí/no, origen «voz») va con
        # por_palabra, y los frenos piden el botón para lo que sale del equipo o instala
        vistos = []
        real = self.nucleo.pedido

        async def pedido(texto, origen="texto", por_palabra=False, de_palabra=None):
            vistos.append((texto, origen, por_palabra))
            return await real(texto, origen, por_palabra, de_palabra)
        self.nucleo.pedido = pedido
        await self.empezar()
        await self.vuelta(1)
        self.cara.recibido.clear()
        await self.oido.mandar({"tipo": "pedido", "texto": "¿Qué hora es?", "origen": "voz"})
        await self.final()
        await self.cara.pedir("¿Qué hora es?")
        await self.final()
        self.assertIn(("¿Qué hora es?", "voz", True), vistos)
        self.assertIn(("¿Qué hora es?", "texto", False), vistos, "lo escrito en su teclado no cambia")

    def test_frenos_lo_grave_pide_el_boton(self):
        trabajo = herramientas.TRABAJO

        def d(grupo, accion, args, tarea):
            nombre, sale, cambia, _, _ = herramientas.TABLA[(grupo, accion)]
            return frenos.decidir(nombre, args, tarea, trabajo, False, sale, cambia, por_palabra=True)[0]
        self.assertEqual(d("comunicar", "enviar", {"para": "ana@ejemplo.example", "asunto": "hola", "texto": "hola"},
                           "envía el correo a Ana ana@ejemplo.example"), frenos.CON_OK)
        # JC 02/12: instalar, un «sí» con pitido (el hablado, solo en el micro del pitido: prueba_jc0212b)
        self.assertEqual(d("paquetes", "instalar", {"nombre": "vlc"}, "instala vlc"), frenos.CON_VOZ)
        # JC 03/12: quitar lo que venía con el sistema, el botón (lo que puso Markai, un «sí»: prueba_jc0312)
        with mock.patch.object(frenos, "apps_instaladas", return_value=[]):
            self.assertEqual(d("paquetes", "quitar", {"nombre": "vlc"}, "quita vlc"), frenos.CON_OK)
        self.assertEqual(d("red", "apagar", {}, "apaga el wifi"), frenos.CON_VOZ)
        self.assertEqual(d("apps", "abrir", {"nombre": "firefox"}, "abre firefox"), frenos.LIBRE)


if __name__ == "__main__":
    unittest.main()
