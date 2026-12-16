#!/usr/bin/env python3
"""dictado_local · la voz a texto en el propio equipo, sin internet (beta, 25/11).

Motor: Canary-180M-Flash de NVIDIA (int8, CC-BY-4.0) con sherpa-onnx 1.13.8 (Apache-2.0), que trae su onnxruntime (MIT).
Medido en el Asus de JC (i7-3537U, sin AVX2, 8 GB) con sistema/voz-banco/markai-medir-voz.sh: 1,5 s por frase y 2,8 %
de palabras mal con su voz; carga en 1,6 s, ~320 MB de pico y ningún «Illegal instruction». Whisper base se equivocaba
mucho y Whisper small tardaba 3-4 s por frase. Mismas descargas y huellas (sha256) que ese banco.

Tres usos:
  dictado_local.py servir    el servicio de la sesión de cada persona (markai-dictado-local.socket/.service). systemd
                             abre el socket al entrar; el programa arranca con el primer pedido, carga el modelo una
                             vez y se va a los DORMIR s sin pedidos (suelta los ~320 MB). Sin red (solo AF_UNIX): el
                             audio no puede salir del equipo. Ni audio ni texto en disco ni en el registro.
  dictado_local.py bajar     el servicio del sistema markai-dictado-bajar (usuario de usar y tirar, DynamicUser, sin
                             privilegios): en un equipo actualizado por USB que no lo trae, lo baja UNA vez cuando hay
                             internet, en silencio, con las huellas comprobadas, y lo deja en /var/lib/markai-dictado.
  dictado_local.py pasar     el paso de root de esa misma unidad (ExecStartPost=+): vuelve a mirar la huella (sha256) de
                             los 5 archivos MIENTRAS los copia a /usr/lib/markai/dictado (de root, 0644), donde lo
                             pone la ISO. El dictado solo carga de ahí: nada que pueda cambiar un usuario sin permisos.
  dictado_local.py limpiar   ya pasado, borra lo bajado (sin privilegios, en la misma unidad).
  dictado_local.py fabricar FUENTES CARPETA · comprobar CARPETA · --probar   lo que usa la fábrica de la ISO:
                             poner los 5 archivos con sus huellas, volver a mirarlas y cargar el modelo con 1 s de
                             silencio.
  dictado_local.py --archivo voz.wav   prueba a mano.

Como módulo, el oído (v3/sistema/oido) usa hay_modelo(), listo(), preparar() y oir(wav).
Protocolo del socket: una línea JSON por conexión. {"tipo": "preparar"} → carga el modelo sin esperar;
{"tipo": "oir", "bytes": N} seguido de N bytes de WAV (16 kHz, 16 bits, mono) → {"ok": true, "texto": "…"};
{"tipo": "estado"} → si está cargado. Todo error → {"ok": false, "error": "…"} (el oído pasa entonces a la nube).
"""
import asyncio
import ctypes
import hashlib
import json
import logging
import os
import pathlib
import platform
import shutil
import socket
import stat
import struct
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request

registro = logging.getLogger("markai.dictado")
TASA = 16000
HILOS = int(os.environ.get("MARKAI_DICTADO_HILOS", "2") or 2)   # el Asus tiene 2 núcleos: con más compite consigo
DORMIR = 300.0          # sin pedidos en 5 min, el servicio se va (y suelta la memoria); el socket lo despierta
MAX_BYTES = 44 + TASA * 2 * 35   # el oído graba 15 s como mucho: 35 s ya es basura
TOPE = 30.0             # segundos como mucho para una frase (el oído, con la nube a mano, no espera tanto)

