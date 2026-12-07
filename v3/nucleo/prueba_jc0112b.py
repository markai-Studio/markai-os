# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que salió de la revisión con pruebas tras la 2912d (JC 01/12, para la 2912e):

1. Un «sí» mal oído («Sync.», «cí», «yes») no era un sí: la pregunta se caía y la frase iba a la IA («te voy a cantar
   una canción de Spider-Man»). Ahora esas formas son un sí y, con el micro abierto para el «sí», 1 o 2 palabras que
   no son una orden se repreguntan (una vez); nunca van a la IA.
2. Promesas falsas: sin haber usado ninguna herramienta, «te voy a…», «ahora mismo lo…» con un verbo de hacer o un
   participio suelto («Alarma creada.») se cambian por la frase honesta. Las explicaciones («voy a explicarte») no.
3. «Markai» a mitad de frase: el oído mira si había voz seguida justo antes (una mención: se ignora) y el núcleo
   ignora lo que sigue en tercera persona («me dijo que…»).
4. Modo conversación con más gente: la vuelta que empieza con voz ya sonando se ignora; dos vueltas seguidas sin
   entender lo terminan; sin pedido claro, la IA no da consejos.
5. La pregunta propia no abre el micro sola si hace nada se oían voces en la sala.

Uso: python3 -m unittest prueba_jc0112b   (desde v3/nucleo)
"""
import array
import asyncio
import importlib.machinery
import importlib.util
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import ClientePrueba
import conversacion
import frases
import nucleo as nucleo_mod
import rutas
import prueba_asus0112
import prueba_conversacion
from prueba_lupa1711 import ConPregunta, hasta

SISTEMA = pathlib.Path(__file__).resolve().parent.parent / "sistema"


def _oido():
    sys.path.insert(0, str(SISTEMA))
    cargador = importlib.machinery.SourceFileLoader("oido_2912e", str(SISTEMA / "oido"))
    spec = importlib.util.spec_from_loader("oido_2912e", cargador)
    modulo = importlib.util.module_from_spec(spec)
    cargador.exec_module(modulo)
    return modulo


oido = _oido()


def _sin_sus_pruebas(clase):
    """Una clase hija de la de otra prueba, sin volver a correr aquí las pruebas heredadas (solo las suyas)."""
    for nombre in dir(clase):
        if nombre.startswith("test") and nombre not in clase.__dict__:
            setattr(clase, nombre, None)
    return clase


def audio(nivel, segundos):
    return array.array("h", [nivel, -nivel] * int(oido.TASA * segundos / 2)).tobytes()


# ───────────────────────── 1. el «sí» mal oído ─────────────────────────
class SiMalOido(unittest.TestCase):
    def test_formas_parecidas_son_un_si(self):
        for dicho in ("sync", "Sync.", "cí", "ci", "yes", "sii", "see", "sink", "Sí.", "sync, envíalo"):
            self.assertEqual(nucleo_mod.si_o_no(rutas.normal(dicho)), "si", dicho)

    def test_sin_colisiones(self):
        for dicho in ("sincroniza", "cine", "si llueve abre la ventana", "sinceramente no", "yes sir abre firefox"):
            self.assertIsNone(nucleo_mod.si_o_no(rutas.normal(dicho)), dicho)
        self.assertEqual(nucleo_mod.si_o_no("no"), "no")

    def test_lo_corto_que_no_es_orden(self):
        for dicho in ("spider", "sí ya", "cantar", "la canción"):
            self.assertTrue(nucleo_mod.respuesta_corta(rutas.normal(dicho)), dicho)
        for dicho in ("abre firefox", "para", "qué hora es", "chao", "sube el volumen"):
            self.assertFalse(nucleo_mod.respuesta_corta(rutas.normal(dicho)), dicho)


class SiMalOidoConLaPregunta(ConPregunta):
    async def micro_para_el_si(self):
        self.oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        self.addAsyncCleanup(self.oido.__aexit__)
        await self.pregunta_apagar("voz")
        await self.oido.mandar({"tipo": "oido.despierto"})
        await hasta(lambda: self.nucleo.escuchando)

    def repreguntas(self):
        return [m for m in self.cara.recibido if m.get("texto") == frases.frase("di_si_o_no")]

    async def test_sync_confirma(self):
        await self.micro_para_el_si()
        await self.cara.pedir("Sync.", "voz")
        self.assertTrue(await hasta(lambda: self.brazo.hechas("sistema.apagar")))
        self.assertEqual(self.ia.pedidos, [])

    async def test_lo_raro_se_repregunta_y_nunca_va_a_la_ia(self):
        await self.micro_para_el_si()
        p = self.nucleo.pendiente
        await self.cara.pedir("Spider.", "voz")
        await self.libre()
        self.assertEqual(len(self.repreguntas()), 1, "se repregunta «¿sí o no?»")
        self.assertIs(self.nucleo.pendiente, p, "la pregunta no se cae")
        await self.oido.mandar({"tipo": "oido.despierto"})
        await hasta(lambda: self.nucleo.escuchando)
        await self.cara.pedir("Spider man", "voz")
        await self.libre()
        self.assertEqual(self.repreguntas(), [], "una sola repregunta")
        self.assertTrue([m for m in self.cara.recibido if m.get("texto") == nucleo_mod.t("confirmar_pista")])
        self.assertIs(self.nucleo.pendiente, p, "sigue a la vista (el botón)")
        self.assertEqual(self.ia.pedidos, [], "nunca a la IA")
        self.assertEqual(self.brazo.hechas("sistema.apagar"), [])


# ───────────────────────── 2. promesas falsas ─────────────────────────
class PromesasFalsas(unittest.TestCase):
    def test_futuro_y_participios_sin_herramienta(self):
        for texto in ("Te voy a cantar una canción de Spider-Man.", "Voy a activar el modo noche.",
                      "Voy a ponerte música.", "Ahora mismo lo pongo.", "Enseguida te lo envío.", "Alarma creada.",
                      "Notificaciones silenciadas.", "Activado.", "Listo, carpeta creada."):
            self.assertEqual(nucleo_mod.corregir(texto, set()), frases.frase(nucleo_mod.SIN_HERRAMIENTA), texto)

    def test_con_herramienta_vale(self):
        for texto in ("Alarma creada.", "Voy a abrir la carpeta que pediste."):
            self.assertIsNone(nucleo_mod.corregir(texto, {"alarma"}), texto)

    def test_explicar_o_informar_no_se_tapa(self):
        for texto in ("Voy a explicarte cómo funciona.", "Te voy a contar un chiste.", "El wifi está activado.",
                      "La tienda está abierta hasta las 8.", "Es una puerta abierta.", "La reunión fue cancelada.",
                      "No voy a borrar nada.", "Bogotá es la capital de Colombia.", "Te ayudo con eso: dime qué hora."):
            self.assertIsNone(nucleo_mod.corregir(texto, set()), texto)


# ───────────────────────── 3. «Markai» a mitad de frase ─────────────────────────
class MencionEnElOido(unittest.IsolatedAsyncioTestCase):
    def test_racha_de_voz(self):
        p = 0.1
        self.assertAlmostEqual(oido.voz_seguida([False] * 10 + [True] * 6, p), 0.6)
        self.assertAlmostEqual(oido.voz_seguida([True] * 6 + [False] * 2, p), 0.6, msg="el silencio del final no")
        self.assertAlmostEqual(oido.voz_seguida([True] * 8 + [False] * 2 + [True] * 6, p), 1.6,
                               msg="un hueco corto es la misma frase")
        self.assertAlmostEqual(oido.voz_seguida([True] * 8 + [False] * 5 + [True] * 6, p), 0.6,
                               msg="una pausa de 0,5 s separa")
        self.assertTrue(oido.es_mencion([True] * 20, p), "voz seguida 2 s: a mitad de frase")
        self.assertFalse(oido.es_mencion([False] * 12 + [True] * 6, p), "«Markai» tras una pausa")
        self.assertFalse(oido.es_mencion([False] * 8 + [True] * 3 + [False] + [True] * 6, p), "«oye, Markai»")

    async def oir(self, antes):
        o, mandado = oido.Oido(), []
        o.mandar = mandado.append
        o.escritor = object()
        o.vad = mock.Mock(activo=False)
        o.palabra = mock.Mock()
        o.palabra.oir.return_value = False
        trozo = int(oido.TASA * 2 * 0.128)
        for i in range(0, len(antes), trozo):
            await o.trozo_de_fondo(antes[i:i + trozo])
        o.palabra.oir.return_value = True
        await o.trozo_de_fondo(audio(3000, 0.128))
        return mandado, o

    async def test_a_mitad_de_frase_se_ignora(self):
        mandado, o = await self.oir(audio(20, 3.0) + audio(3000, 2.0))
        self.assertNotIn({"tipo": "oido.palabra"}, mandado)
        self.assertIsNone(o.tras_palabra)

    async def test_tras_una_pausa_despierta(self):
        mandado, o = await self.oir(audio(20, 3.0) + audio(3000, 0.6) + audio(20, 0.7) + audio(3000, 0.4))
        self.assertIn({"tipo": "oido.palabra"}, mandado)
        mandado, o = await self.oir(audio(20, 3.0))
        self.assertIn({"tipo": "oido.palabra"}, mandado, "«Markai» a secas")
        self.assertIsNotNone(o.tras_palabra)

    async def test_voces_en_la_sala_se_avisan_sin_ruido(self):
        mandado, _ = await self.oir(audio(20, 3.0) + audio(3000, 0.6) + audio(20, 1.0) + audio(3000, 0.6))
        self.assertEqual(sum(1 for m in mandado if m["tipo"] == "oido.voces"), 1, "como mucho cada 2 s")
        mandado, _ = await self.oir(audio(20, 3.0))
        self.assertEqual([m for m in mandado if m["tipo"] == "oido.voces"], [], "sin voces, nada")


class MencionEnElNucleo(prueba_conversacion.EnElNucleo):
    def test_tercera_persona(self):
        for dicho in ("Markai me dijo que iba a llover", "dice que mañana", "es que no sé", "le pregunté y nada",
                      "y me dijo que no"):
            self.assertTrue(nucleo_mod.mencion(dicho), dicho)
        for dicho in ("abre YouTube", "qué hora es", "le mandas un WhatsApp a mi mamá", "puede poner música",
                      "me pones música"):
            self.assertFalse(nucleo_mod.mencion(dicho), dicho)

    async def test_se_ignora_en_silencio(self):
        await self.oido.mandar({"tipo": "pedido", "texto": "me dijo que mañana llueve", "origen": "palabra"})
        n = await self.cara.esperar(lambda m: m["tipo"] == "oido.nada")
        self.assertTrue(n.get("conversacion"), "sin «No te oí»")
        await asyncio.sleep(0.2)
        self.assertEqual(self.ia.pedidos, [])
        self.assertFalse([m for m in self.cara.recibido if m.get("tipo") == "tarjeta"], "nada que decir")

    async def test_en_la_conversacion_si_vale(self):
        await self.empezar()
        await self.vuelta(1)
        self.cara.recibido.clear()
        await self.oido.mandar({"tipo": "pedido", "texto": "es que no sé qué hora es", "origen": "palabra"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("respuesta", "hecho"))
        self.assertFalse([m for m in self.cara.recibido if m.get("tipo") == "oido.nada"])


_sin_sus_pruebas(MencionEnElNucleo)  # (las de prueba_conversacion ya corren allí)


# ───────────────────────── 4. modo conversación con más gente ─────────────────────────
class SinEntender(unittest.TestCase):
    def test_que_es_no_entender(self):
        for texto in ("¿A qué te refieres?", "No te entendí, ¿me lo repites?", "¿Me lo dices otra vez?",
                      "Perdona, no te he entendido bien."):
            self.assertTrue(conversacion.sin_entender(texto), texto)
        for texto in ("Son las tres y cuarto.", "Claro. Bogotá es la capital. ¿Quieres saber algo más de ella?",
                      ""):
            self.assertFalse(conversacion.sin_entender(texto), texto)
        self.assertFalse(conversacion.sin_entender("¿A qué te refieres?", hizo=True))

    def test_dos_seguidas_lo_terminan(self):
        c = conversacion.Conversacion()
        c.empezar()
        self.assertFalse(c.respondio(False))
        self.assertFalse(c.respondio(True), "una que entiende pone a cero")
        self.assertFalse(c.respondio(False))
        self.assertTrue(c.respondio(False))


class ConversacionConGente(prueba_conversacion.EnElNucleo):

    async def test_dos_vueltas_sin_entender_lo_terminan(self):
        self.ia.texto = "¿A qué te refieres?"
        await self.empezar()
        for n in (1, 2):
            await self.vuelta(n)
            await self.oido.mandar({"tipo": "pedido", "texto": "y entonces ella le compró el carro azul",
                                    "origen": "palabra"})
            await asyncio.sleep(0.3)
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == conversacion.FIN_NO_ENTIENDE)
        self.assertEqual(m["clase"], "hecho")
        self.assertFalse(self.nucleo.conversacion.activa)
        self.assertEqual(len(self.abiertas()), 2, "no se vuelve a abrir")

    async def test_sin_pedido_claro_sin_consejos(self):
        await self.empezar()
        await self.vuelta(1)
        await self.oido.mandar({"tipo": "pedido", "texto": "y entonces ella le compró el carro azul", "origen": "palabra"})
        self.assertTrue(await hasta(lambda: self.ia.pedidos))
        self.assertIn("modo conversación: te oye sin que diga Markai", str(self.ia.pedidos[-1]))
        self.nucleo._fin_conversacion("prueba", decir=False)


_sin_sus_pruebas(ConversacionConGente)


class VueltaConVozYaSonando(unittest.IsolatedAsyncioTestCase):
    class Vad:
        activo = True

        def reiniciar(self):
            pass

        def probabilidades(self, a):
            return [0.9 if oido.rms(a[i:i + 1024]) > 500 else 0.0 for i in range(0, len(a) - 1023, 1024)]

    def preparar(self, antes):
        o, mandado = oido.Oido(), []
        o.mandar = mandado.append
        o.vad = self.Vad()
        o.flujo = mock.Mock(returncode=None)
        o.reciente = bytearray(antes)
        return o, mandado

    async def test_habia_voz_al_sonar_el_pitido(self):
        carpeta = pathlib.Path(tempfile.mkdtemp())
        o, mandado = self.preparar(audio(3000, 0.6))
        with mock.patch.object(oido, "CARPETA", carpeta):
            await o.empezar(por="conversacion")
            self.assertTrue(o.voz_al_abrir)
            for _ in range(5):
                await o.trozo_de_fondo(audio(3000, 0.128))   # siguen hablando entre ellos
                await asyncio.sleep(0.16)
            self.assertTrue(await hasta(lambda: {"tipo": "oido.nada"} in mandado))
        self.assertFalse([m for m in mandado if m["tipo"] == "pedido"])
        self.assertIsNone(o.grabando)

    async def test_en_silencio_al_pitido_se_escucha(self):
        o, _ = self.preparar(audio(20, 0.6))
        with mock.patch.object(oido, "CARPETA", pathlib.Path(tempfile.mkdtemp())), \
                mock.patch.object(o, "vigilar", new=mock.AsyncMock()):
            await o.empezar(por="conversacion")
        self.assertFalse(o.voz_al_abrir, "esperaba el pitido callada: su respuesta rápida vale")


# ───────────────────────── 5. la pregunta propia con voces en la sala ─────────────────────────
class PreguntaPropiaConVoces(_sin_sus_pruebas(type("Base", (prueba_asus0112.ElAvisoConSal,), {}))):
    async def test_con_voces_en_la_sala_no_abre_el_micro(self):
        oidas = []

        async def oir(id_p, texto):
            oidas.append(id_p)
        self.nucleo._oir_respuesta = oir
        oido_cliente = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await oido_cliente.mandar({"tipo": "oido.voces"})
            self.assertTrue(await hasta(lambda: time.monotonic() - self.nucleo.voces_cerca < 2))
            await self.avisar(mock.AsyncMock(return_value=False), con_sal=False)
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            await asyncio.sleep(0.05)
            self.assertEqual(oidas, [], "con gente hablando, sigue el botón")
        finally:
            await oido_cliente.__aexit__()


if __name__ == "__main__":
    unittest.main()
