# SPDX-License-Identifier: GPL-3.0-or-later
"""JC y su amigo 27-28/11: «la voz a veces sí y a veces no»; Markai tiene que contestar TODO hablando.

- Todo se dice; lo largo, el principio en voz y «el resto te lo dejo en pantalla» (en la tarjeta y mientras llega).
- Nunca en voz: lo secreto en sí (contraseña, tarjeta, clave) ni un código de la terminal; con la pantalla bloqueada,
  solo lo que la persona acaba de preguntar hablando. Lo privado: en el equipo sí, a ElevenLabs nunca.
- «No hables» se respeta; si le habla con la voz apagada, se le recuerda una vez (por escrito) cómo volver a oírla.
- La voz del equipo se recupera sola: si falla, levanta su servicio y lo intenta otra vez; si falta su puerta, la
  levanta; si se atasca, la corta y sigue. ElevenLabs sin saldo o con la llave mala: un rato sin probar.
- Kokoro: una medida mala (con el procesador ocupado) ya no la descarta para siempre.
- «¿Qué voz usas?»: Kokoro, davefx o ElevenLabs, con su nombre.
Uso: python3 -m unittest prueba_voz2811   (desde v3/nucleo)
"""
import asyncio
import json
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos en una carpeta temporal)
import frenos
import nucleo as nucleo_mod
import voz_equipo
import voz_nube
from frases import frase
from nucleo import Salida, para_voz, recorte_voz, VOZ_MAX_LETRAS
from pronunciar import para_oir
import prueba_nucleo as pn
import prueba_voz_equipo as pve

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "sistema"))
import voz_local  # noqa: E402

LARGA = ("Te cuento lo que encontré sobre el clima de esta semana en Medellín. El lunes estará nublado y fresco. "
         "El martes llueve por la tarde, así que lleva paraguas. El miércoles sale el sol y sube a veintiocho grados. "
         "El jueves vuelve la lluvia desde temprano. El viernes, por fin, un día despejado y agradable para salir. "
         "El fin de semana pinta tranquilo, con algo de viento por la noche.")


class Recorte(unittest.TestCase):
    def test_corta_lo_largo(self):
        dichas, resto = para_voz(["Hola.", "Listo, ya está."])
        self.assertEqual((dichas, resto), (["Hola.", "Listo, ya está."], False), "lo corto, entero")
        dichas, resto = para_voz(LARGA.split(". "))
        self.assertTrue(resto)
        self.assertLessEqual(sum(map(len, dichas)), VOZ_MAX_LETRAS)
        self.assertTrue(dichas[0].startswith("Te cuento"), "el principio, que es lo importante")

    def test_una_frase_larguisima(self):
        f = "uno, " * 200
        corta = recorte_voz(f)
        self.assertLessEqual(len(corta), VOZ_MAX_LETRAS + 1)
        self.assertEqual(para_voz([f])[1], True)


