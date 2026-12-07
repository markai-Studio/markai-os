# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 03/12 (Asus, 2912g): «Markai, instala Obsidian» y «Markai, desinstala Obsidian» preguntaron sin pitido y tuvo que
pulsar el botón. Regla: cada pregunta que acepta un «sí» hablado suena con pitido; si solo vale el botón, lo dice.

Lo que fallaba:
A. Quitar: tras «Markai», quitar_app pedía SIEMPRE el botón (BOTON_TRAS_PALABRA) → sin pitido ni micro. Y además los
   frenos miraban «obsidian» (lo dicho), no «md.obsidian.Obsidian» (lo que puso Markai y lo que quita el brazo): lo
   tomaban por algo del sistema y pedían el botón también sin «Markai». Ahora quitar lo que puso Markai es UN «sí»
   (tras «Markai», solo el oído en el micro del pitido); lo del sistema, el botón, y la pregunta lo dice.
B. Modo conversación: todo lo oído cuenta como tras «Markai», también el «sí» oído en el micro del pitido, y ese «sí»
   se rechazaba siempre (pedía el botón). El micro del pitido es el mismo con o sin conversación: ahí vale.
C. «Sí, desinstálalo» no era un «sí».
Y lo de la revisión 2912g sigue: un «Markai, sí» (la tele) nunca confirma.
Uso: python3 -m unittest prueba_jc0312   (desde v3/nucleo)
"""
import asyncio
import json
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que nada: datos y registro de prueba)
from dobles import ClientePrueba
import catalogo
import frases
import frenos
import herramientas
import nucleo as nucleo_mod
import rutas
from prueba_nucleo import Base

OBSIDIAN = "md.obsidian.Obsidian"


def _decidir(nombre, args, tarea, palabra):
    _, sale, cambia, _, _ = herramientas.TABLA[{"instalar_app": ("paquetes", "instalar"),
                                                  "quitar_app": ("paquetes", "quitar")}[nombre]]
    return frenos.decidir(nombre, args, tarea, "/tmp", False, sale, cambia, por_palabra=palabra)[0]


class Frenos(unittest.TestCase):
    def test_quitar_lo_que_puso_markai_es_un_si(self):
        with mock.patch.object(frenos, "apps_instaladas", return_value=[OBSIDIAN]):
            self.assertEqual(_decidir("quitar_app", {"nombre": OBSIDIAN}, "Markai, desinstala obsidian", True),
                             frenos.CON_VOZ)
            self.assertEqual(_decidir("quitar_app", {"nombre": OBSIDIAN}, "desinstala obsidian", False), frenos.CON_VOZ)
            # lo que venía con el sistema (o puso la persona): el botón, con o sin «Markai»
            self.assertEqual(_decidir("quitar_app", {"nombre": "vlc"}, "Markai, quita vlc", True), frenos.CON_OK)
            self.assertEqual(_decidir("quitar_app", {"nombre": "vlc"}, "quita vlc", False), frenos.CON_OK)

    def test_lo_de_fuera_sigue_igual(self):
        _, sale, cambia, _, _ = herramientas.TABLA[("paquetes", "quitar")]
        with mock.patch.object(frenos, "apps_instaladas", return_value=[OBSIDIAN]):
            nivel, _ = frenos.decidir("quitar_app", {"nombre": OBSIDIAN}, "Markai, resume la web", "/tmp", True, sale,
                                      cambia, por_palabra=True)
        self.assertEqual(nivel, frenos.BLOQUEADO, "lo que pidió una web no se quita")

    def test_el_nombre_que_miran_los_frenos_es_el_que_quita_el_brazo(self):
        with mock.patch.object(catalogo, "flatpak_instalado", lambda n, **k: OBSIDIAN if n == "obsidian" else ""):
            self.assertEqual(nucleo_mod._programa_a_quitar("obsidian"), OBSIDIAN)
            self.assertEqual(nucleo_mod._programa_a_quitar(OBSIDIAN), OBSIDIAN)
            self.assertEqual(nucleo_mod._programa_a_quitar("vlc"), "vlc")

    def test_si_desinstalalo(self):
        for f in ("sí, desinstálalo", "sí, instálalo", "Markai, sí", "sí, quítalo"):
            self.assertEqual(nucleo_mod.si_o_no(rutas.normal(f)), "si", f)
        self.assertEqual(nucleo_mod.si_o_no(rutas.normal("no lo desinstales")), "no")


class Voz(ClientePrueba):
    """La voz aparte: cada «decir» empieza y acaba de sonar (como voz.py)."""
    async def _leer(self):
        while linea := await self.lector.readline():
            m = json.loads(linea)
            m["_t"] = time.monotonic()
            self.recibido.append(m)
            self._nuevo.set()
            if m.get("tipo") == "decir":
                asyncio.ensure_future(self._sonar(m["id"]))

    async def _sonar(self, ident):
        await self.mandar({"tipo": "voz.empieza", "id": ident})
        await asyncio.sleep(0.15)
        await self.mandar({"tipo": "voz.acaba", "id": ident})


class ElFlujoDeVerdad(Base):
    """Lo de JC paso a paso: «Markai» (el oído), lo dicho tras la palabra, la pregunta, el pitido, el micro y su «sí»."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        self.voz = await Voz(self.ruta, "voz").__aenter__()
        self.addCleanup(catalogo._RESUELTOS.pop, OBSIDIAN, None)

        def resolver(nombre, **_):   # Flathub tarda (red): como en el Asus
            time.sleep(1.0)
            hallado = {"paquete": OBSIDIAN, "nombre": "Obsidian", "fuente": "flathub", "verificado": True}
            catalogo._RESUELTOS[OBSIDIAN] = hallado
            return hallado
        for p in (mock.patch.object(catalogo, "resolver", resolver),
                  mock.patch.object(catalogo, "flatpak_instalado", lambda n, **k: OBSIDIAN if n == "obsidian" else ""),
                  mock.patch.object(frenos, "apps_instaladas", return_value=[OBSIDIAN])):
            p.start()
            self.addCleanup(p.stop)

    async def asyncTearDown(self):
        await self.oido.__aexit__()
        await self.voz.__aexit__()
        await super().asyncTearDown()

    async def por_palabra(self, texto):
        """El oído oye «Markai», el núcleo le pide escuchar y llega lo dicho (origen «palabra»)."""
        self.oido.recibido.clear()
        await self.oido.mandar({"tipo": "oido.palabra"})
        await self.oido.esperar(lambda m: m["tipo"] == "escucha" and m.get("por") == "palabra")
        await self.oido.mandar({"tipo": "oido.despierto"})
        await self.oido.mandar({"tipo": "oido.procesando"})
        await self.oido.mandar({"tipo": "pedido", "texto": texto, "origen": "palabra"})

    async def pregunta_con_pitido(self, texto):
        """→ la pregunta, tras comprobar que sonó el pitido y que el micro se abrió para su «sí»."""
        self.cara.recibido.clear()
        self.voz.recibido.clear()
        await self.por_palabra(texto)
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 8)
        self.oido.recibido.clear()
        escucha = await self.oido.esperar(lambda m: m["tipo"] == "escucha" and m.get("accion") == "empieza", 8)
        self.assertEqual(escucha.get("para"), "si_no")
        self.assertNotIn("por", escucha, "lo abrió el pitido, no «Markai»")
        dichos = [m for m in self.voz.recibido if m["tipo"] == "decir"]
        self.assertEqual(dichos[-1].get("grabada"), "tin", "el pitido suena justo antes de abrir el micro")
        self.assertIn("Obsidian", " ".join(m["texto"] for m in dichos), "la pregunta se dijo")
        self.assertEqual(self.nucleo.micro_del_pitido, p["id"])
        return p

    async def contestar(self, texto, origen="voz"):
        """El oído (el micro que abrió el pitido) pasa a texto lo que dijo."""
        await self.oido.mandar({"tipo": "oido.despierto"})
        await self.oido.mandar({"tipo": "oido.procesando"})
        await self.oido.mandar({"tipo": "pedido", "texto": texto, "origen": origen})

    async def test_instala_obsidian_con_pitido_y_su_si(self):
        p = await self.pregunta_con_pitido("Markai, instala Obsidian")
        self.assertEqual(self.nucleo.pendiente.nivel, frenos.CON_VOZ)
        await self.contestar("Sí.")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 8)
        self.assertEqual([a["nombre"] for _, a, _ in self.brazo.hechas("paquetes.instalar")], [OBSIDIAN])

    async def test_spotify_de_la_lista_va_por_flathub(self):
        # JC 03/12 (2912h): «instala Spotify» → «no está en la tienda» (se buscaba «spotify» en apt)
        self.cara.recibido.clear()
        self.oido.recibido.clear()
        await self.por_palabra("Markai, instala Spotify")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 8)
        await self.oido.esperar(lambda m: m["tipo"] == "escucha" and m.get("para") == "si_no", 8)
        await self.contestar("Sí.")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 8)
        self.assertEqual([a["nombre"] for _, a, _ in self.brazo.hechas("paquetes.instalar")], ["com.spotify.Client"])

    async def test_un_cliente_cualquiera_no_pide_ni_contesta(self):
        # auditoría 03/12 (bloqueante): cualquier programa abría el socket, pedía y mandaba «toque sí» con cada id
        p = await self.pregunta_con_pitido("Markai, instala Obsidian")
        async with ClientePrueba(self.ruta, "dock") as intruso:
            await intruso.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
            await intruso.mandar({"tipo": "pedido", "texto": "desinstala firefox", "origen": "texto"})
            await asyncio.sleep(0.5)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        self.assertEqual(self.brazo.hechas("paquetes.quitar"), [])
        self.assertEqual(self.nucleo.pendiente.id, p["id"], "la pregunta sigue esperando a la persona")

    async def test_que_dijiste_repite_la_pregunta(self):
        # auditoría 03/12: «¿qué dijiste?» con la pregunta abierta la olvidaba («Vale, no lo hago»)
        p = await self.pregunta_con_pitido("Markai, instala Obsidian")
        self.oido.recibido.clear()
        await self.contestar("¿Qué dijiste?")
        await self.oido.esperar(lambda m: m["tipo"] == "escucha" and m.get("para") == "si_no", 8)
        self.assertEqual(self.nucleo.pendiente.id, p["id"], "la pregunta sigue")
        await self.contestar("Sí.")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 8)
        self.assertEqual([a["nombre"] for _, a, _ in self.brazo.hechas("paquetes.instalar")], [OBSIDIAN])

    async def test_si_alargado_tras_el_pitido(self):
        # JC 03/12 (2912h): «si digo sí largo no lo entiende»: el dictado lo escribe «Shiii» o «Seee»
        p = await self.pregunta_con_pitido("Markai, instala Obsidian")
        await self.contestar("Shiii.")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 8)
        self.assertEqual([a["nombre"] for _, a, _ in self.brazo.hechas("paquetes.instalar")], [OBSIDIAN])

    async def test_si_alargado_fuera_del_pitido_no_vale(self):
        p = await self.pregunta_con_pitido("Markai, instala Obsidian")
        self.nucleo.micro_del_pitido = None
        await self.cara.pedir("Seee", origen="voz")
        await asyncio.sleep(0.4)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        self.assertEqual(self.nucleo.pendiente.id, p["id"])

    async def test_desinstala_obsidian_con_pitido_y_su_si(self):
        p = await self.pregunta_con_pitido("Markai, desinstala obsidian")
        self.assertEqual(self.nucleo.pendiente.nivel, frenos.CON_VOZ)
        self.assertIn("Obsidian", p["texto"])
        await self.contestar("Sí, desinstálalo.")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 8)
        self.assertEqual([a["nombre"] for _, a, _ in self.brazo.hechas("paquetes.quitar")], [OBSIDIAN])

    async def _la_tele(self, texto, verbo):
        p = await self.pregunta_con_pitido(texto)
        await asyncio.sleep(0.1)
        # la tele: «Markai» (vuelve a abrir el micro, ya no es el del pitido) y luego «sí»
        await self.por_palabra("Markai, sí")
        await asyncio.sleep(0.5)
        self.assertEqual(self.brazo.hechas(verbo), [])
        self.assertEqual(self.nucleo.pendiente.id, p["id"], "la pregunta sigue a la vista, con su botón")
        aviso = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso")
        self.assertEqual(aviso["texto"], frases.frase("boton"))

    async def test_la_tele_no_instala(self):
        await self._la_tele("Markai, instala Obsidian", "paquetes.instalar")

    async def test_la_tele_no_desinstala(self):
        await self._la_tele("Markai, desinstala obsidian", "paquetes.quitar")

    async def test_markai_si_sin_pitido_no_vale(self):
        """El caso de la tele sin pasar por el micro del pitido: «Markai, sí» suelto."""
        p = await self.pregunta_con_pitido("Markai, instala Obsidian")
        self.nucleo.micro_del_pitido = None
        await self.cara.pedir("Markai, sí", origen="palabra")
        await asyncio.sleep(0.4)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        self.assertEqual(self.nucleo.pendiente.id, p["id"])

    async def test_lo_del_sistema_solo_con_el_boton_y_lo_dice(self):
        with mock.patch.object(catalogo, "flatpak_instalado", lambda n, **k: ""):
            self.cara.recibido.clear()
            self.oido.recibido.clear()
            await self.por_palabra("Markai, desinstala vlc")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 8)
            await asyncio.sleep(1.0)
        self.assertEqual(self.nucleo.pendiente.nivel, frenos.CON_OK)
        self.assertIn(frases.frase("boton"), p["texto"], "dice que solo vale el botón")
        self.assertFalse([m for m in self.oido.recibido if m["tipo"] == "escucha" and m.get("accion") == "empieza"
                          and m.get("para") == "si_no" and "por" not in m], "ni pitido ni micro")
        self.assertFalse([m for m in self.voz.recibido if m.get("grabada") == "tin"])
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 8)
        self.assertEqual(len(self.brazo.hechas("paquetes.quitar")), 1)

    async def test_en_modo_conversacion_el_si_del_pitido_vale(self):
        self.nucleo.conversacion.empezar()
        p = await self.pregunta_con_pitido("Markai, instala Obsidian")
        await self.contestar("Sí.")   # en conversación, el oído lo manda como «voz» (cuenta como tras «Markai»)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 8)
        self.assertEqual(len(self.brazo.hechas("paquetes.instalar")), 1)

    async def test_en_modo_conversacion_un_si_de_otro_micro_no_vale(self):
        self.nucleo.conversacion.empezar()
        p = await self.pregunta_con_pitido("Markai, instala Obsidian")
        self.nucleo.micro_del_pitido = None   # lo oyó otro micro (la vuelta de la conversación, «Markai»…)
        await self.cara.pedir("sí", origen="voz")
        await asyncio.sleep(0.4)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        self.assertEqual(self.nucleo.pendiente.id, p["id"])


if __name__ == "__main__":
    unittest.main()
