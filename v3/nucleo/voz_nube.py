# SPDX-License-Identifier: GPL-3.0-or-later
"""voz_nube.py · la voz de ElevenLabs con la cuenta de la persona (JC 13/11: «conectar mi Eleven Labs, ya tendría una
voz mucho mejor»).

Nivel de voz por encima de la grabada: dice TODO (no solo las frases fijas), con una voz natural. Habla mientras llega
(el audio se pide en trozos y suena al momento, sin esperar a la frase entera). La llave está en el llavero
(«elevenlabs») y nunca pasa por el modelo, el historial ni el registro; la voz elegida, en voz.json (no es secreto).
Si algo falla (sin internet, sin saldo), esa frase la dice la voz del equipo (voz_equipo.py) o, si no está, la grabada,
y se avisa una vez en el registro. Sin internet ni se intenta (JC 26/11: no se espera a que la red falle).
Lo privado (correo leído, notas) no sale: el núcleo no se lo manda (ElevenLabs guarda lo que lee).
JC 28/11 («a veces sí y a veces no»): si ElevenLabs dice que la llave no vale o que no queda saldo, se deja de probar un
rato (DESCANSO) y habla la del equipo al momento, sin esperar 8 s por frase; y si el reproductor se cuelga, se corta.
"""
import asyncio
import json
import logging
import os
import pathlib
import shutil
import time
import urllib.error
import urllib.request

registro = logging.getLogger("markai.voz_nube")
CONFIG = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "markai" / "voz.json"
API = "https://api.elevenlabs.io/v1"
MODELO = "eleven_flash_v2_5"   # el rápido y barato (~75 ms), habla español
TASA = 24000
PAGINA = "https://elevenlabs.io/app/settings/api-keys"
DESCANSO = 600.0   # s sin probar ElevenLabs tras «llave mala» o «sin saldo» (401, 402, 403, 429)
ATASCO = 45.0      # s sin avanzar con algo en la cola: atascada (se corta y se empieza de nuevo)
ESCRIBIR = 10.0    # s como mucho para pasarle audio a pw-play


def elegida():
    """La voz apuntada en voz.json (o None: sin ElevenLabs)."""
    try:
        datos = json.loads(CONFIG.read_text())
        return datos.get("voz") if datos.get("proveedor") == "elevenlabs" else None
    except (OSError, ValueError):
        return None


def elegir_voz(llave):
    """→ (True | False | None, id de voz). Pide la lista de voces (no gasta saldo) y elige una que hable español
    latino si la hay; si no, la primera. False = la llave no vale; None = no se pudo saber."""
    pedido = urllib.request.Request(API + "/voices", headers={"xi-api-key": llave, "User-Agent": "markai-libre"})
    try:
        with urllib.request.urlopen(pedido, timeout=10) as r:
            voces = json.loads(r.read(4_000_000) or b"{}").get("voices", [])
    except urllib.error.HTTPError as e:
        return (False if e.code in (401, 403) else None), None
    except (OSError, ValueError):
        return None, None

    def puntos(v):
        etiquetas = " ".join(str(x) for x in (v.get("labels") or {}).values()).lower()
        return sum(p in etiquetas for p in ("latin", "colombi", "mexic", "spanish", "español", "es-419"))
    voces = [v for v in voces if isinstance(v, dict) and v.get("voice_id")]
    if not voces:
        return True, None
    return True, max(voces, key=puntos)["voice_id"]


def apuntar(voz, carpeta=None):
    ruta = pathlib.Path(carpeta) / "voz.json" if carpeta else CONFIG
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps({"proveedor": "elevenlabs", "voz": voz}))