# ------------------------------------------------------------------ qué se usa y de dónde viene
VERSION_SHERPA = "1.13.8"
_GH = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
# nombre: (url, bytes, sha256, {miembro del .tar.bz2: destino}). Las del banco (sistema/voz-banco/markai-medir-voz.sh).
PIEZAS = {
    "sherpa": (f"{_GH}/v{VERSION_SHERPA}/sherpa-onnx-v{VERSION_SHERPA}-linux-x64-shared.tar.bz2", 28156791,
               "c0bdb7907d3a74bba1d55d22bf4d9fa75586cf1530614ebe88a27b9118e015c4",
               {f"sherpa-onnx-v{VERSION_SHERPA}-linux-x64-shared/lib/libsherpa-onnx-c-api.so": "lib/libsherpa-onnx-c-api.so",
                f"sherpa-onnx-v{VERSION_SHERPA}-linux-x64-shared/lib/libonnxruntime.so": "lib/libonnxruntime.so"}),
    "canary": (f"{_GH}/asr-models/sherpa-onnx-nemo-canary-180m-flash-en-es-de-fr-int8.tar.bz2", 153692328,
               "7a38ed8b13f014ad632b09ff8d22e0c6f1359dd046af9235d281dfae841b9ab9",
               {f"sherpa-onnx-nemo-canary-180m-flash-en-es-de-fr-int8/{n}": f"canary/{n}"
                for n in ("encoder.int8.onnx", "decoder.int8.onnx", "tokens.txt")}),
}
# Lo que queda en el equipo (5 archivos, 239 MB): tamaño y huella de cada uno, sacados de esas dos descargas
ARCHIVOS = {
    "lib/libsherpa-onnx-c-api.so": (5124192, "b8351ca1632571ac108adbb317bcc4bf7cfe84b72690e3017316b0da3e1e344f"),
    "lib/libonnxruntime.so": (27026609, "4b3607aebd1784b26b6f9b20e4bd974c7ab8287043e4d095cb7d2cb40b5e566e"),
    "canary/encoder.int8.onnx": (132678643, "7a75b4e2a5857a6dcc0819503bbe3fad66943db4a3ccf21d3f27c633667d303f"),
    "canary/decoder.int8.onnx": (74437848, "e41a2ab9c0c2fe81a1e8ade5a45fb02a74bc4db7d1f91b89a54a25e2cf79cba2"),
    "canary/tokens.txt": (53555, "2dae6fc7815f9640645e0c765522b278ee0cef49b482d91f6913e334628d3e77"),
}
# Dónde está: SOLO en /usr/lib/markai/dictado, de root (revisión 25/11: antes también se cargaba de lo bajado, que era
# del usuario «markai»; quien lo controlara podía cambiar el modelo, o las librerías entre mirar su huella y cargarlas).
# Lo pone ahí la ISO o, tras una actualización por USB, el paso «pasar» (root) con lo bajado en BAJADO/v1.
DE_LA_ISO = pathlib.Path("/usr/lib/markai/dictado")
BAJADO = pathlib.Path("/var/lib/markai-dictado")
CARPETAS = [DE_LA_ISO]


def idioma_dictado():
    """El idioma en que se escucha y se escribe: el del sistema (MARKAI_IDIOMA o LANG), de los que sabe Canary
    (español, inglés, alemán, francés); si no, español."""
    codigo = (os.environ.get("MARKAI_IDIOMA") or os.environ.get("LANG") or "es")[:2].lower()
    return codigo if codigo in ("es", "en", "de", "fr") else "es"

def ruta_socket():
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/markai-{os.getuid()}"
    return pathlib.Path(base) / "markai" / "dictado-local.sock"


def huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def completa(carpeta, archivos=None):
    """¿Están los 5 archivos con su tamaño? (las huellas se miran al fabricar la ISO y al pasar lo bajado a
    /usr/lib; las de las librerías, también al cargar). `archivos`: otra tabla (la voz sin internet, voz_local.py)."""
    carpeta = pathlib.Path(carpeta)
    try:
        return all((carpeta / n).stat().st_size == t for n, (t, _) in (archivos or ARCHIVOS).items())
    except OSError:
        return False


def buscar():
    """La carpeta con el dictado sin internet, o None."""
    return next((c for c in CARPETAS if completa(c)), None)


def hay_modelo():
    return buscar() is not None


def listo():
    """¿Se puede dictar en el equipo? El modelo está, el socket de la sesión escucha y entiende el idioma del sistema
    (JC 15/12: Canary no sabe italiano y lo pasaría al español; en italiano se dicta por la nube)."""
    return entiende_el_idioma() and hay_modelo() and ruta_socket().exists()


def entiende_el_idioma():
    codigo = (os.environ.get("MARKAI_IDIOMA") or os.environ.get("LANG") or "es")[:2].lower()
    # un idioma de verdad que Canary no sabe (italiano…): no; C/POSIX o nada: el de siempre (español)
    return codigo in ("es", "en", "de", "fr") or not (len(codigo) == 2 and codigo.isalpha()) or codigo == "po"


# ------------------------------------------------------------------ sherpa-onnx por dentro (C API 1.13.8, con ctypes)
# Copia exacta de las estructuras de sherpa-onnx/c-api/c-api.h de la 1.13.8 (comprobada con offsetof/sizeof del
# compilador). Si se cambia de versión, hay que volver a copiarlas: por eso la versión va fija con su huella.
_p, _i, _f = ctypes.c_char_p, ctypes.c_int32, ctypes.c_float


def _estructura(nombre, campos):
    return type(nombre, (ctypes.Structure,), {"_fields_": campos})


_Rasgos = _estructura("FeatureConfig", [("sample_rate", _i), ("feature_dim", _i)])
_Uno = _estructura("UnModelo", [("model", _p)])
_Transductor = _estructura("Transducer", [("encoder", _p), ("decoder", _p), ("joiner", _p)])
_Whisper = _estructura("Whisper", [("encoder", _p), ("decoder", _p), ("language", _p), ("task", _p),
                                   ("tail_paddings", _i), ("enable_token_timestamps", _i),
                                   ("enable_segment_timestamps", _i)])
