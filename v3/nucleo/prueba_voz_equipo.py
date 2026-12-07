# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 26/11: Markai lo dice TODO hablado también sin internet (Piper en el equipo, voz_equipo.py + voz_local.py).

- El orden de las voces: ElevenLabs (si está conectado, hay internet y no es privado) → la del equipo → las grabadas.
- La voz del equipo por su socket, con el servicio de verdad (voz_local.Servicio) y un motor y un pw-play falsos:
  suena por trozos, «para» corta al instante y, si falla, la dice la grabada.
- La pronunciación (pronunciar.py) y los ajustes por sus palabras («no hables», «más despacio»…).
- Las dos voces del equipo (JC 26/11, por niveles): «usa la voz más natural» / «la rápida» / «elige tú» y «qué voz
  tienes»; lo pedido va en cada pedido al servicio, que habla con esa (o con la rápida si la natural no está).
Uso: python3 -m unittest prueba_voz_equipo   (desde v3/nucleo)
"""
import asyncio
import os
import pathlib
import shutil
import socket
import stat
import sys
import tempfile
import time
import unittest

import dobles  # noqa: F401  (antes que frenos: los datos en una carpeta temporal)
import capacidades
import frenos
import rapido
import voz_nube
from frases import frase
from nucleo import Nucleo
from pronunciar import numero, para_oir
from voz_equipo import VELOCIDADES, VozEquipo
import prueba_nucleo as pn

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "sistema"))
import voz_local  # noqa: E402


class Pronunciar(unittest.TestCase):
    def test_nombre(self):
        self.assertEqual(para_oir("Hola, soy Markai."), "Hola, soy Markái.")
        self.assertEqual(para_oir("Bienvenido a Markai OS"), "Bienvenido a Markái o ese")

    def test_numeros(self):
        for n, dicho in ((0, "cero"), (16, "dieciséis"), (21, "veintiuno"), (100, "cien"), (101, "ciento uno"),
                         (1000, "mil"), (1001, "mil uno"), (2026, "dos mil veintiséis"), (21000, "veintiún mil"),
                         (500000, "quinientos mil"), (1000000, "un millón"), (2500000, "dos millones quinientos mil")):
            self.assertEqual(numero(n), dicho)
        self.assertEqual(para_oir("Tienes 3 correos"), "Tienes tres correos")
        self.assertEqual(para_oir("Tengo 1 mensaje y 1 hora"), "Tengo un mensaje y una hora")
        self.assertEqual(para_oir("Vinieron 21 personas"), "Vinieron veintiuna personas")
        self.assertEqual(para_oir("3,5 GB libres"), "tres coma cinco gigas libres")

    def test_monedas(self):
        self.assertEqual(para_oir("Cuesta 1.000 euros"), "Cuesta mil euros")
        self.assertEqual(para_oir("Son $20.000"), "Son veinte mil pesos")
        self.assertEqual(para_oir("Vale 1.000 €"), "Vale mil euros")
        self.assertEqual(para_oir("US$ 5"), "cinco dólares")
        self.assertEqual(para_oir("$1.000.000"), "un millón de pesos")
        self.assertEqual(para_oir("$1"), "un peso")

    def test_horas_y_fechas(self):
        self.assertEqual(para_oir("A las 10:30"), "A las diez y treinta")
        self.assertEqual(para_oir("A las 8:00"), "A las ocho en punto")
        self.assertEqual(para_oir("a las 3:15 p. m."), "a las tres y cuarto de la tarde")
        self.assertEqual(para_oir("a las 7 a.m."), "a las siete de la mañana")
        self.assertEqual(para_oir("el 26/11"), "el veintiséis de noviembre")
        self.assertEqual(para_oir("el 1/1/2027"), "el primero de enero de dos mil veintisiete")

    def test_siglas_y_signos(self):
        self.assertEqual(para_oir("Baja el PDF a la USB"), "Baja el pe de efe a la u ese be")
        self.assertEqual(para_oir("La ONU y el wifi"), "La onu y el wifi")
        self.assertEqual(para_oir("El 45 % de batería"), "El cuarenta y cinco por ciento de batería")
        self.assertEqual(para_oir("Hace 24 °C"), "Hace veinticuatro grados")

    def test_sin_emojis_ni_marcas(self):
        self.assertEqual(para_oir("✔ Listo ✅"), "Listo")
        self.assertEqual(para_oir("**Hecho** 👍 mira https://ejemplo.com"), "Hecho mira")
        self.assertEqual(para_oir("📧"), "")
        self.assertEqual(para_oir("- uno\n- dos"), "uno dos")
        self.assertEqual(para_oir("✓ ✗ → ★"), "")


class Voz:
    """Una voz falsa: apunta lo que se le pide decir; `puede` dice si va a sonar."""

    def __init__(self, puede=True, lista=True):
        self.puede, self._lista, self.dichos, self.callada = puede, lista, [], 0
        self.proceso = self.tarea = None
        self.cola = []

    def lista(self):
        return self._lista

    def decir(self, texto, grabada=None):
        if self.puede:
            self.dichos.append((texto, grabada) if grabada else texto)
        return self.puede

    def sonar_archivo(self, archivo):
        return True

    def quitar_archivos(self):
        pass

    def callar(self):
        self.callada += 1


class Orden(pn.Base):
    """nucleo.decir: ElevenLabs → la del equipo → las grabadas."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        n = self.nucleo
        n.voz_nube, n.voz_equipo, n.voz_grabada = Voz(), Voz(), Voz()
        n.privado_turno, n.marcas = False, []
        (frenos.DATOS / "ajustes.json").unlink(missing_ok=True)

    def test_con_elevenlabs(self):
        self.nucleo.decir("Hola, ¿qué tal?")
        self.assertEqual(self.nucleo.voz_nube.dichos, ["Hola, ¿qué tal?"])
        self.assertEqual(self.nucleo.voz_equipo.dichos, [])
        self.assertEqual(self.nucleo.ultima_voz, "nube")

    def test_sin_elevenlabs_la_del_equipo_lo_dice_todo(self):
        self.nucleo.voz_nube.puede = False
        self.nucleo.decir("Mañana estará nublado en Medellín.")
        self.assertEqual(self.nucleo.voz_equipo.dichos, ["Mañana estará nublado en Medellín."])
        self.assertEqual(self.nucleo.voz_grabada.dichos, [])
        self.assertEqual(self.nucleo.ultima_voz, "equipo")

    def test_lo_privado_nunca_a_elevenlabs(self):
        self.nucleo.privado_turno = True
        self.nucleo.decir("Ana dice que llega tarde.")
        self.assertEqual(self.nucleo.voz_nube.dichos, [])
        self.assertEqual(self.nucleo.voz_equipo.dichos, ["Ana dice que llega tarde."], "en el equipo sí")

    def test_sin_la_del_equipo_las_grabadas(self):
        self.nucleo.voz_nube.puede = self.nucleo.voz_equipo.puede = False
        self.nucleo.decir("Listo.")
        self.assertEqual(self.nucleo.voz_grabada.dichos, ["Listo."])
        self.assertEqual(self.nucleo.ultima_voz, "grabada")

    def test_elevenlabs_falla_y_sigue_la_del_equipo(self):
        n = self.nucleo
        self.assertTrue(n._reserva_de_nube("Sin internet."))
        self.assertEqual(n.voz_equipo.dichos, ["Sin internet."])
        self.assertIs(n.reserva_de_nube, n.voz_equipo)
        n.voz_equipo.puede = False
        self.assertTrue(n._reserva_de_nube("Listo."))
        self.assertEqual(n.voz_grabada.dichos, ["Listo."])
        self.assertIs(n.reserva_de_nube, n.voz_grabada)

    def test_no_hables(self):
        self.nucleo._poner_ajuste("voz_callada", True)
        self.nucleo.decir("Esto no suena.")
        self.assertEqual((self.nucleo.voz_nube.dichos, self.nucleo.voz_equipo.dichos,
                          self.nucleo.voz_grabada.dichos), ([], [], []))

    def test_callar_calla_a_todas(self):
        self.nucleo.enviar({"tipo": "callar"})
        self.assertEqual([v.callada for v in (self.nucleo.voz_nube, self.nucleo.voz_equipo,
                                              self.nucleo.voz_grabada)], [1, 1, 1])

    def test_lo_tecnico_no_se_dice(self):
        self.nucleo.voz_nube.puede = False
        self.nucleo.decir("Traceback (most recent call last)")
        self.assertEqual(self.nucleo.voz_equipo.dichos, [])


