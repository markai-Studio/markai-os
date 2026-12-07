#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""entrenar.py · entrena el clasificador de «Markai» (v3/sistema/modelos/markai.npz) sobre los rasgos de openWakeWord.

    ~/kws/bin/python entrenar.py --datos ~/kws/datos --habla ~/kws/libri/entreno --musica ~/kws/musica-entreno \
        --salida ../modelos/markai.npz

1. Cada audio de generar.py (grupo «entreno») se ensucia como en una casa: más rápido o más lento, eco de la sala,
   micrófono barato, de −48 a −12 dBFS (el del Asus, lejos, da −40/−48), con ruido, tele (audiolibros en español y
   música) o nada, a 0–25 dB por debajo de la voz, más el ruido propio del micro.
2. Se pasa por palabra.Rasgos igual que en el equipo (en directo, bloque a bloque) y se guardan las ventanas:
   «sí» las que acaban justo después de «Markai» (0–0,3 s), «no» las de antes de terminar la palabra y todas las de
   frases sin «Markai», horas de audiolibros, música y la voz de Markai (las frases grabadas de v3/voz/grabadas).
3. Red pequeña (torch): 768 → 128 → 64 → 1. Se guarda en numpy (.npz): en el equipo no hace falta torch.
4. Dos rondas: la 2.ª da 8 veces más peso a los «no» que la 1.ª confundía con «Markai».
Semilla fija: misma entrada, mismo modelo.

Cómo se hizo markai.npz (v4, 20/11: sin música «no comercial»), de principio a fin:
    python3 bajar.py ~/kws                                         # audiolibros y música (archive.org)
    ~/kws/bin/python generar.py --voces ~/kws/voces --salida ~/kws/datos     # 7.800 audios sintéticos, ~45 min
    ~/kws/bin/python entrenar.py --datos ~/kws/datos --habla ~/kws/libri/entreno --musica ~/kws/musica-entreno \
        --salida ../modelos/markai.npz --epocas 25 --umbral 0.8   # 520.000 ventanas, ~7 min en un Mac M4
    ~/kws/bin/python medir.py --datos ~/kws/datos --habla ~/kws/libri/prueba --musica ~/kws/musica-prueba
