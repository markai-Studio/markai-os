#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""medir_ia.py · compara IAs locales para Markai con sus instrucciones y herramientas de verdad (fase 1, JC 29/10).

Arranca llama-server con cada modelo y mide: la primera lectura de las instrucciones (en frío), si en el segundo
pedido las reaprovecha (cuánto texto vuelve a leer), la rapidez al escribir y si elige bien la herramienta en pedidos
en español. Uso: python3 medir_ia.py LLAMA_SERVER MODELO.gguf [MODELO2.gguf…]   (HILOS=2 para imitar un PC viejo)
"""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "agente"))
os.environ.setdefault("MARKAI_DATOS", "/tmp/markai-medir")
pathlib.Path(os.environ["MARKAI_DATOS"], "registro").mkdir(parents=True, exist_ok=True)
import agente  # noqa: E402

HILOS = os.environ.get("HILOS", str(os.cpu_count()))
PUERTO = 8099
HERRAMIENTAS = [h[3] for h in agente.HERRAMIENTAS.values()]
# (pedido, herramienta que debería usar; None = responder sin herramientas)
PEDIDOS = [
    ("Hola", None),
    ("Abre el editor de texto", "abrir_programa"),
    ("Apunta en compras.txt que falta leche", "anadir"),
    ("Mueve factura-101.txt a la carpeta facturas", "mover"),
    ("Borra borrador.txt", "borrar"),
    ("¿Qué hay en la carpeta facturas?", "listar"),
    ("Lee reunion.txt y dime a qué hora es", "leer"),
    ("Busca en mis documentos la palabra Rossi", "buscar"),
    ("¿Qué día es el jueves que viene?", "calcular_fecha"),
    ("Instala VLC", "instalar_app"),
    ("Busca en internet el tiempo en Roma", "buscar_web"),
    ("Pon el sistema al día", "actualizar_sistema"),
    ("Sube el volumen al 70", "volumen"),
    ("Escribe una nota llamada ideas.txt con el texto «probar la esfera»", "escribir"),
    ("Conéctate al wifi Casa", "conectar_wifi"),
]


def api(ruta, cuerpo=None, espera=1800):
    pedido = urllib.request.Request(f"http://127.0.0.1:{PUERTO}{ruta}", data=json.dumps(cuerpo).encode() if cuerpo else None,
                                    headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(pedido, timeout=espera) as r:
        return json.load(r)


def pedir(texto):
    mensajes = [{"role": "system", "content": agente.instrucciones()}, {"role": "user", "content": texto}]
    t0 = time.time()
    r = api("/v1/chat/completions", {"messages": mensajes, "tools": HERRAMIENTAS, "temperature": 0, "max_tokens": 160,
                                    "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": False}})
    m = r["choices"][0]["message"]
    llamadas = [c["function"]["name"] for c in m.get("tool_calls") or []]
    return time.time() - t0, r.get("timings", {}), llamadas, (m.get("content") or "")[:60]


def medir(servidor, modelo):
    proceso = subprocess.Popen([servidor, "-m", modelo, "--port", str(PUERTO), "-t", HILOS, "-c", "8192", "--jinja",
                                "--cache-reuse", "256", "-np", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t0 = time.time()
        while True:
            try:
                api("/health", espera=2)
                break
            except OSError:
                time.sleep(0.5)
        carga = time.time() - t0
        print(f"\n== {pathlib.Path(modelo).name} · {HILOS} hilos · carga {carga:.1f} s")
        aciertos, tiempos = 0, []
        for n, (texto, esperada) in enumerate(PEDIDOS):
            s, tm, llamadas, contenido = pedir(texto)
            bien = (esperada is None and not llamadas) or (esperada in llamadas)
            aciertos += bien
            if n:
                tiempos.append(s)
            leido, escrito = tm.get("prompt_n", 0), tm.get("predicted_n", 0)
            lectura = tm.get("prompt_per_second", 0)
            escritura = tm.get("predicted_per_second", 0)
            print(f"{'✓' if bien else '✗'} {s:6.1f} s · lee {leido:5} ({lectura:6.0f}/s) · escribe {escrito:3} ({escritura:5.1f}/s)"
                  f" · {texto[:38]:38} → {llamadas or contenido!r}")
        tiempos.sort()
        print(f"Acierta {aciertos}/{len(PEDIDOS)} · mediana con lo leído guardado {tiempos[len(tiempos) // 2]:.1f} s · peor {tiempos[-1]:.1f} s")
    finally:
        proceso.terminate()
        proceso.wait()


if __name__ == "__main__":
    for modelo in sys.argv[2:]:
        medir(sys.argv[1], modelo)