class Ajustes(pn.Base):
    """«No hables», «vuelve a hablar», «más despacio», «más rápido»: por el camino rápido, sin la IA."""

    def test_frases(self):
        for f, cual in (("no hables", "callada"), ("Markai, no me hables", "callada"),
                        ("háblame solo por escrito", "callada"), ("apaga tu voz", "callada"),
                        ("vuelve a hablar", "habla"), ("ya puedes hablar", "habla"), ("activa tu voz", "habla"),
                        ("habla más despacio", "lenta"), ("háblame más lento por favor", "lenta"),
                        ("dime más despacio", "lenta"), ("habla más rápido", "rapida"), ("habla normal", "normal")):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f), ("voz_ajuste", cual))
        for f in ("prefiero que me hables de tú", "habla de la reunión", "no hables de eso con nadie",
                  "busca cómo hablar más despacio en una entrevista"):
            with self.subTest(f=f):
                self.assertNotEqual((rapido.buscar(f) or ("",))[0], "voz_ajuste")
        self.assertIn("voz_ajuste", capacidades.SOLO_RAPIDO)

    async def test_no_hables_y_vuelve(self):
        (frenos.DATOS / "ajustes.json").unlink(missing_ok=True)
        await self.cara.pedir("no hables")
        tarjeta = await self.final()
        self.assertEqual(tarjeta["texto"], frase("voz_callada_si"))
        self.assertIs(self.nucleo._ajuste("voz_callada"), True)
        await self.cara.pedir("vuelve a hablar")
        self.assertEqual((await self.final())["texto"], frase("voz_callada_no"))
        self.assertIs(self.nucleo._ajuste("voz_callada"), False)

    def test_frases_de_las_dos_voces(self):
        for f, cual in (("usa la voz más natural", "natural"), ("Markai, pon la voz natural", "natural"),
                        ("quiero una voz más natural", "natural"), ("cámbiate a la voz más natural por favor", "natural"),
                        ("usa la voz rápida", "voz_rapida"), ("pon la voz más ligera", "voz_rapida"),
                        ("vuelve a la voz rápida", None), ("elige tú la voz", "auto"),
                        ("qué voz tienes", "cual"), ("¿con qué voz hablas?", "cual"), ("cuál es tu voz", "cual"),
                        ("habla más rápido", "rapida")):
            with self.subTest(f=f):
                if cual is None:
                    continue
                self.assertEqual(rapido.buscar(f), ("voz_ajuste", cual))
        for f in ("busca una voz natural para un vídeo", "qué voz tiene Shakira", "pon la voz de Morgan Freeman"):
            with self.subTest(f=f):
                self.assertNotEqual((rapido.buscar(f) or ("",))[0], "voz_ajuste")

    async def test_elegir_la_voz_y_preguntar_cual(self):
        (frenos.DATOS / "ajustes.json").unlink(missing_ok=True)
        equipo = EquipoFalso(hay={"rapida": True, "natural": False}, da_para=True)
        self.nucleo.voz_equipo, self.nucleo.voz_nube = equipo, None
        self.assertEqual(self.nucleo._voz_preferida(), "auto")
        await self.cara.pedir("usa la voz más natural")
        self.assertEqual((await self.final())["texto"], frase("voz_natural_bajando"), "aún no bajada: habla la rápida")
        self.assertEqual(self.nucleo._voz_preferida(), "natural")
        self.assertEqual(equipo.callada, 1, "lo que sonaba con la otra voz, fuera")
        equipo.da_para = False
        await self.cara.pedir("usa la voz más natural")
        self.assertEqual((await self.final())["texto"], frase("voz_natural_no_da"))
        equipo.hay_ = {"rapida": True, "natural": True}
        await self.cara.pedir("usa la voz más natural")
        self.assertEqual((await self.final())["texto"], frase("voz_natural_si"))
        equipo.voz = "natural"
        await self.cara.pedir("qué voz tienes")
        self.assertEqual((await self.final())["texto"], frase("voz_cual_natural"))
        await self.cara.pedir("usa la voz rápida")
        self.assertEqual((await self.final())["texto"], frase("voz_rapida_si"))
        self.assertEqual(self.nucleo._voz_preferida(), "rapida")
        equipo.voz = "rapida"
        await self.cara.pedir("qué voz tienes")
        self.assertEqual((await self.final())["texto"], frase("voz_cual_rapida_hay_natural"))
        await self.cara.pedir("elige tú la voz")
        self.assertEqual((await self.final())["texto"], frase("voz_auto"))
        self.assertEqual(self.nucleo._voz_preferida(), "auto")
        equipo.vivo, equipo.hay_ = False, {"rapida": False, "natural": False}
        await self.cara.pedir("qué voz tienes")
        self.assertEqual((await self.final())["texto"], frase("voz_cual_ninguna"))

    async def test_velocidad_paso_a_paso_con_tope(self):
        (frenos.DATOS / "ajustes.json").unlink(missing_ok=True)
        self.assertEqual(self.nucleo._velocidad_voz(), 1.0)
        await self.cara.pedir("habla más despacio")
        self.assertEqual((await self.final())["texto"], frase("voz_mas_despacio"))
        self.assertEqual(self.nucleo._velocidad_voz(), 0.9)
        for _ in range(5):
            await self.cara.pedir("habla más despacio")
            await self.final()
        self.assertEqual(self.nucleo._velocidad_voz(), VELOCIDADES[0])
        await self.cara.pedir("habla más despacio")
        self.assertEqual((await self.final())["texto"], frase("voz_tope_lenta"))
        await self.cara.pedir("habla normal")
        await self.final()
        self.assertEqual(self.nucleo._velocidad_voz(), 1.0)
        await self.cara.pedir("habla más rápido")
        await self.final()
        self.assertEqual(self.nucleo._velocidad_voz(), 1.1)


