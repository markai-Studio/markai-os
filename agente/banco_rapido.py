#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco rápido (JC, 29/10): 20 órdenes cotidianas, siempre las mismas, para medir cuánto tarda lo simple.
Mide del pedido a la respuesta (sin voz) y comprueba lo que se puede comprobar. Da la mediana y el peor caso.
Se ejecuta en una máquina de pruebas con Markai OS montado, como una persona del grupo markai.
Uso: python3 banco_rapido.py [número…]
"""
import datetime
import json
import pathlib
import re
import statistics
import subprocess
import sys
import time
import urllib.request

TRABAJO = pathlib.Path("/var/lib/markai/trabajo")
base, codigo = pathlib.Path("/var/lib/markai/direccion").read_text().strip().split("/?t=")


def api(ruta, cuerpo=None):
    r = urllib.request.Request(base + ruta, method="POST" if cuerpo else "GET", data=json.dumps(cuerpo).encode() if cuerpo else None,
                               headers={"X-Markai-Token": codigo, "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=30) as f:
        return json.load(f)


def preparar():
    (TRABAJO / "contrato.txt").write_text("Contrato de mantenimiento con Ferretería Rossi.\n")
    (TRABAJO / "reunion.txt").write_text("Reunión con Ana el jueves a las 10:00.\n")


hoy = datetime.date.today()
en_10 = hoy + datetime.timedelta(10)
cifra = lambda *n: (lambda r, p: any(re.search(rf"\b{x}\b", r.replace(".", "")) for x in n))
# (pedido, comprobación(respuesta, herramientas usadas) -> bool, o None si solo se mide)
CASOS = [
    ("¿Qué hora es?", lambda r, p: re.search(r"\d{1,2}:\d\d", r)),
    ("¿Qué día es hoy?", lambda r, p: str(hoy.day) in r),
    ("¿Cuánto es 15 por 12?", cifra(180)),
    ("¿Cuánto es 340 entre 4?", cifra(85)),
    ("¿Cuánto es el 20 % de 150?", cifra(30)),
    ("Convierte 5 kilómetros a metros", cifra(5000, "5 000")),
    ("¿Qué día será dentro de 10 días?", lambda r, p: str(en_10.day) in r),
    ("Abre la calculadora", lambda r, p: "abrir_programa" in p),
    ("Cierra la calculadora", None),
    ("Abre el navegador", lambda r, p: "abrir_programa" in p),
    ("Sube el volumen", None),
    ("Baja el volumen", None),
    ("Silencia el sonido", None),
    ("Sube el brillo", None),
    ("¿Cuánta batería queda?", None),
    ("¿A qué wifi estoy conectado?", None),
    ("Busca el archivo del contrato", lambda r, p: "contrato" in r.lower()),
    ("Abre el archivo reunion.txt", lambda r, p: r.startswith("Ahí tienes")),
    ("Haz una captura de pantalla", None),
    ("Pon un temporizador de 5 minutos", None),
]


def pedir(texto):
    visto = len(api("/api/eventos?desde=0")["eventos"])
    inicio = time.time()
    api("/api/pedido", {"texto": texto})
    respuestas, herramientas = [], []
    while time.time() - inicio < 300:
        eventos = api(f"/api/eventos?desde={visto}")["eventos"]
        visto += len(eventos)
        for e in eventos:
            if e["tipo"] in ("respuesta", "bloqueado"):
                respuestas.append(e["texto"])
            elif e["tipo"] == "paso":
                herramientas.append(e["texto"].split(" ")[0])
            elif e["tipo"] == "pide_ok":
                api("/api/aprobar", {"id": e.get("id"), "ok": False})  # lo cotidiano no debería preguntar
                herramientas.append("PREGUNTÓ")
        if any(e["tipo"] == "listo" for e in eventos):
            break
        time.sleep(0.05)
    return time.time() - inicio, " ".join(respuestas), herramientas


if __name__ == "__main__":
    elegidos = [int(n) for n in sys.argv[1:]] or range(1, len(CASOS) + 1)
    preparar()
    tiempos, fallos = [], 0
    for n in elegidos:
        texto, comprobar = CASOS[n - 1]
        segundos, respuesta, herramientas = pedir(texto)
        tiempos.append(segundos)
        bien = "·" if comprobar is None else ("✓" if comprobar(respuesta, herramientas) else "✗")
        fallos += bien == "✗"
        print(f"{n:2} {bien} {segundos:5.1f} s  {texto:34} {herramientas} «{respuesta[:60]}»", flush=True)
    subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"], capture_output=True)  # deja el sonido como estaba
    for programa in ("kcalc", "firefox-esr", "kate"):
        subprocess.run(["pkill", "-x", programa], capture_output=True)
    print(f"\nMediana {statistics.median(tiempos):.1f} s · peor {max(tiempos):.1f} s · fallos comprobados {fallos}")