class VozNube:
    def __init__(self, leer_llave, de_reserva, al_hablar=None, archivo_de_reserva=None, velocidad=None, hay_red=None):
        self.ultimo_archivo = ("", 0.0)   # lo último que sonó de verdad (y cuándo): el pitido del «sí o no»
        self.leer_llave = leer_llave              # async () → llave o None
        self.de_reserva = de_reserva              # (texto) → la dice la voz grabada si puede (True si va a sonar)
        # (archivo) → lo pone en la cola de la voz de reserva, detrás de lo que dice (True si va a sonar)
        self.archivo_de_reserva = archivo_de_reserva
        self.al_hablar = al_hablar or (lambda empieza: None)
        self.velocidad = velocidad or (lambda: 1.0)   # «habla más despacio» (ElevenLabs acepta de 0,7 a 1,2)
        self.hay_red = hay_red                        # () → ¿hay internet? (puente.hay_internet: NetworkManager)
        self.cola, self.tarea, self.proceso, self.respuesta = [], None, None, None
        self.vuelta = 0
        self.descanso_hasta = 0.0        # hasta cuándo no se prueba (llave mala o sin saldo)
        self.ultimo_aviso = ("", 0.0)
        self.avance = time.monotonic()

    def lista(self):
        return elegida() is not None and shutil.which("pw-play") is not None

    def _atascada(self):
        if not self.tarea or self.tarea.done() or time.monotonic() - self.avance < ATASCO:
            return
        registro.warning("ElevenLabs se atascó: lo corto y sigo")
        self.callar()
        self.tarea.cancel()
        self.tarea = None

    def _apuntar(self, que):
        ahora = time.monotonic()
        if que != self.ultimo_aviso[0] or ahora - self.ultimo_aviso[1] > 300:
            registro.warning("ElevenLabs no habló (%s): habla la voz del equipo", que)
            self.ultimo_aviso = (que, ahora)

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
        """Un sonido propio (el pitido del «sí o no») a la cola, detrás de lo que esté diciendo: suena pegado a la
        pregunta (JC 24/11). False si no puede sonar."""
        if shutil.which("pw-play") is None:
            return False
        self.cola.append(pathlib.Path(archivo))
        if not self.tarea or self.tarea.done():
            self.tarea = asyncio.ensure_future(self._hablar())
        return True

    def quitar_archivos(self):
        self.cola[:] = [c for c in self.cola if not isinstance(c, pathlib.Path)]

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
        en_reserva = False   # lo último lo está diciendo la voz de reserva (ElevenLabs falló)
        try:
            while self.cola:
                vuelta, texto = self.vuelta, self.cola.pop(0)
                self.avance = time.monotonic()
                if isinstance(texto, pathlib.Path):
                    # Revisión 24/11: si la pregunta la dice la voz de reserva, el pitido va en SU cola, detrás de
                    # ella; si no, sonaba (y el micro se abría) mientras aún se decía la pregunta
                    if en_reserva and self.archivo_de_reserva and self.archivo_de_reserva(texto):
                        continue
                    await self._archivo(texto, vuelta)
                    continue
                if await self._una(texto, vuelta):
                    en_reserva = False
                elif vuelta == self.vuelta:
                    en_reserva = bool(self.de_reserva(texto))
        finally:
            self.al_hablar(False)

    async def _una(self, texto, vuelta):
        if time.monotonic() < self.descanso_hasta:
            return False   # la llave no valía o no quedaba saldo: un rato sin probar (habla la del equipo ya)
        if self.hay_red and not await asyncio.to_thread(self.hay_red):
            return False   # sin internet: la dice la voz del equipo, sin esperar a que falle la red
        llave, voz = await self.leer_llave(), elegida()
        if not llave or not voz:
            return False
        pedido = {"text": texto[:2000], "model_id": MODELO, "language_code": "es"}
        velocidad = float(self.velocidad() or 1.0)
        if abs(velocidad - 1.0) > 0.01:
            pedido["voice_settings"] = {"speed": round(min(1.2, max(0.7, velocidad)), 2)}
        cuerpo = json.dumps(pedido).encode()
        pedido = urllib.request.Request(f"{API}/text-to-speech/{voz}/stream?output_format=pcm_{TASA}", data=cuerpo,
                                        headers={"xi-api-key": llave, "Content-Type": "application/json",
                                                 "User-Agent": "markai-libre"})
        del llave
        try:
            respuesta = await asyncio.to_thread(urllib.request.urlopen, pedido, timeout=8)
        except (OSError, ValueError) as e:
            codigo = getattr(e, "code", None)
            if codigo in (401, 402, 403, 429):
                self.descanso_hasta = time.monotonic() + DESCANSO
            self._apuntar(str(codigo or type(e).__name__))
            return False
        self.respuesta = respuesta
        try:
            if vuelta != self.vuelta:
                return True
            self.proceso = await asyncio.create_subprocess_exec(
                # --raw (Asus 30/11): con PipeWire 1.6, «-» sin --raw no suena («Format not recognised»)
                "pw-play", "--media-role", "Assistant", "--raw", "--rate", str(TASA), "--channels", "1", "--format",
                "s16", "-",
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            while vuelta == self.vuelta:
                trozo = await asyncio.to_thread(respuesta.read, 4800)   # 0,1 s de audio
                if not trozo:
                    break
                self.avance = time.monotonic()
                self.proceso.stdin.write(trozo)
                await asyncio.wait_for(self.proceso.stdin.drain(), ESCRIBIR)
            if self.proceso.stdin and not self.proceso.stdin.is_closing():
                self.proceso.stdin.close()
            if vuelta == self.vuelta:
                try:
                    await asyncio.wait_for(self.proceso.wait(), 30)
                except asyncio.TimeoutError:   # el reproductor se quedó colgado: se corta (ya sonó)
                    self.proceso.kill()
            return True
        except (OSError, ValueError, ConnectionError, AttributeError, asyncio.TimeoutError):
            if self.proceso and self.proceso.returncode is None:
                try:
                    self.proceso.kill()   # colgado: fuera
                except ProcessLookupError:
                    pass
            return vuelta != self.vuelta
        finally:
            self.respuesta = None
            try:
                respuesta.close()
            except OSError:
                pass
            self.proceso = None

    def callar(self):
        self.vuelta += 1
        self.cola.clear()
        if self.respuesta:   # corta la descarga en curso (si no, la siguiente frase esperaba a la red)
            try:
                self.respuesta.close()
            except OSError:
                pass
        if self.proceso and self.proceso.returncode is None:
            try:
                self.proceso.kill()
            except ProcessLookupError:
                pass
