#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""hacer_grabadas.py · fabrica las frases fijas de la voz (suenan al momento, sin esperar al modelo).

Se hacen con la voz elegida (hoy Kokoro ef_dora, es-419) y salen ya normalizadas a −16 LUFS. Son provisionales:
cuando JC elija la voz definitiva se vuelven a fabricar con este mismo guion (en el instalador o al cambiar de voz).
El núcleo las pide por su nombre: {"tipo": "decir", "id": "d7", "texto": "Listo.", "grabada": "listo"}.
Uso: hacer_grabadas.py [carpeta]   (por defecto, v3/voz/grabadas)
"""
import json
import pathlib
import sys

import voz as V

FRASES = {
    "si": "¿Sí?",
    "listo": "Listo.",
    "un_momento": "Un momento.",
    "no_entendi": "No te he entendido.",
    "hecho": "Hecho.",
    "arrancando": "Dame un momento, estoy terminando de arrancar.",
}
# Rama idioma-en (14/12): las mismas frases fijas en inglés (van a grabadas/en/, ver voz.GRABADAS).
FRASES_EN = {
    "si": "Yes?",
    "listo": "Done.",
    "un_momento": "One moment.",
    "no_entendi": "Sorry, I didn't catch that.",
    "hecho": "Done.",
    "arrancando": "Give me a moment, I'm still starting up.",
}
if V.IDIOMA == "en":
    FRASES = FRASES_EN


def frases_del_catalogo():
    """Las frases fijas que dice el agente (es.json, sin datos variables), para la voz pregrabada (JC 11/11: «incluir
    voz, al menos pregrabada»). Nombre de archivo estable: f + 10 cifras de la huella del texto."""
    import hashlib
    import re
    raiz = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(raiz / "nucleo"))
    from voz_grabada import FIN_FRASE, normal   # el mismo corte y la misma forma que usa el núcleo al hablar
    datos = json.loads((raiz / "idiomas" / f"{V.IDIOMA}.json").read_text())
    textos = [v for v in datos.get("frases", {}).values() if isinstance(v, str)]
    textos += [v for v in datos.values() if isinstance(v, str)]
    textos += [v for v in datos.get("respuestas", {}).values() if isinstance(v, str)]   # «hola», «gracias»…
    salida = {}
    for texto in textos:
        for f in FIN_FRASE.split(texto):
            f = f.strip()
            if (not f or "{" in f or len(f) > 140 or re.search(r"[<|·✓✗]|\d|Ctrl|archivo como|suelta|Esc ", f)
                    or len(f.split()) < 2 and not f.endswith(("?", ".", "!"))):
                continue
            salida["f" + hashlib.sha1(normal(f).encode()).hexdigest()[:10]] = f
    return salida


def tin(frecuencia):
    """El «tin» de «te he oído»: dos notas suaves que se apagan (como en la v2), 0,22 s."""
    t = V.np.arange(int(frecuencia * 0.22)) / frecuencia
    onda = (V.np.sin(2 * V.np.pi * 880 * t) + 0.6 * V.np.sin(2 * V.np.pi * 1320 * t)) * V.np.exp(-t * 18)
    return V.sonido.limitar(onda / V.np.abs(onda).max() * 0.35)


def main():
    carpeta = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else V.GRABADAS)
    carpeta.mkdir(parents=True, exist_ok=True)
    motor = V.cargar_motor()
    motor.sintetizar("Hola.")
    todas = {**FRASES, **frases_del_catalogo()}
    (carpeta / "indice.json").write_text(json.dumps({**todas, "tin": ""}, ensure_ascii=False, indent=1))
    for nombre, texto in todas.items():
        if (carpeta / f"{nombre}.wav").exists() and nombre not in FRASES:
            continue   # ya grabada (el nombre sale del texto: si el texto cambia, cambia el nombre)
        x = V.sonido.normalizar(motor.sintetizar(texto), motor.frecuencia)
        V.guardar_wav(carpeta / f"{nombre}.wav", x, motor.frecuencia)
        print(f"{nombre}.wav · {len(x) / motor.frecuencia:.2f} s · {V.sonido.sonoridad(x, motor.frecuencia):.1f} LUFS")
    V.guardar_wav(carpeta / "tin.wav", tin(motor.frecuencia), motor.frecuencia)
    (carpeta / "indice.json").write_text(json.dumps({**todas, "tin": ""}, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