_SenseVoice = _estructura("SenseVoice", [("model", _p), ("language", _p), ("use_itn", _i)])
_Moonshine = _estructura("Moonshine", [("preprocessor", _p), ("encoder", _p), ("uncached_decoder", _p),
                                       ("cached_decoder", _p), ("merged_decoder", _p)])
_FireRed = _estructura("FireRedAsr", [("encoder", _p), ("decoder", _p)])
_Canary = _estructura("Canary", [("encoder", _p), ("decoder", _p), ("src_lang", _p), ("tgt_lang", _p), ("use_pnc", _i)])
_FunAsrNano = _estructura("FunASRNano", [("encoder_adaptor", _p), ("llm", _p), ("embedding", _p), ("tokenizer", _p),
                                         ("system_prompt", _p), ("user_prompt", _p), ("max_new_tokens", _i),
                                         ("temperature", _f), ("top_p", _f), ("seed", _i), ("language", _p),
                                         ("itn", _i), ("hotwords", _p)])
_Qwen3 = _estructura("Qwen3ASR", [("conv_frontend", _p), ("encoder", _p), ("decoder", _p), ("tokenizer", _p),
                                  ("max_total_len", _i), ("max_new_tokens", _i), ("temperature", _f), ("top_p", _f),
                                  ("seed", _i), ("hotwords", _p)])
_Cohere = _estructura("CohereTranscribe", [("encoder", _p), ("decoder", _p), ("language", _p), ("use_punct", _i),
                                           ("use_itn", _i)])
_Modelo = _estructura("OfflineModelConfig", [
    ("transducer", _Transductor), ("paraformer", _Uno), ("nemo_ctc", _Uno), ("whisper", _Whisper), ("tdnn", _Uno),
    ("tokens", _p), ("num_threads", _i), ("debug", _i), ("provider", _p), ("model_type", _p), ("modeling_unit", _p),
    ("bpe_vocab", _p), ("telespeech_ctc", _p), ("sense_voice", _SenseVoice), ("moonshine", _Moonshine),
    ("fire_red_asr", _FireRed), ("dolphin", _Uno), ("zipformer_ctc", _Uno), ("canary", _Canary), ("wenet_ctc", _Uno),
    ("omnilingual", _Uno), ("medasr", _Uno), ("funasr_nano", _FunAsrNano), ("fire_red_asr_ctc", _Uno),
    ("qwen3_asr", _Qwen3), ("cohere_transcribe", _Cohere)])
_LM = _estructura("OfflineLMConfig", [("model", _p), ("scale", _f)])
_Homofonos = _estructura("HomophoneReplacerConfig", [("dict_dir", _p), ("lexicon", _p), ("rule_fsts", _p)])
_Config = _estructura("OfflineRecognizerConfig", [
    ("feat_config", _Rasgos), ("model_config", _Modelo), ("lm_config", _LM), ("decoding_method", _p),
    ("max_active_paths", _i), ("hotwords_file", _p), ("hotwords_score", _f), ("rule_fsts", _p), ("rule_fars", _p),
    ("blank_penalty", _f), ("hr", _Homofonos)])
# lo medido con el compilador (offsetof/sizeof) sobre c-api.h 1.13.8, igual en x86-64 y arm64 (25/11): si ctypes no
# da lo mismo, no se llama a nada (prueba_dictado_local.py mira cada una)
TAMANO_CONFIG = 608
POSICIONES = {"model_config": 8, "model_config.tokens": 104, "model_config.num_threads": 112,
              "model_config.provider": 120, "model_config.canary": 256, "model_config.canary.use_pnc": 288,
              "lm_config": 512, "decoding_method": 528, "blank_penalty": 576, "hr": 584}


