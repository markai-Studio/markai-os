# SPDX-License-Identifier: GPL-3.0-or-later
"""Asus 01/12 (JC, Ubuntu 26.04 + Plasma 6, con contraseña al entrar): tres fallos.

1. Llavero en cada reinicio: «Tu llavero está cerrado… ¿Lo abro?»; JC dice «sí» y se abre al instante, sin pedir
   nada (la contraseña de entrar ya estaba dada: pam_kwallet5 y su «sal»). Ahora, con la sal, primero se prueba a
   abrirlo sin preguntar (poco tiempo; si no se abre, se retira la petición para que no quede una ventana suelta).
2. Sin pitido en el «sí»: esa pregunta la hace Markai solo al arrancar; como la persona aún no había hablado, ni
   pitido ni micro. Ahora la pregunta propia que se dice en voz alta espera el «sí» hablado, con su pitido.
3. Modo conversación: el pitido llegaba segundos tarde (la espera del «sí» tomaba la respuesta por «escrita» y
   esperaba lo que se tarda en leerla). Ahora el pitido sale ≤ 300 ms tras callar la voz y el micro se abre justo
   detrás (del micrófono de fondo, que nunca se cerró).
Uso: python3 -m unittest prueba_asus0112   (desde v3/nucleo)
"""
import asyncio
import json
import pathlib
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que nada: datos y registro de prueba)
from dobles import ClientePrueba
import frases
import puente
from prueba_nucleo import Base

PROMPT = "/org/freedesktop/secrets/prompt/p9"


def busctl_falso(llamadas, abre_al_pedir):
    """Secret Service falso: Unlock devuelve una petición; Prompt la abre (si `abre_al_pedir`)."""
    abierto = []

    async def busctl(*argv, espera=5):
        llamadas.append(argv)
        if "ReadAlias" in argv:
            return 0, json.dumps({"type": "o", "data": ["/org/freedesktop/secrets/collection/kdewallet"]})
        if "Unlock" in argv:
            return 0, json.dumps({"type": "aoo", "data": [[], PROMPT]})
        if "Prompt" in argv and abre_al_pedir:
            abierto.append(True)
        return 0, ""

    async def estado():
        return "abierto" if abierto else "cerrado"
    return busctl, estado


# ───────────────────────── 1. el llavero ─────────────────────────
class AbrirSinPreguntar(unittest.IsolatedAsyncioTestCase):
    async def test_se_abre_al_pedirlo_sin_ventana(self):
        llamadas = []
        busctl, estado = busctl_falso(llamadas, abre_al_pedir=True)
        self.assertTrue(await puente.abrir_llavero(1, 0.01, busctl, estado, silencioso=True))
        self.assertFalse(any("Dismiss" in a for a in llamadas), "abierto: nada que retirar")

    async def test_si_no_se_abre_no_deja_ventana(self):
        llamadas = []
        busctl, estado = busctl_falso(llamadas, abre_al_pedir=False)
        inicio = time.monotonic()
        self.assertFalse(await puente.abrir_llavero(0.1, 0.01, busctl, estado, silencioso=True))
        self.assertLess(time.monotonic() - inicio, 1.0, "poco tiempo")
        self.assertTrue(any("Dismiss" in a and PROMPT in a for a in llamadas),
                        "se retira la petición: ninguna ventana de contraseña sin que nadie la pidiera")

    async def test_con_la_persona_no_se_retira(self):
        llamadas = []
        busctl, estado = busctl_falso(llamadas, abre_al_pedir=False)
        self.assertFalse(await puente.abrir_llavero(0.05, 0.01, busctl, estado))
        self.assertFalse(any("Dismiss" in a for a in llamadas), "si lo pidió ella, su ventana es suya")

    def test_la_sal_de_la_entrada(self):
        self.assertEqual(puente.sal_de_la_entrada().parts[-2:], ("kwalletd", "kdewallet.salt"))


