# SPDX-License-Identifier: GPL-3.0-or-later
"""comun.py · lo que comparten entrenar.py y medir.py: leer audio, fondos (ruido, tele, música) y ensuciar la voz."""
import json
import pathlib
import sys
import wave

import numpy as np

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import palabra  # noqa: E402

TASA = 16000


def leer(ruta):
    with wave.open(str(ruta)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32)
        frec, canales = w.getframerate(), w.getnchannels()
    if canales > 1:
        x = x.reshape(-1, canales).mean(axis=1)
    if frec != TASA:
        n = int(round(len(x) * TASA / frec))
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    return x


def indice(carpeta):
    filas = []
    for linea in open(pathlib.Path(carpeta) / "indice.jsonl"):
        try:
            filas.append(json.loads(linea))
        except ValueError:   # la última, a medio escribir (generar.py aún trabaja)
            pass
    return filas


def rms(x):
    return float(np.sqrt(np.mean(x * x) + 1e-9)) if len(x) else 0.0


def a_dbfs(x, db):
    """La voz (lo que suena de verdad, sin el silencio) a db dBFS."""
    if not len(x):
        return x
    k = 400
    n = len(x) // k
    if n:
        e = np.sqrt(np.mean(x[:n * k].reshape(n, k) ** 2, axis=1))
        fuerte = e[e > 0.1 * e.max()]
        voz = float(np.sqrt(np.mean(fuerte ** 2))) if len(fuerte) else 0.0
    else:
        voz = rms(x)
    return x * (32767 * 10 ** (db / 20) / max(voz, 1e-3))


def ruido(n, rnd, tipo=None):
    """Ruido sintético: blanco, rosa, marrón, zumbido de la red (60 Hz) o ventilador."""
    tipo = tipo or rnd.choice(["blanco", "rosa", "marron", "zumbido", "ventilador"])
    if tipo == "zumbido":
        t = np.arange(n) / TASA
        f = rnd.choice([50, 60])
        x = sum(np.sin(2 * np.pi * f * k * t + rnd.random() * 6) / k for k in range(1, 6))
        return (x + 0.05 * np.random.default_rng(rnd.randint(0, 1 << 30)).standard_normal(n)).astype(np.float32)
    g = np.random.default_rng(rnd.randint(0, 1 << 30))
    blanco = g.standard_normal(n).astype(np.float32)
    if tipo == "blanco":
        return blanco
    espectro = np.fft.rfft(blanco)
    f = np.fft.rfftfreq(n, 1 / TASA)
    f[0] = f[1] if len(f) > 1 else 1
    if tipo == "rosa":
        espectro /= np.sqrt(f)
    elif tipo == "marron":
        espectro /= f
    else:   # ventilador: banda ancha centrada en ~200-600 Hz
        c = rnd.uniform(150, 600)
        espectro *= np.exp(-((np.log(f) - np.log(c)) ** 2) / 1.5)
    return np.fft.irfft(espectro, n).astype(np.float32)


def sala(x, rnd):
    """Eco de una habitación: respuesta al impulso de ruido que se apaga (RT60 de 0,15 a 0,7 s)."""
    rt60 = rnd.uniform(0.15, 0.7)
    n = int(rt60 * TASA)
    t = np.arange(n) / TASA
    g = np.random.default_rng(rnd.randint(0, 1 << 30))
    ri = g.standard_normal(n).astype(np.float32) * np.exp(-6.9 * t / rt60)
    ri[0] = 1.0
    ri /= np.sqrt(np.sum(ri ** 2))
    mojado = np.fft.irfft(np.fft.rfft(x, len(x) + n) * np.fft.rfft(ri, len(x) + n))[:len(x)].astype(np.float32)
    seco = rnd.uniform(0.3, 1.0)
    return seco * x + (1 - seco) * mojado * (rms(x) / max(rms(mojado), 1e-3))


def color(x, rnd):
    """El micrófono: corta graves (portátil) y/o agudos (micro barato)."""
    espectro = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / TASA)
    if rnd.random() < 0.6:
        espectro *= 1 / np.sqrt(1 + (rnd.uniform(80, 400) / np.maximum(f, 1)) ** 2)
    if rnd.random() < 0.5:
        espectro *= 1 / np.sqrt(1 + (f / rnd.uniform(3000, 7000)) ** 4)
    return np.fft.irfft(espectro, len(x)).astype(np.float32)


def velocidad(x, factor):
    n = int(len(x) / factor)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


class Fondos:
    """Trozos de fondo: voz de audiolibros (tele hablada), música y la propia voz de Markai."""

    def __init__(self, voz=(), musica=(), propia=()):
        self.voz = [leer(r) for r in voz]
        self.musica = [leer(r) for r in musica]
        self.propia = [leer(r) for r in propia]

    def trozo(self, de, n, rnd):
        pool = [x for x in de if len(x) > n]
        if not pool:
            return np.zeros(n, np.float32)
        x = rnd.choice(pool)
        i = rnd.randint(0, len(x) - n - 1)
        return x[i:i + n]

    def tele(self, n, rnd):
        """Una tele: gente hablando, música o las dos cosas."""
        r = rnd.random()
        if r < 0.4 or not self.musica:
            return self.trozo(self.voz, n, rnd)
        if r < 0.65:
            return self.trozo(self.musica, n, rnd)
        v, m = self.trozo(self.voz, n, rnd), self.trozo(self.musica, n, rnd)
        return a_dbfs(v, -20) + a_dbfs(m, -20 - rnd.uniform(3, 15))


def mezclar(voz, fondo, snr_db):
    if fondo is None or snr_db is None:
        return voz
    suena = voz[np.abs(voz) > 0.05 * np.abs(voz).max()] if len(voz) else voz
    return voz + fondo * (rms(suena) / max(rms(fondo), 1e-3) / 10 ** (snr_db / 20))


def piso_micro(n, rnd, db=None):
    """El ruido propio del micrófono (siempre hay algo)."""
    db = db if db is not None else rnd.uniform(-75, -58)
    return ruido(n, rnd, "blanco") * 32767 * 10 ** (db / 20)
