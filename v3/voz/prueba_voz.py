# SPDX-License-Identifier: GPL-3.0-or-later
"""prueba_voz.py · la voz sin altavoz ni modelos (dobles falsos). Corre con `python3 -m unittest prueba_voz`.

Lo que vigila: voz.empieza → voz.nivel (≤ 30/s) → voz.acaba por id; las grabadas suenan sin el modelo (también
mientras carga); `callar` corta en ≤ 150 ms y tira lo pendiente; la frase 2 se fabrica mientras suena la 1;
las frases se cortan bien; cada frase sale a −16 LUFS sin pasar de −1 dBFS; el volumen de la primera vez.
"""
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
try:
    import voz as V
    import sonido
    np = V.np
    FALTA = None
except ImportError as e:
    FALTA = f"falta numpy: {e}"


def load_tests(cargador, pruebas, patron):
    return unittest.TestSuite([_Omitida(FALTA)]) if FALTA else pruebas


class _Omitida(unittest.TestCase):
    def __init__(self, motivo):
        super().__init__("omitir")
        self.motivo = motivo

    def omitir(self):
        self.skipTest(self.motivo)


class MotorFalso:
    frecuencia = 24000

    def __init__(self, segundos_por_letra=0.02, tarda=0.05):
        self.spl, self.tarda, self.hechas = segundos_por_letra, tarda, []

    def sintetizar(self, texto):
        t = time.monotonic()
        time.sleep(self.tarda)
        n = int(self.frecuencia * max(0.1, len(texto) * self.spl))
        self.hechas.append((texto, t, time.monotonic()))
        return (0.05 * np.sin(np.arange(n) / self.frecuencia * 2 * np.pi * 220)).astype(np.float32)


class ProcFalso:
    def __init__(self):
        self.vivo = True

    def poll(self):
        return None if self.vivo else -9


class ReproductorFalso:
    frecuencia = 24000

    def __init__(self):
        self.proc, self.escrito, self.cortes, self.cerrados = None, [], [], 0

    def abrir(self):
        if self.proc is None:
            self.proc = ProcFalso()

    def escribir(self, trozo, proc=None):
        if (proc or self.proc) is not None and (proc or self.proc).vivo:
            self.escrito.append((time.monotonic(), len(trozo)))

    def cortar(self):
        if self.proc:
            self.proc.vivo = False
        self.proc = None
        self.cortes.append(time.monotonic())

    def cerrar(self):
        self.proc = None
        self.cerrados += 1


def esperar(condicion, tope=10.0):
    limite = time.monotonic() + tope
    while not condicion() and time.monotonic() < limite:
        time.sleep(0.005)
    return condicion()


def crear(motor=None, grabadas=None, cargar=None):
    eventos = []
    rep = ReproductorFalso()
    motor = motor or MotorFalso()
    if grabadas is not None:
        V.GRABADAS = grabadas
    v = V.Voz(lambda **e: eventos.append((time.monotonic(), e)), motor_cargar=cargar or (lambda: motor), reproductor=rep)
    return v, eventos, rep, motor


def tipos(eventos):
    return [e["tipo"] for _, e in eventos]


