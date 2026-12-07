# SPDX-License-Identifier: GPL-3.0-or-later
"""palabra.py · despertar a Markai diciendo «Markai» (JC 20/11), todo dentro del equipo.

Apagado de fábrica: solo escucha si la persona lo enciende (configuración del agente o «actívate con tu nombre»).
El audio de esta escucha continua nunca sale del equipo ni se guarda: se mira en la memoria, trozo a trozo, y se
olvida. Solo tras oír «Markai» se abre el dictado normal (el de Groq/Gemini), como si se hubiera pulsado el micro.

Cómo oye (elegido el 20/11 con medidas; ver v3/sistema/palabra_entreno/):
- Rasgos de openWakeWord (Apache-2.0): un espectrograma (onnx, fijo) y el «speech_embedding» de Google (onnx,
  Apache-2.0, preentrenado con miles de horas de voz): convierte cada 80 ms de audio en 96 números que ya «saben»
  de voz. Por eso basta un clasificador pequeño entrenado con voces sintéticas.
- El clasificador de «Markai» (modelos/markai.npz) es nuestro: 3 capas, ~107 mil números, corre en numpy.
  Despierta con 2 puntuaciones seguidas ≥ 0,8 (un pico suelto, no; el umbral va dentro de markai.npz).
- Barato (listón: el Asus de 2 núcleos sin AVX2): una puerta de volumen deja el modelo grande quieto cuando la sala
  está en silencio (solo el espectrograma, ~0,1 ms cada 80 ms en el Mac) y lo pone a trabajar cuando suena algo;
  entonces rellena lo que se saltó, así que oye igual que si nunca hubiera parado. El modelo grande corre cada 160 ms,
  no cada 80: la mitad de gasto, sin perder «Markai» (dura ~0,6 s).

Medido el 20/11 (palabra_entreno/medir.py, con voces y audio que el entrenamiento no oyó; cifras en entrenar.py):
CPU 0,8 % de un núcleo del Mac M4 con voz o tele sin parar y 0,13 % con la sala callada. En el Asus (Ivy Bridge sin
AVX2, ~6-8 veces más lento por núcleo) se esperan ~5-6 % y ~1 %: lo dice el registro del oído cada 10 minutos
(journalctl --user -u markai-dictado | grep palabra) o, a mano, `python3 palabra.py --micro 60`.

Sin onnxruntime, numpy o los modelos, `Palabra.cargar()` devuelve None y el dictado sigue como siempre (micro a mano).
"""
import logging
import os
import pathlib
import time

registro = logging.getLogger("markai.oido")
MODELOS = pathlib.Path(os.environ.get("MARKAI_MODELOS_PALABRA",
                                      pathlib.Path(__file__).resolve().parent / "modelos"))
TASA = 16000
BLOQUE = 1280        # 80 ms: lo que da 8 columnas del espectrograma
PREVIO = 480         # 30 ms del bloque anterior delante (como openWakeWord: el espectrograma necesita contexto)
COLUMNAS = 76        # columnas del espectrograma que mira el modelo de rasgos (0,775 s)
PASO = 2             # el modelo de rasgos corre cada 2 bloques (160 ms)
VENTANA = 8          # rasgos que mira el clasificador: 8 × 160 ms (con los 0,775 s del primero, ~1,9 s de audio)
UMBRAL = 0.5         # probabilidad para «oí Markai» (el de markai.npz manda; elegido con palabra_entreno/medir.py)
SEGUIDOS = 2         # puntuaciones seguidas (cada 160 ms) por encima del umbral: un pico suelto no despierta
DESCANSO = 2.0       # tras un disparo, 2 s sin volver a disparar (el mismo «Markai» no cuenta dos veces)
# Puerta de volumen: suena algo = 3 veces el fondo de la sala y al menos −54 dBFS (el micro del Asus, lejos, da la voz
# a −40/−48 dBFS). Se queda abierta 1,2 s tras lo último que sonó: «Markai» se decide justo al acabar la palabra.
PUERTA_VECES, PUERTA_MIN, PUERTA_SIGUE = 3.0, 65.0, 1.2


