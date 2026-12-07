# SPDX-License-Identifier: GPL-3.0-or-later
"""voz_equipo.py · la voz del propio equipo, sin internet (JC 26/11: «dale»): Markai lo dice TODO hablado.

Orden de las voces (núcleo.decir): ElevenLabs si está conectado y hay internet (lo privado nunca) → esta, en el equipo
→ las frases grabadas, de reserva (si esta no está o falla). Pide el audio al servicio de la sesión
markai-voz-local (v3/sistema/voz_local.py: Piper con sherpa-onnx, sin red, sin privilegios) frase a frase, según
llegan, y lo reproduce con pw-play mientras llega el siguiente trozo. Dos voces en el equipo (JC 26/11, por niveles):
la rápida (Piper davefx, en la ISO) y la natural (Kokoro ef_dora, solo bajada en equipos modernos); cuál habla lo
decide el servicio con lo que pidió la persona («usa la voz más natural» / «usa la voz rápida», `preferencia`). «Callar» («para») corta al instante: mata el
reproductor y cuelga el pedido (el servicio deja de fabricar).
El texto se prepara para oírse (pronunciar.py): números, horas, monedas, siglas; sin emojis.

Que nunca se quede callada (JC 28/11: «la voz a veces sí y a veces no»). Si una frase falla, se apunta por qué en el
registro (sin el texto), se levanta el servicio (borra el «fallido» de systemd y vuelve a poner su puerta, como el
guardia del oído) y esa frase se prueba otra vez; si tampoco, la dice la grabada. Si falta su puerta, se levanta sola.
Y si lo que suena se atasca (pw-play colgado, el servicio sin contestar), el siguiente «decir» lo corta y empieza de
nuevo: antes, una cola atascada dejaba a Markai muda (y sorda a «Markai», que no escucha mientras habla).
"""
import asyncio
import json
import logging
import os
import pathlib
import shutil
import subprocess
import time

from pronunciar import para_oir

registro = logging.getLogger("markai.voz_equipo")
MODELO = pathlib.Path(os.environ.get("MARKAI_VOZ_LOCAL_DIR", "/usr/lib/markai/voz/piper")) / "modelo.onnx"
MODELO_NATURAL = pathlib.Path(os.environ.get("MARKAI_VOZ_NATURAL_DIR", "/usr/lib/markai/voz/kokoro")) / "model.int8.onnx"
PREFERENCIAS = ("auto", "natural", "rapida")
VELOCIDADES = (0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3)   # «habla más despacio» / «más rápido»: un paso cada vez
UNIDADES = pathlib.Path(os.environ.get("MARKAI_UNIDADES_USUARIO", "/usr/lib/systemd/user"))
PUERTA, SERVICIO = "markai-voz-local.socket", "markai-voz-local.service"
ATASCO = 45.0          # s sin avanzar con algo en la cola: atascada (el primer trozo puede tardar ~25 s, no más)
ENTRE_REPAROS = 60.0   # s entre dos intentos de levantar el servicio
ESCRIBIR = 10.0        # s como mucho para pasarle un trozo a pw-play (si no lo acepta, está colgado)
AVISO_CADA = 300.0     # s: el mismo fallo no se repite en el registro más a menudo


def reparable(unidades=None):
    """¿Se puede levantar la voz desde aquí? (Markai OS: con systemctl y sus unidades)."""
    return bool(shutil.which("systemctl")) and (pathlib.Path(unidades or UNIDADES) / PUERTA).is_file()


def reparar_servicio(reiniciar=False, unidades=None, ruta=None):
    """Levanta la voz sin internet (servicio de la sesión: nada de root). Borra el «fallido» de systemd, pone su puerta
    y, si `reiniciar` (contesta pero falla o se cuelga), reinicia el servicio. Solo en Markai OS (con sus unidades).
    → True si hizo algo (y la puerta está)."""
    if not reparable(unidades):
        return False

    def correr(*argv):
        try:
            return subprocess.run(["systemctl", "--user", *argv], capture_output=True, text=True,
                                  timeout=15).returncode
        except (OSError, subprocess.SubprocessError):
            return 1
    correr("reset-failed", PUERTA, SERVICIO)
    hecho = correr("start", PUERTA) == 0
    puerta = pathlib.Path(ruta or ruta_socket())
    if not puerta.exists():
        # Asus 30/11: la puerta seguía «activa» para systemd pero sin su archivo (el servicio lo borraba al dormirse):
        # «start» no hacía nada y cada pedido decía «levanté la voz» sin voz. Se vuelve a abrir, con el servicio
        # parado (con él en marcha systemd no la abre)
        correr("stop", SERVICIO)
        hecho = correr("restart", PUERTA) == 0 and puerta.exists()
    if reiniciar:
        hecho = correr("restart", SERVICIO) == 0 or hecho
    return hecho