class Canary:
    """El modelo cargado una vez. oir(audio) → texto. Un uso a la vez (lo cuida el servicio)."""

    def __init__(self, carpeta, libreria=None, hilos=HILOS, comprobar=True):
        carpeta = pathlib.Path(carpeta)
        libreria = pathlib.Path(libreria or carpeta / "lib" / "libsherpa-onnx-c-api.so")
        if comprobar:   # las librerías son código: su huella, siempre (32 MB, ~0,1 s); el modelo se miró al ponerlo
            for n in ("lib/libsherpa-onnx-c-api.so", "lib/libonnxruntime.so"):
                if huella(carpeta / n) != ARCHIVOS[n][1]:
                    raise OSError(f"{n} no es la que debe")
        if ctypes.sizeof(_Config) != TAMANO_CONFIG:
            raise OSError("las estructuras de sherpa-onnx no cuadran")
        lib = ctypes.CDLL(str(libreria))
        lib.SherpaOnnxCreateOfflineRecognizer.restype = ctypes.c_void_p
        lib.SherpaOnnxCreateOfflineRecognizer.argtypes = [ctypes.POINTER(_Config)]
        lib.SherpaOnnxDestroyOfflineRecognizer.argtypes = [ctypes.c_void_p]
        lib.SherpaOnnxCreateOfflineStream.restype = ctypes.c_void_p
        lib.SherpaOnnxCreateOfflineStream.argtypes = [ctypes.c_void_p]
        lib.SherpaOnnxDestroyOfflineStream.argtypes = [ctypes.c_void_p]
        lib.SherpaOnnxAcceptWaveformOffline.argtypes = [ctypes.c_void_p, _i, ctypes.POINTER(_f), _i]
        lib.SherpaOnnxDecodeOfflineStream.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        lib.SherpaOnnxGetOfflineStreamResult.restype = ctypes.c_void_p
        lib.SherpaOnnxGetOfflineStreamResult.argtypes = [ctypes.c_void_p]
        lib.SherpaOnnxDestroyOfflineRecognizerResult.argtypes = [ctypes.c_void_p]
        self.lib = lib
        m = carpeta / "canary"
        self._textos = [str(x).encode() for x in (m / "encoder.int8.onnx", m / "decoder.int8.onnx", m / "tokens.txt")]
        c = _Config()
        c.feat_config.sample_rate, c.feat_config.feature_dim = TASA, 80
        c.model_config.canary.encoder, c.model_config.canary.decoder, c.model_config.tokens = self._textos
        # JC 15/12: en el idioma del sistema. Canary también traduce: con «es» fijo, «hello» salía «hola»
        c.model_config.canary.src_lang = c.model_config.canary.tgt_lang = idioma_dictado().encode()
        c.model_config.canary.use_pnc = 1           # con tildes, mayúsculas y puntos
        c.model_config.num_threads = max(1, int(hilos))
        c.model_config.provider = b"cpu"
        c.decoding_method = b"greedy_search"
        self._config = c
        self.reconocedor = lib.SherpaOnnxCreateOfflineRecognizer(ctypes.byref(c))
        if not self.reconocedor:
            raise OSError("sherpa-onnx no pudo cargar Canary")

    def oir(self, muestras, tasa=TASA):
        """muestras: (puntero a float, cuántas) de muestras_de(). Devuelve el texto (puede ser «»)."""
        puntero, n = muestras
        flujo = self.lib.SherpaOnnxCreateOfflineStream(self.reconocedor)
        if not flujo:
            raise OSError("sin flujo")
        try:
            self.lib.SherpaOnnxAcceptWaveformOffline(flujo, tasa, puntero, n)
            self.lib.SherpaOnnxDecodeOfflineStream(self.reconocedor, flujo)
            r = self.lib.SherpaOnnxGetOfflineStreamResult(flujo)
            if not r:
                return ""
            try:
                texto = ctypes.cast(r, ctypes.POINTER(ctypes.c_char_p))[0] or b""   # el primer campo: text
            finally:
                self.lib.SherpaOnnxDestroyOfflineRecognizerResult(r)
        finally:
            self.lib.SherpaOnnxDestroyOfflineStream(flujo)
        return " ".join(texto.decode("utf-8", "replace").split())

    def cerrar(self):
        if self.reconocedor:
            self.lib.SherpaOnnxDestroyOfflineRecognizer(self.reconocedor)
            self.reconocedor = None


