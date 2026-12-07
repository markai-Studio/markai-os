# SPDX-License-Identifier: GPL-3.0-or-later
"""vad.py · ¿es voz o es ruido? (JC 13/11: «nunca nos ha quedado bien el automático»).

Antes el oído medía solo el volumen, y el ruido de una casa (un ventilador, la calle, la tele) lo engañaba: o no
cortaba al callar o cortaba a mitad. Silero VAD (MIT, 2,3 MB, v3/sistema/modelos) es un modelo pequeño que distingue
la voz humana del resto; corre en el procesador, ~1 ms por trozo de 32 ms, también en el Asus (sin AVX2).
Si falta onnxruntime o el modelo, Vad() queda inactivo y el oído sigue con el volumen, como antes.
"""
import contextlib
import logging
import os
import pathlib

registro = logging.getLogger("markai.oido")
MODELO = pathlib.Path(os.environ.get("MARKAI_VAD", pathlib.Path(__file__).resolve().parent / "modelos" / "silero_vad.onnx"))
TASA = 16000
TROZO = 512        # muestras por trozo (32 ms a 16 kHz): lo que pide el modelo
CONTEXTO = 64      # muestras del trozo anterior que el modelo quiere delante
GANANCIA = 8.0     # la segunda pasada, para la voz lejana (ver probabilidades)


@contextlib.contextmanager
def _callado():
    """onnxruntime de Debian/Ubuntu escribe cientos de «Schema error» al cargar (aviso del empaquetado, inofensivo):
    mientras carga, la salida de errores va a ninguna parte para no llenar el registro."""
    guardada = os.dup(2)
    try:
        with open(os.devnull, "w") as nulo:
            os.dup2(nulo.fileno(), 2)
            yield
    finally:
        os.dup2(guardada, 2)
        os.close(guardada)


class Vad:
    def __init__(self, modelo=MODELO):
        self.activo = False
        try:
            with _callado():
                self._cargar(modelo)
            self.activo = True
        except Exception as e:   # sin la librería o sin el modelo: se mide el volumen, como antes
            registro.info("sin detector de voz (%s): uso el volumen", type(e).__name__)
        self.reiniciar()

    def _cargar(self, modelo):
        import numpy as np
        import onnxruntime as ort
        ort.set_default_logger_severity(3)   # sin avisos de la librería en el registro
        opciones = ort.SessionOptions()
        opciones.intra_op_num_threads = 1      # un hilo: el resto del equipo sigue libre
        opciones.inter_op_num_threads = 1
        opciones.log_severity_level = 3
        self.np = np
        self.sesion = ort.InferenceSession(str(modelo), sess_options=opciones, providers=["CPUExecutionProvider"])

    def reiniciar(self):
        if not self.activo:
            return
        np = self.np
        self.estado = np.zeros((2, 1, 128), dtype=np.float32)
        self.contexto = np.zeros((1, CONTEXTO), dtype=np.float32)
        self.estado_alto = np.zeros((2, 1, 128), dtype=np.float32)
        self.contexto_alto = np.zeros((1, CONTEXTO), dtype=np.float32)
        self.resto = b""
        self.cerca = False   # la pasada normal ya oyó voz: manda ella (la ×8 alarga el final con ruido fuerte)

    def _paso(self, trozo, estado, contexto):
        np = self.np
        entrada = np.concatenate([contexto, trozo[None, :]], axis=1)
        prob, estado = self.sesion.run(None, {"input": entrada, "state": estado, "sr": np.array(TASA, dtype=np.int64)})
        return float(prob[0][0]), estado, entrada[:, -CONTEXTO:]

    def probabilidades(self, audio):
        """Recibe audio de 16 bits a 16 kHz (cualquier largo) y devuelve la probabilidad de voz de cada trozo
        completo de 32 ms; lo que sobra se guarda para la siguiente vez."""
        if not self.activo:
            return []
        np = self.np
        datos = self.resto + audio
        n = len(datos) // (TROZO * 2)
        self.resto = datos[n * TROZO * 2:]
        salida = []
        for i in range(n):
            trozo = np.frombuffer(datos[i * TROZO * 2:(i + 1) * TROZO * 2], dtype="<i2").astype(np.float32) / 32768.0
            normal, self.estado, self.contexto = self._paso(trozo, self.estado, self.contexto)
            # JC 16/11: lejos del micro, un «sí» a −48 dBFS no contaba como voz. Una segunda pasada con el audio ×8
            # (fija, para que el modelo no vea saltos) sí lo oye; el ruido de fondo ×8 no se vuelve voz (medido con
            # ruido blanco, rosa y de ventilador de −60 a −30 dBFS). En cuanto la normal oye voz, manda ella.
            alto, self.estado_alto, self.contexto_alto = self._paso(np.clip(trozo * GANANCIA, -1.0, 1.0),
                                                                    self.estado_alto, self.contexto_alto)
            self.cerca = self.cerca or normal > 0.5
            salida.append(normal if self.cerca else max(normal, alto))
        return salida
