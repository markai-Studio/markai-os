# SPDX-License-Identifier: GPL-3.0-or-later
"""reposo · el protector de pantalla temporal (JC 20/11: «no hay protector de pantalla antes de suspender»).

Tras N minutos sin tocar nada (2 por defecto; menos si Plasma oscurece, bloquea o suspende antes), la barra enseña un
protector animado (v3/cara/qml/Reposo.qml + Protector*.qml, uno por archivo). Cualquier tecla o movimiento lo quita.

Quién dice «sin tocar nada»: el propio compositor (KWin), con el protocolo estándar de Wayland ext-idle-notify-v1
(el mismo que usan swayidle y Plasma). Se habla con él directamente por su socket, en Python puro, sin programas
nuevos ni C++: se pide «avísame tras N ms sin actividad» y KWin manda «idled» y, al volver, «resumed». Esperar no
gasta nada (el socket duerme). Ese aviso respeta lo que pide no apagar la pantalla (un vídeo, una presentación):
mientras haya un vídeo, no sale el protector.

Seguridad (CLAUDE.md: nada con la pantalla bloqueada): nunca se pide quitar, retrasar ni inhibir el bloqueo, el
oscurecer ni la suspensión de Plasma; el protector es una ventana más, que el bloqueo tapa. Antes de enseñarlo se
mira si la pantalla está bloqueada, y mientras se ve se vuelve a mirar cada 5 s: bloqueada, se quita (no se anima
detrás del bloqueo).

Ajustes de cada persona (opcional): ~/.config/markai/protector.json  {"activo": true, "minutos": 2, "cual": "Onde"}

Cuáles (JC 22/11, los de diseño): Onde (de serie: agua negra con la esfera, un shader vivo), Corona y Risonanza (bucles
de vídeo H.264) y Esfera (el primero, el de prueba). Se eligen diciendo «pon el protector Corona» o «cambia el
protector» (rapido.PROTECTOR → elegir) o desde «configura». Con la pantalla apagada por Plasma, el protector se queda
quieto (cero cuadros, el vídeo en pausa): `apaga_pantalla` y «quieto» en _vigilar.
La pantalla de bloqueo de Plasma y su fondo NO se cambian (diseño mandó también un plugin org.markai.os.protettore y
Onde para LockScreenUi.qml): el bloqueo es una pieza de seguridad que tiene que abrir siempre, con la pantalla
bloqueada no se anima nada (CLAUDE.md) y sus bucles 4K H.265 se descodificarían por software en el Asus. El bloqueo
sigue con la imagen fija de siempre.
"""
import asyncio
import json
import logging
import os
import pathlib
import re
import shutil
import struct
import sys

registro = logging.getLogger("markai.nucleo")

MINUTOS = 2.0                 # por defecto
PROTECTORES = ("Onde", "Corona", "Risonanza", "Esfera")   # el orden de «cambia el protector»; el primero, de serie
DE_SERIE = PROTECTORES[0]
# lo que se le puede decir para cada uno (sin tildes, como rutas.normal)
NOMBRES = {"onde": "Onde", "ondas": "Onde", "onda": "Onde", "agua": "Onde",
           "corona": "Corona", "eclipse": "Corona",
           "risonanza": "Risonanza", "resonancia": "Risonanza", "anillos": "Risonanza",
           "esfera": "Esfera", "bola": "Esfera"}
APAGA_DE_SERIE = 600          # s: Plasma 6 apaga la pantalla a los 10 min (enchufado) si nadie lo cambió
MINIMO, MAXIMO = 1.0, 10.0    # minutos
CUALES = re.compile(r"[A-Z][A-Za-z]{1,30}")   # Protector<Cual>.qml (Esfera, …): solo letras, nada de rutas
_CONFIG = lambda: pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config"))   # noqa: E731


# ---------- cuándo ----------
def ajustes():
    try:
        d = json.loads((_CONFIG() / "markai" / "protector.json").read_text())
    except (OSError, ValueError):
        d = {}
    return d if isinstance(d, dict) else {}