def _sesion(ruta):
    import onnxruntime as ort
    ort.set_default_logger_severity(3)
    opciones = ort.SessionOptions()
    opciones.intra_op_num_threads = 1      # un hilo y sin «girar» esperando: no roba CPU entre bloques
    opciones.inter_op_num_threads = 1
    opciones.log_severity_level = 3
    opciones.add_session_config_entry("session.intra_op.allow_spinning", "0")
    opciones.add_session_config_entry("session.inter_op.allow_spinning", "0")
    return ort.InferenceSession(str(ruta), sess_options=opciones, providers=["CPUExecutionProvider"])


class Rasgos:
    """Audio de 16 bits a 16 kHz → rasgos de openWakeWord (96 números cada 160 ms), en directo.

    `meter(muestras_int16)` devuelve la lista de pasos nuevos [(n, rasgo o None)]; None = la puerta estaba cerrada y
    no se calculó (se calcula después, si hace falta, con `rellenar`)."""

    def __init__(self, carpeta=MODELOS, np=None):
        import numpy
        self.np = np or numpy
        self.mel = _sesion(pathlib.Path(carpeta) / "oww-melspectrogram.onnx")
        self.emb = _sesion(pathlib.Path(carpeta) / "oww-embedding.onnx")
        self.reiniciar()

    def reiniciar(self):
        np = self.np
        self.resto = np.zeros(0, np.float32)
        self.cola = np.zeros(PREVIO, np.float32)
        # columnas guardadas: las 76 del primer rasgo de la ventana más las de toda la ventana
        self.max_columnas = COLUMNAS + 8 * PASO * VENTANA
        self.columnas = np.ones((COLUMNAS, 32), np.float32)   # como openWakeWord al empezar
        self.n = 0                 # bloques de 80 ms vistos
        self.rasgos = {}           # n del bloque → rasgo (solo los últimos)
        self.calculados = 0        # cuántas veces corrió el modelo grande (para medir)

    def _rasgo_en(self, n):
        """El rasgo que acaba en el bloque n (si sus columnas siguen guardadas)."""
        atras = (self.n - n) * 8
        fin = self.columnas.shape[0] - atras
        if fin - COLUMNAS < 0:
            return None
        trozo = self.columnas[fin - COLUMNAS:fin]
        self.calculados += 1
        return self.emb.run(None, {"input_1": trozo[None, :, :, None]})[0].reshape(96)

    def meter(self, muestras, calcular=True):
        np = self.np
        x = np.concatenate([self.resto, np.asarray(muestras, np.float32)])
        nuevos = []
        while len(x) >= BLOQUE:
            bloque, x = x[:BLOQUE], x[BLOQUE:]
            entrada = np.concatenate([self.cola, bloque])[None, :]
            self.cola = bloque[-PREVIO:]
            spec = self.mel.run(None, {"input": entrada})[0].reshape(-1, 32) / 10 + 2
            self.columnas = np.concatenate([self.columnas, spec])[-self.max_columnas:]
            self.n += 1
            if self.n % PASO == 0:
                r = self._rasgo_en(self.n) if calcular else None
                self.rasgos[self.n] = r
                for viejo in [k for k in self.rasgos if k <= self.n - PASO * VENTANA]:
                    del self.rasgos[viejo]
                nuevos.append((self.n, r))
        self.resto = x
        return nuevos

    def ventana(self):
        """Los VENTANA últimos rasgos (calculando los que se saltó la puerta), o None si aún no hay bastantes."""
        np = self.np
        ultimo = self.n - self.n % PASO
        pasos = [ultimo - PASO * i for i in range(VENTANA - 1, -1, -1)]
        if pasos[0] <= 0:
            return None
        filas = []
        for p in pasos:
            r = self.rasgos.get(p)
            if r is None:
                r = self._rasgo_en(p)
                if r is None:
                    return None
                self.rasgos[p] = r
            filas.append(r)
        return np.stack(filas)


