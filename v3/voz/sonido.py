# SPDX-License-Identifier: GPL-3.0-or-later
"""sonido.py · cuentas de audio de la voz, solo con numpy.

- `sonoridad(x, frec)`: sonoridad integrada en LUFS (ITU-R BS.1770: filtro K, bloques de 400 ms, compuertas −70 y
  −10). El filtro K se aplica en frecuencia (una FFT), sin scipy.
- `normalizar(x, frec)`: deja cada frase a −16 LUFS con un limitador suave que no pasa de −1 dBFS. Las voces
  sintéticas salen bajas y cada una a su volumen (la v2 solo recortaba a ±1): así todas suenan igual de fuerte.
- `nivel(trozo)`: 0…1 para que la esfera se mueva con la voz.
"""
import math

import numpy as np

OBJETIVO = -16.0       # LUFS
TECHO = 10 ** (-1 / 20)  # −1 dBFS
RODILLA = 0.70
GANANCIA_MAX = 10 ** (24 / 20)


def _biquad_respuesta(b, a, w):
    z = np.exp(-1j * w)
    return (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)


def _filtro_k(n, frec):
    """|H|² del filtro K (estante +4 dB a 1,5 kHz y paso alto a 38 Hz) en las frecuencias de una rfft de n."""
    w = 2 * np.pi * np.fft.rfftfreq(n, 1 / frec) / frec
    # 1.ª etapa: estante alto (G = 4 dB, Q = 1/√2, 1500 Hz)
    A, w0 = 10 ** (4.0 / 40), 2 * math.pi * 1500 / frec
    al, c, r = math.sin(w0) / (2 * (1 / math.sqrt(2))), math.cos(w0), math.sqrt(A)
    b1 = [A * ((A + 1) + (A - 1) * c + 2 * r * al), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - 2 * r * al)]
    a1 = [(A + 1) - (A - 1) * c + 2 * r * al, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - 2 * r * al]
    # 2.ª etapa: paso alto RLB (38 Hz, Q = 0,5)
    w0 = 2 * math.pi * 38 / frec
    al, c = math.sin(w0) / (2 * 0.5), math.cos(w0)
    b2 = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
    a2 = [1 + al, -2 * c, 1 - al]
    return np.abs(_biquad_respuesta(b1, a1, w) * _biquad_respuesta(b2, a2, w)) ** 2


def sonoridad(x, frec):
    """LUFS integrados (−inf si es silencio)."""
    x = np.asarray(x, dtype=np.float64).ravel()
    if len(x) == 0:
        return -math.inf
    n = 1 << (len(x) + int(0.2 * frec) - 1).bit_length()
    X = np.fft.rfft(x, n)
    y = np.fft.irfft(X * np.sqrt(_filtro_k(n, frec)), n)[:len(x)]
    bloque, paso = int(0.4 * frec), int(0.1 * frec)
    if len(y) < bloque:
        potencias = np.array([np.mean(y ** 2)])
    else:
        cuadrados = np.concatenate([[0.0], np.cumsum(y ** 2)])
        inicios = np.arange(0, len(y) - bloque + 1, paso)
        potencias = (cuadrados[inicios + bloque] - cuadrados[inicios]) / bloque
    with np.errstate(divide="ignore"):
        lufs = -0.691 + 10 * np.log10(potencias)
    vale = potencias[lufs > -70]
    if len(vale) == 0:
        return -math.inf
    relativo = -0.691 + 10 * math.log10(np.mean(vale)) - 10
    vale = potencias[(lufs > -70) & (lufs > relativo)]
    return -0.691 + 10 * math.log10(np.mean(vale)) if len(vale) else -math.inf


def limitar(x):
    """Limitador suave: por debajo de 0,7 no toca nada; por encima, curva hasta −1 dBFS sin pasarse nunca."""
    y = np.asarray(x, dtype=np.float32).copy()
    m = np.abs(y) > RODILLA
    if m.any():
        sobra = (np.abs(y[m]) - RODILLA) / (TECHO - RODILLA)
        y[m] = np.sign(y[m]) * (RODILLA + (TECHO - RODILLA) * np.tanh(sobra))
    return y


def normalizar(x, frec, objetivo=OBJETIVO):
    x = np.asarray(x, dtype=np.float32).ravel()
    actual = sonoridad(x, frec)
    if not math.isfinite(actual):
        return x
    y = limitar(x * min(GANANCIA_MAX, 10 ** ((objetivo - actual) / 20)))
    despues = sonoridad(y, frec)  # si el limitador se comió volumen (voz con muchos picos), una vuelta más
    if math.isfinite(despues) and despues < objetivo - 0.5:
        y = limitar(y * min(2.0, 10 ** ((objetivo - despues) / 20)))
    return y


def nivel(trozo):
    """0…1. Una frase a −16 LUFS ronda 0,1–0,2 de RMS: se escala para que la voz normal llegue a ~0,6–0,9."""
    if len(trozo) == 0:
        return 0.0
    rms = float(np.sqrt(np.mean(np.square(trozo, dtype=np.float32))))
    return round(min(1.0, math.sqrt(rms / 0.25)), 3)


def remuestrear(x, de, a):
    if de == a or len(x) == 0:
        return np.asarray(x, dtype=np.float32)
    n = int(round(len(x) * a / de))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
