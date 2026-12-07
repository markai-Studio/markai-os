#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""corpus.py · fabrica el corpus de prueba del oído con las voces instaladas (sin micrófono, sin personas).

OJO: son voces SINTÉTICAS. Sirven para comparar versiones y vigilar que nada se rompe; no dicen cómo irá con voces
reales (eso pide grabar personas con su permiso: research_notes/Markai v3 esquema/voz.md §6).
Salida: <carpeta>/*.wav (16 kHz mono, 1 s de silencio delante, ruido suave a −50 dBFS) + indice.json con
{archivo, texto, clase (si|no), espera (palabra que debe llegar), voz, velocidad, voz_inicio, voz_fin, nombre_fin}.
Uso: corpus.py <carpeta>
"""
import json
import pathlib
import sys

import voz as V  # pone en el camino el numpy de la carga de Markai

np = V.np

POSITIVAS = [("Markai, abre la calculadora.", "calculadora"), ("Markai, ¿qué hora es?", "hora"),
             ("Markai, para.", "para")]
NEGATIVAS = ["Marca.", "Me gusta esa marca de café.", "Vamos al mercado a por pan.", "Marcos, abre la puerta.",
             "Me caí en el mar.", "Hoy hace muy buen tiempo, vamos a dar un paseo.",
             "Para qué quieres saber eso, ya te lo contaré mañana.", "Mark, ¿qué hora es?", "El mar Caribe.",
             "Más cae la lluvia."]
VELOCIDADES = [0.85, 1.0, 1.2]


def a16k(x, frec):
    return V.sonido.remuestrear(x, frec, 16000)


def voces():
    kokoro = V.Kokoro(hilos=2)
    for nombre in ("ef_dora", "em_alex", "em_santa"):
        kokoro.voz = nombre
        yield f"kokoro-{nombre}", kokoro
    try:
        sup = V.Supertonic(hilos=2)
    except Exception as e:  # noqa: BLE001
        print("sin Supertonic:", e)
        return
    for nombre in ("F1", "M1", "F3", "M3"):
        sup.estilo = sup.tts.get_voice_style(nombre)
        yield f"supertonic-{nombre}", sup


def recortar(x, umbral=0.01):
    voz = np.flatnonzero(np.abs(x) > umbral)
    return x[voz[0]:voz[-1] + 1] if len(voz) else x


def main():
    carpeta = pathlib.Path(sys.argv[1])
    carpeta.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    indice = []
    for nombre_voz, motor in voces():
        base = 1.05 if "supertonic" in nombre_voz else 1.0
        for vel in VELOCIDADES:
            motor.velocidad = base * vel
            solo_nombre = recortar(a16k(V.sonido.normalizar(motor.sintetizar("Markai."), motor.frecuencia),
                                        motor.frecuencia))
            frases = [(t, "si", e) for t, e in POSITIVAS] + ([(t, "no", "") for t in NEGATIVAS] if vel == 1.0 else [])
            for n, (texto, clase, espera) in enumerate(frases):
                x = recortar(a16k(V.sonido.normalizar(motor.sintetizar(texto), motor.frecuencia), motor.frecuencia))
                audio = np.concatenate([np.zeros(16000, np.float32), x * 0.5])  # ~−22 LUFS: como un micro a 1 m
                audio = audio + rng.normal(0, 10 ** (-50 / 20), len(audio)).astype(np.float32)
                archivo = f"{clase}-{nombre_voz}-{vel}-{n}.wav"
                V.guardar_wav(carpeta / archivo, audio, 16000)
                indice.append({"archivo": archivo, "texto": texto, "clase": clase, "espera": espera, "voz": nombre_voz,
                               "velocidad": vel, "voz_inicio": 1.0, "voz_fin": 1.0 + len(x) / 16000,
                               "nombre_fin": 1.0 + len(solo_nombre) / 16000 if clase == "si" else None})
                print(archivo)
    (carpeta / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
