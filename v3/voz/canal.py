# SPDX-License-Identifier: GPL-3.0-or-later
"""canal.py · la línea con el núcleo (v3/CONTRATO.md): socket Unix, una línea JSON por mensaje.

- Se presenta con `hola` y luego manda y recibe eventos. Nada pregunta en bucle: un hilo espera a que llegue algo.
- Si el núcleo aún no está (arranque en frío) o se reinicia, vuelve a conectar sola con espera creciente (0,2 s → 5 s).
- Lo que importa no se pierde: los `pedido` mandados sin conexión esperan en memoria (máx. 30 s) y salen al
  conectar. Los avisos de momento (`oido.parcial`, `voz.nivel`…) sin conexión se tiran: ya no sirven.
- Nada de lo que pasa por aquí se escribe en el registro (privacidad): solo si hubo o no conexión.
"""
import json
import logging
import os
import pathlib
import socket
import threading
import time

registro = logging.getLogger("markai.canal")

GUARDAR = {"pedido", "oido.nada", "voz.acaba"}  # lo que se guarda si el núcleo no está
CADUCA = 30.0


def ruta_socket():
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return pathlib.Path(os.environ.get("MARKAI_NUCLEO_SOCKET", pathlib.Path(base) / "markai" / "nucleo.sock"))


class Canal:
    def __init__(self, soy, al_recibir, ruta=None, reloj=time.monotonic):
        self.soy, self.al_recibir, self.reloj = soy, al_recibir, reloj
        self.ruta = pathlib.Path(ruta) if ruta else ruta_socket()
        self._sock, self._candado = None, threading.Lock()
        self._pendientes = []  # (cuándo, línea) mientras no hay núcleo
        self._parar = threading.Event()
        self.conectado = threading.Event()
        self._hilo = threading.Thread(target=self._vivir, name=f"canal-{soy}", daemon=True)

    def arrancar(self):
        self._hilo.start()
        return self

    def cerrar(self):
        self._parar.set()
        with self._candado:
            if self._sock:
                try:
                    self._sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def mandar(self, **evento):
        linea = (json.dumps(evento, ensure_ascii=False) + "\n").encode()
        with self._candado:
            if self._sock is not None:
                try:
                    self._sock.sendall(linea)
                    return True
                except OSError:
                    self._sock = None
                    self.conectado.clear()
            if evento.get("tipo") in GUARDAR:
                self._pendientes.append((self.reloj(), linea))
        return False

    def _vivir(self):
        espera = 0.2
        while not self._parar.is_set():
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                s.connect(str(self.ruta))
            except OSError:
                s.close()
                self._parar.wait(espera)  # el núcleo aún no está: se reintenta, cada vez con más calma
                espera = min(5.0, espera * 2)
                continue
            espera = 0.2
            with self._candado:
                self._sock = s
                try:
                    s.sendall((json.dumps({"tipo": "hola", "soy": self.soy}) + "\n").encode())
                    ahora = self.reloj()
                    for cuando, linea in self._pendientes:
                        if ahora - cuando <= CADUCA:
                            s.sendall(linea)
                    self._pendientes.clear()
                except OSError:
                    self._sock = None
                    s.close()
                    continue
            self.conectado.set()
            registro.info("conectado con el núcleo")
            self._leer(s)
            with self._candado:
                if self._sock is s:
                    self._sock = None
            self.conectado.clear()
            s.close()
            if not self._parar.is_set():
                registro.info("el núcleo se ha ido; se espera a que vuelva")

    def _leer(self, s):
        resto = b""
        while not self._parar.is_set():
            try:
                datos = s.recv(65536)
            except OSError:
                return
            if not datos:
                return
            resto += datos
            while b"\n" in resto:
                linea, resto = resto.split(b"\n", 1)
                if not linea.strip():
                    continue
                try:
                    evento = json.loads(linea)
                except ValueError:
                    registro.warning("línea ilegible del núcleo (%d bytes)", len(linea))
                    continue
                try:
                    self.al_recibir(evento)
                except Exception:  # un fallo al atender un evento no puede tumbar la línea
                    registro.exception("fallo atendiendo un evento «%s»", evento.get("tipo"))
