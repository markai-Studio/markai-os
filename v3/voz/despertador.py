# SPDX-License-Identifier: GPL-3.0-or-later
"""despertador.py · las dos piezas pequeñas que escuchan siempre: la palabra «Markai» y el detector de voz.

`Despertador` es la interfaz: hoy la cumple el KWS de sherpa-onnx (sin entrenar; ver `KwsSherpa`). Mañana la
puede cumplir un detector entrenado para «Markai» (microWakeWord/openWakeWord) sin tocar `oido.py`: basta otra
clase con `oir()` y `reiniciar()`.
"""
import os
import pathlib

import numpy as np

MUESTREO = 16000
AQUI = pathlib.Path(__file__).resolve().parent


class Despertador:
    """Interfaz. `oir(bloque)` recibe float32 16 kHz mono (cualquier tamaño) y dice si acaba de oír «Markai»."""

    nombre = "ninguno"

    def oir(self, bloque):
        raise NotImplementedError

    def reiniciar(self):
        """Olvida lo oído (tras un disparo, para no disparar dos veces con el mismo «Markai»)."""


def _modelo(carpeta, parte):
    """El .int8.onnx si lo hay; si no, el normal (el decodificador del modelo de fonemas solo viene sin int8)."""
    return str(next(carpeta.glob(f"{parte}*.int8.onnx"), None) or next(carpeta.glob(f"{parte}*.onnx")))


class KwsSherpa(Despertador):
    """sherpa-onnx KeywordSpotter (vocabulario abierto, sin entrenar). Dos modelos posibles:
    - zh-en-3M-2025-12-20 con FONEMAS («M AA1 R K AY1»…): el elegido. Medido el 01/11 con 133 frases sintéticas:
      53/63 «Markai» oídos y 1/70 falsas alarmas (frente a 40/63 y 9/70 del de la v2).
    - gigaspeech-3.3M (el de la v2) con tokens BPE ingleses («▁MAR K A I»…): reserva si falta el otro."""

    nombre = "sherpa-kws"

    def __init__(self, carpeta, palabras=None, hilos=1):
        import sherpa_onnx
        carpeta = self.carpeta = pathlib.Path(carpeta)
        if palabras is None:
            fonemas = "AY1" in (carpeta / "tokens.txt").read_text().split()
            palabras = AQUI / "palabra-markai-fonemas.txt" if fonemas else carpeta / "palabra-markai.txt"
        self.kws = sherpa_onnx.KeywordSpotter(
            tokens=str(carpeta / "tokens.txt"), encoder=_modelo(carpeta, "encoder"),
            decoder=_modelo(carpeta, "decoder"), joiner=_modelo(carpeta, "joiner"),
            keywords_file=str(palabras), num_threads=hilos, provider="cpu")
        self.flujo = self.kws.create_stream()

    def oir(self, bloque):
        self.flujo.accept_waveform(MUESTREO, np.asarray(bloque, dtype=np.float32))
        oido = False
        while self.kws.is_ready(self.flujo):
            self.kws.decode_stream(self.flujo)
            if self.kws.get_result(self.flujo):
                oido = True
                self.kws.reset_stream(self.flujo)
        return oido

    def reiniciar(self):
        self.kws.reset_stream(self.flujo)


class VadSilero:
    """Silero VAD (onnxruntime) con UN hilo y sin hilos «girando» a la espera (v2 dejaba onnxruntime con un hilo
    por núcleo dando vueltas: gastaba CPU entre bloques). Solo corre mientras se escucha una frase."""

    BLOQUE = 512  # 32 ms

    def __init__(self, modelo):
        import onnxruntime
        opciones = onnxruntime.SessionOptions()
        opciones.intra_op_num_threads = 1
        opciones.inter_op_num_threads = 1
        opciones.add_session_config_entry("session.intra_op.allow_spinning", "0")
        opciones.add_session_config_entry("session.inter_op.allow_spinning", "0")
        self.sesion = onnxruntime.InferenceSession(str(modelo), sess_options=opciones,
                                                   providers=["CPUExecutionProvider"])
        self.sr = np.array(MUESTREO, np.int64)
        self.reiniciar()

    def reiniciar(self):
        self.estado = np.zeros((2, 1, 128), np.float32)
        self.contexto = np.zeros((1, 64), np.float32)

    def prob(self, bloque):
        x = np.asarray(bloque, dtype=np.float32)[None, :self.BLOQUE]
        entrada = np.concatenate([self.contexto, x], axis=1)
        self.contexto = entrada[:, -64:]
        p, self.estado = self.sesion.run(None, {"input": entrada, "state": self.estado, "sr": self.sr})
        return float(p[0][0])


def cargar_despertador():
    """MARKAI_KWS manda; si no, el de fonemas si está instalado; si no, el de la v2."""
    carpeta = os.environ.get("MARKAI_KWS")
    if not carpeta:
        fonemas = pathlib.Path("/usr/lib/markai/oido/kws-fonemas")
        carpeta = fonemas if (fonemas / "tokens.txt").exists() else pathlib.Path("/usr/lib/markai/oido/kws")
    palabras = os.environ.get("MARKAI_KWS_PALABRAS")  # otra lista (p. ej. umbral más estricto) sin tocar el modelo
    return KwsSherpa(carpeta, palabras)


def cargar_vad():
    return VadSilero(os.environ.get("MARKAI_VAD", "/usr/lib/markai/oido/vad.onnx"))