def ruta_socket():
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/markai-{os.getuid()}"
    return pathlib.Path(base) / "markai" / "voz-local.sock"


class VozEquipo:
    def __init__(self, de_reserva, al_hablar=None, archivo_de_reserva=None, velocidad=None, socket=None,
                 modelo=None, modelo_natural=None, preferencia=None, reparar=None):
        self.ultimo_archivo = ("", 0.0)   # lo último que sonó de verdad (y cuándo): el pitido del «sí o no»
        self.de_reserva = de_reserva              # (texto) → la dice la voz grabada si puede (True si va a sonar)
        self.archivo_de_reserva = archivo_de_reserva
        self.al_hablar = al_hablar or (lambda empieza: None)
        self.velocidad = velocidad or (lambda: 1.0)
        self.socket = pathlib.Path(socket) if socket else None
        self.modelo = pathlib.Path(modelo) if modelo else MODELO
        self.modelo_natural = pathlib.Path(modelo_natural) if modelo_natural else MODELO_NATURAL
        self.preferencia = preferencia or (lambda: "auto")   # la voz que pidió la persona
        self.cola, self.tarea, self.proceso, self.escritor = [], None, None, None
        self.vuelta = 0
        self.reparar = reparar or reparar_servicio   # (reiniciar) → True si levantó algo
        self.fallos = 0                  # frases seguidas que no sonaron
        self.ultimo_reparo = None        # cuándo se intentó levantar el servicio (monotónico)
        self.ultimo_aviso = ("", 0.0)    # (qué falló, cuándo se apuntó): sin llenar el registro
        self.ultimo_error = ""
        self.avance = time.monotonic()   # la última vez que la cola avanzó (ver _atascada)

    def _ruta(self):
        return self.socket or ruta_socket()

    def _pedida(self):
        p = self.preferencia()
        return p if p in PREFERENCIAS else "auto"

    def hay(self):
        """Qué voces hay en el equipo (sin preguntar al servicio)."""
        return {"rapida": self.modelo.is_file(), "natural": self.modelo_natural.is_file()}

    def lista(self):
        """¿Puede hablar? Una voz está en el equipo, hay con qué sonar y su puerta escucha (o, si systemd la dejó
        caer, se puede levantar: Asus 30/11, la frase espera a que se levante en vez de callarse o pasar a la grabada).
        """
        if not (any(self.hay().values()) and shutil.which("pw-play") is not None):
            return False
        if self._ruta().exists():
            return True
        if self.reparar is reparar_servicio and not reparable():
            return False   # fuera de Markai OS: nada que levantar
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return False
        return True

    async def _puerta(self):
        """Su puerta está; si no, se levanta antes de llamar. → True si ya se puede llamar."""
        if self._ruta().exists():
            return True
        self._apuntar("sin su puerta")
        await self._reparar(reiniciar=False)
        return self._ruta().exists()

    def _apuntar(self, que):
        """Al registro, sin el texto: qué falló (el mismo fallo, como mucho cada AVISO_CADA s)."""
        ahora = time.monotonic()
        if que != self.ultimo_aviso[0] or ahora - self.ultimo_aviso[1] > AVISO_CADA:
            registro.warning("la voz del equipo no habló (%s; %d seguidas)", que, self.fallos)
            self.ultimo_aviso = (que, ahora)

    async def _reparar(self, reiniciar):
        """Levanta el servicio (como mucho cada ENTRE_REPAROS s). True si hizo algo: vale la pena probar otra vez."""
        ahora = time.monotonic()
        if self.ultimo_reparo is not None and ahora - self.ultimo_reparo < ENTRE_REPAROS:
            return False
        self.ultimo_reparo = ahora
        try:
            if self.reparar is reparar_servicio:   # la de verdad mira SU puerta (la de las pruebas, otra)
                hecho = bool(await asyncio.to_thread(reparar_servicio, reiniciar, None, self._ruta()))
            else:
                hecho = bool(await asyncio.to_thread(self.reparar, reiniciar))
        except Exception as e:   # noqa: BLE001 — levantarla nunca tumba al núcleo
            registro.warning("no pude levantar la voz del equipo (%s)", type(e).__name__)
            return False
        if hecho:
            registro.warning("levanté la voz del equipo (%s)", "reiniciada" if reiniciar else "su puerta")
        return hecho

    def _atascada(self):
        """Algo en marcha que no avanza hace ATASCO s: se corta (lo que había en la cola, fuera) y se empieza de nuevo."""
        if not self.tarea or self.tarea.done() or time.monotonic() - self.avance < ATASCO:
            return False
        registro.warning("la voz del equipo se atascó: la corto y sigo")
        self.vuelta += 1
        self._matar()
        self.tarea.cancel()
        self.tarea = None
        self.cola.clear()
        return True

    async def estado(self):
        """«¿Qué voz tienes?»: el servicio dice cuál hablaría ahora y cuáles hay. None si no contesta."""
        if not self._ruta().exists():
            return None
        try:
            lector, escritor = await asyncio.wait_for(asyncio.open_unix_connection(str(self._ruta())), 1.0)
            escritor.write((json.dumps({"tipo": "estado", "voz": self._pedida()}) + "\n").encode())
            await escritor.drain()
            r = json.loads(await asyncio.wait_for(lector.readline(), 3.0) or b"null")
            escritor.close()
            return r if isinstance(r, dict) and r.get("ok") else None
        except (OSError, ValueError, asyncio.TimeoutError):
            return None

    def decir(self, texto):
        if not self.lista():
            return False
        self._atascada()
        self.cola.append(texto)
        if not self.tarea or self.tarea.done():
            self.avance = time.monotonic()
            self.tarea = asyncio.ensure_future(self._hablar())
        return True

    def sonar_archivo(self, archivo):
        """Un sonido propio (el pitido del «sí o no») a la cola, detrás de lo que esté diciendo. False si no puede."""
        if shutil.which("pw-play") is None or not archivo:
            return False
        self._atascada()
        self.cola.append(pathlib.Path(archivo))
        if not self.tarea or self.tarea.done():
            self.avance = time.monotonic()
            self.tarea = asyncio.ensure_future(self._hablar())
        return True

    def quitar_archivos(self):
        self.cola[:] = [c for c in self.cola if not isinstance(c, pathlib.Path)]

    async def preparar(self):
        """Que vaya cargando la voz (al empezar un pedido): la primera frase suena antes. No espera ni falla."""
        if not self.lista() or not await self._puerta():
            return False
        try:
            lector, escritor = await asyncio.wait_for(asyncio.open_unix_connection(str(self._ruta())), 1.0)
            escritor.write((json.dumps({"tipo": "preparar", "voz": self._pedida()}) + "\n").encode())
            await escritor.drain()
            await asyncio.wait_for(lector.readline(), 1.0)
            escritor.close()
            return True
        except (OSError, asyncio.TimeoutError):
            self.fallos += 1
            self._apuntar("no contesta al preparar")
            await self._reparar(reiniciar=self.fallos > 1)
            return False

    async def _archivo(self, archivo, vuelta):
        try:
            self.proceso = await asyncio.create_subprocess_exec(
                "pw-play", "--media-role", "Assistant", str(archivo),
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            if vuelta != self.vuelta:
                self.proceso.kill()
            if await asyncio.wait_for(self.proceso.wait(), 10) == 0 and vuelta == self.vuelta:
                self.ultimo_archivo = (str(archivo), time.monotonic())   # JC 30/11: el pitido sonó de verdad
        except (OSError, ProcessLookupError, asyncio.TimeoutError):
            pass
        finally:
            self.proceso = None

    async def _hablar(self):
        self.al_hablar(True)
        en_reserva = False   # lo último lo dijo la voz grabada (esta falló)
        try:
            while self.cola:
                vuelta, texto = self.vuelta, self.cola.pop(0)
                self.avance = time.monotonic()
                if isinstance(texto, pathlib.Path):
                    if en_reserva and self.archivo_de_reserva and self.archivo_de_reserva(texto):
                        continue   # el pitido, detrás de la voz que dijo la pregunta
                    await self._archivo(texto, vuelta)
                    continue
                ok = await self._una(texto, vuelta)
                if not ok and vuelta == self.vuelta:
                    # JC 28/11: no se queda callada. Se levanta el servicio y esa frase se prueba otra vez
                    self.fallos += 1
                    self._apuntar(self.ultimo_error or "falló")
                    if await self._reparar(reiniciar=self.fallos > 1) \
                            and vuelta == self.vuelta:
                        self.avance = time.monotonic()
                        ok = await self._una(texto, vuelta)
                if ok:
                    if self.fallos and vuelta == self.vuelta:
                        registro.warning("la voz del equipo vuelve a hablar (tras %d fallos)", self.fallos)
                        self.fallos = 0
                    en_reserva = False
                elif vuelta == self.vuelta:
                    en_reserva = bool(self.de_reserva(texto))
        finally:
            self.al_hablar(False)

    async def _una(self, texto, vuelta):
        """Dice una frase. True si sonó (o se calló a propósito); False si la voz del equipo falló antes de sonar."""
        dicho = para_oir(texto)
        if not dicho:
            return True   # solo un emoji: no hay nada que decir
        sono, escritor = False, None
        self.ultimo_error = ""
        try:
            if not await self._puerta():
                self.ultimo_error = "sin su puerta"
                return False
            velocidad = float(self.velocidad() or 1.0)
            lector, escritor = await asyncio.wait_for(asyncio.open_unix_connection(str(self._ruta()), limit=1 << 16),
                                                      2.0)
            self.escritor = escritor
            escritor.write((json.dumps({"tipo": "decir", "texto": dicho, "velocidad": velocidad,
                                        "voz": self._pedida()}, ensure_ascii=False) + "\n").encode())
            await escritor.drain()
            tasa = None
            while vuelta == self.vuelta:
                # la primera vez carga la voz (~1,3 s en el Asus) y fabrica el primer trozo (la natural, la primera vez
                # en el equipo, además se mide: unos segundos más)
                cabeza = json.loads(await asyncio.wait_for(lector.readline(), 25) or b"null")
                if not isinstance(cabeza, dict) or not cabeza.get("ok"):
                    self.ultimo_error = f"el servicio dijo {str((cabeza or {}).get('error'))[:40]}"
                    raise OSError(self.ultimo_error)
                if cabeza.get("fin"):
                    break
                n = cabeza.get("bytes")
                if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 50_000_000:
                    raise ValueError("trozo raro")
                audio = await asyncio.wait_for(lector.readexactly(n), 15)
                self.avance = time.monotonic()
                if vuelta != self.vuelta:
                    break
                if self.proceso is None or tasa != cabeza.get("tasa"):
                    await self._cerrar_reproductor(vuelta)
                    tasa = int(cabeza.get("tasa") or 22050)   # 22 050 (davefx) o 24 000 (Kokoro)
                    self.proceso = await asyncio.create_subprocess_exec(
                        # --raw (Asus 30/11): con PipeWire 1.6 «-» sin --raw lo lee como un archivo de sonido
                        # («Format not recognised») y no suena nada
                        "pw-play", "--media-role", "Assistant", "--raw", "--rate", str(tasa), "--channels", "1",
                        "--format", "s16", "-", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL)
                self.proceso.stdin.write(audio)
                await asyncio.wait_for(self.proceso.stdin.drain(), ESCRIBIR)   # pw-play colgado: no espera siempre
                sono = True
            await self._cerrar_reproductor(vuelta)
            return True
        except (OSError, ValueError, ConnectionError, asyncio.TimeoutError, asyncio.IncompleteReadError,
                AttributeError) as e:
            if isinstance(e, asyncio.TimeoutError):
                self._matar()   # lo que se quedó colgado, fuera (lo siguiente abre otro reproductor)
            if vuelta != self.vuelta or sono:
                return True   # se calló a propósito, o ya sonó una parte: no se repite con otra voz
            if not self.ultimo_error.startswith("el servicio dijo"):
                self.ultimo_error = type(e).__name__
            return False
        finally:
            if escritor:
                try:
                    escritor.close()
                except (OSError, RuntimeError):
                    pass
            self.escritor = None
            if self.proceso and vuelta != self.vuelta:
                self._matar()

    async def _cerrar_reproductor(self, vuelta):
        """Termina lo que suena (deja que acabe de sonar, salvo «para»)."""
        proceso, self.proceso = self.proceso, None
        if not proceso:
            return
        try:
            if proceso.stdin and not proceso.stdin.is_closing():
                proceso.stdin.close()
            if vuelta == self.vuelta:
                self.proceso = proceso   # sigue contando como «suena» mientras acaba
                try:
                    await asyncio.wait_for(proceso.wait(), 60)
                except asyncio.TimeoutError:
                    proceso.kill()
            else:
                proceso.kill()
        except (OSError, ProcessLookupError):
            pass
        finally:
            self.proceso = None

    def _matar(self):
        if self.proceso and self.proceso.returncode is None:
            try:
                self.proceso.kill()
            except ProcessLookupError:
                pass

    def callar(self):
        self.vuelta += 1
        self.cola.clear()
        if self.escritor:   # cuelga el pedido: el servicio deja de fabricar lo que falta
            try:
                self.escritor.close()
            except (OSError, RuntimeError):
                pass
        self._matar()
