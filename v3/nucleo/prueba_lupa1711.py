# SPDX-License-Identifier: GPL-3.0-or-later
"""Revisión antes de la ISO (17/11, «lupa»): la conversación con preguntas abiertas, el dictado, el correo que espera
la dirección, las preguntas del propio Markai y la descarga de la IA. Todo por el camino de verdad (pedido()).

Uso: python3 -m unittest prueba_lupa1711     (desde v3/nucleo)
"""
import asyncio
import datetime
import json
import threading
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import ClientePrueba
import conectar
import equipo
import frases
import frenos
import herramientas
import nucleo as nucleo_mod
import perfil
from prueba_nucleo import Base, herramienta


async def hasta(cond, espera=3.0):
    limite = time.monotonic() + espera
    while time.monotonic() < limite:
        if cond():
            return True
        await asyncio.sleep(0.05)
    return False


class ConPregunta(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.ia.texto = "Vale."

    async def pregunta_apagar(self, origen="texto"):
        await self.cara.pedir("apaga el equipo", origen)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        return self.nucleo.pendiente

    async def libre(self):
        """Espera a que el núcleo acabe lo que tiene en la cola."""
        await asyncio.sleep(0.1)
        await hasta(lambda: self.nucleo.cola.empty() and not (self.nucleo.actual and not self.nucleo.actual.done()))
        await asyncio.sleep(0.1)


# ───────────────────────── 1. dictando, un «vale» es texto, nunca el «sí» de una pregunta ─────────────────────────
class DictadoConPreguntaAbierta(ConPregunta):
    async def test_vale_dictado_no_apaga(self):
        await self.pregunta_apagar()
        await self.cara.pedir("voy a dictar una carta", "voz")
        self.assertTrue(await hasta(lambda: self.nucleo.dictado))
        self.assertIsNone(self.nucleo.pendiente, "al dictar, la pregunta de antes se suelta")
        for dicho in ("Hecho.", "Vale.", "Sí."):
            await self.cara.pedir(dicho, "voz")
            await asyncio.sleep(0.3)
        self.assertEqual(self.brazo.hechas("sistema.apagar"), [])
        self.assertEqual(len(self.nucleo.dictado["trozos"]), 3, "lo dicho se escribe")

    async def test_la_de_un_trabajo_de_fondo_espera_al_dictado(self):
        p = await self.pregunta_apagar()
        p.trabajo = object()   # como la de un trabajo de fondo
        await self.cara.pedir("voy a dictar una carta", "voz")
        self.assertTrue(await hasta(lambda: self.nucleo.dictado))
        self.assertIsNone(self.nucleo.pendiente)
        self.assertIn(p, self.nucleo.en_espera, "vuelve al acabar el dictado")
        await self.cara.pedir("Vale.", "voz")
        await asyncio.sleep(0.3)
        self.assertEqual(self.brazo.hechas("sistema.apagar"), [])
        p.trabajo = None


# ───────────────────────── 2. el correo que espera la dirección ─────────────────────────
class DireccionPorPedido(ConPregunta):
    def esperando(self):
        self.nucleo.correo_sin_destino = {"accion": "redactar", "args": {"asunto": "Hola", "texto": "Hola"},
                                          "caduca": time.monotonic() + 300}

    async def atender(self, texto):
        calls = []
        original = self.nucleo._accion

        async def espia(h, a, args, *resto, **k):
            calls.append((h, a, dict(args)))
            return "hecho", "ok"
        self.nucleo._accion = espia
        try:
            await self.nucleo.pedido(texto)
            await self.libre()
        finally:
            self.nucleo._accion = original
        return calls

    async def test_envialo_o_mandalo_con_la_direccion_completan(self):
        for texto, d in (("envíalo a pedro arroba gmail punto com", "pedro@gmail.com"),
                         ("mándalo a ana@x.example", "ana@x.example"), ("ana@x.example", "ana@x.example"),
                         ("ramonkar123, ramonkar con K, arroba icloud", "ramonkar123@icloud.com"),
                         ("es ana arroba gmail punto com", "ana@gmail.com")):
            with self.subTest(texto=texto):
                self.esperando()
                calls = await self.atender(texto)
                self.assertEqual(calls[:1], [("comunicar", "redactar", {"asunto": "Hola", "texto": "Hola", "para": d})])

    async def test_otra_orden_con_direccion_no(self):
        for texto in ("busca los correos de ana@x.example", "no, mejor busca los correos de ana@x.example",
                      "envíale un correo nuevo a ana@x.example y busca los de pedro"):
            with self.subTest(texto=texto):
                self.esperando()
                calls = await self.atender(texto)
                self.assertNotIn(("comunicar", "redactar", {"asunto": "Hola", "texto": "Hola", "para": "ana@x.example"}),
                                 calls)


# ───────────────────────── 3. lo corto con el micro abierto para el «sí» ─────────────────────────
class OrdenCortaConPregunta(ConPregunta):
    async def micro_para_el_si(self):
        self.oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        self.addAsyncCleanup(self.oido.__aexit__)
        await self.pregunta_apagar("voz")
        await self.oido.mandar({"tipo": "oido.despierto"})
        await hasta(lambda: self.nucleo.escuchando)

    def repreguntas(self):
        return [m for m in self.cara.recibido if m.get("texto") == frases.frase("di_si_o_no")]

    async def test_una_orden_no_se_traga(self):
        for orden in ("abre firefox", "qué hora es", "sube el volumen", "olvídalo"):
            with self.subTest(orden=orden):
                self.cara.recibido.clear()
                self.brazo.llamadas.clear()
                await self.micro_para_el_si()
                await self.cara.pedir(orden, "voz")
                await self.libre()
                self.assertEqual(self.repreguntas(), [], f"«{orden}» no es una respuesta fallida")
                self.assertEqual(self.brazo.hechas("sistema.apagar"), [])
                if orden == "sube el volumen":
                    self.assertTrue(self.brazo.hechas("sistema.volumen"), "la orden se hace")

    async def test_abre_firefox_lo_abre(self):
        await self.micro_para_el_si()
        await self.cara.pedir("abre firefox", "voz")
        self.assertTrue(await hasta(lambda: self.brazo.hechas("apps.abrir")))

    async def test_un_relleno_si_se_repregunta(self):
        for dicho in ("Eh.", "mmm", "este pues"):
            with self.subTest(dicho=dicho):
                self.cara.recibido.clear()
                await self.micro_para_el_si()
                await self.cara.pedir(dicho, "voz")
                await self.libre()
                self.assertTrue(self.repreguntas(), f"«{dicho}» sí se repregunta")
                self.nucleo.pendiente = None

    def test_obvio_que_si(self):
        self.assertEqual(nucleo_mod.si_o_no("obvio que si"), "si")


# ───────────────────────── 5. «no oí nada» con la pregunta caducada o muy delicada ─────────────────────────
class NadaOido(ConPregunta):
    async def test_caducada_o_con_boton_no_se_reabre(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        self.addAsyncCleanup(oido.__aexit__)
        for caso in ("caducada", "boton"):
            with self.subTest(caso=caso):
                p = await self.pregunta_apagar("voz")
                if caso == "caducada":
                    p.caduca = time.monotonic() - 1
                else:
                    p.nivel = frenos.CON_OK
                await oido.mandar({"tipo": "oido.despierto"})
                await asyncio.sleep(0.1)
                self.cara.recibido.clear()
                await oido.mandar({"tipo": "oido.nada"})
                await asyncio.sleep(0.4)
                self.assertEqual([m for m in self.cara.tarjetas() if m["texto"] == nucleo_mod.t("confirmar_pista")], [])
                self.nucleo.pendiente = None


# ───────────────────────── 6 y 8 y S4. las preguntas del propio Markai ─────────────────────────
class PreguntasDeMarkai(ConPregunta):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        (frenos.DATOS / "avisos.json").unlink(missing_ok=True)
        self.addCleanup((frenos.DATOS / "avisos.json").unlink, missing_ok=True)
        privacidad = conectar.CONFIG / "privacidad.json"
        privacidad.unlink(missing_ok=True)
        self.addCleanup(privacidad.unlink, missing_ok=True)

    def gemini(self):
        return [m for m in self.cara.tarjetas("pregunta") if m["texto"] == frases.frase("pregunta_datos_gemini")]

    async def test_consentimiento_con_la_pantalla_bloqueada_no(self):
        self.nucleo._avisar_entrena()
        p = self.nucleo.pendiente
        self.bloqueada = True
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p.id})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("bloqueada"))
        self.assertIsNone(conectar.datos_a_gemini())

    async def test_consentimiento_solo_con_el_boton_o_la_frase(self):
        self.nucleo._avisar_entrena()
        p = self.nucleo.pendiente
        self.assertEqual(p.nivel, frenos.CON_OK)
        await self.cara.pedir("sí", "voz")
        await asyncio.sleep(0.3)
        self.assertIsNone(conectar.datos_a_gemini(), "un «sí» suelto no vale (podía ser para la IA)")
        self.nucleo.pendiente = None
        (frenos.DATOS / "avisos.json").unlink(missing_ok=True)
        self.nucleo._avisar_entrena()
        await self.cara.pedir("sí, mis datos también", "texto")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("datos_gemini_si"))
        self.assertTrue(conectar.datos_a_gemini())

    async def test_no_tras_una_respuesta_que_pregunta(self):
        with mock.patch.object(nucleo_mod.Nucleo, "_avisar_entrena") as aviso:
            self.nucleo._avisos_luego = set()
            self.ia.texto = "¿Quieres que te lo resuma?"
            with mock.patch.object(nucleo_mod.Nucleo, "_ofrecer_ia", new_callable=mock.AsyncMock) as ofrecer:
                await self.cara.pedir("lee esto")
                await self.final()
                await self.libre()
                ofrecer.assert_not_called()
                self.ia.texto = "Vale, ahí va otra cosa."
                await self.cara.pedir("cuéntame otra cosa")
                await self.libre()
                ofrecer.assert_called()
            aviso.assert_not_called()

    async def test_de_fondo_no_es_de_un_trabajo_ni_caduca_al_minuto(self):
        self.nucleo._turno_suelto.trabajo = object()
        try:
            self.nucleo._avisar_entrena()
        finally:
            self.nucleo._turno_suelto.trabajo = None
        p = self.nucleo.pendiente
        self.assertIsNone(p.trabajo)
        self.assertGreater(p.caduca, time.monotonic() + 300)
        # tras esperar su turno no se le acorta el tiempo
        self.nucleo.pendiente = None
        self.nucleo.en_espera.append(p)
        self.nucleo._siguiente_pregunta()
        self.assertIs(self.nucleo.pendiente, p)
        self.assertGreater(p.caduca, time.monotonic() + 300)