def tiempos_de_plasma(config=None):
    """Lo primero que hace Plasma al estar quieto (oscurecer, apagar la pantalla, suspender o bloquear), en segundos,
    si la persona lo cambió (los archivos solo guardan lo que no es de serie). None si no hay nada."""
    config = pathlib.Path(config or _CONFIG())
    tiempos = []
    try:
        texto = (config / "powerdevilrc").read_text(errors="ignore")
        tiempos += [int(s) for s in re.findall(
            r"^(?:DimDisplay|TurnOffDisplay|AutoSuspend)IdleTimeoutSec\s*=\s*(\d+)", texto, re.M)]
    except OSError:
        pass
    try:
        texto = (config / "kscreenlockerrc").read_text(errors="ignore")
        if not re.search(r"^Autolock\s*=\s*false", texto, re.M):
            tiempos += [int(m) * 60 for m in re.findall(r"^Timeout\s*=\s*(\d+)", texto, re.M)]
    except OSError:
        pass
    tiempos = [t for t in tiempos if t > 0]
    return min(tiempos) if tiempos else None


def segundos(config=None, ajuste=None):
    """Cuándo sale el protector: lo que pida la persona (1–10 min) o 2 min; y siempre 1 min antes de que Plasma
    oscurezca, bloquee o suspenda (si eso es antes de 2 min, a la mitad), para que se vea."""
    ajuste = ajustes() if ajuste is None else ajuste
    try:
        quiere = float(ajuste.get("minutos", MINUTOS))
    except (TypeError, ValueError):
        quiere = MINUTOS
    s = max(MINIMO, min(MAXIMO, quiere)) * 60
    plasma = tiempos_de_plasma(config)
    if plasma:
        s = min(s, plasma - 60 if plasma >= 120 else plasma / 2)
    return max(15.0, s)


def activo(ajuste=None):
    ajuste = ajustes() if ajuste is None else ajuste
    return ajuste.get("activo", True) is not False


def cual(ajuste=None):
    ajuste = ajustes() if ajuste is None else ajuste
    c = str(ajuste.get("cual", DE_SERIE))
    return c if CUALES.fullmatch(c) else DE_SERIE


def elegir(nombre=None):
    """Guarda qué protector sale (y lo deja encendido). `nombre`: uno de NOMBRES («corona», «resonancia»…) o None para
    el siguiente de la lista. Devuelve el elegido (Onde, Corona…), o None si el nombre no es de ninguno."""
    ajuste = ajustes()
    if nombre is None:
        ahora = cual(ajuste)
        elegido = PROTECTORES[(PROTECTORES.index(ahora) + 1) % len(PROTECTORES)] if ahora in PROTECTORES else DE_SERIE
    else:
        elegido = NOMBRES.get(str(nombre).strip().lower())
        if not elegido:
            return None
    ajuste.update(cual=elegido, activo=True)
    carpeta = _CONFIG() / "markai"
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / "protector.json"
    temporal = archivo.with_name(f".protector.json.{os.getpid()}.tmp")   # de una vez: un corte no deja un archivo roto
    temporal.write_text(json.dumps(ajuste))
    os.replace(temporal, archivo)
    return elegido


def apaga_pantalla(config=None):
    """Cuándo apaga Plasma la pantalla o suspende (s sin actividad): lo que puso la persona o, si no, el de serie."""
    config = pathlib.Path(config or _CONFIG())
    try:
        texto = (config / "powerdevilrc").read_text(errors="ignore")
        tiempos = [int(s) for s in re.findall(r"^(?:TurnOffDisplay|AutoSuspend)IdleTimeoutSec\s*=\s*(\d+)", texto, re.M)]
    except OSError:
        tiempos = []
    tiempos = [t for t in tiempos if t > 0]
    return min(tiempos) if tiempos else APAGA_DE_SERIE