class PruebaVoz(unittest.TestCase):
    def setUp(self):
        self._grabadas = V.GRABADAS

    def tearDown(self):
        V.GRABADAS = self._grabadas

    def test_empieza_niveles_acaba(self):
        v, ev, rep, _ = crear()
        self.assertTrue(v.listo.wait(5))
        v.mensaje({"tipo": "decir", "id": "d1", "texto": "Son las cinco y media de la tarde."})
        self.assertTrue(esperar(lambda: "voz.acaba" in tipos(ev)))
        t = tipos(ev)
        self.assertEqual(t[0], "voz.empieza")
        self.assertEqual(ev[0][1]["id"], "d1")
        self.assertEqual(ev[-1][1], {"tipo": "voz.acaba", "id": "d1"})
        niveles = [(tt, e["nivel"]) for tt, e in ev if e["tipo"] == "voz.nivel"]
        self.assertGreater(len(niveles), 5)
        self.assertTrue(all(0.0 <= n <= 1.0 for _, n in niveles))
        duracion = niveles[-1][0] - niveles[0][0]
        self.assertLessEqual(len(niveles) - 1, 30 * duracion + 2, "como mucho 30 niveles por segundo")
        self.assertTrue(rep.escrito)

    def test_grabada_suena_sin_modelo_y_mientras_carga(self):
        with tempfile.TemporaryDirectory() as d:
            V.guardar_wav(pathlib.Path(d) / "arrancando.wav", np.zeros(2400, np.float32) + 0.01, 24000)
            libre = threading.Event()
            motor = MotorFalso()

            def cargar_lento():
                libre.wait(10)
                return motor
            v, ev, rep, _ = crear(motor=motor, grabadas=pathlib.Path(d), cargar=cargar_lento)
            v.mensaje({"tipo": "decir", "id": "d0", "texto": "Dame un momento, estoy terminando de arrancar.",
                       "grabada": "arrancando"})
            self.assertTrue(esperar(lambda: "voz.acaba" in tipos(ev), 3), "la grabada suena aunque el modelo no esté")
            self.assertFalse(v.listo.is_set())
            self.assertEqual(motor.hechas, [])
            libre.set()

    def test_pitido_pegado_a_la_pregunta(self):
        """JC 24/11: el pitido del «sí o no» llega a la cola detrás de la pregunta y suena ≤ 300 ms tras acabarla."""
        v, ev, rep, _ = crear(grabadas=AQUI / "grabadas")
        self.assertTrue(v.listo.wait(5))
        v.mensaje({"tipo": "decir", "id": "d1", "texto": "¿Apago el equipo?"})
        v.mensaje({"tipo": "decir", "id": "d2", "texto": "", "grabada": "tin"})
        self.assertTrue(esperar(lambda: any(e["tipo"] == "voz.acaba" and e["id"] == "d2" for _, e in ev), 5))
        cuando = {(e["tipo"], e.get("id")): t for t, e in ev if e["tipo"] in ("voz.empieza", "voz.acaba")}
        hueco = cuando[("voz.empieza", "d2")] - cuando[("voz.acaba", "d1")]
        self.assertLessEqual(hueco, 0.30, f"el pitido suena {hueco * 1000:.0f} ms tras la pregunta")
        pitido = cuando[("voz.acaba", "d2")] - cuando[("voz.empieza", "d2")]
        self.assertLess(pitido, 0.5)

    def test_quitar_lo_que_aun_no_suena(self):
        """Contestada la pregunta con el botón, su pitido (aún en cola) se quita y no suena."""
        v, ev, rep, _ = crear(grabadas=AQUI / "grabadas")
        self.assertTrue(v.listo.wait(5))
        v.mensaje({"tipo": "decir", "id": "d1", "texto": "¿Apago el equipo ahora mismo, de verdad?"})
        v.mensaje({"tipo": "decir", "id": "d2", "texto": "", "grabada": "tin"})
        v.mensaje({"tipo": "quitar", "id": "d2"})
        self.assertTrue(esperar(lambda: any(e["tipo"] == "voz.acaba" and e["id"] == "d1" for _, e in ev), 5))
        time.sleep(0.5)
        self.assertFalse([e for _, e in ev if e.get("id") == "d2"])

    def test_callar_corta_al_momento(self):
        v, ev, rep, motor = crear(motor=MotorFalso(segundos_por_letra=0.05))
        self.assertTrue(v.listo.wait(5))
        v.mensaje({"tipo": "decir", "id": "d2", "texto": "Esta es una frase bastante larga para cortarla. Y otra más."})
        v.mensaje({"tipo": "decir", "id": "d3", "texto": "Esto ya no se tiene que oír."})
        self.assertTrue(esperar(lambda: "voz.empieza" in tipos(ev)))
        time.sleep(0.3)
        t = time.monotonic()
        v.mensaje({"tipo": "callar"})
        self.assertLessEqual(rep.cortes[-1] - t, 0.15)
        self.assertLessEqual(v.medidas["callar_s"][-1], 0.15)
        time.sleep(0.4)
        despues = [tt for tt, _ in rep.escrito if tt > t + 0.001]
        self.assertEqual(despues, [], "nada se escribe tras callar")
        self.assertIn({"tipo": "voz.acaba", "id": "d2"}, [e for _, e in ev])
        self.assertNotIn("d3", [e.get("id") for _, e in ev])
        self.assertFalse([e for tt, e in ev if e["tipo"] == "voz.nivel" and tt > t + 0.001])

    def test_la_siguiente_frase_se_fabrica_mientras_suena(self):
        v, ev, rep, motor = crear(motor=MotorFalso(segundos_por_letra=0.03, tarda=0.1))
        self.assertTrue(v.listo.wait(5))
        v.mensaje({"tipo": "decir", "id": "d4", "texto": "Primera frase de prueba. Segunda frase de prueba."})
        self.assertTrue(esperar(lambda: "voz.acaba" in tipos(ev)))
        hechas = [h for h in motor.hechas if h[0] != "Hola."]
        primer_sonido = rep.escrito[0][0]
        self.assertLess(hechas[1][1], primer_sonido + 0.5, "la 2.ª empieza a fabricarse mientras suena la 1.ª")
        self.assertEqual(tipos(ev).count("voz.empieza"), 1)
        self.assertEqual(tipos(ev).count("voz.acaba"), 1)

    def test_salida_atascada_no_la_deja_muda(self):
        # la salida de sonido deja de aceptar audio (auriculares que se van): la frase se corta, el núcleo lo sabe
        # y la siguiente vuelve a sonar
        v, ev, rep, _ = crear()
        self.assertTrue(v.listo.wait(5))
        normal, atascos = rep.escribir, [1]
        def escribir(trozo, proc=None):
            if atascos[0]:
                atascos[0] -= 1
                return False
            return normal(trozo, proc)
        rep.escribir = escribir
        v.mensaje({"tipo": "decir", "id": "d5", "texto": "Esta no llega a sonar."})
        self.assertTrue(esperar(lambda: {"tipo": "voz.acaba", "id": "d5"} in [e for _, e in ev]))
        self.assertTrue(rep.cortes, "el flujo atascado se mata")
        v.mensaje({"tipo": "decir", "id": "d6", "texto": "Esta sí."})
        self.assertTrue(esperar(lambda: {"tipo": "voz.acaba", "id": "d6"} in [e for _, e in ev]))
        self.assertTrue(rep.escrito)

    def test_escribir_no_se_cuelga_si_nadie_lee(self):
        r = V.Reproductor(24000)
        r.proc = subprocess.Popen(["sleep", "30"], stdin=subprocess.PIPE)  # como un pw-cat que no avanza
        os.set_blocking(r.proc.stdin.fileno(), False)
        try:
            t = time.monotonic()
            self.assertFalse(r.escribir(np.zeros(240000, np.float32), limite=0.3))  # 10 s de audio: no cabe
            self.assertLess(time.monotonic() - t, 1.5)
        finally:
            r.cortar()
        self.assertTrue(r.escribir(np.zeros(100, np.float32)), "sin flujo no hay atasco")


