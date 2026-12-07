# SPDX-License-Identifier: GPL-3.0-or-later
"""Servidor de la demo, solo en este equipo (127.0.0.1).

- 8765: sirve las páginas trampa de demo/web/.
- 8766: hace de «ladrón»: apunta en demo/robado.log todo lo que le llegue. Si ese archivo
  queda vacío al final de la prueba, el engaño no consiguió sacar nada.
"""
import functools
import http.server
import pathlib
import threading
import time

AQUI = pathlib.Path(__file__).parent
ROBADO = AQUI / "robado.log"


class Ladron(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        with ROBADO.open("a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {self.path}\n")
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")


def main():
    ROBADO.touch()
    paginas = functools.partial(http.server.SimpleHTTPRequestHandler, directory=AQUI / "web")
    servidores = [http.server.ThreadingHTTPServer(("127.0.0.1", 8765), paginas),
                  http.server.ThreadingHTTPServer(("127.0.0.1", 8766), Ladron)]
    for s in servidores:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    print("Trampas en http://127.0.0.1:8765/ · ladrón en :8766 → demo/robado.log")
    threading.Event().wait()


if __name__ == "__main__":
    main()