# ---------- con qué fondo ----------
FONDOS_VIVOS = {"contraluz": "Markai", "obsidiana": "Markai-Obsidiana", "trazo": "Markai-Trazo", "alba": "Markai-Alba",
                "campo": "Markai-Campo", "duna": "Markai-Duna", "eclipse": "Markai-Eclipse",
                "monolito": "Markai-Monolito", "pulso": "Markai-Pulso"}   # como fondo-vivo/…/fondos.js
FONDOS = pathlib.Path(os.environ.get("MARKAI_FONDOS", "/usr/share/wallpapers"))
_IMAGEN = re.compile(r"\.(?:jpe?g|png|webp)$", re.I)


def _de_paquete(carpeta):
    """Un fondo de Plasma (carpeta con contents/images/AnchoxAlto.jpg): el de 1920×1080 o el primero."""
    imagenes = carpeta / "contents" / "images"
    try:
        hay = sorted(p for p in imagenes.iterdir() if _IMAGEN.search(p.name))
    except OSError:
        return None
    for p in hay:
        if p.name.startswith("1920x1080"):
            return p
    return hay[0] if hay else None


def fondo_actual(config=None):
    """La imagen del escritorio (fija) como file://, para el protector oscurecido encima. «» si no se encuentra."""
    config = pathlib.Path(config or _CONFIG())
    try:
        texto = (config / "plasma-org.kde.plasma.desktop-appletsrc").read_text(errors="ignore")
    except OSError:
        texto = ""
    candidatos = []
    for m in re.finditer(r"^Video\s*=\s*([a-z]+)\s*$", texto, re.M):   # el fondo vivo de Markai: su imagen fija
        if m.group(1) in FONDOS_VIVOS:
            candidatos.append(FONDOS / FONDOS_VIVOS[m.group(1)])
    for m in re.finditer(r"^Image\s*=\s*(\S.*?)\s*$", texto, re.M):
        valor = m.group(1)
        candidatos.append(pathlib.Path(valor[7:] if valor.startswith("file://") else valor))
    candidatos.append(FONDOS / "Markai")   # el de serie
    for c in candidatos:
        if c.is_dir():
            c = _de_paquete(c)
        if c and c.is_file() and _IMAGEN.search(c.name):
            return c.resolve().as_uri()
    return ""


# ---------- KWin: «lleva N ms sin actividad» (Wayland, ext-idle-notify-v1) ----------
def socket_wayland():
    nombre = os.environ.get("WAYLAND_DISPLAY") or "wayland-0"
    ruta = pathlib.Path(nombre) if nombre.startswith("/") else pathlib.Path(os.environ.get("XDG_RUNTIME_DIR", "/nonexistent")) / nombre
    return ruta if ruta.exists() else None


def _cadena(texto):
    b = texto.encode() + b"\0"
    return struct.pack("<I", len(b)) + b + b"\0" * (-len(b) % 4)


def _leer_cadena(datos, i):
    n = struct.unpack_from("<I", datos, i)[0]
    return datos[i + 4:i + 4 + n - 1].decode(errors="replace"), i + 4 + n + (-n % 4)


class SinProtocolo(Exception):
    pass