def muestras_de(wav):
    """WAV de 16 bits (el del oído: 16 kHz, mono) → (puntero a float en −1…1, cuántas). Sin numpy también."""
    inicio = wav.find(b"data")
    if not wav.startswith(b"RIFF") or inicio < 0:
        raise ValueError("no es un WAV")
    datos = wav[inicio + 8:]
    datos = datos[:len(datos) // 2 * 2]
    n = len(datos) // 2
    try:
        import numpy as np
        x = np.frombuffer(datos, dtype="<i2").astype(np.float32) / 32768.0
        return x.ctypes.data_as(ctypes.POINTER(_f)), n, x   # x: que no se suelte mientras se usa
    except ImportError:
        valores = struct.unpack(f"<{n}h", datos)
        arreglo = (_f * n)(*(v / 32768.0 for v in valores))
        return ctypes.cast(arreglo, ctypes.POINTER(_f)), n, arreglo


# ------------------------------------------------------------------ el servicio de la sesión
class Servicio:
    def __init__(self, carpeta=None, motor=None, fabrica=Canary):
        self.carpeta, self.motor, self.fabrica = carpeta, motor, fabrica
        self.candado = threading.Lock()   # cargar y oír, uno a la vez
        self.ultimo = time.monotonic()
        self.ocupado = 0

    def cargar(self):
        with self.candado:
            if self.motor is None:
                carpeta = self.carpeta or buscar()
                if carpeta is None:
                    raise OSError("sin modelo")
                t0 = time.monotonic()
                self.motor = self.fabrica(carpeta)
                registro.info("Canary cargado en %.1f s", time.monotonic() - t0)
        return self.motor

    def _cargar_callado(self):
        try:
            self.cargar()
        except Exception as e:   # noqa: BLE001 — el oído lo verá al pedir; aquí solo se apunta
            registro.warning("no pude cargar el dictado sin internet: %s", e)

    def oir(self, wav):
        motor = self.cargar()
        puntero, n, _guardar = muestras_de(wav)
        with self.candado:
            return motor.oir((puntero, n))

    def soltar(self):
        with self.candado:
            if self.motor is not None and hasattr(self.motor, "cerrar"):
                self.motor.cerrar()
            self.motor = None

    async def atender(self, lector, escritor):
        self.ocupado += 1
        respuesta = {"ok": False, "error": "pedido"}
        try:
            linea = await asyncio.wait_for(lector.readline(), 10)
            msg = json.loads(linea or b"{}")
            tipo = msg.get("tipo") if isinstance(msg, dict) else None
            if tipo == "preparar":   # al empezar a grabar: carga mientras la persona habla
                asyncio.get_running_loop().run_in_executor(None, self._cargar_callado)
                respuesta = {"ok": True, "cargado": self.motor is not None}
            elif tipo == "estado":
                respuesta = {"ok": True, "cargado": self.motor is not None, "modelo": "canary-180m-flash"}
            elif tipo == "oir":
                n = msg.get("bytes")
                if isinstance(n, bool) or not isinstance(n, int) or not 44 < n <= MAX_BYTES:
                    respuesta = {"ok": False, "error": "tamaño"}
                else:
                    wav = await asyncio.wait_for(lector.readexactly(n), 10)
                    t0 = time.monotonic()
                    texto = await asyncio.to_thread(self.oir, wav)
                    del wav
                    # sin el texto: solo cuánto tardó (para medir en el Asus)
                    registro.info("frase de %.1f s en %.2f s", (n - 44) / (TASA * 2), time.monotonic() - t0)
                    respuesta = {"ok": True, "texto": texto, "segundos": round(time.monotonic() - t0, 2)}
        except Exception as e:   # noqa: BLE001 — cualquier fallo, dicho; el oído pasa a la nube
            respuesta = {"ok": False, "error": type(e).__name__}
        finally:
            try:
                escritor.write((json.dumps(respuesta, ensure_ascii=False) + "\n").encode())
                await escritor.drain()
                escritor.close()
            except (OSError, RuntimeError):
                pass
            self.ocupado -= 1
            self.ultimo = time.monotonic()

    async def vivir(self, sock, dormir=DORMIR, de_systemd=False):
        # Asus 30/11: el archivo de la puerta es de systemd. Python (3.13+) lo borraba al cerrarse el servidor (al
        # dormirse): systemd seguía escuchando, pero sin archivo nadie podía llamar y el primer pedido tras dormir no
        # llegaba. Con el socket de systemd, no se borra (como el núcleo)
        extra = {"cleanup_socket": False} if de_systemd and sys.version_info >= (3, 13) else {}
        servidor = await asyncio.start_unix_server(self.atender, sock=sock, limit=1 << 16, **extra)
        async with servidor:
            while True:
                await asyncio.sleep(min(15.0, dormir))
                if self.ocupado or time.monotonic() - self.ultimo < dormir:
                    continue
                if de_systemd:   # se va: systemd vuelve a arrancarlo con el siguiente pedido
                    registro.info("sin pedidos: me duermo")
                    return
                if self.motor is not None:
                    self.soltar()


def socket_de_systemd():
    """El socket que abrió systemd (markai-dictado-local.socket), o None."""
    if os.environ.get("LISTEN_PID") == str(os.getpid()) and os.environ.get("LISTEN_FDS") == "1":
        s = socket.socket(fileno=3)
        s.setblocking(False)
        return s
    return None


def servir():
    sock, de_systemd = socket_de_systemd(), True
    if sock is None:   # a mano (pruebas): su propio socket
        de_systemd = False
        ruta = ruta_socket()
        ruta.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        ruta.unlink(missing_ok=True)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(ruta))
        os.chmod(ruta, 0o600)
        sock.listen(8)
        sock.setblocking(False)
    asyncio.run(Servicio().vivir(sock, de_systemd=de_systemd))


# ------------------------------------------------------------------ lo que usa el oído
def _pedir(msg, datos=b"", limite=5.0, ruta=None):
    final = time.monotonic() + limite
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(limite)
        s.connect(str(ruta or ruta_socket()))
        s.sendall((json.dumps(msg) + "\n").encode() + datos)
        recibido = b""
        while not recibido.endswith(b"\n"):
            s.settimeout(max(0.05, final - time.monotonic()))
            trozo = s.recv(65536)
            if not trozo:
                break
            recibido += trozo
            if len(recibido) > 1 << 16:
                raise ValueError("respuesta demasiado larga")
    respuesta = json.loads(recibido or b"null")
    if not isinstance(respuesta, dict):
        raise ValueError("respuesta rara")
    return respuesta