class Clasificador:
    """Red pequeña (numpy): ventana de rasgos → probabilidad de que acabe de decirse «Markai»."""

    def __init__(self, ruta, np=None):
        import numpy
        self.np = np = np or numpy
        with np.load(str(ruta)) as datos:
            self.capas = []
            i = 0
            while f"w{i}" in datos:
                self.capas.append((datos[f"w{i}"].astype(np.float32), datos[f"b{i}"].astype(np.float32)))
                i += 1
            self.media = datos["media"].astype(np.float32) if "media" in datos else None
            self.escala = datos["escala"].astype(np.float32) if "escala" in datos else None
            self.umbral = float(datos["umbral"]) if "umbral" in datos else UMBRAL
            self.seguidos = int(datos["seguidos"]) if "seguidos" in datos else SEGUIDOS

    def prob(self, ventana):
        np = self.np
        x = ventana.reshape(-1).astype(np.float32)
        if self.media is not None:
            x = (x - self.media) / self.escala
        with np.errstate(all="ignore"):   # numpy del Mac (Accelerate) avisa en falso al multiplicar
            for i, (w, b) in enumerate(self.capas):
                x = x @ w + b
                if i < len(self.capas) - 1:
                    x = np.maximum(x, 0)
            return float(1 / (1 + np.exp(-np.clip(x[0], -50, 50))))


class Palabra:
    """Lo que usa el oído: `oir(bytes_s16)` → True cuando acaba de oír «Markai». Lleva la cuenta de lo que gasta."""

    def __init__(self, rasgos, clasificador, umbral=None):
        self.rasgos, self.clasificador = rasgos, clasificador
        self.umbral = umbral if umbral is not None else clasificador.umbral
        self.np = rasgos.np
        self.al_puntuar = None
        self.reiniciar()
        self.cpu = 0.0         # segundos de CPU gastados (para el registro)
        self.audio = 0.0       # segundos de audio oídos
        self.mejor = 0.0       # la probabilidad más alta desde la última vez que se miró (para afinar en el Asus)

    @classmethod
    def cargar(cls, carpeta=MODELOS):
        """La palabra lista, o None si falta algo (sin onnxruntime, numpy o los modelos)."""
        try:
            return cls(Rasgos(carpeta), Clasificador(pathlib.Path(carpeta) / "markai.npz"))
        except Exception as e:   # noqa: BLE001 · sin la palabra, el dictado sigue con el micro a mano
            registro.info("sin palabra «Markai» (%s)", type(e).__name__)
            return None

    def reiniciar(self):
        """Olvida lo oído (al volver de dictar o de hablar: nada de lo de antes cuenta)."""
        self.rasgos.reiniciar()
        self.fondo = None
        self.abierta_hasta = -1.0
        self.reloj = 0.0       # segundos de audio desde reiniciar
        self.descanso_hasta = 0.0
        self.racha, self.ultima = 0, -9.0   # puntuaciones seguidas por encima del umbral

    def _puerta(self, x):
        """¿Suena algo? Fondo de la sala que baja rápido y sube despacio (una tele no se vuelve «fondo» al momento)."""
        np = self.np
        nivel = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
        if self.fondo is None:
            self.fondo = nivel
        elif nivel < self.fondo:
            self.fondo = 0.7 * self.fondo + 0.3 * nivel
        else:
            self.fondo = min(nivel, self.fondo * 1.003 + 0.05)
        if nivel > max(PUERTA_VECES * self.fondo, PUERTA_MIN):
            self.abierta_hasta = self.reloj + PUERTA_SIGUE
        return self.reloj <= self.abierta_hasta

    def oir(self, datos):
        np = self.np
        t0 = time.process_time()
        x = np.frombuffer(datos, dtype="<i2").astype(np.float32) if isinstance(datos, (bytes, bytearray)) \
            else np.asarray(datos, np.float32)
        oida = False
        # de bloque en bloque (80 ms) para que la puerta y el clasificador vayan al paso
        for i in range(0, len(x), BLOQUE):
            trozo = x[i:i + BLOQUE]
            self.reloj += len(trozo) / TASA
            abierta = self._puerta(trozo)
            for _ in self.rasgos.meter(trozo, calcular=abierta):
                if not abierta or self.reloj < self.descanso_hasta:
                    continue
                ventana = self.rasgos.ventana()
                if ventana is None:
                    continue
                p = self.clasificador.prob(ventana)
                self.mejor = max(self.mejor, p)
                if self.al_puntuar:   # para medir (palabra_entreno/medir.py)
                    self.al_puntuar(self.reloj, p)
                seguida = self.reloj - self.ultima < 0.2   # la anterior fue justo el paso de antes
                self.ultima = self.reloj
                self.racha = (self.racha + 1 if seguida else 1) if p >= self.umbral else 0
                if self.racha >= self.clasificador.seguidos:
                    oida = True
                    self.racha = 0
                    self.descanso_hasta = self.reloj + DESCANSO
        self.audio += len(x) / TASA
        self.cpu += time.process_time() - t0
        return oida

    def gasto(self):
        """(% de un núcleo, segundos de audio, mejor probabilidad) desde la última vez; y vuelve a contar."""
        pct = 100 * self.cpu / self.audio if self.audio else 0.0
        hecho = (pct, self.audio, self.mejor)
        self.cpu = self.audio = self.mejor = 0.0
        return hecho