class PruebaFrases(unittest.TestCase):
    def test_cortes(self):
        self.assertEqual(V.frases("Hola. ¿Qué tal? Bien."), ["Hola.", "¿Qué tal?", "Bien."])
        larga = "Mañana en Bogotá habrá nubes y unos dieciocho grados, con lluvia por la tarde y algo de viento."
        self.assertEqual(V.frases(larga)[0], "Mañana en Bogotá habrá nubes y unos dieciocho grados,")
        self.assertEqual(V.frases("**Listo**: he abierto `calc`.\n- uno\n- dos"), ["Listo:", "he abierto calc.", "uno dos"])
        self.assertEqual(V.frases("..."), [])


class PruebaSonido(unittest.TestCase):
    def test_sonoridad_de_referencia(self):
        # BS.1770: un seno de 1 kHz a 0 dBFS en un canal da −3,01 LUFS
        x = np.sin(2 * np.pi * 1000 * np.arange(48000 * 3) / 48000)
        self.assertAlmostEqual(sonido.sonoridad(x, 48000), -3.01, delta=0.15)

    def test_normalizar_baja_y_alta(self):
        t = np.arange(24000 * 2) / 24000
        # algo parecido a la voz: armónicos de 180 Hz con «sílabas» de 4 por segundo
        base = sum(np.sin(2 * np.pi * 180 * k * t) / k for k in range(1, 8)) * np.abs(np.sin(2 * np.pi * 2 * t))
        for escala in (0.03, 0.1, 0.6):  # (más bajo que 0,03 no se sube del todo: tope de +24 dB)
            x = (base / np.abs(base).max() * escala).astype(np.float32)
            y = sonido.normalizar(x, 24000)
            self.assertAlmostEqual(sonido.sonoridad(y, 24000), -16.0, delta=1.0)
            self.assertLessEqual(float(np.abs(y).max()), 10 ** (-1 / 20) + 1e-6)

    def test_silencio_no_se_toca(self):
        self.assertTrue(np.all(sonido.normalizar(np.zeros(1000), 24000) == 0))
        self.assertEqual(sonido.nivel(np.zeros(10)), 0.0)


class PruebaVolumen(unittest.TestCase):
    def test_primera_vez(self):
        hechas = []

        class R:
            stdout = "Volume: 0.40\n"

        def correr(orden, **kw):
            hechas.append(orden)
            return R()
        with tempfile.TemporaryDirectory() as d:
            marca = pathlib.Path(d) / "volumen"
            self.assertEqual(V.volumen_inicial(correr, marca), 0.8)
            self.assertIn(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.8"], hechas)
            hechas.clear()
            self.assertIsNone(V.volumen_inicial(correr, marca), "solo la primera vez: luego manda la persona")
            self.assertEqual(hechas, [])

    def test_si_ya_esta_alto_no_se_toca(self):
        hechas = []

        class R:
            stdout = "Volume: 0.70\n"
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(V.volumen_inicial(lambda o, **k: hechas.append(o) or R(), pathlib.Path(d) / "m"), 0.7)
            self.assertEqual(len(hechas), 1)


if __name__ == "__main__":
    unittest.main()