def preparar(ruta=None):
    """Que vaya cargando el modelo (al pulsar el micro). No espera ni falla: True si el servicio contestó."""
    try:
        return bool(_pedir({"tipo": "preparar"}, limite=1.0, ruta=ruta).get("ok"))
    except (OSError, ValueError):
        return False


def oir(wav, limite=TOPE, ruta=None):
    """El texto de esta frase (WAV de 16 kHz y 16 bits). OSError si el servicio no está o falla; ValueError si
    contesta algo raro."""
    r = _pedir({"tipo": "oir", "bytes": len(wav)}, wav, limite=limite, ruta=ruta)
    if not r.get("ok") or not isinstance(r.get("texto"), str):
        raise OSError(f"el dictado del equipo falló: {r.get('error')}")
    return r["texto"]


# ------------------------------------------------------------------ bajarlo (tras una actualización por USB)
LIMITE_BPS = 1_500_000   # sin comerse la conexión de la casa: 180 MB en ~2 min con buena red


def conexion_medida():
    """¿Datos del celular (compartir internet) o una red marcada «medida»? NetworkManager: 1 = sí, 3 = parece que sí.
    Ahí no se baja nada sin preguntar (nada que cueste a escondidas)."""
    try:
        r = subprocess.run(["busctl", "get-property", "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
                            "org.freedesktop.NetworkManager", "Metered"], capture_output=True, text=True, timeout=5)
        return r.stdout.split()[-1:] in (["1"], ["3"])
    except (OSError, subprocess.SubprocessError):
        return False


def descargar(url, parcial, tamano, intentos=6, limite_bps=LIMITE_BPS, abrir=urllib.request.urlopen):
    """Baja url a `parcial`, siguiendo donde se quedó si se corta. True si llegó entera (del tamaño justo)."""
    fallos = 0
    while True:
        hecho = parcial.stat().st_size if parcial.exists() else 0
        if hecho >= tamano:
            if hecho > tamano:
                parcial.unlink()
            return hecho == tamano
        antes = hecho
        try:
            pedido = urllib.request.Request(url, headers={"Range": f"bytes={hecho}-", "User-Agent": "markai"})
            with abrir(pedido, timeout=60) as r, open(parcial, "ab" if r.status == 206 else "wb") as f:
                desde = hecho if r.status == 206 else 0   # sin 206 el servidor manda todo desde el principio
                inicio, leido = time.monotonic(), 0
                while desde + leido <= tamano:
                    trozo = r.read(1 << 18)
                    if not trozo:
                        break
                    f.write(trozo)
                    leido += len(trozo)
                    if limite_bps:   # despacio a propósito: que el resto de la casa siga navegando
                        adelanto = leido / limite_bps - (time.monotonic() - inicio)
                        if adelanto > 0:
                            time.sleep(adelanto)
        except urllib.error.HTTPError as e:
            if e.code == 416:
                continue
            registro.warning("corte en la descarga (%s)", e.code)
        except OSError as e:
            registro.warning("corte en la descarga (%s)", type(e).__name__)
        ahora = parcial.stat().st_size if parcial.exists() else 0
        fallos = 0 if ahora > antes else fallos + 1
        if fallos >= intentos:
            return False
        if fallos:
            time.sleep(min(60.0, 5.0 * 2 ** (fallos - 1)))


def sacar(tar_ruta, quiero, destino, archivos=None):
    """Saca del .tar.bz2 solo los archivos de `quiero` ({miembro: ruta relativa}), con su huella comprobada. Nunca
    escribe fuera de `destino` (las rutas de destino son las nuestras, no las del archivo)."""
    puestos = set()
    with tarfile.open(tar_ruta, "r|bz2") as tar:
        for m in tar:
            if m.name not in quiero or not m.isfile():
                continue
            rel = quiero[m.name]
            final = destino / rel
            final.parent.mkdir(parents=True, exist_ok=True)
            h = hashlib.sha256()
            with tar.extractfile(m) as origen, open(final, "wb") as f:
                for trozo in iter(lambda: origen.read(1 << 20), b""):
                    h.update(trozo)
                    f.write(trozo)
            tamano, esperada = (archivos or ARCHIVOS)[rel]
            if final.stat().st_size != tamano or h.hexdigest() != esperada:
                raise ValueError(f"{rel} no es el que debe")
            final.chmod(0o644)
            puestos.add(rel)
    if puestos != set(quiero.values()):
        raise ValueError(f"faltan en el archivo: {sorted(set(quiero.values()) - puestos)}")