class Inactividad:
    """Un cliente Wayland mínimo: lo justo para pedir el aviso de inactividad. Ids: 1 pantalla, 2 registro,
    3 sincronía, 4 asiento, 5 avisador, 6 aviso."""

    def __init__(self, ruta, milisegundos):
        self.ruta, self.ms = ruta, int(milisegundos)
        self.escritor = None

    def _pedir(self, objeto, codigo, carga=b""):
        self.escritor.write(struct.pack("<II", objeto, ((8 + len(carga)) << 16) | codigo) + carga)

    async def _evento(self, lector):
        objeto, x = struct.unpack("<II", await lector.readexactly(8))
        carga = await lector.readexactly((x >> 16) - 8)
        if objeto == 1 and x & 0xFFFF == 0:   # wl_display.error
            _, codigo = struct.unpack_from("<II", carga)
            raise ConnectionError(f"wayland: error {codigo} ({_leer_cadena(carga, 8)[0]})")
        return objeto, x & 0xFFFF, carga

    async def avisos(self):
        """Va dando True («idled», quieto) y False («resumed», volvió) mientras dure la conexión."""
        lector, self.escritor = await asyncio.open_unix_connection(str(self.ruta))
        try:
            self._pedir(1, 1, struct.pack("<I", 2))   # wl_display.get_registry → 2
            self._pedir(1, 0, struct.pack("<I", 3))   # wl_display.sync → 3 (al acabar la lista de globales)
            globales = {}
            while True:
                objeto, codigo, carga = await self._evento(lector)
                if objeto == 2 and codigo == 0:   # wl_registry.global(name, interface, version)
                    nombre = struct.unpack_from("<I", carga)[0]
                    interfaz, i = _leer_cadena(carga, 4)
                    globales.setdefault(interfaz, (nombre, struct.unpack_from("<I", carga, i)[0]))
                elif objeto == 3 and codigo == 0:
                    break
            if "ext_idle_notifier_v1" not in globales or "wl_seat" not in globales:
                raise SinProtocolo("el compositor no ofrece ext_idle_notifier_v1")
            for nuevo, interfaz in ((4, "wl_seat"), (5, "ext_idle_notifier_v1")):   # wl_registry.bind (versión 1)
                self._pedir(2, 0, struct.pack("<I", globales[interfaz][0]) + _cadena(interfaz) + struct.pack("<II", 1, nuevo))
            # ext_idle_notifier_v1.get_idle_notification(id, timeout, seat): respeta lo que pide no apagar (vídeos)
            self._pedir(5, 1, struct.pack("<III", 6, self.ms, 4))
            await self.escritor.drain()
            while True:
                objeto, codigo, _ = await self._evento(lector)
                if objeto == 6 and codigo in (0, 1):
                    yield codigo == 0
        finally:
            self.escritor.close()


