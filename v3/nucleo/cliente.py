# SPDX-License-Identifier: GPL-3.0-or-later
"""cliente · hablar con el núcleo a mano, para probar.

Uso: python3 v3/nucleo/cliente.py "abre la calculadora"
     python3 v3/nucleo/cliente.py              (sin frase: escribe pedidos uno tras otro; vacío para salir)
Si sale una pregunta («¿Lo instalo?»), contesta s/n.
"""
import json
import socket
import sys
import time

from nucleo import ruta_socket


def conectar(ruta, intentos=20):
    for _ in range(intentos):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(ruta)
            return s
        except OSError:
            time.sleep(0.25)  # el núcleo puede estar arrancando
    print("El núcleo no está en marcha. Arráncalo con: python3 v3/nucleo/nucleo.py")
    sys.exit(1)


def mandar(s, msg):
    s.sendall((json.dumps(msg, ensure_ascii=False) + "\n").encode())


def escuchar(s, archivo, espera=120):
    """Muestra lo que llega hasta que el núcleo vuelve a reposo (o pregunta algo)."""
    s.settimeout(espera)
    inicio, visto, trozos = time.monotonic(), False, False
    for linea in archivo:
        m = json.loads(linea)
        ms = (time.monotonic() - inicio) * 1000
        tipo = m["tipo"]
        if tipo == "trozo":
            print(m["texto"], end="", flush=True)
            trozos = True
            continue
        if trozos:
            print()
            trozos = False
        if tipo == "estado":
            print(f"  [{ms:5.0f} ms] · {m['estado']}")
            if m["estado"] == "permiso":
                return True
            if visto and m["estado"] in ("reposo", "hablo"):
                return False
        elif tipo == "tarjeta":
            visto = True
            botones = f"  [{' / '.join(m['botones'])}]" if m.get("botones") else ""
            print(f"  [{ms:5.0f} ms] {m['clase']}: {m['texto']}{botones}")
            if m["clase"] == "pregunta":
                ultima_pregunta[0] = m["id"]
        elif tipo == "paso":
            print(f"  [{ms:5.0f} ms] … {m['texto']}")
        elif tipo == "listo":
            print("  listo:", ", ".join(k for k, v in m["partes"].items() if v))
    return False


ultima_pregunta = [None]


def main():
    s = conectar(ruta_socket())
    archivo = s.makefile("r", encoding="utf-8")
    mandar(s, {"tipo": "hola", "soy": "prueba"})
    frases = [" ".join(sys.argv[1:])] if len(sys.argv) > 1 else None
    while True:
        texto = frases.pop(0) if frases else (None if frases is not None else input("> ").strip())
        if not texto:
            break
        mandar(s, {"tipo": "pedido", "texto": texto, "origen": "texto"})
        while escuchar(s, archivo):
            si = input("  ¿Sí o no? (s/n) ").strip().lower().startswith("s")
            mandar(s, {"tipo": "toque", "accion": "si" if si else "no", "id": ultima_pregunta[0]})


if __name__ == "__main__":
    main()
