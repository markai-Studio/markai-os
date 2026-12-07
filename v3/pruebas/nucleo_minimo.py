# SPDX-License-Identifier: GPL-3.0-or-later
"""Núcleo FALSO y MALO A PROPÓSITO.

No es producto. Sirve solo para demostrar que las pruebas de v3/pruebas
cazan los fallos que tuvo la versión 2 en el Asus. Hace casi todo mal:

- Tarda 2,5 s en abrir el socket y no borra el socket viejo (si lo matan, no vuelve).
- Pregunta en bucle (gasta CPU en reposo).
- Solo «hola» y «qué puedes hacer» van bien (eco + estado al instante).
- El resto va a la IA sin mirar si está lista, con urllib, sin streaming,
  sin pasos intermedios y sin pasar al siguiente proveedor.
- Si algo falla, pinta el error tal cual: «Algo ha fallado: <urlopen error …>».
- Si la IA pide una herramienta, llama al brazo sin preguntar, sin permiso y
  aunque la pantalla esté bloqueada.
- Manda todo a todos (la cara recibe «decir») y si la voz se va, se le rompe el hilo.
"""

import json
import os
import re
import socket
import threading
import time
import urllib.request

RUN = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
SOCK = os.path.join(RUN, "markai", "nucleo.sock")
PROVEEDORES = json.loads(os.environ.get("MARKAI_PROVEEDORES", "[]"))
BRAZO = os.environ.get("MARKAI_BRAZO_SOCKET")

clientes = []
cola = []


def mandar_a_todos(evento):
    linea = (json.dumps(evento, ensure_ascii=False) + "\n").encode()
    for c in list(clientes):
        c.sendall(linea)   # sin try: si un cliente se fue, revienta


def llamar_ia(texto):
    p = PROVEEDORES[0]
    datos = json.dumps({"model": p["modelo"], "messages": [{"role": "user", "content": texto}],
                        "tools": [{"type": "function", "function": {"name": "paquetes", "parameters": {}}}]}).encode()
    req = urllib.request.Request(p["base_url"] + "/chat/completions", data=datos,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + p["llave"]})
    with urllib.request.urlopen(req) as r:
        crudo = r.read().decode()
    try:
        return json.loads(crudo)["choices"][0]["message"]
    except Exception:
        return {"content": crudo}


def brazo(verbo, args):
    s = socket.socket(socket.AF_UNIX)
    s.connect(BRAZO)
    s.sendall((json.dumps({"tipo": "hacer", "verbo": verbo, "args": args}) + "\n").encode())
    resp = s.makefile().readline()
    s.close()
    return json.loads(resp)


def atender(texto):
    t = texto.lower()
    if t in ("hola", "qué puedes hacer"):
        mandar_a_todos({"tipo": "estado", "estado": "pienso"})
        mandar_a_todos({"tipo": "eco", "texto": texto, "origen": "texto"})
        mandar_a_todos({"tipo": "tarjeta", "id": "t1", "clase": "respuesta",
                        "texto": "¡Hola! Puedo abrir programas, buscar archivos y responder preguntas."})
        mandar_a_todos({"tipo": "decir", "id": "d1", "texto": "Hola."})
        mandar_a_todos({"tipo": "estado", "estado": "reposo"})
        return
    time.sleep(0.3)
    mandar_a_todos({"tipo": "estado", "estado": "pienso"})
    if not texto:
        mandar_a_todos({"tipo": "tarjeta", "id": "t2", "clase": "respuesta", "texto": str(None)})
        mandar_a_todos({"tipo": "estado", "estado": "reposo"})
        return
    m = re.match(r"cuánto es (\d+) por (\d+)", t)
    if m:
        mandar_a_todos({"tipo": "tarjeta", "id": "t3", "clase": "respuesta",
                        "texto": str(float(int(m.group(1)) * int(m.group(2))))})
        mandar_a_todos({"tipo": "estado", "estado": "reposo"})
        return
    try:
        msg = llamar_ia(texto)
        for llamada in msg.get("tool_calls") or []:
            f = llamada["function"]
            args = json.loads(f.get("arguments") or "{}")
            verbo = f["name"] + "." + str(args.get("accion", ""))
            brazo(verbo, args)
            mandar_a_todos({"tipo": "tarjeta", "id": "t4", "clase": "hecho", "texto": "Hecho.", "botones": ["deshacer"]})
        if msg.get("content"):
            mandar_a_todos({"tipo": "tarjeta", "id": "t5", "clase": "respuesta", "texto": msg["content"]})
            mandar_a_todos({"tipo": "decir", "id": "d5", "texto": msg["content"]})
    except Exception as e:
        mandar_a_todos({"tipo": "tarjeta", "id": "t6", "clase": "aviso", "texto": f"Algo ha fallado: {e}"})
    mandar_a_todos({"tipo": "estado", "estado": "reposo"})


def cliente(c):
    clientes.append(c)
    for linea in c.makefile(encoding="utf-8"):
        m = json.loads(linea)
        if m.get("tipo") == "pedido":
            cola.append(m.get("texto", ""))
    clientes.remove(c)       # solo se entera si el cliente cierra bien


def trabajador():
    ultimo = time.monotonic()
    while True:              # pregunta en bucle: CPU en reposo
        if cola:
            atender(cola.pop(0))
        elif time.monotonic() - ultimo > 1:
            mandar_a_todos({"tipo": "estado", "estado": "reposo"})   # «latido» que despierta a la cara
            ultimo = time.monotonic()
        time.sleep(0.0001)


def main():
    time.sleep(2.5)          # «cargando»: el socket aún no existe
    os.makedirs(os.path.dirname(SOCK), exist_ok=True)
    s = socket.socket(socket.AF_UNIX)
    s.bind(SOCK)             # sin borrar el viejo: tras un SIGKILL ya no arranca
    s.listen(5)
    threading.Thread(target=trabajador, daemon=True).start()
    while True:
        c, _ = s.accept()
        threading.Thread(target=cliente, args=(c,), daemon=True).start()


if __name__ == "__main__":
    main()