class ElAvisoConSal(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.carpeta = pathlib.Path(tempfile.mkdtemp(prefix="mk-sal-"))
        self.sal = self.carpeta / "kdewallet.salt"
        self.voz = await ClientePrueba(self.ruta, "voz").__aenter__()

    async def asyncTearDown(self):
        puente.LLAVERO_CERRADO.clear()
        self.nucleo.pendiente = None
        await self.voz.__aexit__()
        await super().asyncTearDown()

    async def avisar(self, abrir, con_sal=True):
        if con_sal:
            self.sal.write_bytes(b"x" * 56)
        puente.LLAVERO_CERRADO.update({"groq", "gemini"})
        self.puente._llaves.update({"groq": None, "gemini": None})

        async def cerrado(*a, **k):
            return "cerrado"
        self.parches = [mock.patch.object(puente, "esperar_llavero", cerrado),
                        mock.patch.object(puente, "abrir_llavero", abrir),
                        mock.patch.object(puente, "sal_de_la_entrada", lambda: self.sal)]
        for p in self.parches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.parches])
        self.cara.recibido.clear()
        self.nucleo._avisar_llavero_cerrado()

    async def test_con_sal_se_abre_sin_preguntar(self):
        abrir = mock.AsyncMock(return_value=True)
        await self.avisar(abrir)
        for _ in range(50):
            if not puente.LLAVERO_CERRADO:
                break
            await asyncio.sleep(0.02)
        self.assertEqual(puente.LLAVERO_CERRADO, set())
        abrir.assert_awaited_once()
        self.assertTrue(abrir.await_args.kwargs.get("silencioso"), "sin ventana ni pregunta")
        self.assertNotIn("gemini", self.puente._llaves, "las llaves se vuelven a leer ya")
        await asyncio.sleep(0.1)
        self.assertFalse([m for m in self.cara.recibido if m.get("tipo") == "tarjeta"], "no se pregunta nada")

    async def test_con_sal_que_no_basta_pregunta_como_siempre(self):
        abrir = mock.AsyncMock(side_effect=[False, True])
        await self.avisar(abrir)
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertEqual(p["texto"].split(" ¿")[0], frases.frase("llavero_cerrado", quien="Groq y Gemini")
                         .split(" ¿")[0])
        await self.cara.pedir("sí")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho")
        self.assertEqual(abrir.await_count, 2)
        self.assertTrue(abrir.await_args_list[0].kwargs.get("silencioso"))
        self.assertFalse(abrir.await_args_list[1].kwargs.get("silencioso"), "con su «sí», su ventana")

    async def test_sin_sal_no_se_intenta_a_escondidas(self):
        abrir = mock.AsyncMock(return_value=True)
        await self.avisar(abrir, con_sal=False)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        abrir.assert_not_awaited()

    # ───────────── 2. el pitido en el «sí» de la pregunta propia ─────────────
    async def test_la_pregunta_propia_dicha_abre_el_micro_con_pitido(self):
        oidas = []

        async def oir(id_p, texto):
            oidas.append(id_p)
        self.nucleo._oir_respuesta = oir
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            self.assertNotEqual(self.nucleo.ultimo_origen, "voz", "al arrancar nadie ha hablado aún")
            await self.avisar(mock.AsyncMock(return_value=False), con_sal=False)
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            await asyncio.sleep(0.05)
            self.assertEqual(oidas, [p["id"]], "se dijo en voz alta: pitido y micro para su «sí»")
        finally:
            await oido.__aexit__()

    async def test_si_acaba_de_escribir_sigue_con_el_teclado(self):
        oidas = []

        async def oir(id_p, texto):
            oidas.append(id_p)
        self.nucleo._oir_respuesta = oir
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            self.nucleo.ultima_accion = time.monotonic()
            await self.avisar(mock.AsyncMock(return_value=False), con_sal=False)
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            await asyncio.sleep(0.05)
            self.assertEqual(oidas, [])
        finally:
            await oido.__aexit__()


# ───────────────────────── 3. el pitido de la conversación ─────────────────────────
class CallaYa(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.suena = False
        self.nucleo._suena_algo = lambda: self.suena

    async def apagar_en(self, segundos):
        await asyncio.sleep(segundos)
        self.suena = False
        return time.monotonic()

    async def test_pitido_poco_despues_de_callar(self):
        self.suena = True
        ahora = time.monotonic()
        self.nucleo.ultimo_decir = ahora
        apagar = asyncio.ensure_future(self.apagar_en(0.3))
        callo = await self.nucleo._conv_esperar_fin("Son las tres.", ahora - 1, ahora)
        fin_real = await apagar
        tarde = time.monotonic() - fin_real
        self.assertLess(tarde, 0.3, f"listo {tarde * 1000:.0f} ms tras el final real (antes, segundos)")
        self.assertIsNotNone(callo)

    async def test_si_ya_callo_no_espera(self):
        ahora = time.monotonic()
        self.nucleo.ultimo_decir = ahora - 1.0
        inicio = time.monotonic()
        callo = await self.nucleo._conv_esperar_fin("Una respuesta bastante larga " * 10, ahora - 2, ahora - 0.5)
        self.assertLess(time.monotonic() - inicio, 0.1, "ya calló: nada de «el tiempo de leerla»")
        self.assertAlmostEqual(callo, ahora - 0.5, places=3)

    async def test_escrita_el_tiempo_de_leerla(self):
        self.nucleo.ultimo_decir = 0.0
        inicio = time.monotonic()
        self.assertIsNone(await self.nucleo._conv_esperar_fin("hola", time.monotonic(), None))
        self.assertGreaterEqual(time.monotonic() - inicio, 0.1)

    async def test_no_corta_entre_frases_de_la_voz_aparte(self):
        self.suena = True
        ahora = time.monotonic()
        self.nucleo.ultimo_decir = ahora
        self.nucleo._voz_mandadas["d7"] = ahora   # la segunda frase aún por sonar

        async def frases_seguidas():
            await asyncio.sleep(0.1)
            self.suena = False      # hueco entre frases (la voz aparte fabrica la siguiente)
            await asyncio.sleep(0.3)
            self.suena = True
            await asyncio.sleep(0.1)
            self.suena = False
            self.nucleo._voz_mandadas.clear()   # voz.acaba de la última
            return time.monotonic()
        tarea = asyncio.ensure_future(frases_seguidas())
        await self.nucleo._conv_esperar_fin("Uno. Dos.", ahora - 1, ahora)
        self.assertTrue(tarea.done(), "esperó a la segunda frase")
        self.assertLess(time.monotonic() - tarea.result(), 0.3)

    async def test_la_vuelta_abre_el_micro_ya(self):
        import conversacion
        tines = []

        async def tin(local=False):
            tines.append(time.monotonic())
            return True
        self.nucleo._sonar_tin = tin
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            self.suena = True   # dice «Vale, hablemos…»
            await self.cara.pedir("Markai, activa el modo conversación", origen="voz")
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == conversacion.EMPEZADO)
            fin_real = await self.apagar_en(0.4)
            o = await oido.esperar(lambda m: m["tipo"] == "escucha" and m.get("por") == "conversacion")
            self.assertLess(tines[0] - fin_real, 0.3, "el pitido, casi al momento")
            self.assertLess(o["_t"] - fin_real, 0.4, "y el micro abierto justo detrás")
        finally:
            self.nucleo._fin_conversacion("prueba", decir=False)
            await oido.__aexit__()


if __name__ == "__main__":
    unittest.main()
