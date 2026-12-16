#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""voz.py · `markai-voz`: la voz de Markai OS v3. Un proceso que se queda cargado.

- El modelo (Kokoro; Supertonic de reserva) se carga UNA vez al arrancar y se calienta con una frase.
- Habla frase a frase: mientras suena una, ya se está fabricando la siguiente.
- Las frases fijas («¿Sí?», «Listo.»…) están grabadas en `grabadas/` y suenan al momento, incluso mientras el modelo
  aún se carga («Dame un momento, estoy terminando de arrancar.»).
- `callar` corta en seco: se mata el flujo de sonido (≤ 150 ms) y se tira lo pendiente.
- Cada frase sale a −16 LUFS (todas igual de fuertes) y con un limitador a −1 dBFS.
- Avisa al núcleo: `voz.empieza` / `voz.acaba` (por id) y `voz.nivel` (30 por segundo, solo mientras suena).
- El flujo de PipeWire se abre al hablar y se cierra a los 2 s de silencio: en reposo, 0 % de CPU.

Uso:  voz.py                       (el servicio)
      voz.py --decir "texto" [--guardar X.wav]   (pruebas)
"""
import argparse
import collections
import json
import logging
import os
import pathlib
import queue
import re
import select
import subprocess
import sys
import threading
import time
import wave

AQUI = pathlib.Path(__file__).resolve().parent
for ruta in os.environ.get("MARKAI_PY", "/usr/lib/markai/voz/py").split(":"):
    if ruta and os.path.isdir(ruta) and ruta not in sys.path:
        sys.path.append(ruta)

import numpy as np  # noqa: E402

sys.path.insert(0, str(AQUI))
import sonido  # noqa: E402

registro = logging.getLogger("markai.voz")

TROZO_S = 0.035            # cada trozo que se escribe: 35 ms (y un `voz.nivel` por trozo: < 30 por segundo)
ADELANTO = 0.10            # lo que se escribe por delante de lo que suena (lo que tarda en callar, como mucho)
CIERRE = 2.0               # segundos de silencio tras los que se cierra el flujo de PipeWire
ATASCO = 2.0               # si la salida de sonido no acepta audio en este tiempo, está atascada
# Idioma de la voz (rama idioma-en, 14/12): el mismo que el de los textos (MARKAI_IDIOMA o LANG; español si no).
IDIOMA = (os.environ.get("MARKAI_IDIOMA") or os.environ.get("LANG") or "es")[:2].lower()
IDIOMA = IDIOMA if IDIOMA in ("es", "en", "it") else "es"   # LANG=C.UTF-8 y similares: español
# Voz de Kokoro por idioma: (voz, idioma de la pronunciación). Lo que no esté aquí, en español.
VOCES = {"es": ("ef_dora", "es-419"), "en": ("af_heart", "en-us"), "it": ("if_sara", "it")}
# Las frases pregrabadas del español en grabadas/; las de otro idioma en grabadas/<código>/ (si faltan, en vivo).
GRABADAS = pathlib.Path(os.environ.get("MARKAI_VOZ_GRABADAS",
                                       AQUI / "grabadas" if IDIOMA == "es" else AQUI / "grabadas" / IDIOMA))
VOZ = pathlib.Path(os.environ.get("MARKAI_VOZ_DIR", "/usr/lib/markai/voz"))


# ---------------------------------------------------------------- texto → frases
def sin_marcas(texto):
    """La IA a veces escribe con formato (**negrita**, `código`, # títulos, listas): en voz sobra."""
    texto = re.sub(r"https?://\S+", "", texto)
    texto = re.sub(r"[*_`#>]+", "", texto)
    texto = re.sub(r"^\s*([-•]|\d+[.)])\s+", "", texto, flags=re.M)
    return " ".join(texto.split())


def frases(texto, primera_corta=True):
    """Corta en frases. La primera, si es larga, se corta en la primera coma tras ≥ 4 palabras: así empieza antes."""
    partes = [p.strip() for p in re.split(r"(?<!\b[ap]\.)(?<=[.!?…;:])\s+(?![ap]\.(?:\s|$))|\n+", sin_marcas(texto)) if p.strip()]
    salida = []
    for p in partes:
        while len(p) > 220 and "," in p[40:220]:  # nada eterno: se corta en una coma
            corte = p.index(",", 40) + 1
            salida.append(p[:corte].strip())
            p = p[corte:].strip()
        salida.append(p)
    if primera_corta and salida and len(salida[0].split()) > 10:
        m = re.search(r",", salida[0])
        if m and len(salida[0][:m.start()].split()) >= 4:
            salida[:1] = [salida[0][:m.end()].strip(), salida[0][m.end():].strip()]
    return [f for f in salida if re.search(r"\w", f)]


# ---------------------------------------------------------------- motores
class Kokoro:
    def __init__(self, modelo=None, voces=None, voz=None, idioma=None, hilos=2, velocidad=1.0):
        import onnxruntime
        from kokoro_onnx import Kokoro as K
        modelo = modelo or os.environ.get("MARKAI_KOKORO", str(VOZ / "kokoro" / "kokoro-v1.0.int8.onnx"))
        voces = voces or str(pathlib.Path(modelo).with_name("voices-v1.0.bin"))
        o = onnxruntime.SessionOptions()
        o.intra_op_num_threads, o.inter_op_num_threads = hilos, 1
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        sesion = onnxruntime.InferenceSession(modelo, sess_options=o, providers=["CPUExecutionProvider"])
        self.k = K.from_session(sesion, voces)
        de_serie = VOCES.get(IDIOMA, VOCES["es"])
        self.voz = voz or os.environ.get("MARKAI_VOZ", de_serie[0])
        self.idioma = idioma or os.environ.get("MARKAI_VOZ_IDIOMA", de_serie[1])
        self.velocidad, self.frecuencia = velocidad, 24000

    def sintetizar(self, texto):
        audio, frec = self.k.create(texto, voice=self.voz, speed=self.velocidad, lang=self.idioma)
        self.frecuencia = frec
        return np.asarray(audio, dtype=np.float32).ravel()


class Supertonic:
    def __init__(self, carpeta=None, voz=None, hilos=2, velocidad=1.05):
        from supertonic import TTS
        self.tts = TTS(model_dir=carpeta or VOZ / "modelo", auto_download=False, intra_op_num_threads=hilos,
                       inter_op_num_threads=1)
        self.estilo = self.tts.get_voice_style(voz or os.environ.get("MARKAI_VOZ_SUPERTONIC", "F1"))
        self.frecuencia, self.velocidad = self.tts.sample_rate, velocidad

    def sintetizar(self, texto):
        audio, _ = self.tts.synthesize(texto, voice_style=self.estilo, lang=IDIOMA if IDIOMA in ("es", "en") else "es", speed=self.velocidad)
        return np.asarray(audio, dtype=np.float32).ravel()


def cargar_motor():
    hilos = int(os.environ.get("MARKAI_VOZ_HILOS", "2"))
    elegido = os.environ.get("MARKAI_VOZ_MOTOR", "kokoro")
    if elegido == "kokoro":
        try:
            return Kokoro(hilos=hilos)
        except Exception:
            registro.exception("Kokoro no carga; se usa Supertonic")
    return Supertonic(hilos=hilos)


# ---------------------------------------------------------------- salida de sonido
class Reproductor:
    """Un `pw-cat --playback` que lee audio por una tubería. Se abre al hablar y se mata para callar al momento."""

    def __init__(self, frecuencia, destino=None):
        self.frecuencia, self.destino, self.proc = frecuencia, destino, None

    def abrir(self):
        if self.proc and self.proc.poll() is None:
            return
        orden = ["pw-cat", "--playback", "--raw", "--rate", str(self.frecuencia), "--channels", "1", "--format", "s16",
                 "--latency", "40ms", "-P", "{ node.name = markai-voz node.description = \"Voz de Markai\" "
                 "media.role = Assistant }"]
        if self.destino:
            orden += ["--target", self.destino]
        self.proc = subprocess.Popen(orden + ["-"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
        os.set_blocking(self.proc.stdin.fileno(), False)  # escribir nunca se queda colgado: ver `escribir`

    def escribir(self, muestras, proc=None, limite=ATASCO):
        """Escribe en ESE flujo (si `callar` lo ha matado mientras tanto, la escritura falla y no pasa nada).
        False si la salida no acepta nada en `limite` s (auriculares que se van, HDMI desenchufado…): sin esto la voz
        se quedaría esperando para siempre y no volvería a hablar."""
        proc = proc or self.proc
        if proc is None:
            return True
        datos = memoryview((np.clip(muestras, -1, 1) * 32767).astype("<i2").tobytes())
        try:
            fd = proc.stdin.fileno()
            while datos:
                if not select.select([], [fd], [], limite)[1]:
                    return False
                datos = datos[os.write(fd, datos):]
        except (BrokenPipeError, OSError, ValueError):
            pass
        return True

    def cortar(self):
        if self.proc:
            self.proc.kill()  # en seco: PipeWire suelta el flujo y deja de sonar en el siguiente ciclo (~20 ms)
            self.proc.wait()
            self.proc = None

    def cerrar(self):
        if self.proc:
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()
            self.proc = None


class Voz:
    """La lógica: recibe `decir` y `callar` del núcleo, fabrica frases y las hace sonar a su ritmo."""

    def __init__(self, mandar, motor_cargar=cargar_motor, reproductor=None, reloj=time.monotonic,
                 dormir=time.sleep):
        self.mandar, self.reloj, self.dormir = mandar, reloj, dormir
        self.motor, self.listo = None, threading.Event()
        self.frecuencia = 24000
        self.reproductor = reproductor
        self.gen = 0
        self.pendientes = queue.Queue()     # (gen, id, texto, grabada) que llegan del núcleo
        self.sonar = queue.Queue(maxsize=3)  # (gen, id, audio, ultima) ya fabricadas, a la espera de sonar
        self.candado = threading.Lock()
        self.sonando_id = None
        self.quitados = collections.deque(maxlen=50)   # ids que el núcleo ya no quiere oír (el pitido de una pregunta ya contestada)
        self._cursor, self._avisos = None, collections.deque()  # (cuándo suena, gen, evento)
        self.grabadas = self._cargar_grabadas()
        self.medidas = collections.defaultdict(lambda: collections.deque(maxlen=200))
        threading.Thread(target=self._cargar, args=(motor_cargar,), name="voz-carga", daemon=True).start()
        threading.Thread(target=self._fabricar, name="voz-fabrica", daemon=True).start()
        threading.Thread(target=self._sonar, name="voz-altavoz", daemon=True).start()

    def _cargar_grabadas(self):
        grabadas = {}
        for archivo in sorted(GRABADAS.glob("*.wav")):
            try:
                with wave.open(str(archivo)) as w:
                    x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
                    grabadas[archivo.stem] = (x, w.getframerate())
            except (OSError, wave.Error):
                registro.warning("grabada ilegible: %s", archivo.name)
        return grabadas

    def _cargar(self, motor_cargar):
        t = self.reloj()
        try:
            motor = motor_cargar()
            motor.sintetizar("Hola.")  # la primera vuelta de onnxruntime es lenta: se hace ahora, no con la persona
        except Exception:
            registro.exception("no se pudo cargar ninguna voz")  # quedan las grabadas
            return
        with self.candado:
            self.motor, self.frecuencia = motor, motor.frecuencia
            if self.reproductor is not None and getattr(self.reproductor, "frecuencia", None) not in (None, motor.frecuencia):
                self.reproductor.cortar()
                self.reproductor = None
            if self.reproductor is None:
                self.reproductor = Reproductor(self.frecuencia, os.environ.get("MARKAI_VOZ_SALIDA"))
        self.medidas["carga_s"].append(self.reloj() - t)
        self.listo.set()
        registro.info("voz lista en %.1f s", self.reloj() - t)

    # ---- entradas del núcleo ----
    def mensaje(self, evento):
        tipo = evento.get("tipo")
        if tipo == "decir":
            self.pendientes.put((self.gen, evento.get("id"), evento.get("texto") or "", evento.get("grabada")))
        elif tipo == "callar":
            self.callar()
        elif tipo == "quitar":   # JC 24/11: lo que aún no suena de ese id no suena (no corta lo que ya suena)
            self.quitados.append(evento.get("id"))

    def callar(self):
        t = self.reloj()
        with self.candado:
            self.gen += 1
            for q in (self.pendientes, self.sonar):
                while True:
                    try:
                        q.get_nowait()
                    except queue.Empty:
                        break
            if self.reproductor:
                self.reproductor.cortar()
            cortado, self.sonando_id = self.sonando_id, None
            self._cursor = None
        self.medidas["callar_s"].append(self.reloj() - t)
        if cortado is not None:
            self.mandar(tipo="voz.acaba", id=cortado)

    # ---- fábrica: texto → audio normalizado ----
    def _audio_de(self, texto, grabada):
        if grabada and grabada in self.grabadas:
            x, frec = self.grabadas[grabada]
            if not self.listo.is_set() and self.reproductor is None:
                self.frecuencia = frec
                self.reproductor = Reproductor(frec, os.environ.get("MARKAI_VOZ_SALIDA"))
            yield sonido.remuestrear(x, frec, self.frecuencia)
            return
        if grabada:
            registro.warning("falta la grabada «%s»; se dice con la voz", grabada)
        partes = frases(texto)
        if partes and not self.listo.is_set():
            self.listo.wait(120)  # aún cargando: el núcleo ya dijo «Dame un momento…» con la grabada
        for frase in partes:
            t = self.reloj()
            x = self.motor.sintetizar(frase)
            self.medidas["sintesis_s"].append((self.reloj() - t, len(x) / self.frecuencia, len(frase)))
            yield sonido.normalizar(x, self.frecuencia)

    def _fabricar(self):
        while True:
            gen, ident, texto, grabada = self.pendientes.get()
            if gen != self.gen or ident in self.quitados:
                continue
            try:
                alguna = False
                for audio in self._audio_de(texto, grabada):
                    if gen != self.gen:
                        break
                    self._a_sonar((gen, ident, audio, False))  # cada frase sale en cuanto está hecha
                    alguna = True
                if gen == self.gen:
                    if alguna:
                        self._a_sonar((gen, ident, None, True))  # marca de «ya no hay más de este id»
                    else:
                        self.mandar(tipo="voz.acaba", id=ident)  # nada que decir: se cierra igual
            except Exception:
                registro.exception("no se pudo decir una frase")  # el texto no se registra
                self.mandar(tipo="voz.acaba", id=ident)

    def _a_sonar(self, item):
        while item[0] == self.gen:
            try:
                self.sonar.put(item, timeout=0.5)
                return
            except queue.Full:
                continue

    # ---- altavoz: escribe al ritmo real y avisa del nivel ----
    # `cursor` = hora a la que empezará a sonar lo próximo que se escriba. Se escribe como mucho ADELANTO por delante:
    # entre frases de la misma respuesta no hay hueco, y `callar` solo tiene que tirar ~0,1 s ya entregado.
    def _sonar(self):
        abierto = False
        while True:
            if self._avisos:
                espera = max(0.0, self._avisos[0][0] - self.reloj())
            else:
                espera = CIERRE if abierto else None
            try:
                gen, ident, audio, ultima = self.sonar.get(timeout=espera)
            except queue.Empty:
                if self._avisos:
                    self._avisar()
                    continue
                with self.candado:
                    if self.reproductor:
                        self.reproductor.cerrar()  # 2 s callada: se suelta el flujo (0 % de CPU en reposo)
                abierto, self._cursor = False, None
                continue
            if gen != self.gen or (ident in self.quitados and self.sonando_id != ident):
                continue
            abierto = True
            self._tocar(gen, ident, audio, ultima)

    def _tocar(self, gen, ident, audio, ultima):
        paso = max(1, int(self.frecuencia * TROZO_S))
        ahora = self.reloj()
        cursor = self._cursor
        if audio is None:
            audio = np.zeros(0, np.float32)
            cursor = cursor if cursor is not None else ahora
        elif cursor is None or cursor < ahora + ADELANTO:
            cursor = ahora + ADELANTO
        for n, i in enumerate(range(0, len(audio), paso)):
            trozo = audio[i:i + paso]
            espera = cursor - ADELANTO - self.reloj()
            if espera > 0:
                self.dormir(espera)
            with self.candado:  # solo comprobar y abrir (rápido); escribir, fuera: `callar` nunca espera
                if gen != self.gen:
                    return
                self.reproductor.abrir()
                flujo = self.reproductor.proc
                if n == 0 and self.sonando_id != ident:
                    self.sonando_id = ident
                    self.medidas["primer_sonido"].append(self.reloj())
                    self._avisos.append((cursor, gen, {"tipo": "voz.empieza", "id": ident}))
                self._avisos.append((cursor, gen, {"tipo": "voz.nivel", "nivel": sonido.nivel(trozo)}))
            if self.reproductor.escribir(trozo, flujo) is False:
                registro.warning("la salida de sonido no avanza: se corta la frase y se reabre para la siguiente")
                self.callar()  # avisa `voz.acaba` (el núcleo no se queda en «hablo») y mata el flujo atascado
                return
            cursor += len(trozo) / self.frecuencia
            self._avisar()
        with self.candado:
            if gen == self.gen:
                self._cursor = cursor
        if not ultima:
            return  # la frase siguiente sigue escribiendo sin hueco; los avisos pendientes salen a su hora
        while self.reloj() < cursor and gen == self.gen:
            self.dormir(min(TROZO_S, max(0.0, cursor - self.reloj())))
            self._avisar()
        self._avisar(todo=True)
        if gen == self.gen:
            with self.candado:
                if self.sonando_id == ident:
                    self.sonando_id = None
            self.mandar(tipo="voz.nivel", nivel=0.0)
            self.mandar(tipo="voz.acaba", id=ident)

    def _avisar(self, todo=False):
        ahora = self.reloj()
        while self._avisos and (todo or self._avisos[0][0] <= ahora):
            _, gen, evento = self._avisos.popleft()
            if gen == self.gen:
                self.mandar(**evento)


# ---------------------------------------------------------------- volumen de la primera vez
def volumen_inicial(correr=subprocess.run, marca=None):
    """Primera vez en esta cuenta: si la salida está por debajo del 50 %, se pone al 80 % (escala de la barra de
    volumen). WirePlumber deja cada salida nueva al 40 % (≈ −24 dB): por eso «se oía bajito». Solo una vez: luego
    manda la persona."""
    base = pathlib.Path(os.environ.get("XDG_STATE_HOME", pathlib.Path.home() / ".local" / "state"))
    marca = pathlib.Path(marca or base / "markai" / "volumen-inicial")
    if marca.exists():
        return None
    try:
        dicho = correr(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], capture_output=True, text=True, timeout=5).stdout
        actual = float(re.search(r"Volume:\s*([\d.]+)", dicho).group(1))
    except (OSError, AttributeError, ValueError, subprocess.TimeoutExpired):
        return None  # sin salida de sonido todavía: se intentará en el próximo arranque
    puesto = actual
    if actual < 0.5:
        correr(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.8"], capture_output=True, timeout=5)
        puesto = 0.8
    marca.parent.mkdir(parents=True, exist_ok=True)
    marca.write_text(f"{actual} -> {puesto}\n")
    return puesto


def guardar_wav(ruta, x, frec):
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(frec)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def main():
    p = argparse.ArgumentParser(description="La voz de Markai OS")
    p.add_argument("--decir", help="dice un texto y sale (pruebas)")
    p.add_argument("--guardar", help="con --decir: lo deja en un .wav normalizado en vez de sonar")
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    if a.decir and a.guardar:
        motor = cargar_motor()
        x = np.concatenate([sonido.normalizar(motor.sintetizar(f), motor.frecuencia) for f in frases(a.decir)])
        guardar_wav(a.guardar, x, motor.frecuencia)
        return 0
    if a.decir:
        acabado = threading.Event()
        voz = Voz(lambda **e: acabado.set() if e.get("tipo") == "voz.acaba" else None)
        voz.mensaje({"tipo": "decir", "id": "prueba", "texto": a.decir})
        acabado.wait(120)
        voz.reproductor and voz.reproductor.cerrar()
        return 0
    volumen_inicial()
    import canal
    ref = []
    linea = canal.Canal("voz", lambda e: ref[0].mensaje(e))
    ref.append(Voz(linea.mandar))
    linea.arrancar()
    threading.Event().wait()


if __name__ == "__main__":
    sys.exit(main())
