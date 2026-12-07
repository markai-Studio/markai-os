#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""bajar.py · el audio «de fondo» para entrenar y medir la palabra «Markai» (archive.org; nada de esto viaja en la ISO).

    python3 bajar.py ~/kws      →  ~/kws/libri/entreno, ~/kws/libri/prueba, ~/kws/musica-entreno, ~/kws/musica-prueba

Habla: audiolibros de LibriVox en español (dominio público), lectores distintos para entrenar y para medir.
Música para entrenar (solo para que aprenda qué NO es «Markai»; no se copia ni se publica): SOLO licencias libres sin
«no comercial» ni «sin derivados»: dominio público, CC0, CC BY o CC BY-SA. bajar.py mira la licencia de cada disco
en archive.org y se niega a bajar cualquier otra (JC/Mia 20/11: nada NC en lo que entrena el modelo que viaja).
Música para medir (no entrena; solo cuenta falsos): una cumbia CC BY-NC-SA y dos movimientos de Musopen.
Lo mismo que se usó el 20/11 para markai.npz (v4). Necesita ffmpeg.
"""
import json
import pathlib
import subprocess
import sys
import urllib.parse
import urllib.request

HABLA_ENTRENO = (1.5, ["relatosycuentos_1103_librivox", "spanishpoetry_002_librivox"])
HABLA_ENTRENO_MAS = (0.6, ["tiranobanderas_2510_librivox", "fabulasyverdades_2412_librivox",
                           "historiadeunpepe_2402_librivox", "historia_de_simbad_el_marino_2105_librivox",
                           "tormento_2204_librivox", "sombrerotrespicos_1405_librivox", "20000leguas_1602_librivox",
                           "pepitajimenez_2510_librivox", "enterradoenvida_1801_librivox",
                           "primerviajeglobo_1904_librivox", "orgulloyprejuiciovol1_2005_librivox"])
HABLA_PRUEBA = (1.0, ["spanishpoetry_001_librivox", "romanceshistoricosmexicanos_2409_librivox"])
# (disco de archive.org, cuántas canciones). Licencias comprobadas al bajar (ver LIBRES).
MUSICA_ENTRENO = [("Musopen-Libre", 13), ("MusopenChopinWaltzOp69no1", 1), ("hr096", 3), ("hr088", 2),
                  ("extrano01", 3), ("gt040Redsk-WhiteLotus", 2), ("gt082NoSmile-RapGanja", 2),
                  ("DjLeonLamont-FreeGrooves", 2), ("SPUTNIKRECORDS033", 2), ("haltura0001", 2),
                  ("gt462TheCirculatorySystem-JazzLoopsMalfunctioning", 2)]
LIBRES = ("publicdomain/zero", "publicdomain/mark", "licenses/by/", "licenses/by-sa/")
EN_PRUEBA = ("Op.55-2", "Op.55-3")   # de Musopen: solo para medir, nunca para entrenar
MUSICA_PRUEBA = [("mysg013", 1)]   # y los movimientos 2 y 3 de la Heroica de Musopen (ver abajo)


def segundos(v):
    t = 0.0
    for x in str(v or 0).split(":"):
        t = t * 60 + float(x)
    return t


def archivos(ident):
    with urllib.request.urlopen(f"https://archive.org/metadata/{ident}/files") as r:
        return json.load(r)["result"]


def a_wav(ident, nombre, destino):
    wav = destino / (ident + "__" + pathlib.Path(nombre).stem.replace("/", "_") + ".wav")
    if wav.exists():
        return wav
    mp3 = destino / "bajando.mp3"
    urllib.request.urlretrieve(f"https://archive.org/download/{ident}/{urllib.parse.quote(nombre)}", mp3)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(mp3), "-ac", "1", "-ar", "16000",
                    "-sample_fmt", "s16", str(wav)], check=True)
    mp3.unlink()
    print(wav.name, flush=True)
    return wav


def habla(destino, horas, idents):
    destino.mkdir(parents=True, exist_ok=True)
    for ident in idents:
        total = 0.0
        for f in [f for f in archivos(ident) if f["name"].endswith("_64kb.mp3")]:
            if total > horas * 3600:
                break
            a_wav(ident, f["name"], destino)
            total += segundos(f.get("length"))


def licencia(ident):
    with urllib.request.urlopen(f"https://archive.org/metadata/{ident}/metadata") as r:
        return str(json.load(r).get("result", {}).get("licenseurl", ""))


def musica(destino, lista, solo=None, libre=True):
    destino.mkdir(parents=True, exist_ok=True)
    for ident, n in lista:
        lic = licencia(ident)
        if libre and not any(x in lic for x in LIBRES):
            print(f"{ident}: licencia «{lic}» no libre: no se usa", flush=True)
            continue
        print(f"{ident}: {lic}", flush=True)
        mp3s = [f["name"] for f in archivos(ident) if f["name"].lower().endswith(".mp3")
                and not f["name"].endswith("_64kb.mp3")]
        mp3s = [m for m in mp3s if solo(m)] if solo else [m for m in mp3s if not any(x in m for x in EN_PRUEBA)]
        for nombre in mp3s[:n]:
            a_wav(ident, nombre, destino)


def main():
    base = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    habla(base / "libri" / "entreno", *HABLA_ENTRENO)
    habla(base / "libri" / "entreno", *HABLA_ENTRENO_MAS)
    habla(base / "libri" / "prueba", *HABLA_PRUEBA)
    musica(base / "musica-entreno", MUSICA_ENTRENO)
    musica(base / "musica-prueba", MUSICA_PRUEBA, libre=False)   # solo para medir
    musica(base / "musica-prueba", [("Musopen-Libre", 2)], solo=lambda m: any(x in m for x in EN_PRUEBA))
    return 0


if __name__ == "__main__":
    sys.exit(main())