class EquipoFalso:
    """La voz del equipo para el núcleo: qué hay y qué contesta el servicio a «estado»."""

    def __init__(self, hay, da_para):
        self.hay_, self.da_para, self.voz, self.vivo, self.callada = hay, da_para, "rapida", True, 0
        self.proceso = self.tarea = None

    def hay(self):
        return dict(self.hay_)

    async def estado(self):
        if not self.vivo:
            return None
        return {"ok": True, "voz": self.voz, "hay": self.hay(), "da_para_natural": self.da_para}

    def lista(self):
        return any(self.hay_.values())

    def decir(self, texto):
        return False

    async def preparar(self):
        return False

    def sonar_archivo(self, archivo):
        return False

    def quitar_archivos(self):
        pass

    def callar(self):
        self.callada += 1


PW_PLAY = """#!/usr/bin/env python3
import os, sys, time
salida = os.environ["MARKAI_PRUEBA_PW"]
if sys.argv[-1] == "-" and "--raw" not in sys.argv:   # como PipeWire 1.6 (Asus 30/11): sin --raw, «-» no suena
    sys.stderr.write('sndfile: failed to open audio file "-": Format not recognised\\n')
    sys.exit(1)
if sys.argv[-1] == "-":
    n = 0
    while True:
        b = sys.stdin.buffer.read(4096)
        if not b:
            break
        n += len(b)
        time.sleep(float(os.environ.get("MARKAI_PRUEBA_PW_LENTO", "0")))
    with open(salida, "a") as f:
        f.write(f"flujo {n}\\n")
else:
    with open(salida, "a") as f:
        f.write(f"archivo {os.path.basename(sys.argv[-1])}\\n")
"""


