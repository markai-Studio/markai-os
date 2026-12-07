#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""generar.py · fabrica las voces sintéticas para entrenar y probar la palabra «Markai» (v3/sistema/palabra.py).

Reproducible (semilla fija). No va en la ISO: se usa en un equipo de desarrollo, con su propio entorno de Python:
    python3 -m venv ~/kws && ~/kws/bin/pip install numpy onnxruntime piper-tts torch
    ~/kws/bin/python generar.py --voces ~/kws/voces --salida ~/kws/datos
Baja solo las voces de Piper que falten (Hugging Face rhasspy/piper-voices, ~460 MB): las de español (es_MX, es_ES,
es_AR) y una inglesa con 904 personas (LibriTTS-R, CC BY 4.0) a la que se le dan los fonemas en español: así
«Markai» sale con cientos de voces distintas (el truco de openWakeWord). En un Mac, además, las voces de `say`.

Qué sale (16 kHz, mono, 16 bits) + indice.jsonl con {archivo, clase si|no, fin (muestra donde acaba «Markai»),
voz, grupo entreno|prueba}:
- «si»: «Markai» solo, con algo delante («oye Markai») o con el pedido detrás («Markai, abre YouTube»), con dos
  acentos (MÁR-kai y mar-KÁI), con y sin r fuerte, a distintas velocidades.
- «no»: frases del agente (es.json), frases reales de JC (pruebas del núcleo) y palabras que se le parecen
  («marca», «Marcos», «mercado», «me caí», «Maicao»…), con las MISMAS voces (si no, aprendería a reconocer voces).