def traer(fuentes, nombre, abrir=urllib.request.urlopen, limite_bps=LIMITE_BPS, piezas=None):
    """El .tar.bz2 de esa pieza en `fuentes`, bajado si hace falta y con su huella. Devuelve su ruta; ValueError si
    la huella no es la buena (se borra: la próxima vez, de cero) y OSError si no se pudo bajar."""
    url, tamano, sha, _ = (piezas or PIEZAS)[nombre]
    final = pathlib.Path(fuentes) / url.rsplit("/", 1)[1]
    if final.exists() and (final.stat().st_size != tamano or huella(final) != sha):
        final.unlink()
    if not final.exists():
        parcial = final.with_name(final.name + ".parcial")
        if not descargar(url, parcial, tamano, abrir=abrir, limite_bps=limite_bps):
            raise OSError(f"no pude bajar {nombre}")
        if huella(parcial) != sha:
            parcial.unlink(missing_ok=True)
            raise ValueError(f"{nombre} no tiene la huella que debe: lo borré")
        os.replace(parcial, final)
    return final


def poner(fuentes, destino, abrir=urllib.request.urlopen, limite_bps=LIMITE_BPS, piezas=None, archivos=None):
    """Deja en `destino` los 5 archivos (lib/ y canary/), sacados de las dos piezas con su huella comprobada. Lo usan
    la fábrica de la ISO (fabricar) y la bajada tras una actualización (bajar); la voz sin internet, con sus tablas."""
    destino = pathlib.Path(destino)
    piezas = piezas or PIEZAS
    for nombre in piezas:
        sacar(traer(fuentes, nombre, abrir, limite_bps, piezas), piezas[nombre][3], destino, archivos)
    for d in [destino, *(p for p in destino.rglob("*") if p.is_dir())]:
        d.chmod(0o755)
    if comprobar(destino, archivos):
        raise ValueError(f"no cuadran: {comprobar(destino, archivos)}")


def comprobar(carpeta, archivos=None):
    """Los archivos que faltan o no tienen su huella (lista vacía: está bien)."""
    malos = []
    for n, (tamano, sha) in (archivos or ARCHIVOS).items():
        f = pathlib.Path(carpeta) / n
        if not f.is_file() or f.stat().st_size != tamano or huella(f) != sha:
            malos.append(n)
    return malos


def bajar(base=BAJADO, abrir=urllib.request.urlopen, maquina=None, medida=conexion_medida):
    """Lo baja una vez a base/v1 (sin privilegios; luego «pasar», de root, lo pone en /usr/lib). 0 si ya está, quedó
    bajado o no toca en este equipo; 1 si falló (el temporizador vuelve a probar más tarde). Mientras no esté, el
    dictado sigue como antes (con la nube)."""
    if (maquina or platform.machine()) not in ("x86_64", "AMD64"):
        print("Este equipo no es x86-64: el dictado sin internet aún no viene para él.")
        return 0
    if hay_modelo():
        print("El dictado sin internet ya está.")
        return 0
    if medida():
        print("Conexión medida (datos del celular): no bajo nada; lo intento con otra red.")
        return 0
    base = pathlib.Path(base)
    base.mkdir(parents=True, exist_ok=True)
    final = base / "v1"
    if final.is_dir() and not comprobar(final):
        print("El dictado sin internet ya está bajado: falta pasarlo al sistema.")
        return 0
    if shutil.disk_usage(base).free < 1_000_000_000:
        print("Queda menos de 1 GB libre: no lo bajo.")
        return 1
    preparando = base / ".preparando"
    shutil.rmtree(preparando, ignore_errors=True)
    try:
        poner(base, preparando, abrir=abrir)
        shutil.rmtree(final, ignore_errors=True)
        os.replace(preparando, final)
        for nombre, (url, *_resto) in PIEZAS.items():   # los .tar.bz2 ya sacados no se quedan ocupando sitio
            (base / url.rsplit("/", 1)[1]).unlink(missing_ok=True)
        print(f"Dictado sin internet bajado en {final}.")
        return 0
    except (OSError, ValueError, tarfile.TarError) as e:
        print(f"No pude ponerlo ({e}). Lo intento más tarde.")
        shutil.rmtree(preparando, ignore_errors=True)
        return 1


# ------------------------------------------------------------------ pasarlo al sistema (root) y limpiar
def _copiar_comprobando(origen, destino, tamano, esperada):
    """Copia origen → destino (nuevo, 0644) mirando la huella de los MISMOS bytes que escribe: aunque quien bajó cambie
    el origen a la vez (o ponga un enlace, una tubería…), lo que queda solo vale si es lo de la huella fija."""
    fd = os.open(origen, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"{origen} no es un archivo normal")
        h, total = hashlib.sha256(), 0
        sal = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "rb", closefd=False) as f, os.fdopen(sal, "wb") as g:
            os.fchmod(sal, 0o644)   # sin depender de la umask
            while total <= tamano:
                trozo = f.read(min(1 << 20, tamano + 1 - total))
                if not trozo:
                    break
                h.update(trozo)
                g.write(trozo)
                total += len(trozo)
            g.flush()
            os.fsync(g.fileno())
    finally:
        os.close(fd)
    if total != tamano or h.hexdigest() != esperada:
        raise ValueError(f"{origen} no es el que debe")