def _principal(argv):
    """Para probar en el equipo de verdad (el Asus), sin el núcleo:
        python3 /usr/lib/markai/v3/sistema/palabra.py --micro [segundos]   di «Markai» unas veces: enseña cada disparo,
                                                                          la puntuación más alta y la CPU gastada
        python3 /usr/lib/markai/v3/sistema/palabra.py --archivo voz.wav    lo mismo con un .wav (16 kHz, mono, 16 bits)
    Nada se guarda: el audio pasa por la memoria y se olvida."""
    import subprocess
    import wave
    palabra = Palabra.cargar()
    if palabra is None:
        print("No carga: falta onnxruntime, numpy o los modelos.")
        return 1
    puntos = []
    palabra.al_puntuar = lambda t, p: puntos.append(p)

    def mirar(datos):
        if palabra.oir(datos):
            print(f"  «Markai» a los {palabra.reloj:.1f} s (puntuación {max(puntos[-3:]):.2f})", flush=True)

    if len(argv) >= 2 and argv[0] == "--archivo":
        with wave.open(argv[1]) as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (TASA, 1, 2):
                print("El .wav tiene que ser de 16 kHz, mono y 16 bits.")
                return 1
            datos = w.readframes(w.getnframes())
        datos = bytes(TASA * 2) + datos + bytes(TASA * 2)   # un segundo de silencio delante y detrás
        for i in range(0, len(datos), 2048):
            mirar(datos[i:i + 2048])
    elif argv and argv[0] == "--micro":
        segundos = float(argv[1]) if len(argv) > 1 else 30
        print(f"Escuchando {segundos:.0f} s: di «Markai» unas veces (y habla normal, para ver que no se dispara)…")
        grabadora = subprocess.Popen(["pw-record", "--raw", "--rate", str(TASA), "--channels", "1", "--format", "s16",
                                      "--latency", "64ms", "-"], stdout=subprocess.PIPE)
        try:
            fin = time.monotonic() + segundos
            while time.monotonic() < fin:
                datos = grabadora.stdout.read(2048)
                if not datos:
                    break
                mirar(datos)
        finally:
            grabadora.terminate()
    else:
        print(_principal.__doc__)
        return 1
    pct, segundos, mejor = palabra.gasto()
    print(f"{segundos:.0f} s oídos · puntuación más alta {mejor:.2f} (dispara desde {palabra.umbral:.2f}) · "
          f"CPU: {pct:.1f} % de un núcleo")
    return 0


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    sys.exit(_principal(sys.argv[1:]))