# ───────────────────────── 4. la oferta de IA y la descarga ─────────────────────────
class OfertaYDescarga(ConPregunta):
    async def test_oferta_fuera_del_bucle_y_una_vez_al_dia(self):
        hilos = []

        def oferta():
            hilos.append(threading.current_thread() is threading.main_thread())
            return None
        with mock.patch.object(equipo, "oferta", oferta):
            for texto in ("cuéntame algo", "otra cosa", "y otra"):
                await self.cara.pedir(texto)
                await self.libre()
        self.assertEqual(hilos, [False], "una sola vez y fuera del hilo principal")

    async def test_la_oferta_es_con_boton(self):
        plan = {"ok": True, "archivo": "x.gguf", "nivel": "alta", "gb": 5.0, "minutos": 10, "tipo": "nueva"}
        (frenos.DATOS / "avisos.json").unlink(missing_ok=True)
        self.addCleanup((frenos.DATOS / "avisos.json").unlink, missing_ok=True)
        with mock.patch.object(equipo, "oferta", lambda: plan):
            await self.nucleo._ofrecer_ia()
        self.assertEqual(self.nucleo.pendiente.nivel, frenos.CON_OK)

    async def test_sin_estado_no_espera_horas(self):
        with mock.patch.object(equipo, "estado_mejora", lambda: None):
            await asyncio.wait_for(self.nucleo._vigilar_mejora("alta", pausa=0.01, sin_estado=0.2), 3)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso" and m["texto"] == frases.frase(
            "mejorar_ia_fallo", nivel="alta", hace_falta="", libres=""), 2)

    async def test_el_latido_lo_mantiene(self):
        empieza = time.monotonic()

        def estado():
            if time.monotonic() - empieza < 0.5:
                return {"fase": "comprobando", "nivel": "alta", "cuando": time.time()}
            return {"fase": "lista", "nivel": "alta", "cuando": time.time()}
        with mock.patch.object(equipo, "estado_mejora", estado):
            await asyncio.wait_for(self.nucleo._vigilar_mejora("alta", pausa=0.01, sin_estado=0.2), 3)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase(
            "mejorar_ia_lista", nivel="alta"), 2)

    async def test_cancelar_mientras_vigila_aunque_el_estado_sea_viejo(self):
        viejo = {"fase": "comprobando", "nivel": "alta", "cuando": time.time() - 900}
        with mock.patch.object(equipo, "estado_mejora", lambda: viejo):
            vigila = self.nucleo._fondo(self.nucleo._vigilar_mejora("alta", pausa=0.05))
            await asyncio.sleep(0.1)
            clase, texto = await self.nucleo._mejorar_ia(frenos.LIBRE, {"que": "cancelar"}, "cancela la descarga")
            vigila.cancel()
        self.assertEqual(texto, frases.frase("mejorar_ia_cancelada"))
        self.assertEqual(self.brazo.hechas("equipo.mejorar_ia")[-1][1], {"que": "cancelar"})