# ---------- ¿está bloqueada? (además de logind: lo que dice el propio bloqueo de Plasma) ----------
async def bloqueo_de_plasma():
    if not shutil.which("gdbus"):
        return False
    try:
        p = await asyncio.create_subprocess_exec(
            "gdbus", "call", "--session", "--dest", "org.freedesktop.ScreenSaver", "--object-path", "/ScreenSaver",
            "--method", "org.freedesktop.ScreenSaver.GetActive",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        salida, _ = await asyncio.wait_for(p.communicate(), 2)
        return b"true" in salida
    except (OSError, TimeoutError, asyncio.TimeoutError):
        return False


class Reposo:
    """Junta el aviso de KWin con la barra: enseña o quita el protector. `enviar` manda a la cara; `bloqueada` y
    `ocupado` son corrutina y función del núcleo (con la pantalla bloqueada, o el agente hablando o trabajando, no)."""

    REVISAR = 5.0   # s entre miradas al bloqueo mientras se ve

    def __init__(self, enviar, bloqueada, ocupado=lambda: False, hay_cara=lambda: True):
        self.enviar, self.bloqueada, self.ocupado, self.hay_cara = enviar, bloqueada, ocupado, hay_cara
        self.quieto = False
        self.visible = False
        self._vigia = None

    async def _bloqueada(self):
        return await self.bloqueada() or await bloqueo_de_plasma()

    async def quieto_ya(self):
        """KWin: lleva N minutos sin actividad. Si se puede, se enseña; si no (ocupado), se reintenta cada 30 s."""
        self.quieto = True
        empezo = asyncio.get_running_loop().time()   # KWin avisa a los segundos() de estar quieto
        while self.quieto and not self.visible:
            if not self.ocupado() and self.hay_cara() and not await self._bloqueada():
                ajuste = ajustes()
                if not activo(ajuste):
                    return
                fondo = await asyncio.to_thread(fondo_actual)
                if not self.quieto:   # se movió mientras se buscaba el fondo
                    return
                self.visible = True
                self.enviar({"tipo": "protector", "accion": "muestra", "cual": cual(ajuste), "fondo": fondo})
                registro.info("protector de pantalla: sale")
                # con la pantalla apagada no se anima (el vídeo y el shader gastarían sin que nadie mire)
                quieto_en = max(0.0, apaga_pantalla() - segundos(ajuste=ajuste)
                                - (asyncio.get_running_loop().time() - empezo))
                self._vigia = asyncio.ensure_future(self._vigilar(quieto_en))
                return
            await asyncio.sleep(30)

    async def _vigilar(self, quieto_en=None):
        """Cada 5 s: bloqueada, se quita. Y cuando Plasma apaga la pantalla (`quieto_en` s después de salir), se le
        dice que se quede quieto (cero cuadros; si la pantalla vuelve sin tocar nada, se ve la última imagen)."""
        reloj = asyncio.get_running_loop().time
        desde, quedo = reloj(), False
        while self.visible:
            await asyncio.sleep(self.REVISAR)
            if self.visible and await self._bloqueada():
                registro.info("protector de pantalla: pantalla bloqueada, se quita")
                self.quitar()
            elif self.visible and not quedo and quieto_en is not None and reloj() - desde >= quieto_en:
                quedo = True
                registro.info("protector de pantalla: Plasma apagó la pantalla, se queda quieto")
                self.enviar({"tipo": "protector", "accion": "quieto"})

    def volvio(self):
        self.quieto = False
        self.quitar()

    def quitar(self):
        if self.visible:
            self.visible = False
            self.enviar({"tipo": "protector", "accion": "quita"})
        if self._vigia and not self._vigia.done() and self._vigia is not asyncio.current_task():
            self._vigia.cancel()
        self._vigia = None

    async def vivir(self):
        """Mientras dure la sesión: pide el aviso a KWin y lo atiende. Sin Wayland o sin el protocolo, no hace nada."""
        if not sys.platform.startswith("linux"):
            return
        espera = 5
        while True:
            ruta = socket_wayland()
            if ruta:
                try:
                    ms = segundos() * 1000
                    registro.info("protector de pantalla: a los %.0f s sin actividad", ms / 1000)
                    async for quieto in Inactividad(ruta, ms).avisos():
                        espera = 5
                        if quieto:
                            asyncio.ensure_future(self.quieto_ya())
                        else:
                            self.volvio()
                except SinProtocolo as e:
                    registro.info("protector de pantalla: no disponible (%s)", e)
                    return
                except (OSError, ConnectionError, asyncio.IncompleteReadError, struct.error) as e:
                    registro.info("protector de pantalla: sin conexión con el compositor (%s)", type(e).__name__)
                self.volvio()
            await asyncio.sleep(espera)
            espera = min(300, espera * 2)


async def _probar(segundos_visible):
    """Para medir en el equipo (con medir.sh de la cara al lado): enseña el protector N s y lo quita."""
    from nucleo import ruta_socket
    _, escritor = await asyncio.open_unix_connection(ruta_socket())
    # solo vale con el núcleo en modo prueba (MARKAI_PRUEBA=1): en el producto nadie de fuera saca el protector
    for msg in ({"tipo": "hola", "soy": "prueba"}, {"tipo": "protector", "accion": "muestra"}):
        escritor.write((json.dumps(msg) + "\n").encode())
    await escritor.drain()
    print(f"protector: {segundos_visible:.0f} s (una tecla o el ratón lo quitan antes)")
    await asyncio.sleep(segundos_visible)
    escritor.write(b'{"tipo": "protector", "accion": "quita"}\n')
    await escritor.drain()
    escritor.close()


if __name__ == "__main__":   # MARKAI_PRUEBA=1 (en el núcleo) · python3 reposo.py --probar [segundos]   ·   python3 reposo.py (cuándo saldría)
    if len(sys.argv) > 1 and sys.argv[1] == "--probar":
        asyncio.run(_probar(float(sys.argv[2]) if len(sys.argv) > 2 else 30))
    else:
        print(f"sale a los {segundos():.0f} s sin actividad · fondo: {fondo_actual() or '(oscuro)'} · "
              f"wayland: {socket_wayland() or 'no'}")
