# SPDX-License-Identifier: GPL-3.0-or-later
"""fin_de_frase.py · ¿ha terminado la persona de hablar? (Smart Turn v3.2 de Pipecat, BSD-2, ~8 MB, con español).
Copiado de la v2 (sistema/fin_de_frase.py, que nadie usaba); en v3 lo usa el oído para no esperar siempre 0,8 s.

Con solo el silencio había que esperar 1 s entero para no cortar a quien hace una pausa («abre… el documento de
ayer»). El modelo escucha cómo suena el final (entonación, palabras a medias) y dice si la frase está completa: si lo
está, Markai contesta antes; si no, espera. Las características de audio (las de Whisper) se calculan aquí con numpy,
para no cargar la librería transformers.
"""
import numpy as np

MUESTREO = 16000
SEGUNDOS = 8


def _filtros_mel(n_fft=400, n_mels=80, sr=MUESTREO):
    """Banco de filtros mel «slaney», el mismo que usa Whisper."""
    def a_mel(f):
        f = np.asarray(f, dtype=np.float64)
        lin = f / (200.0 / 3)
        return np.where(f >= 1000, 15 + np.log(np.maximum(f, 1e-10) / 1000) / (np.log(6.4) / 27), lin)

    def de_mel(m):
        m = np.asarray(m, dtype=np.float64)
        return np.where(m >= 15, 1000 * np.exp((np.log(6.4) / 27) * (m - 15)), (200.0 / 3) * m)

    frec = np.linspace(0, sr / 2, n_fft // 2 + 1)
    puntos = de_mel(np.linspace(a_mel(0), a_mel(sr / 2), n_mels + 2))
    dif = np.diff(puntos)
    rampas = puntos[:, None] - frec[None, :]
    filtros = np.maximum(0, np.minimum(-rampas[:-2] / dif[:-1, None], rampas[2:] / dif[1:, None]))
    return filtros * (2.0 / (puntos[2:n_mels + 2] - puntos[:n_mels]))[:, None]


_MEL = _filtros_mel()
_VENTANA = np.hanning(401)[:-1]  # Hann periódica de 400


def caracteristicas(audio):
    """Audio 16 kHz (float, −1…1) → log-mel 80×800 como el WhisperFeatureExtractor de 8 s."""
    x = np.asarray(audio, dtype=np.float32)[-SEGUNDOS * MUESTREO:]
    x = (x - x.mean()) / np.sqrt(x.var() + 1e-7)            # do_normalize
    x = np.pad(x, (0, SEGUNDOS * MUESTREO - len(x)))
    x = np.pad(x, (200, 200), mode="reflect")                # centrado, como el STFT de Whisper
    tramas = np.lib.stride_tricks.sliding_window_view(x, 400)[::160] * _VENTANA
    potencia = np.abs(np.fft.rfft(tramas, axis=1)) ** 2       # (801, 201)
    mel = _MEL @ potencia[:-1].T                              # (80, 800)
    logmel = np.log10(np.maximum(mel, 1e-10))
    logmel = np.maximum(logmel, logmel.max() - 8.0)
    return ((logmel + 4.0) / 4.0).astype(np.float32)


class FinDeFrase:
    def __init__(self, modelo):
        import onnxruntime
        opciones = onnxruntime.SessionOptions()
        opciones.inter_op_num_threads = 1
        opciones.intra_op_num_threads = 1
        opciones.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.sesion = onnxruntime.InferenceSession(str(modelo), sess_options=opciones)

    def completa(self, audio):
        """Probabilidad (0–1) de que la frase haya terminado."""
        return float(self.sesion.run(None, {"input_features": caracteristicas(audio)[None]})[0].ravel()[0])