# ───────────────────────── 7. «+ Nueva» lo olvida todo ─────────────────────────
class NuevaConversacion(ConPregunta):
    async def test_nueva_olvida(self):
        n = self.nucleo
        n.correo_sin_destino = {"accion": "redactar", "args": {}, "caduca": time.monotonic() + 300}
        n._dichos = [(time.monotonic(), "hola")]
        n.vistas_antes = ["archivos"]
        n.whatsapp_pedido = "dile hola"
        n.ultimo_archivo = "Documentos/Carta.txt"
        await self.cara.mandar({"tipo": "toque", "accion": "nueva"})
        await asyncio.sleep(0.2)
        self.assertIsNone(n.correo_sin_destino)
        self.assertEqual(n._dichos, [])
        self.assertEqual(n.vistas_antes, [])
        self.assertEqual(n.whatsapp_pedido, "")
        self.assertIsNone(n.ultimo_archivo)


# ───────────────────────── 9. la plantilla pedida sigue tras el «sí» ─────────────────────────
class PlantillaTrasElSi(ConPregunta):
    async def test_plantilla_con_si(self):
        original = frenos.decidir

        def decidir(nombre, args, *resto, **mas):
            if nombre == "escribir":
                return frenos.CON_VOZ, ""
            return original(nombre, args, *resto, **mas)
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Formato.txt",
                                                  "texto": "Nombre:\nCédula:\nFirma: ________"}), "Listo."]
        with mock.patch.object(frenos, "decidir", decidir):
            await self.cara.pedir("hazme un formato en blanco para llenar")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"] and m["clase"] != "pregunta"
                                    and m["clase"] != "progreso")
        self.assertTrue((self.trabajo / "Documentos" / "Formato.txt").exists(), self.cara.textos())


# ───────────────────────── 10 y S9. lo secreto sigue secreto ─────────────────────────
class SecretoSigue(ConPregunta):
    async def test_la_ficha_no_baja_lo_secreto(self):
        self.nucleo.privado_turno = "secreto"
        with mock.patch.object(perfil, "para_la_ia", lambda *a, **k: "(Su ficha: Ana)"):
            await self.nucleo._pensar("escríbele a Pedro", self.nucleo._id("t"))
        self.assertEqual(self.nucleo.marcas[-1][1], "secreto")

    def test_tarjeta_escondida_en_entidades(self):
        self.nucleo.privado_turno = False
        oculto = "".join(f"&#{ord(c)};" for c in "4111 1111 1111 1111")
        self.assertTrue(frenos.tiene_secretos(oculto))
        self.nucleo._marcar_privado("web", "abrir", f"tu tarjeta: {oculto}")
        self.assertEqual(self.nucleo.privado_turno, "secreto")


if __name__ == "__main__":
    unittest.main()
