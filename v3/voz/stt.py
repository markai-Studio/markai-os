# SPDX-License-Identifier: GPL-3.0-or-later
"""stt.py · pasar voz a texto con el modelo cargado una sola vez (whisper.cpp dentro del proceso).

En la v2 cada vistazo lanzaba `whisper-cli` y volvía a cargar el modelo (57 o 182 MB) desde el disco. Aquí se carga
al arrancar y se queda en memoria. ctypes suelta el candado de Python mientras whisper trabaja, así que el hilo que
lee el micrófono nunca se para.
Privacidad: el audio entra como memoria y no se guarda; el texto se devuelve y aquí no se escribe en ningún sitio.
"""
import ctypes
import os
import pathlib
import re
import threading

import numpy as np

MUESTREO = 16000
# Pista para Whisper: solo el nombre, nunca órdenes (con órdenes de ejemplo se las inventaba en el silencio, v2 30/10).
# Medido el 01/11 con 133 frases sintéticas (modelo small): «Markai, Markai OS.» (la de la v2) se inventa «OS» y oye
# «Markai» en 18/70 frases ajenas; sin pista no reconoce el nombre (49/63). «Hola, Markai.»: 56/63 pedidos bien y
# 12/70 nombres de más, que el detector de la palabra ya ha filtrado antes (solo llega aquí lo que él deja pasar).
PISTA = os.environ.get("MARKAI_OIDO_PISTA", "Hola, Markai.")


def contexto_para(segundos):
    """Whisper mira 30 s de audio aunque la frase dure 2. Mirar solo lo que dura (con margen) la entiende igual y va
    varias veces más rápido (v2, 29/10). Por debajo de ~50 por segundo de audio se estropea."""
    return int(min(1500, max(256, (int(segundos * 50 * 1.2) // 64 + 2) * 64)))


def limpiar(texto):
    """Whisper marca el silencio y los ruidos entre corchetes ([SILENCIO], (música)…): no son palabras."""
    return " ".join(re.sub(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*", " ", texto).split())


class Whisper:
    """Un modelo de whisper.cpp cargado en memoria. `oir(audio)` → texto. Un solo uso a la vez (candado)."""

    def __init__(self, libreria, modelo, hilos=2, idioma="es"):
        self.lib = ctypes.CDLL(str(libreria))
        self.lib.markai_cargar.restype = ctypes.c_void_p
        self.lib.markai_cargar.argtypes = [ctypes.c_char_p, ctypes.c_int]
        self.lib.markai_oir.restype = ctypes.c_int
        self.lib.markai_oir.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_float), ctypes.c_int, ctypes.c_char_p,
                                        ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_char_p,
                                        ctypes.c_int]
        self.lib.markai_soltar.argtypes = [ctypes.c_void_p]
        self.ctx = self.lib.markai_cargar(str(modelo).encode(), hilos)
        if not self.ctx:
            raise RuntimeError(f"no se pudo cargar el modelo {modelo}")
        self.hilos, self.idioma = hilos, idioma.encode()
        self.candado = threading.Lock()
        self._salida = ctypes.create_string_buffer(4096)

    def oir(self, audio, rapido=False):
        """audio: float32 16 kHz mono (−1…1). rapido=True: sin segundas pasadas (para los vistazos parciales)."""
        x = np.ascontiguousarray(audio, dtype=np.float32)
        if len(x) < MUESTREO // 4:
            return ""
        with self.candado:
            n = self.lib.markai_oir(self.ctx, x.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), len(x), self.idioma,
                                    PISTA.encode(), contexto_para(len(x) / MUESTREO), self.hilos, int(rapido),
                                    self._salida, len(self._salida))
            texto = self._salida.value.decode("utf-8", "replace") if n > 0 else ""
            ctypes.memset(self._salida, 0, len(self._salida))  # no queda ni en memoria más de lo necesario
        return limpiar(texto)

    def cerrar(self):
        if self.ctx:
            self.lib.markai_soltar(self.ctx)
            self.ctx = None


def cargar(rapido=True):
    """El modelo de serie: `rapido.bin` (base, 57 MB) para vistazos; `modelo.bin` (small, 182 MB) para el texto final.
    Rutas cambiables con MARKAI_OIDO_LIB y MARKAI_OIDO_MODELOS."""
    lib = pathlib.Path(os.environ.get("MARKAI_OIDO_LIB", pathlib.Path(__file__).with_name("liboido-whisper.so")))
    modelos = pathlib.Path(os.environ.get("MARKAI_OIDO_MODELOS", "/usr/lib/markai/oido"))
    hilos = int(os.environ.get("MARKAI_OIDO_HILOS", "2"))
    idioma = (os.environ.get("MARKAI_IDIOMA") or os.environ.get("LANG") or "es")[:2].lower()
    return Whisper(lib, modelos / ("rapido.bin" if rapido else "modelo.bin"), hilos=hilos,
                   idioma=idioma if idioma in ("es", "en", "it") else "es")
