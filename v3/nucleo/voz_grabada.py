# SPDX-License-Identifier: GPL-3.0-or-later
"""voz_grabada.py · la voz pregrabada (JC 11/11: «incluir voz, al menos pregrabada»).

Sin el motor de voz completo (que no va en la ISO del Asus: gasta mucho), el núcleo dice en voz alta las frases fijas
que ya están grabadas (v3/voz/grabadas, hechas una vez con Kokoro por hacer_grabadas.py): «Listo.», «¿Lo hago?»,
«Ahora no tengo internet…». Lo que no está grabado (una respuesta con datos) sale solo escrito.
Suena al momento y no gasta procesador: solo reproduce un archivo. Una frase tras otra; «callar» corta en seco.
"""
import asyncio
import json
import logging
import os
import pathlib
import re
import shutil
import time
import unicodedata

from frases import FIN_FRASE  # noqa: F401  (hacer_grabadas.py corta igual que el núcleo)

registro = logging.getLogger("markai.voz_grabada")

CARPETAS = [pathlib.Path(p) for p in (os.environ.get("MARKAI_GRABADAS", ""), "/usr/lib/markai/v3/voz/grabadas",
                                      str(pathlib.Path(__file__).resolve().parent.parent / "voz" / "grabadas")) if p]


def normal(texto):
    """La forma con la que se busca una frase: sin tildes ni signos, en minúsculas."""
    t = "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^\w\s]", " ", t).split())


class VozGrabada:
    def __init__(self, carpeta=None, al_hablar=None):
        self.al_hablar = al_hablar or (lambda empieza: None)
        self.vuelta = 0   # sube con cada «callar»: lo que ya iba a sonar de antes no suena
        self.ultimo_archivo = ("", 0.0)   # lo último que sonó de verdad (y cuándo): el pitido del «sí o no»
        self.carpeta = carpeta or next((c for c in CARPETAS if (c / "indice.json").is_file()), None)
        self.por_texto, self.por_nombre = {}, {}
        if self.carpeta:
            try:
                indice = json.loads((self.carpeta / "indice.json").read_text())
            except (OSError, ValueError):
                indice = {}
            for nombre, texto in indice.items():
                archivo = self.carpeta / f"{nombre}.wav"
                if archivo.is_file():
                    self.por_nombre[nombre] = archivo
                    if texto:
                        self.por_texto[normal(texto)] = archivo
        self.cola = []
        self.proceso = None
        self.tarea = None
        self.activa = bool(self.por_texto) and shutil.which("pw-play") is not None

    def archivo(self, texto, grabada=None):
        return self.por_nombre.get(grabada) if grabada else self.por_texto.get(normal(texto))

    def decir(self, texto, grabada=None):
        """Si la frase está grabada, a la cola; si no, nada (sale escrita). Devuelve si va a sonar."""
        if not self.activa:
            return False
        archivo = self.archivo(texto, grabada)
        if not archivo:
            return False
        self.cola.append(archivo)
        if not self.tarea or self.tarea.done():
            self.tarea = asyncio.ensure_future(self._sonar())
        return True

    async def _sonar(self):
        self.al_hablar(True)
        try:
            while self.cola:
                vuelta, archivo = self.vuelta, self.cola.pop(0)
                try:
                    proceso = await asyncio.create_subprocess_exec(
                        "pw-play", "--media-role", "Assistant", str(archivo),
                        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                    if vuelta != self.vuelta:   # «callar» llegó mientras arrancaba
                        proceso.kill()
                    self.proceso = proceso
                    if await asyncio.wait_for(proceso.wait(), 20) == 0 and vuelta == self.vuelta:
                        self.ultimo_archivo = (str(archivo), time.monotonic())   # JC 30/11: lo que sonó de verdad
                except (OSError, ProcessLookupError, asyncio.TimeoutError):
                    registro.info("no pude decir una frase grabada")
                finally:
                    self.proceso = None
        finally:
            self.al_hablar(False)

    def sonar_archivo(self, archivo):
        """Un sonido a la cola, detrás de lo que esté diciendo (el pitido del «sí o no» cuando ElevenLabs falló y la
        pregunta la dice esta voz). True si va a sonar."""
        if shutil.which("pw-play") is None or not archivo:
            return False
        self.cola.append(archivo)
        if not self.tarea or self.tarea.done():
            self.tarea = asyncio.ensure_future(self._sonar())
        return True

    def quitar_archivo(self, archivo):
        if archivo:
            self.cola[:] = [c for c in self.cola if c != archivo]

    def quitar(self, grabada):
        """Lo que aún no suena de esa grabada sale de la cola (el pitido de una pregunta ya contestada)."""
        archivo = self.por_nombre.get(grabada)
        self.cola[:] = [c for c in self.cola if c != archivo]

    def callar(self):
        self.vuelta += 1
        self.cola.clear()
        if self.proceso and self.proceso.returncode is None:
            try:
                self.proceso.kill()
            except ProcessLookupError:
                pass