def pasar(origen=None, destino=DE_LA_ISO, archivos=None, que="el dictado sin internet"):
    """Root (ExecStartPost=+ de markai-dictado-bajar): lo bajado (origen, del usuario sin privilegios) pasa a destino,
    de root: 0755 las carpetas y 0644 los archivos, como lo deja la ISO. Todas las huellas (sha256, también las de los
    .onnx) se miran sobre lo que se copia; si una no cuadra no queda nada a medias. Con destino ya bueno no hace nada.
    0 si quedó (o no había nada que pasar); 1 si algo no cuadró. `archivos` y `que`: la voz sin internet (voz_local)."""
    origen = pathlib.Path(origen or BAJADO / "v1")
    destino = pathlib.Path(destino)
    archivos = archivos or ARCHIVOS
    if completa(destino, archivos) and not comprobar(destino, archivos):
        return 0
    if not origen.is_dir():
        print("No hay nada bajado que pasar al sistema.")
        return 0
    nuevo, viejo = destino.with_name(f".{destino.name}.nuevo"), destino.with_name(f".{destino.name}.viejo")
    for x in (nuevo, viejo):
        shutil.rmtree(x, ignore_errors=True)
    try:
        destino.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        nuevo.mkdir(mode=0o700)
        for rel, (tamano, sha) in archivos.items():
            (nuevo / rel).parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            _copiar_comprobando(origen / rel, nuevo / rel, tamano, sha)
        for d in [nuevo, *(p for p in nuevo.rglob("*") if p.is_dir())]:
            d.chmod(0o755)
        if destino.exists():   # uno a medias (de otra vez): fuera, sin quedarse nunca con dos mezclados
            os.replace(destino, viejo)
        os.replace(nuevo, destino)
        shutil.rmtree(viejo, ignore_errors=True)
    except (OSError, ValueError) as e:
        shutil.rmtree(nuevo, ignore_errors=True)
        print(f"No pude pasar {que} al sistema ({e}). Lo bajo otra vez más tarde.")
        return 1
    print(f"Listo {que} en {destino}.")
    return 0


def limpiar(base=BAJADO):
    """Sin privilegios, tras «pasar»: lo bajado ya no hace falta (239 MB). Si no se pasó, se queda (y si no cuadra,
    también fuera: la próxima vez, de cero)."""
    final = pathlib.Path(base) / "v1"
    if hay_modelo() or (final.is_dir() and comprobar(final)):
        shutil.rmtree(final, ignore_errors=True)
        (pathlib.Path(base) / "listo").unlink(missing_ok=True)   # el de antes del 25/11
    return 0


# ------------------------------------------------------------------ a mano
def _probar(wav=None):
    carpeta = buscar()
    if carpeta is None:
        sys.exit("No está el dictado sin internet.")
    t0 = time.monotonic()
    motor = Canary(carpeta)
    carga = time.monotonic() - t0
    wav = wav or (b"RIFF" + struct.pack("<I", 36 + TASA * 2) + b"WAVEfmt " +
                  struct.pack("<IHHIIHH", 16, 1, 1, TASA, TASA * 2, 2, 16) + b"data" + struct.pack("<I", TASA * 2) +
                  bytes(TASA * 2))
    puntero, n, _g = muestras_de(wav)
    t0 = time.monotonic()
    texto = motor.oir((puntero, n))
    print(f"carga {carga:.1f} s · frase {time.monotonic() - t0:.2f} s · «{texto}»")
    motor.cerrar()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    orden = sys.argv[1:] or ["?"]
    if orden[0] == "servir":
        servir()
    elif orden[0] == "bajar":
        sys.exit(bajar())
    elif orden[0] == "pasar":   # root, solo desde markai-dictado-bajar (ExecStartPost=+)
        sys.exit(pasar())
    elif orden[0] == "limpiar":
        sys.exit(limpiar())
    elif orden[0] == "fabricar" and len(orden) == 3:   # la ISO: fabricar /srv/markai-fuentes CARPETA
        poner(orden[1], orden[2], limite_bps=0)
    elif orden[0] == "comprobar" and len(orden) == 2:   # la ISO: las huellas de lo que quedó dentro
        malos = comprobar(orden[1])
        sys.exit(f"El dictado sin internet no cuadra: {', '.join(malos)}" if malos else 0)
    elif orden[0] == "--probar":
        _probar()
    elif orden[0] == "--archivo" and len(orden) == 2:
        _probar(pathlib.Path(orden[1]).read_bytes())
    else:
        sys.exit(__doc__)