class Todo(pn.Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        n = self.nucleo
        n.voz_nube, n.voz_equipo, n.voz_grabada = pve.Voz(puede=False), pve.Voz(), pve.Voz()
        n.privado_turno, n.marcas = False, []
        (frenos.DATOS / "ajustes.json").unlink(missing_ok=True)

    def dichos(self):
        return self.nucleo.voz_equipo.dichos

    def test_lo_largo_el_principio_y_el_resto_en_pantalla(self):
        self.nucleo.tarjeta("t1", "respuesta", LARGA)
        self.assertEqual(self.dichos()[-1], frase("voz_resto_en_pantalla"))
        self.assertLessEqual(sum(len(d) for d in self.dichos()[:-1]), VOZ_MAX_LETRAS)
        self.assertTrue(self.dichos()[0].startswith("Te cuento"))

    def test_lo_corto_entero(self):
        self.nucleo.tarjeta("t1", "respuesta", "Son las tres. Mañana llueve.")
        self.assertEqual(self.dichos(), ["Son las tres.", "Mañana llueve."])

    def test_mientras_llega_tambien_se_corta(self):
        s = Salida(self.nucleo, "t2")
        for palabra in LARGA.split(" "):
            s.anadir(palabra + " ")
        s.cerrar()
        self.assertEqual(self.dichos()[-1], frase("voz_resto_en_pantalla"))
        self.assertLessEqual(sum(len(d) for d in self.dichos()[:-1]), VOZ_MAX_LETRAS)
        self.assertEqual(self.dichos().count(frase("voz_resto_en_pantalla")), 1)

    def test_lo_privado_en_el_equipo_si(self):
        self.nucleo.voz_nube = pve.Voz()
        self.nucleo.privado_turno = "secreto"   # el dinero de su libreta: sí se dice, en el equipo
        self.nucleo.decir("Este mes gastaste doscientos mil pesos.")
        self.assertEqual(self.nucleo.voz_nube.dichos, [], "a ElevenLabs nunca")
        self.assertEqual(self.dichos(), ["Este mes gastaste doscientos mil pesos."])

    def test_lo_secreto_en_si_nunca_en_voz(self):
        for texto in ("Tu contraseña: perro123", "La tarjeta es 4111 1111 1111 1111", "Usa sk-ant-abcdefghijklmnopqrstu"):
            self.nucleo.decir(texto)
        self.assertEqual(self.dichos(), [])

    def test_el_codigo_de_la_terminal_nunca_en_voz(self):
        p = nucleo_mod.Pendiente("t9", "terminal", "ejecutar", {}, frenos.CON_OK, "")
        p.reto = mock.Mock(codigo="R457")
        self.nucleo.pendiente = p
        self.nucleo.decir("Para seguir, escribe R457.")
        self.nucleo.decir("Escribe el código K318 para seguir.")
        self.assertEqual(self.dichos(), [])
        self.nucleo.decir("El vuelo A320 sale a las tres.")
        self.assertEqual(self.dichos(), ["El vuelo A320 sale a las tres."], "un número así sin «código» sí se dice")

    def test_pantalla_bloqueada(self):
        self.nucleo.bloqueo_visto = True
        self.nucleo.decir("Terminó la copia de tus fotos.")   # de fondo, sin turno
        self.assertEqual(self.dichos(), [])
        turno = nucleo_mod.Turno("qué hora es")
        token = nucleo_mod._TURNO.set(turno)
        try:
            self.nucleo.ultimo_origen = "voz"
            self.nucleo.decir("Son las tres.")   # lo que acaba de preguntar hablando: sí
            self.nucleo.ultimo_origen = "texto"
            self.nucleo.decir("Otra cosa.")
        finally:
            nucleo_mod._TURNO.reset(token)
        self.assertEqual(self.dichos(), ["Son las tres."])

    async def test_el_bloqueo_se_apunta_al_mirarlo(self):
        self.bloqueada = True
        self.assertTrue(await self.nucleo.bloqueada())
        self.assertTrue(self.nucleo.bloqueo_visto)
        self.bloqueada = False
        await self.nucleo.bloqueada()
        self.assertFalse(self.nucleo.bloqueo_visto)

    async def test_no_hables_se_respeta_y_se_recuerda_una_vez(self):
        self.nucleo._poner_ajuste("voz_callada", True)
        for _ in range(2):
            self.nucleo.ultimo_origen = "voz"
            await self.nucleo._atender_pedido("qué hora es")
        await asyncio.sleep(0.2)   # lo que llega a la barra
        avisos = [m for m in self.cara.recibido if m.get("tipo") == "tarjeta"
                  and m.get("texto") == frase("voz_callada_recuerdo")]
        self.assertEqual(len(avisos), 1, "una sola vez")
        self.assertEqual(self.dichos(), [], "callada: nada en voz")

    async def test_que_voz_usas_con_su_nombre(self):
        equipo = pve.EquipoFalso(hay={"rapida": True, "natural": False}, da_para=True)
        self.nucleo.voz_equipo, self.nucleo.voz_nube = equipo, None
        await self.cara.pedir("qué voz usas")
        texto = (await self.final())["texto"]
        self.assertEqual(texto, frase("voz_cual_rapida_bajando"))
        self.assertIn("davefx", texto)
        self.assertIn("Kokoro", texto)
        equipo.hay_, equipo.voz = {"rapida": True, "natural": True}, "natural"
        await self.cara.pedir("¿qué voz usas?")
        self.assertIn("Kokoro", (await self.final())["texto"])
        equipo.da_para, equipo.hay_, equipo.voz = False, {"rapida": True, "natural": False}, "rapida"
        await self.cara.pedir("qué voz usas")
        self.assertEqual((await self.final())["texto"], frase("voz_cual_rapida"))
        self.assertIn("ElevenLabs", frase("voz_cual_nube"))

    def test_los_nombres_se_pronuncian(self):
        self.assertEqual(para_oir("Hablo con davefx."), "Hablo con deiv efe equis.")
        self.assertIn("Íleven Labs", para_oir("Hablo con ElevenLabs."))


class MotorQueFallaUnaVez:
    def __init__(self):
        self.dichos, self.fallos = [], 1

    def decir(self, texto, velocidad=1.0):
        if self.fallos:
            self.fallos -= 1
            raise OSError("roto")
        self.dichos.append(texto)
        return 22050, bytes(2205 * 2)


class SeRecupera(pve.PorSuSocket):
    """La voz del equipo no se queda callada: levanta su servicio y vuelve a probar."""

    async def test_si_falla_levanta_y_lo_dice(self):
        self.motor = MotorQueFallaUnaVez()
        self.servicio.fabricas["rapida"] = lambda c: self.motor
        levantadas = []
        self.voz.reparar = lambda reiniciar: levantadas.append(reiniciar) or True
        self.voz.decir("Mañana llueve.")
        await self.callada()
        self.assertEqual(self.motor.dichos, ["Mañana llueve."], "la misma frase, otra vez, ya con el servicio en pie")
        self.assertEqual(self.reserva, [])
        self.assertEqual(len(levantadas), 1)
        self.assertEqual(self.voz.fallos, 0, "vuelve a la normalidad")

    async def test_sin_poder_levantarla_la_grabada_y_sin_insistir(self):
        levantadas = []
        self.voz.reparar = lambda reiniciar: levantadas.append(reiniciar) or False
        self.voz.decir("Esto falla.")
        self.voz.decir("Y esto falla.")
        await self.callada()
        self.assertEqual(self.reserva, ["Esto falla.", "Y esto falla."])
        self.assertEqual(len(levantadas), 1, "como mucho una vez por minuto")

    async def test_sin_su_puerta_la_levanta(self):
        """Asus 30/11: sin su puerta, la frase espera a que se levante (antes se perdía); si no se levanta, la grabada."""
        levantadas = []
        self.voz.reparar = lambda reiniciar: levantadas.append(reiniciar) or True
        self.voz.socket = self.t / "no-existe.sock"
        self.assertTrue(self.voz.decir("Hola."))
        await self.callada()
        self.assertEqual(levantadas, [False], "pone su puerta (sin reiniciar nada)")
        self.assertEqual(self.reserva, ["Hola."], "no se levantó: la dice la grabada, no se queda callada")

    async def test_sin_su_puerta_la_levanta_y_habla(self):
        """La puerta vuelve (systemd la abre otra vez): esa misma frase suena con la voz del equipo."""
        real = self.voz.socket
        self.voz.socket = self.t / "puerta.sock"

        def levantar(reiniciar):
            real.rename(self.voz.socket)
            return True
        self.voz.reparar = levantar
        self.assertTrue(self.voz.decir("Hola."))
        await self.callada()
        self.assertEqual([t for t, _ in self.motor.dichos], ["Hola."])
        self.assertEqual(self.reserva, [])

    async def test_atascada_se_corta_y_sigue(self):
        colgada = asyncio.get_running_loop().create_future()   # algo que nunca acaba (pw-play colgado)
        self.voz.tarea = asyncio.ensure_future(colgada)
        self.voz.cola.append("lo de antes")
        self.voz.avance = time.monotonic() - voz_equipo.ATASCO - 1
        self.assertTrue(self.voz.decir("Hola."))
        await self.callada()
        self.assertEqual([t for t, _ in self.motor.dichos], ["Hola."], "lo de antes, fuera; lo nuevo suena")
        self.assertTrue(colgada.cancelled() or self.voz.tarea is not colgada)


class ElevenLabsSinSaldo(unittest.IsolatedAsyncioTestCase):
    async def test_sin_saldo_descansa(self):
        import urllib.error
        llamadas = []

        async def llave():
            return "x"

        def falla(*a, **k):
            llamadas.append(1)
            raise urllib.error.HTTPError("u", 402, "sin saldo", {}, None)
        nube = voz_nube.VozNube(leer_llave=llave, de_reserva=lambda t: True, hay_red=lambda: True)
        with mock.patch.object(voz_nube, "elegida", lambda: "voz1"), \
                mock.patch.object(voz_nube.urllib.request, "urlopen", falla):
            self.assertFalse(await nube._una("Hola.", nube.vuelta))
            self.assertFalse(await nube._una("Otra.", nube.vuelta))
        self.assertEqual(len(llamadas), 1, "tras «sin saldo», un rato sin probar: habla la del equipo al momento")


class MedidaDeKokoro(unittest.TestCase):
    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="mk-medida-"))
        self.s = voz_local.Servicio(carpetas={"rapida": self.t, "natural": self.t}, medida=self.t / "m.json",
                                    fabricas={}, da_para=True)

    def poner(self, **datos):
        (self.t / "m.json").write_text(json.dumps(datos))

    def test_una_mala_no_la_descarta_para_siempre(self):
        self.poner(natural=False, fallos=1, otra_vez=time.time() + 100)
        self.assertEqual(self.s.elegir(), "rapida", "aún no toca volver a medir")
        self.poner(natural=False, fallos=1, otra_vez=time.time() - 1)
        self.assertEqual(self.s.elegir(), "natural", "toca volver a medirla")
        self.assertTrue(self.s._toca_medir())
        self.poner(natural=False, fallos=3)
        self.assertEqual(self.s.elegir(), "rapida", "tras tres malas, la rápida (salvo que la pida)")
        self.assertEqual(self.s.elegir("natural"), "natural")
        self.poner(natural=False, tiempo_real=1.2, primero=3.0)   # una medida de antes del 28/11
        self.assertEqual(self.s.elegir(), "rapida")

    def test_la_medida_cuenta_las_malas(self):
        class Lento:
            def decir(self, texto, velocidad=1.0):
                time.sleep(0.02)
                return 24000, bytes(48)   # 1 ms de voz en 20 ms: muy lento
        for n in (1, 2, 3):
            self.assertFalse(self.s._medir(Lento()))
            m = json.loads((self.t / "m.json").read_text())
            self.assertEqual(m["fallos"], n)
            self.assertEqual("otra_vez" in m, n < voz_local.MEDIDAS_MAX)
            self.assertEqual(set(m) - {"natural", "tiempo_real", "primero", "fallos", "otra_vez"}, set(),
                             "solo números")


if __name__ == "__main__":
    unittest.main()
