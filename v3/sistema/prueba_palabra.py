# SPDX-License-Identifier: GPL-3.0-or-later
"""palabra · «Markai» con el modelo de verdad (python3 -m unittest prueba_palabra, desde v3/sistema).

Necesita numpy y onnxruntime (en el equipo vienen con python3-onnxruntime); sin ellos, se salta.
Las muestras (palabra_entreno/muestras) son voces sintéticas de LibriTTS-R (CC BY 4.0) que el entrenamiento nunca oyó.
"""
import pathlib
import sys
import time
import unittest
import unittest.mock
import wave

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import palabra  # noqa: E402

MUESTRAS = AQUI / "palabra_entreno" / "muestras"
try:
    import numpy as np
    import onnxruntime  # noqa: F401
except ImportError:
    np = None


def leer(nombre):
    with wave.open(str(MUESTRAS / nombre)) as w:
        return w.readframes(w.getnframes())


def silencio(segundos, nivel=30, semilla=1):
    """El ruido propio de un micrófono en una sala callada (~−60 dBFS)."""
    g = np.random.default_rng(semilla)
    return (g.standard_normal(int(segundos * palabra.TASA)) * nivel).astype("<i2").tobytes()


def disparos(p, datos, trozo=2048):
    salida = []
    for i in range(0, len(datos), trozo):
        if p.oir(datos[i:i + trozo]):
            salida.append(p.reloj)
    return salida


@unittest.skipIf(np is None, "sin numpy u onnxruntime")
class Palabra(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = palabra.Palabra.cargar()

    def setUp(self):
        self.assertIsNotNone(self.p, "los modelos de v3/sistema/modelos tienen que cargar")
        self.p.reiniciar()
        self.p.gasto()

    def test_oye_markai(self):
        for nombre in sorted(MUESTRAS.glob("si-*.wav")):
            with self.subTest(muestra=nombre.name):
                self.p.reiniciar()
                d = disparos(self.p, silencio(1.5) + leer(nombre.name) + silencio(1.5, semilla=2))
                self.assertEqual(len(d), 1, f"un disparo, y solo uno: {d}")

    def test_no_se_dispara_con_otras_frases(self):
        for nombre in sorted(MUESTRAS.glob("no-*.wav")):
            with self.subTest(muestra=nombre.name):
                self.p.reiniciar()
                self.assertEqual(disparos(self.p, silencio(1.0) + leer(nombre.name) + silencio(1.0)), [])

    def test_en_silencio_casi_no_gasta(self):
        t0 = time.process_time()
        self.assertEqual(disparos(self.p, silencio(60)), [])
        self.assertEqual(self.p.rasgos.calculados, 0, "con la sala callada, el modelo grande no corre")
        print(f"\n  palabra «Markai» en silencio: {100 * (time.process_time() - t0) / 60:.2f} % de un núcleo")

    def test_la_puerta_no_cambia_lo_que_oye(self):
        """Con la puerta cerrada se salta el modelo grande, pero al abrirse rellena: la puntuación es la misma."""
        datos = silencio(2) + leer(sorted(MUESTRAS.glob("si-*.wav"))[0].name) + silencio(1, semilla=3)
        con, sin = [], []
        self.p.al_puntuar = lambda t, x: con.append((round(t, 2), x))
        disparos(self.p, datos)
        self.p.reiniciar()
        self.p.al_puntuar = lambda t, x: sin.append((round(t, 2), x))
        with unittest.mock.patch.object(self.p, "_puerta", return_value=True):
            disparos(self.p, datos)
        self.p.al_puntuar = None
        sin = dict(sin)
        for t, x in con:
            self.assertAlmostEqual(x, sin[t], places=4)

    def test_dos_markai_seguidos_un_disparo(self):
        uno = leer(sorted(MUESTRAS.glob("si-*.wav"))[0].name)
        d = disparos(self.p, silencio(1) + uno + silencio(0.2) + uno + silencio(1))
        self.assertEqual(len(d), 1, "el mismo llamado no cuenta dos veces (descanso de 2 s)")


if __name__ == "__main__":
    unittest.main()