class MotorFalso:
    def __init__(self, lento=0.0):
        self.dichos, self.lento = [], lento

    def decir(self, texto, velocidad=1.0):
        time.sleep(self.lento)
        if "falla" in texto:
            raise OSError("roto")
        self.dichos.append((texto, velocidad))
        return 22050, bytes(4410 * 2)   # 0,2 s


class PorSuSocket(unittest.IsolatedAsyncioTestCase):
    """VozEquipo ↔ voz_local.Servicio de verdad (motor falso) ↔ pw-play falso."""

    async def asyncSetUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="mve-", dir="/tmp"))
        pw = self.t / "bin/pw-play"
        pw.parent.mkdir()
        pw.write_text(PW_PLAY)
        pw.chmod(pw.stat().st_mode | stat.S_IEXEC)
        self.salida = self.t / "sonó.txt"
        self.antes = dict(os.environ)
        os.environ["PATH"] = f"{pw.parent}:{os.environ['PATH']}"
        os.environ["MARKAI_PRUEBA_PW"] = str(self.salida)
        (self.t / "modelo.onnx").write_bytes(b"x")
        self.motor, self.natural = MotorFalso(), MotorFalso()
        self.carpetas = {"rapida": self.t, "natural": None}
        self.servicio = voz_local.Servicio(carpetas=self.carpetas,
                                           fabricas={"rapida": lambda c: self.motor, "natural": lambda c: self.natural},
                                           medida=self.t / "medida.json", da_para=True)
        self.pedida = "auto"
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(str(self.t / "voz.sock"))
        s.listen(4)
        s.setblocking(False)
        self.vida = asyncio.ensure_future(self.servicio.vivir(s, dormir=60))
        self.reserva, self.hablando = [], []
        self.voz = VozEquipo(de_reserva=lambda t: self.reserva.append(t) or True, al_hablar=self.hablando.append,
                             velocidad=lambda: 0.9, socket=self.t / "voz.sock", modelo=self.t / "modelo.onnx",
                             modelo_natural=self.t / "kokoro.onnx", preferencia=lambda: self.pedida)

    async def asyncTearDown(self):
        self.voz.callar()
        self.vida.cancel()
        try:
            await self.vida
        except (asyncio.CancelledError, Exception):
            pass
        os.environ.clear()
        os.environ.update(self.antes)
        shutil.rmtree(self.t, ignore_errors=True)

    async def callada(self, tope=5):
        fin = time.monotonic() + tope
        while (self.voz.tarea and not self.voz.tarea.done()) and time.monotonic() < fin:
            await asyncio.sleep(0.02)

    def sonado(self):
        return self.salida.read_text().split("\n")[:-1] if self.salida.exists() else []

    async def test_dice_con_su_pronunciacion_y_velocidad(self):
        self.assertTrue(self.voz.lista())
        self.assertTrue(self.voz.decir("Cuesta $20.000 ✔"))
        await self.callada()
        self.assertEqual(self.motor.dichos, [("Cuesta veinte mil pesos", 0.9)])
        self.assertEqual(self.sonado(), [f"flujo {4410 * 2}"])
        self.assertEqual(self.hablando, [True, False])
        self.assertEqual(self.reserva, [])

    async def test_frase_a_frase_y_el_pitido_detras(self):
        self.voz.decir("Hola.")
        self.voz.decir("¿Lo hago?")
        self.voz.sonar_archivo(self.t / "tin.wav")
        await self.callada()
        self.assertEqual([t for t, _ in self.motor.dichos], ["Hola.", "¿Lo hago?"])
        self.assertEqual(self.sonado()[-1], "archivo tin.wav", "el pitido, pegado detrás de la pregunta")

    async def test_para_corta_al_instante(self):
        os.environ["MARKAI_PRUEBA_PW_LENTO"] = "0.2"   # cada 4 KB tarda: suena «de verdad»
        self.motor.lento = 0.05
        self.voz.decir(" ".join(f"Frase número {i}." for i in range(30)))
        fin = time.monotonic() + 5
        while not self.voz.proceso and time.monotonic() < fin:
            await asyncio.sleep(0.01)
        self.assertIsNotNone(self.voz.proceso, "empezó a sonar")
        t0 = time.monotonic()
        self.voz.callar()
        await self.callada()
        self.assertLess(time.monotonic() - t0, 0.5, "«para» corta al momento")
        await asyncio.sleep(0.4)
        self.assertLess(len(self.motor.dichos), 15, "el servicio deja de fabricar lo que falta")
        self.assertEqual(self.reserva, [], "lo callado no lo repite otra voz")

    async def test_si_falla_la_dice_la_grabada(self):
        self.voz.decir("Esto falla.")
        await self.callada()
        self.assertEqual(self.reserva, ["Esto falla."])

    async def test_sin_servicio_la_grabada(self):
        self.vida.cancel()
        (self.t / "voz.sock").unlink()
        self.assertFalse(self.voz.lista(), "sin su puerta no se ofrece")
        self.voz.socket = self.t / "no-existe.sock"
        self.assertFalse(self.voz.decir("Hola."))

    async def test_solo_un_emoji_no_suena(self):
        self.voz.decir("👍")
        await self.callada()
        self.assertEqual(self.motor.dichos, [])
        self.assertEqual(self.reserva, [])

    async def test_preparar_carga_la_voz(self):
        self.assertTrue(await self.voz.preparar())
        await asyncio.sleep(0.1)
        self.assertIsNotNone(self.servicio.motor)


    async def test_la_voz_pedida_llega_al_servicio(self):
        """«Usa la voz más natural»: va en cada pedido; sin la natural en el equipo, habla la rápida."""
        self.pedida = "natural"
        self.voz.decir("Hola, ¿qué tal?")
        await self.callada()
        self.assertEqual(len(self.motor.dichos), 1, "sin la natural, la rápida")
        (self.t / "kokoro.onnx").write_bytes(b"k")
        self.carpetas["natural"] = self.t
        self.voz.decir("Ahora con la natural.")
        await self.callada()
        self.assertEqual([t for t, _ in self.natural.dichos], ["Ahora con la natural."])
        self.pedida = "rapida"
        self.voz.decir("Y otra vez la rápida.")
        await self.callada()
        self.assertEqual(self.motor.dichos[-1][0], "Y otra vez la rápida.")
        estado = await self.voz.estado()
        self.assertEqual((estado["voz"], estado["hay"]), ("rapida", {"rapida": True, "natural": True}))
        self.pedida = "auto"
        self.assertEqual((await self.voz.estado())["voz"], "natural", "equipo que da para ella y sin medir aún")

    async def test_lista_con_cualquiera_de_las_dos(self):
        (self.t / "modelo.onnx").unlink()
        self.assertFalse(self.voz.lista())
        (self.t / "kokoro.onnx").write_bytes(b"k")
        self.assertTrue(self.voz.lista())


class ElevenLabsSinRed(unittest.IsolatedAsyncioTestCase):
    async def test_sin_internet_ni_lo_intenta(self):
        llamadas = []

        async def llave():
            llamadas.append("llave")
            return "x"
        nube = voz_nube.VozNube(leer_llave=llave, de_reserva=lambda t: True, hay_red=lambda: False)
        self.assertFalse(await nube._una("Hola.", nube.vuelta))
        self.assertEqual(llamadas, [], "sin red no se pide la llave ni se llama a ElevenLabs")


if __name__ == "__main__":
    unittest.main()
