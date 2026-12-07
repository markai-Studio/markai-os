#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""medir.py · aciertos, falsos despertares y CPU de la palabra «Markai», por el mismo camino que en el equipo
(palabra.Palabra, en directo, con la puerta de volumen).

    ~/kws/bin/python medir.py --datos ~/kws/datos --habla ~/kws/libri/prueba --musica ~/kws/musica-prueba \
        [--modelo ../modelos/markai.npz] [--umbrales 0.3,0.5,0.7,0.9]

Solo voces y audio que el entrenamiento no oyó (grupo «prueba», otros audiolibros, otra música, la otra mitad de las
frases grabadas de Markai). Aciertos: «Markai» oído entre 0,3 s antes y 1,2 s después de acabar la palabra.
Falsos: disparos con horas de audiolibros, «tele» (habla + música), solo música y la voz de Markai; por hora.
CPU: segundos de CPU por segundo de audio en ESTE equipo (en el Asus, mirar el registro del oído: ver palabra.py).
"""
import argparse
import pathlib
import random
import sys
import time

import numpy as np

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import comun as C  # noqa: E402
from entrenar import grabadas_partidas  # noqa: E402

P = C.palabra
ANTES, DESPUES = 0.3, 1.2
TROZO = 1024   # lo que entrega pw-record (64 ms)


def puntuar(palabra, audio):
    """[(segundo, probabilidad)] de todo el audio, en trozos como los del micrófono."""
    puntos = []
    palabra.al_puntuar = lambda t, p: puntos.append((t, p))
    for i in range(0, len(audio), TROZO):
        palabra.oir(np.clip(audio[i:i + TROZO], -32768, 32767).astype("<i2").tobytes())
    palabra.al_puntuar = None
    return puntos


SEGUIDOS = None


def disparos(puntos, umbral):
    """Cuándo dispararía con ese umbral (como en el equipo: N puntuaciones seguidas por encima y descanso de 2 s)."""
    seguidos = SEGUIDOS or P.SEGUIDOS
    salida, hasta, racha, antes = [], -1.0, 0, -9.0
    for t, p in puntos:
        racha = racha + 1 if p >= umbral and t - antes < 0.2 else (1 if p >= umbral else 0)
        antes = t
        if racha >= seguidos and t >= hasta:
            salida.append(t)
            hasta = t + P.DESCANSO
            racha = 0
    return salida


CONDICIONES = {   # nombre → (dBFS de la voz, fondo, SNR, eco)
    "cerca": (-25, None, None, False),
    "lejos": (-45, None, None, True),
    "ruido": (-30, "ruido", 10, True),
    "tele": (-30, "tele", 10, True),
    "tele fuerte": (-30, "tele", 5, True),
}


def familia(voz):
    return "libritts" if voz.startswith("libritts") else "say" if voz.startswith("say") else voz.rsplit("-", 1)[0]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--datos", required=True, type=pathlib.Path)
    p.add_argument("--habla", required=True, type=pathlib.Path)
    p.add_argument("--musica", type=pathlib.Path)
    p.add_argument("--modelo", type=pathlib.Path, default=P.MODELOS / "markai.npz")
    p.add_argument("--umbrales", default="0.3,0.5,0.7,0.8,0.9,0.95")
    p.add_argument("--max-si", type=int, default=400, help="«Markai» de prueba por condición (al azar)")
    p.add_argument("--horas", type=float, default=1.0, help="horas de audiolibro y de tele para los falsos")
    p.add_argument("--semilla", type=int, default=7)
    p.add_argument("--seguidos", type=int, help="puntuaciones seguidas por encima del umbral (por defecto, las de palabra.py)")
    a = p.parse_args()
    global SEGUIDOS
    SEGUIDOS = a.seguidos
    rnd = random.Random(a.semilla)
    umbrales = [float(u) for u in a.umbrales.split(",")]
    palabra = P.Palabra(P.Rasgos(), P.Clasificador(a.modelo), umbral=2.0)   # nunca dispara: se mira la puntuación
    habla = sorted(a.habla.glob("*.wav"))
    musica = sorted(a.musica.glob("*.wav")) if a.musica else []
    _, propia = grabadas_partidas()
    fondos = C.Fondos(habla, musica, propia)
    filas = [f for f in C.indice(a.datos) if f["grupo"] == "prueba"]
    si = [f for f in filas if f["clase"] == "si"]
    no = [f for f in filas if f["clase"] == "no"]
    print(f"modelo {a.modelo.name} · prueba: {len(si)} «Markai», {len(no)} frases sin «Markai»")

    # 1 · aciertos por condición (y por familia de voces)
    for nombre, (db, fondo, snr, eco) in CONDICIONES.items():
        muestra = rnd.sample(si, min(a.max_si, len(si)))
        aciertos = {u: 0 for u in umbrales}
        por_familia = {}
        falsos_aqui = {u: 0 for u in umbrales}
        for f in muestra:
            x = C.leer(a.datos / f["archivo"])
            if eco:
                x = C.sala(x, rnd)
            x = C.a_dbfs(x, db)
            antes = int(rnd.uniform(1.5, 2.5) * C.TASA)
            voz = np.zeros(antes + len(x) + C.TASA, np.float32)
            voz[antes:antes + len(x)] = x
            if fondo == "ruido":
                voz = C.mezclar(voz, C.ruido(len(voz), rnd), snr)
            elif fondo == "tele":
                voz = C.mezclar(voz, fondos.tele(len(voz), rnd), snr)
            voz = voz + C.piso_micro(len(voz), rnd, -65)
            palabra.reiniciar()
            fin = (antes + f["fin"]) / C.TASA
            puntos = puntuar(palabra, voz)
            fam = por_familia.setdefault(familia(f["voz"]), [0, 0])
            fam[1] += 1
            for u in umbrales:
                d = disparos(puntos, u)
                bien = any(fin - ANTES <= t <= fin + DESPUES for t in d)
                aciertos[u] += bien
                falsos_aqui[u] += sum(1 for t in d if not fin - ANTES <= t <= fin + DESPUES)
                if u == 0.5:
                    fam[0] += bien
        print(f"\n[{nombre}] {len(muestra)} «Markai»: " + " · ".join(
            f"u={u}: {100 * aciertos[u] / len(muestra):.1f} %" + (f" (+{falsos_aqui[u]} fuera de sitio)"
                                                                  if falsos_aqui[u] else "") for u in umbrales))
        print("   con u=0.5 por voces: " + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(por_familia.items())))

    # 2 · frases parecidas o normales, con voces de prueba
    puntos_no = []
    for f in no:
        x = C.a_dbfs(C.leer(a.datos / f["archivo"]), -25)
        voz = np.concatenate([np.zeros(C.TASA, np.float32), x, np.zeros(C.TASA // 2, np.float32)])
        voz = voz + C.piso_micro(len(voz), rnd, -65)
        palabra.reiniciar()
        puntos_no.append(puntuar(palabra, voz))
    print(f"\n[frases sin «Markai»] {len(no)} (incluye «marca», «Marcos», «me caí»…): " + " · ".join(
        f"u={u}: {sum(1 for pt in puntos_no if disparos(pt, u))} disparos" for u in umbrales))

    # 3 · horas seguidas: audiolibros, tele, música, la voz de Markai
    def largo(nombre, audio):
        palabra.reiniciar()
        palabra.gasto()
        t0 = time.process_time()
        puntos = puntuar(palabra, audio)
        cpu = time.process_time() - t0
        horas = len(audio) / C.TASA / 3600
        print(f"\n[{nombre}] {horas * 60:.0f} min, CPU {100 * cpu / (len(audio) / C.TASA):.2f} % de un núcleo "
              f"(este equipo): " + " · ".join(f"u={u}: {len(disparos(puntos, u))} ({len(disparos(puntos, u)) / horas:.1f}/h)"
                                              for u in umbrales))
        return puntos

    seg = int(a.horas * 3600 * C.TASA)
    libros = np.concatenate([C.leer(r) for r in habla])[:seg]
    largo("audiolibros", C.a_dbfs(libros, -25) + C.piso_micro(len(libros), rnd, -65))
    if musica:
        m = np.concatenate([C.leer(r) for r in musica])
        n = min(len(m), len(libros))
        tele = C.a_dbfs(libros[:n], -25) + C.a_dbfs(m[:n], -32)
        largo("tele (habla + música)", tele + C.piso_micro(n, rnd, -65))
        largo("solo música", C.a_dbfs(m, -25) + C.piso_micro(len(m), rnd, -65))
    if propia:
        pausa = np.zeros(C.TASA // 2, np.float32)
        voz = np.concatenate([np.concatenate([C.leer(r), pausa]) for r in propia] * 3)
        largo("la voz de Markai (frases grabadas, ×3)", C.a_dbfs(voz, -20) + C.piso_micro(len(voz), rnd, -65))
    silencio = C.piso_micro(10 * 60 * C.TASA, rnd, -65)
    largo("sala en silencio (puerta cerrada)", silencio)
    return 0


if __name__ == "__main__":
    sys.exit(main())