Grupo «prueba»: voces que el entrenamiento nunca oye (100 personas de LibriTTS, la argentina y todas las de `say`).
"""
import argparse
import json
import pathlib
import random
import re
import subprocess
import sys
import tempfile
import urllib.request
import wave

import numpy as np

AQUI = pathlib.Path(__file__).resolve().parent
V3 = AQUI.parents[1]
HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
VOCES = {   # nombre → (ruta en HF, grupo)
    "en_US-libritts_r-medium": ("en/en_US/libritts_r/medium", None),   # por persona: ver grupo_libritts
    "es_MX-ald-medium": ("es/es_MX/ald/medium", "entreno"),
    "es_MX-claude-high": ("es/es_MX/claude/high", "entreno"),
    "es_ES-sharvard-medium": ("es/es_ES/sharvard/medium", "entreno"),
    "es_ES-davefx-medium": ("es/es_ES/davefx/medium", "entreno"),
    "es_AR-daniela-high": ("es/es_AR/daniela/high", "prueba"),
}
# «Markai» en fonemas (los de espeak-ng en español, que usan todas las voces de Piper)
MARKAI = ["mˈaɾkaɪ", "maɾkˈaɪ", "mˈaɾkai", "maɾkˈai", "mˈarkaɪ", "maɾkˈaj", "mˈaɾkaj", "maɾˈkaɪ"]
DELANTE = ["oye", "hola", "ey", "oiga", "a ver", "bueno", "oye, oye", "disculpa"]
PEDIDOS = ["abre YouTube", "¿qué hora es?", "pon música", "apaga el equipo", "sube el volumen", "abre el correo",
           "crea una nota", "busca el archivo de la factura", "conecta el wifi", "para", "ayúdame con esto",
           "¿cómo estás?", "abre la calculadora", "imprime el documento", "cierra todo", "llama a mi mamá"]
PARECIDAS = ["marca", "Marcos", "mercado", "me caí", "Maicao", "Macario", "marcar", "marqué el número", "Mar Caribe",
             "mar y cielo", "Marta", "caray", "Kai", "Mark", "Mariana", "mañana", "marcador", "Marcela", "Marco",
             "macabro", "mar calmado", "Marcial", "más caliente", "mar Caspio", "Marcalá", "Maicol", "Michael",
             "Malibú", "Mascota", "máquina", "mar abierto", "Marcos y Kai", "marca X", "Marquitos", "Manchay",
             "Marcos, ¿qué hora es?", "Mark, abre YouTube", "me caí del caballo", "la marca del carro", "mar, cae"]
GENERALES = ["Hoy hace muy buen tiempo, vamos a dar un paseo.", "¿Ya almorzaste? Hay arroz con pollo en la nevera.",
             "Mañana tengo cita médica a las ocho.", "El partido de Colombia empieza a las tres.",
             "Ponle cuidado a la olla que se quema.", "¿Dónde dejaste las llaves del carro?",
             "En las noticias dijeron que va a llover toda la semana.", "Pásame el control, que quiero ver la novela.",
             "Ese computador está muy lento, hay que limpiarlo.", "Llamé a la oficina pero nadie contestó.",
             "Compra pan y leche cuando salgas.", "La reunión se pasó para el jueves.",
             "Bienvenidos al noticiero de las siete.", "Y ahora, el pronóstico del clima para mañana.",
             "Gol, gol de Colombia, qué jugada.", "No me gusta esa marca de café.", "Vamos al mercado a por pan."]


def leer_wav(ruta):
    with wave.open(str(ruta)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32)
        frec, canales = w.getframerate(), w.getnchannels()
    if canales > 1:
        x = x.reshape(-1, canales).mean(axis=1)
    return remuestrear(x, frec, 16000)


def remuestrear(x, de, a):
    if de == a or not len(x):
        return x.astype(np.float32)
    n = int(round(len(x) * a / de))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def escribir(ruta, x):
    y = np.clip(np.round(x), -32768, 32767).astype("<i2")
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(y.tobytes())


def recortar(x, umbral_db=-40):
    """Quita el silencio de delante y de detrás (relativo al pico)."""
    if not len(x):
        return x
    k = 160
    n = len(x) // k
    e = np.sqrt(np.mean(x[:n * k].reshape(n, k) ** 2, axis=1) + 1e-9)
    hay = np.nonzero(20 * np.log10(e / (e.max() + 1e-9)) > umbral_db)[0]
    if not len(hay):
        return x[:0]
    return x[max(0, hay[0] - 2) * k:min(n, hay[-1] + 3) * k]


def bajar_voces(carpeta):
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre, (ruta, _) in VOCES.items():
        for ext in (".onnx", ".onnx.json"):
            destino = carpeta / (nombre + ext)
            if not destino.exists():
                print("bajando", destino.name, flush=True)
                urllib.request.urlretrieve(f"{HF}/{ruta}/{nombre}{ext}", destino)


class Piper:
    def __init__(self, ruta):
        from piper import PiperVoice
        self.voz = PiperVoice.load(str(ruta))
        self.frec = self.voz.config.sample_rate
        self.personas = self.voz.config.num_speakers

    def _agrupar(self, fon):
        """Letras de fonema → los fonemas de esta voz (las españolas tienen «aɪ» como uno solo)."""
        grupos = set(getattr(self.voz.config, "vowel_clusters", None) or ())
        salida = []
        for c in fon:
            if salida and (salida[-1], c) in grupos:
                salida[-1] += c
            else:
                salida.append(c)
        return salida

    def _cfg(self, persona, rnd):
        from piper import SynthesisConfig
        return SynthesisConfig(speaker_id=persona if self.personas > 1 else None,
                               length_scale=rnd.uniform(0.75, 1.35), noise_scale=rnd.uniform(0.4, 0.9),
                               noise_w_scale=rnd.uniform(0.5, 1.0))

    def _audio(self, fonemas, cfg):
        audio = np.asarray(self.voz.phoneme_ids_to_audio(self.voz.phonemes_to_ids(fonemas), cfg), np.float32)
        audio = audio.reshape(-1) * (32767 if np.abs(audio).max() <= 1.5 else 1)
        return remuestrear(audio, self.frec, 16000)

    def fonemas(self, fon, persona, rnd):
        return self._audio(self._agrupar(fon), self._cfg(persona, rnd))

    def texto(self, texto, persona, rnd):
        """Texto en español → fonemas de espeak-ng «es-419» (también la voz inglesa habla así en español)."""
        self.voz.config.espeak_voice = "es-419"
        cfg = self._cfg(persona, rnd)
        partes = [self._audio(f, cfg) for f in self.voz.phonemize(texto) if f]
        return np.concatenate(partes) if partes else np.zeros(0, np.float32)


def voces_say():
    try:
        salida = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
    except OSError:
        return []
    return [re.split(r"\s{2,}", l)[0].strip() for l in salida.splitlines() if re.search(r"\bes_(ES|MX)\b", l)]


def con_say(voz, texto, rnd):
    with tempfile.TemporaryDirectory() as d:
        ruta = pathlib.Path(d) / "a.wav"
        subprocess.run(["say", "-v", voz, "-r", str(rnd.randint(140, 230)), "--file-format=WAVE",
                        "--data-format=LEI16@16000", "-o", str(ruta), texto], check=True, capture_output=True)
        return leer_wav(ruta)


def textos_negativos():
    """Frases sin «Markai»: las del agente (es.json) y las reales de JC (pruebas del núcleo)."""
    def hojas(x):
        if isinstance(x, dict):
            for v in x.values():
                yield from hojas(v)
        elif isinstance(x, list):
            for v in x:
                yield from hojas(v)
        elif isinstance(x, str):
            yield x
    salida = set()
    for t in hojas(json.loads((V3 / "idiomas" / "es.json").read_text())):
        t = re.sub(r"\{[^}]*\}", "", t)
        if 10 <= len(t) <= 140 and "arkai" not in t.lower() and not re.search(r"[_\\/=<>|*#]", t):
            salida.add(t.strip())
    for nombre in ("prueba_frases_reales.py", "prueba_frases.py"):
        s = (V3 / "nucleo" / nombre).read_text()
        for m in re.findall(r"\"([^\"\n]{8,90})\"", s):
            if re.search("[a-záéíóúñ] [a-záéíóúñ]", m) and "arkai" not in m.lower() and not re.search(r"[_{}\\/=<>()]", m):
                salida.add(m.strip())
    return sorted(salida)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--voces", required=True, type=pathlib.Path)
    p.add_argument("--salida", required=True, type=pathlib.Path)
    p.add_argument("--por-persona", type=int, default=3, help="«Markai» por persona de LibriTTS")
    p.add_argument("--por-voz", type=int, default=80, help="«Markai» por voz española de Piper o de say")
    p.add_argument("--personas", type=int, default=0, help="como mucho tantas personas de LibriTTS (0: todas)")
    p.add_argument("--semilla", type=int, default=20)
    a = p.parse_args()
    rnd = random.Random(a.semilla)
    bajar_voces(a.voces)
    a.salida.mkdir(parents=True, exist_ok=True)
    negativos = textos_negativos()
    print(len(negativos), "frases negativas", flush=True)
    indice = open(a.salida / "indice.jsonl", "w")
    n = [0]

    def guardar(x, clase, fin, voz, grupo):
        if len(x) < 1600:
            return
        n[0] += 1
        nombre = f"{clase}-{n[0]:06d}.wav"
        escribir(a.salida / nombre, x)
        indice.write(json.dumps({"archivo": nombre, "clase": clase, "fin": int(fin), "voz": voz, "grupo": grupo},
                                ensure_ascii=False) + "\n")

    def pausa(rnd):
        return np.zeros(int(16000 * rnd.uniform(0.03, 0.35)), np.float32)

    def un_si(markai, decir, rnd, voz, grupo):
        """«Markai» con algo delante y/o detrás (con la misma voz)."""
        m = recortar(markai)
        if not len(m):
            return
        forma = rnd.random()
        antes = recortar(decir(rnd.choice(DELANTE))) if forma > 0.75 else np.zeros(0, np.float32)
        x = np.concatenate([antes, pausa(rnd) if len(antes) else antes, m])
        fin = len(x)
        if 0.35 < forma <= 0.9:
            x = np.concatenate([x, pausa(rnd), recortar(decir(rnd.choice(PEDIDOS)))])
        guardar(x, "si", fin, voz, grupo)

    def unos_no(decir, rnd, voz, grupo, cuantos):
        for _ in range(cuantos):
            t = rnd.choice(PARECIDAS) if rnd.random() < 0.4 else rnd.choice(negativos + GENERALES)
            guardar(recortar(decir(t)), "no", 0, voz, grupo)

    # 1 · LibriTTS-R: 904 personas, con fonemas en español. Las 100 últimas, solo para probar.
    lib = Piper(a.voces / "en_US-libritts_r-medium.onnx")
    todas = list(range(lib.personas))
    if a.personas:
        todas = todas[:a.personas // 2] + todas[-(a.personas - a.personas // 2):]
    for persona in todas:
        grupo = "prueba" if persona >= lib.personas - 100 else "entreno"
        voz = f"libritts-{persona}"
        decir = lambda t, persona=persona: lib.texto(t, persona, rnd)  # noqa: E731
        for _ in range(a.por_persona):
            un_si(lib.fonemas(rnd.choice(MARKAI), persona, rnd), decir, rnd, voz, grupo)
        unos_no(decir, rnd, voz, grupo, a.por_persona)
        if persona % 100 == 0:
            print("libritts", persona, n[0], flush=True)
    # 2 · voces españolas de Piper
    for nombre, (_, grupo) in VOCES.items():
        if nombre.startswith("en_"):
            continue
        v = Piper(a.voces / f"{nombre}.onnx")
        for persona in range(max(1, v.personas)):
            voz = f"{nombre}-{persona}"
            decir = lambda t, v=v, persona=persona: v.texto(t, persona, rnd)  # noqa: E731
            for _ in range(a.por_voz):
                un_si(v.fonemas(rnd.choice(MARKAI), persona, rnd), decir, rnd, voz, grupo)
            unos_no(decir, rnd, voz, grupo, a.por_voz)
            print(voz, n[0], flush=True)
    # 3 · las voces de `say` (Mac): otro motor de voz entero, solo para probar
    for voz in voces_say():
        decir = lambda t, voz=voz: con_say(voz, t, rnd)  # noqa: E731
        for _ in range(a.por_voz // 2):
            un_si(con_say(voz, rnd.choice(["Markai", "Markái", "Marcai", "Már kai", "Markay"]), rnd), decir, rnd,
                  f"say-{voz}", "prueba")
        unos_no(decir, rnd, f"say-{voz}", "prueba", a.por_voz // 2)
        print("say", voz, n[0], flush=True)
    indice.close()
    print("listo:", n[0], "audios en", a.salida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
