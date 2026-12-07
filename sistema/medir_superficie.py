#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""medir_superficie.py · cuánto le cuesta «la superficie» al equipo (regla de JC: medir antes y después).
Simula a alguien hablando (la esfera y las ondas en marcha) mientras la IA escribe, y compara con la pantalla
quieta: velocidad de la IA (palabras por segundo) y procesador que gasta KWin. Se lanza en la sesión de la persona."""
import importlib.machinery, importlib.util, json, math, os, subprocess, threading, time, urllib.request

def cargar_escuchar():
    l = importlib.machinery.SourceFileLoader("escuchar", "/usr/lib/markai/escuchar")
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("escuchar", l))
    l.exec_module(m)
    return m

def cpu_kwin():
    pid = subprocess.run(["pidof", "kwin_wayland"], capture_output=True, text=True).stdout.split()[0]
    with open(f"/proc/{pid}/stat") as f:
        c = f.read().rsplit(")", 1)[1].split()
    return (int(c[11]) + int(c[12])) / 100   # segundos de procesador usados

def ia(modelo):
    datos = json.dumps({"model": modelo, "prompt": "Escribe un párrafo largo sobre el mar.", "stream": False,
                        "think": False, "options": {"num_predict": 120, "seed": 1, "temperature": 0,
                                    **({"num_thread": int(os.environ["HILOS"])} if os.environ.get("HILOS") else {})}}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate", datos), timeout=300))
    return r["eval_count"] / (r["eval_duration"] / 1e9)

def medir(cara, con_efecto, modelo):
    parar = threading.Event()
    def voz():   # habla «de verdad»: sílabas a 5 por segundo, con agudos que cambian
        t0 = time.time()
        while not parar.is_set():
            t = time.time() - t0
            cara.mandar(nivel=max(0, math.sin(t * 31.4)) * (0.5 + 0.4 * math.sin(t * 1.7)), agudo=0.5 + 0.5 * math.sin(t * 5))
            time.sleep(0.033)
    if con_efecto:
        cara.mandar(estado="escucho", texto="Escribe un párrafo largo sobre el mar.")
        hilo = threading.Thread(target=voz, daemon=True); hilo.start()
        time.sleep(2)   # que termine de abrirse
    c0, t0 = cpu_kwin(), time.time()
    rapidez = ia(modelo)
    gasto = (cpu_kwin() - c0) / (time.time() - t0) * 100
    parar.set()
    if con_efecto:
        cara.cerrar(); time.sleep(2)
    return rapidez, gasto

if __name__ == "__main__":
    import sys
    modelo = sys.argv[1] if len(sys.argv) > 1 else "qwen3.5:4b"
    e = cargar_escuchar()
    ia(modelo)   # calentar
    for nombre, con in [("sin efecto", False), ("con efecto (hablando)", True)]:
        r, g = medir(e.CARA, con, modelo)
        print(f"{nombre:24} IA {r:5.1f} palabras/s · KWin {g:5.0f} % de un núcleo")