Medida de v4 (2 seguidas ≥ 0,8; voces que no oyó: 100 personas de LibriTTS, la argentina de Piper y 18 de `say`;
150 «Markai» por condición): cerca 99 %, lejos (−45 dBFS con eco) 77 %, ventilador a 10 dB 64 %, tele a 10 dB 43 %,
tele a 5 dB 21 %. Falsos: 2 por hora de audiolibros, 1 en 25 min de tele (habla + música), 0 en 25 min de música,
0 con la voz de Markai, 30 de 1.100 frases de prueba (muchas a propósito parecidas: «Marcos y Kai», «Maicol»…).
Con 0,5: más aciertos (lejos 83 %, ruido 68 %, tele 47 %) y más falsos (3/h audiolibros, ~5/h tele).
v3 (con música NC, retirada): con 0,5, 1 falso/h y 0 en tele. v1 (1 sola puntuación): 16 falsos/h.
Licencias de todo lo usado: v3/sistema/modelos/LICENCIA-openwakeword.txt.
"""
import argparse
import multiprocessing as mp
import pathlib
import random
import sys
import time

import numpy as np

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import comun as C  # noqa: E402

P = C.palabra
GRABADAS = AQUI.parents[1] / "voz" / "grabadas"
SI_DESDE, SI_HASTA, NO_ANTES = 0.0, 0.45, 0.30   # segundos respecto al final de «Markai»
_rasgos = _fondos = None


def _iniciar(habla, musica, propia, si_hasta=None):
    global _rasgos, _fondos, SI_HASTA
    SI_HASTA = si_hasta if si_hasta is not None else SI_HASTA
    _rasgos = P.Rasgos()
    _fondos = C.Fondos(habla, musica, propia)


def ventanas(audio):
    """[(fin del bloque en muestras, ventana)] de todo el audio, en directo como en el equipo."""
    _rasgos.reiniciar()
    salida = []
    for i in range(0, len(audio) - P.BLOQUE + 1, P.BLOQUE):
        for n, _ in _rasgos.meter(audio[i:i + P.BLOQUE]):
            v = _rasgos.ventana()
            if v is not None:
                salida.append((n * P.BLOQUE, v.astype(np.float16)))
    return salida


def ensuciar(x, rnd, fin=None, delante=(1.0, 2.6)):
    """La voz en una casa. Devuelve (audio, dónde acaba «Markai» en el audio nuevo)."""
    if rnd.random() < 0.5:
        f = rnd.uniform(0.88, 1.12)
        x = C.velocidad(x, f)
        fin = int(fin / f) if fin is not None else None
    if rnd.random() < 0.6:
        x = C.sala(x, rnd)
    x = C.color(x, rnd)
    x = C.a_dbfs(x, rnd.uniform(-48, -12))
    antes = int(rnd.uniform(*delante) * C.TASA)
    despues = int(rnd.uniform(0.3, 0.8) * C.TASA)
    voz = np.zeros(antes + len(x) + despues, np.float32)
    voz[antes:antes + len(x)] = x
    r = rnd.random()
    if r < 0.25:
        audio = voz
    elif r < 0.6:
        audio = C.mezclar(voz, C.ruido(len(voz), rnd), rnd.uniform(0, 25))
    else:
        audio = C.mezclar(voz, _fondos.tele(len(voz), rnd), rnd.uniform(0, 20))
    audio = audio + C.piso_micro(len(audio), rnd)
    return np.clip(audio, -32768, 32767).astype(np.float32), (antes + fin if fin is not None else None)


def tarea(t):
    clase, ruta, fin, semilla = t
    rnd = random.Random(semilla)
    if clase in ("si", "no"):
        audio, fin_abs = ensuciar(C.leer(ruta), rnd, fin if clase == "si" else None)
    else:   # «fondo»: un trozo largo de audiolibro, música o voz de Markai, entero «no»
        x = C.leer(ruta)
        x = C.a_dbfs(C.color(x, rnd), rnd.uniform(-45, -15))
        audio, fin_abs = x + C.piso_micro(len(x), rnd), None
    X, y = [], []
    for fin_bloque, v in ventanas(audio):
        if clase == "si":
            d = (fin_bloque - fin_abs) / C.TASA
            if SI_DESDE <= d <= SI_HASTA:
                X.append(v)
                y.append(1)
            elif d < -NO_ANTES:
                X.append(v)
                y.append(0)
        else:
            X.append(v)
            y.append(0)
    return X, y


def trozos_largos(rutas, carpeta, segundos=30):
    """Parte audios largos en archivos de 30 s (para repartir el trabajo)."""
    carpeta.mkdir(parents=True, exist_ok=True)
    salida = []
    for r in rutas:
        x = C.leer(r)
        n = segundos * C.TASA
        for i in range(0, len(x) - C.TASA, n):
            destino = carpeta / f"{pathlib.Path(r).stem[:40]}-{i // n:04d}.wav"
            if not destino.exists():
                import wave
                with wave.open(str(destino), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(C.TASA)
                    w.writeframes(np.clip(x[i:i + n], -32768, 32767).astype("<i2").tobytes())
            salida.append(destino)
    return salida


def grabadas_partidas():
    """La voz de Markai: la mitad para entrenar, la otra para medir (siempre la misma mitad)."""
    todas = sorted(GRABADAS.glob("*.wav"))
    return [r for i, r in enumerate(todas) if i % 2 == 0], [r for i, r in enumerate(todas) if i % 2 == 1]


def red(entrada):
    import torch
    return torch.nn.Sequential(torch.nn.Linear(entrada, 128), torch.nn.ReLU(), torch.nn.Dropout(0.2),
                               torch.nn.Linear(128, 64), torch.nn.ReLU(), torch.nn.Linear(64, 1))


def entrenar_red(X, y, Xp, yp, epocas, semilla, peso_no, extra=None):
    import torch
    torch.manual_seed(semilla)
    media = X.mean(axis=0)
    escala = X.std(axis=0) + 1e-3
    Xn = torch.tensor((X - media) / escala, dtype=torch.float32)
    yt = torch.tensor(y, dtype=torch.float32)
    Xpn = torch.tensor((Xp - media) / escala, dtype=torch.float32)
    modelo = red(X.shape[1])
    opt = torch.optim.AdamW(modelo.parameters(), lr=1e-3, weight_decay=1e-4)
    pesos = torch.where(yt > 0, torch.tensor(1.0), torch.tensor(peso_no))
    if extra is not None:   # los «no» que la ronda anterior confundía con «Markai» pesan más
        pesos = pesos * torch.tensor(extra, dtype=torch.float32)
    g = torch.Generator().manual_seed(semilla)
    for ep in range(epocas):
        modelo.train()
        orden = torch.randperm(len(Xn), generator=g)
        total = 0.0
        for i in range(0, len(orden), 1024):
            k = orden[i:i + 1024]
            # el peso del «no» crece: al final importa más no despertar en falso (como openWakeWord)
            w = pesos[k] * torch.where(yt[k] > 0, torch.tensor(1.0), torch.tensor(0.3 + 0.7 * ep / max(1, epocas - 1)))
            perdida = torch.nn.functional.binary_cross_entropy_with_logits(modelo(Xn[k]).squeeze(1), yt[k], weight=w)
            opt.zero_grad()
            perdida.backward()
            opt.step()
            total += float(perdida.detach()) * len(k)
        modelo.eval()
        with torch.no_grad():
            pp = torch.sigmoid(modelo(Xpn).squeeze(1)).numpy()
        si, no = pp[yp == 1], pp[yp == 0]
        print(f"época {ep + 1}: pérdida {total / len(orden):.4f} · prueba: «sí» ≥0,5 {np.mean(si >= 0.5):.3f}, "
              f"«no» ≥0,5 {np.mean(no >= 0.5):.5f} ({int(np.sum(no >= 0.5))} de {len(no)})", flush=True)
    capas = [m for m in modelo if isinstance(m, torch.nn.Linear)]
    return {**{f"w{i}": c.weight.detach().numpy().T.copy() for i, c in enumerate(capas)},
            **{f"b{i}": c.bias.detach().numpy().copy() for i, c in enumerate(capas)},
            "media": media.astype(np.float32), "escala": escala.astype(np.float32)}


def puntuar(pesos, X):
    """La red en numpy, como palabra.Clasificador (para buscar los «no» difíciles)."""
    x = (X - pesos["media"]) / pesos["escala"]
    i = 0
    while f"w{i}" in pesos:
        x = x @ pesos[f"w{i}"] + pesos[f"b{i}"]
        if f"w{i + 1}" in pesos:
            x = np.maximum(x, 0)
        i += 1
    return 1 / (1 + np.exp(-np.clip(x[:, 0], -50, 50)))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--datos", required=True, type=pathlib.Path)
    p.add_argument("--habla", required=True, type=pathlib.Path, help="carpeta con .wav de habla sin «Markai»")
    p.add_argument("--musica", type=pathlib.Path, help="carpeta con .wav de música")
    p.add_argument("--salida", required=True, type=pathlib.Path)
    p.add_argument("--copias-si", type=int, default=3)
    p.add_argument("--copias-no", type=int, default=2)
    p.add_argument("--epocas", type=int, default=30)
    p.add_argument("--peso-no", type=float, default=4.0)
    p.add_argument("--umbral", type=float, default=0.5)
    p.add_argument("--semilla", type=int, default=20)
    p.add_argument("--si-hasta", type=float, default=SI_HASTA, help="ventanas «sí»: hasta tantos s tras «Markai»")
    p.add_argument("--rondas", type=int, default=2, help="la 2.ª da más peso a los «no» que la 1.ª confundía")
    p.add_argument("--peso-dificil", type=float, default=8.0)
    p.add_argument("--seguidos", type=int, default=2)
    p.add_argument("--cache", type=pathlib.Path, help="guarda/lee las ventanas (.npz) para no recalcularlas")
    a = p.parse_args()
    globals()["SI_HASTA"] = a.si_hasta
    rnd = random.Random(a.semilla)
    filas = C.indice(a.datos)
    habla = sorted(a.habla.glob("*.wav"))
    musica = sorted(a.musica.glob("*.wav")) if a.musica else []
    propia_entreno, _ = grabadas_partidas()
    if a.cache and a.cache.exists():
        d = np.load(a.cache)
        X, y, Xp, yp = d["X"], d["y"], d["Xp"], d["yp"]
    else:
        tareas, pruebas = [], []
        for f in filas:
            ruta = a.datos / f["archivo"]
            copias = a.copias_si if f["clase"] == "si" else a.copias_no
            destino = tareas if f["grupo"] == "entreno" else pruebas
            for _ in range(copias if f["grupo"] == "entreno" else 1):
                destino.append((f["clase"], str(ruta), f["fin"], rnd.randint(0, 1 << 30)))
        tmp = a.datos.parent / "trozos-30s"
        largos = trozos_largos(habla, tmp / "habla") + trozos_largos(musica, tmp / "musica") + \
            trozos_largos(propia_entreno, tmp / "propia", segundos=600)
        tareas += [("fondo", str(r), 0, rnd.randint(0, 1 << 30)) for r in largos]
        print(len(tareas), "audios de entreno,", len(pruebas), "de prueba", flush=True)
        t0 = time.time()
        with mp.Pool(max(1, mp.cpu_count() - 1), _iniciar, ([str(r) for r in habla], [str(r) for r in musica],
                                                             [str(r) for r in propia_entreno], a.si_hasta)) as pool:
            X, y = [], []
            for i, (xs, ys) in enumerate(pool.imap_unordered(tarea, tareas, chunksize=16)):
                X += xs
                y += ys
                if i % 2000 == 0:
                    print(f"  {i}/{len(tareas)} · {time.time() - t0:.0f} s", flush=True)
            Xp, yp = [], []
            for xs, ys in pool.imap_unordered(tarea, pruebas, chunksize=16):
                Xp += xs
                yp += ys
        X = np.stack(X).reshape(len(X), -1)
        Xp = np.stack(Xp).reshape(len(Xp), -1)
        y, yp = np.array(y, np.float32), np.array(yp, np.float32)
        bien, bienp = np.isfinite(X).all(axis=1), np.isfinite(Xp).all(axis=1)
        print("ventanas con números raros (fuera):", int((~bien).sum() + (~bienp).sum()))
        X, y, Xp, yp = X[bien], y[bien], Xp[bienp], yp[bienp]
        if a.cache:
            np.savez(a.cache, X=X, y=y, Xp=Xp, yp=yp)
    print(f"ventanas: entreno {len(y)} ({int(y.sum())} «sí»), prueba {len(yp)} ({int(yp.sum())} «sí»)", flush=True)
    X, Xp = X.astype(np.float32), Xp.astype(np.float32)
    extra = None
    for ronda in range(a.rondas):
        print(f"ronda {ronda + 1}", flush=True)
        pesos = entrenar_red(X, y, Xp, yp, a.epocas, a.semilla, a.peso_no, extra)
        if ronda + 1 < a.rondas:
            p = puntuar(pesos, X)
            dificiles = (y == 0) & (p > 0.2)
            print(f"  «no» difíciles (>0,2): {int(dificiles.sum())}; pesan ×{a.peso_dificil}", flush=True)
            extra = np.where(dificiles, a.peso_dificil, 1.0) if extra is None else \
                np.maximum(extra, np.where(dificiles, a.peso_dificil, 1.0))
    pesos["umbral"] = np.float32(a.umbral)
    pesos["seguidos"] = np.int32(a.seguidos)
    a.salida.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.salida, **{k: np.asarray(v) for k, v in pesos.items()})
    print("guardado", a.salida, a.salida.stat().st_size // 1024, "KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
