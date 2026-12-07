# SPDX-License-Identifier: GPL-3.0-or-later
"""equipos · «Mis cosas en todos mis equipos» (JC 25/11), con Syncthing (MPL-2.0, paquete «syncthing» de Ubuntu).

Sin nube y sin cuentas: los equipos de la persona se pasan sus carpetas directamente por la red de casa.
  «conecta este computador con mi otro computador»   enseña el código de este equipo (las 14 primeras letras de su
                                                      ID de Syncthing, más un QR con el ID entero para el celular) y
                                                      busca en la red 10 minutos. La primera vez pregunta qué carpetas
                                                      (Documentos e Imágenes, o una de las dos).
  En el otro equipo, lo mismo: ve este en la red y pregunta «¿Conecto este equipo con …? Le pasaré tus …» (con el
  botón, como emparejar el celular). Aquí llega su petición y se pregunta igual: sí en los dos lados. Con las dos
  carpetas puestas, antes se pregunta qué se le pasa a ese equipo (lo primero, solo Imágenes: lo normal en un celular).
  «conecta con el código ABCD234-EFGH567»            lo mismo, eligiendo ese (14 letras; con dos parecidos, ninguno).
  «qué equipos tengo conectados»                     la lista, con si están conectados ahora y cómo van las carpetas.
  «desconecta el portátil»                           lo quita de la lista (sus archivos se quedan donde están).
  «sincroniza también Imágenes» / «deja de sincronizar Imágenes» / «deja de sincronizar»
  «recupera lo que borré en mis equipos»             dice dónde está la papelera de Mis equipos (30 días).
Seguridad (lo primero):
  - nunca se acepta un equipo solo: solo con el botón, y solo uno que vio Syncthing (VISTOS: lo pone este código,
    nunca la IA). Revisión 26/11: las peticiones de conexión solo se ofrecen si llegaron en los 10 minutos tras pedir
    conectar (fuera de esa ventana, cualquiera en el mismo wifi podía hacer salir la pregunta); las demás se ignoran;
  - como KDE Connect: Syncthing solo anuncia y escucha en las redes donde la persona conectó sus equipos (o en la de
    ahora mientras pide conectar), nunca en una red pública. En otra red se para; si ella pide algo de Mis equipos ahí,
    arranca «callado» (sin anuncios y escuchando solo dentro del equipo);
  - solo red local: sin servidores de anuncio global, sin relevos, sin abrir puertos del router (NAT), sin STUN, sin
    informes de uso ni de fallos y sin buscar versiones nuevas (las trae el sistema);
  - el panel web de Syncthing no escucha en ningún puerto: solo en un socket de la carpeta de la persona (0700), con
    contraseña y clave al azar;
  - si el cortafuegos (ufw) está activo, sus puertos se abren solo para la subred de la conexión de ahora y con el
    botón (como el celular), nunca en una red pública; cada red nueva se pregunta otra vez;
  - lo que llega de otro equipo nunca se ejecuta: sin permisos (ignorePerms) y sin lanzadores (*.desktop), autostart
    ni nada oculto (.config, .local…). Los enlaces simbólicos de las carpetas sincronizadas no los sigue Markai
    (frenos.dentro_de);
  - lo borrado o cambiado en otro equipo va a la papelera de Mis equipos (.stversions, 30 días): nada se pierde por
    sincronizar;
  - los nombres de los equipos los pone quien los tiene: van marcados como de fuera.
Syncthing corre como servicio de la sesión de la persona (markai-equipos.service, sin privilegios), solo cuando la
persona lo pidió; «deja de sincronizar» lo para.
"""
import asyncio
import datetime
import http.client
import json
import os
import pathlib
import re
import secrets
import shutil
import socket
import subprocess
import time
import xml.etree.ElementTree as ET

import frenos
import herramientas
import qr
from herramientas import Resultado

PROGRAMA = "/usr/bin/syncthing"
UNIDAD = "markai-equipos.service"
ID = re.compile(r"^[A-Z2-7]{7}(?:-[A-Z2-7]{7}){7}$")
# Revisión 26/11: el código que se compara son 14 letras (dos grupos del ID, 70 bits): con 7 (35 bits) se podía
# fabricar un ID que empezara igual
LETRAS_CODIGO = 14
CODIGO = re.compile(r"^[A-Z2-7]{14}$")
# lista cerrada: clave → (carpeta XDG, cómo se dice, id de la carpeta en Syncthing, el mismo en todos los equipos)
CARPETAS = {"documentos": ("DOCUMENTS", "Documentos", "markai-documentos"),
            "imagenes": ("PICTURES", "Imágenes", "markai-imagenes")}
DIAS_PAPELERA = "30"
VISTOS = {}          # id → nombre de los equipos que vio Syncthing (pedidos que llegaron o anunciados en la red)
REDES_VISTAS = {}    # como celular.REDES_VISTAS
BUSCA = {"hasta": 0.0, "desde": 0.0}   # la ventana tras «conecta este computador…» (monotonic y reloj de pared)
BUSCA_TOPE = 600.0
MAX_REDES = 5
# Lo que nunca se recibe de otro equipo (revisión 26/11): lanzadores, arranque automático y lo oculto (.config, .local…)
IGNORAR = ["*.desktop", "autostart", ".*"]
SIN_SYNCTHING = "Me falta el programa que une tus equipos. Llega con la próxima actualización de Markai."
SIN_PUERTO = ("No encuentro un puerto libre para tus equipos (del 22000 al 22099): los está usando otro programa o "
              "las demás personas de este computador.")
# Lo que se fuerza en la configuración (nada sale de la red de casa)
OPCIONES = {"globalAnnounceEnabled": False, "relaysEnabled": False, "natEnabled": False, "urAccepted": -1,
            "urSeen": 3, "autoUpgradeIntervalH": 0, "startBrowser": False, "crashReportingEnabled": False,
            "stunKeepaliveStartS": 0, "localAnnounceEnabled": True, "announceLANAddresses": True,
            # el que se conectó por su código («equipo ABCD234») pasa a llamarse como se llama de verdad
            "overwriteRemoteDeviceNamesOnConnect": True}
# Revisión 26/11: «callado», en una red que no es de casa: ni anuncia ni oye anuncios, y escucha solo dentro del equipo
OPCIONES_CALLADO = {**OPCIONES, "localAnnounceEnabled": False, "announceLANAddresses": False}
URL_APP = "https://play.google.com/store/apps/details?id=com.github.catfriend1.syncthingandroid"


def _xml(opciones):
    return {k: ("true" if v is True else "false" if v is False else str(v)) for k, v in opciones.items()}


def casa_st():
    """Donde guarda Syncthing su configuración y sus llaves (solo de la persona)."""
    return pathlib.Path(os.environ.get("MARKAI_EQUIPOS_CASA") or
                        pathlib.Path.home() / ".local" / "share" / "markai" / "equipos")


PUERTOS = range(22000, 22100)   # los que abre el brazo en el cortafuegos (verbos.PUERTOS_EQUIPOS)


def _libre(p):
    """¿Nadie usa ese puerto (tcp y udp)? Se mira con Syncthing parado."""
    for tipo in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        s = socket.socket(socket.AF_INET, tipo)
        try:
            s.bind(("0.0.0.0", p))
        except OSError:
            return False
        finally:
            s.close()
    return True


LIBRE = _libre   # las pruebas ponen uno falso


def puerto(actual=None):
    """Su puerto en la red (22000-22099). Revisión 26/11: con 22000 + (uid - 1000), las personas con uid 1100 o más
    chocaban. Se queda con el que ya tenía si está libre; si no, el de su uid; si no, el primero libre. None si no
    queda ninguno."""
    preferido = PUERTOS[(os.getuid() - 1000) % len(PUERTOS)]
    for p in ([actual] if actual in PUERTOS else []) + [preferido] + list(PUERTOS):
        if LIBRE(p):
            return p
    return None


def codigo(id_):
    """El código que se enseña y se compara: los dos primeros grupos del ID («ABCD234-EFGH567»)."""
    return str(id_ or "")[:LETRAS_CODIGO + 1]


# ───────────────────────── hablar con Syncthing ─────────────────────────
class _PorSocket(http.client.HTTPConnection):
    def __init__(self, ruta, espera):
        super().__init__("localhost", timeout=espera)
        self.ruta = ruta

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self.ruta)
        self.sock = s


def _config():
    try:
        return ET.parse(casa_st() / "config.xml").getroot()
    except (OSError, ET.ParseError):
        return None


def _clave():
    raiz = _config()
    e = raiz.find("gui/apikey") if raiz is not None else None
    return e.text if e is not None and e.text else ""


def _api(metodo, ruta, cuerpo=None, espera=10):
    """(código HTTP, datos) del panel de Syncthing por su socket, o (None, None) si no está."""
    clave = _clave()
    if not clave:
        return None, None
    try:
        c = _PorSocket(str(casa_st() / "gui.sock"), espera)
        c.request(metodo, ruta, body=json.dumps(cuerpo) if cuerpo is not None else None,
                  headers={"X-API-Key": clave, "Content-Type": "application/json"})
        r = c.getresponse()
        datos = r.read(4 * 1024 * 1024)
        c.close()
    except (OSError, http.client.HTTPException):
        return None, None
    try:
        return r.status, json.loads(datos) if datos.strip() else None
    except ValueError:
        return r.status, None


def _correr(argv, espera=20, entrada=None):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=espera, input=entrada,
                           stdin=None if entrada is not None else subprocess.DEVNULL)
        return p.returncode, p.stdout
    except (OSError, subprocess.SubprocessError):
        return None, ""


API = _api        # las pruebas ponen uno falso
CORRER = _correr
FALLO = {"motivo": ""}   # por qué no arrancó la última vez («puerto»), para decirlo claro


def instalado():
    return CORRER is not _correr or shutil.which("syncthing") is not None


def preparar_config(callado_=False):
    """La primera vez crea las llaves y la configuración; siempre deja lo de OPCIONES (u OPCIONES_CALLADO), el panel en
    su socket y el puerto de esta persona (con Syncthing parado: se escribe el archivo)."""
    casa = casa_st()
    casa.mkdir(parents=True, exist_ok=True)
    os.chmod(casa, 0o700)
    archivo = casa / "config.xml"
    if not archivo.exists():
        codigo_, _ = CORRER([PROGRAMA, "generate", f"--home={casa}", "--no-default-folder", "--skip-port-probing",
                             "--gui-user=markai", "--gui-password=-"], 60, entrada=secrets.token_urlsafe(24))
        if codigo_ != 0 or not archivo.exists():
            return False
    try:
        arbol = ET.parse(archivo)
    except (OSError, ET.ParseError):
        return False
    raiz = arbol.getroot()
    gui = raiz.find("gui")
    if gui is None or gui.find("address") is None:
        return False
    gui.set("tls", "false")
    gui.find("address").text = str(casa / "gui.sock")
    opciones = raiz.find("options")
    antes = None
    for viejo in opciones.findall("listenAddress"):
        m = re.search(r":(\d+)$", viejo.text or "")
        antes = antes or (int(m.group(1)) if m else None)
        opciones.remove(viejo)
    p = puerto(antes)
    if p is None:
        FALLO["motivo"] = "puerto"
        return False
    # callado: solo dentro del equipo (el panel sigue en su socket); nadie de la red lo ve ni lo alcanza
    direcciones = (f"tcp://127.0.0.1:{p}",) if callado_ else (f"tcp://0.0.0.0:{p}", f"quic://0.0.0.0:{p}")
    for i, direccion in enumerate(direcciones):
        e = ET.Element("listenAddress")
        e.text = direccion
        opciones.insert(i, e)
    for k, v in _xml(OPCIONES_CALLADO if callado_ else OPCIONES).items():
        e = opciones.find(k)
        if e is None:
            e = ET.SubElement(opciones, k)
        e.text = v
    temporal = archivo.with_name(".config.xml.tmp")
    arbol.write(temporal)
    os.chmod(temporal, 0o600)
    os.replace(temporal, archivo)
    return True


def en_marcha():
    return API("GET", "/rest/system/ping")[0] == 200


ESPERA = 0.25


def callado():
    """¿Está (o arrancaría) callado? Lo dice su configuración."""
    raiz = _config()
    e = raiz.find("options/localAnnounceEnabled") if raiz is not None else None
    return e is not None and e.text == "false"


def _opciones_al_dia(opciones):
    """Revisión 26/11: antes se reescribía la configuración cada 20 s; ahora solo si algo cambió."""
    codigo_, hay = API("GET", "/rest/config/options")
    hay = hay if codigo_ == 200 and isinstance(hay, dict) else {}
    cambia = {k: v for k, v in opciones.items() if hay.get(k) != v}
    if cambia:
        API("PATCH", "/rest/config/options", cambia)


def arrancar(callado_=False):
    """Syncthing en marcha (con las opciones de siempre o, callado_, sin red). True si está."""
    FALLO["motivo"] = ""
    if en_marcha():
        if callado() == callado_:
            _opciones_al_dia(OPCIONES_CALLADO if callado_ else OPCIONES)
            return True
        parar()   # cambia de modo: dónde escucha se escribe con Syncthing parado
        for _ in range(40):
            if not en_marcha():
                break
            time.sleep(ESPERA)
    if not instalado() or not preparar_config(callado_):
        return False
    CORRER(["systemctl", "--user", "start", UNIDAD], 20)
    for _ in range(40):
        if en_marcha():
            return True
        time.sleep(ESPERA)
    return False


def parar():
    CORRER(["systemctl", "--user", "stop", UNIDAD], 20)


def activo():
    """¿La persona ya conectó algún equipo? (entonces Syncthing arranca solo al entrar, lo arranca el núcleo)."""
    raiz = _config()
    return raiz is not None and len(raiz.findall("device")) > 1


def nombres_guardados():
    """Los nombres de los equipos conectados, leídos de su configuración (sin preguntar a Syncthing)."""
    raiz = _config()
    return [_nombre(d.get("name")) for d in raiz.findall("device")] if raiz is not None else []


# ───────────────────────── en qué redes (revisión 26/11) ─────────────────────────
def _ajuste(clave, defecto=None):
    try:
        v = json.loads((frenos.DATOS / "ajustes.json").read_text()).get(clave)
    except (OSError, ValueError, AttributeError):
        return defecto
    return defecto if v is None else v


def _poner_ajuste(clave, valor):
    ajustes = frenos.DATOS / "ajustes.json"
    try:
        d = json.loads(ajustes.read_text())
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    d[clave] = valor
    ajustes.parent.mkdir(parents=True, exist_ok=True)
    temporal = ajustes.with_name(f".ajustes.json.{os.getpid()}.eq")
    temporal.write_text(json.dumps(d))
    os.replace(temporal, ajustes)


def redes_conocidas():
    v = _ajuste("equipos_redes", [])
    return [r for r in v if isinstance(r, str)] if isinstance(v, list) else []


def apuntar_red(nombre):
    redes = redes_conocidas()
    if nombre and nombre not in redes:
        _poner_ajuste("equipos_redes", (redes + [nombre])[-MAX_REDES:])


def buscando():
    return time.monotonic() < BUSCA["hasta"]


def empezar_busqueda():
    BUSCA["hasta"], BUSCA["desde"] = time.monotonic() + BUSCA_TOPE, time.time()


def red_permitida(buscando_=None, correr=None):
    """(se puede usar la red, la red de ahora). Como KDE Connect: solo en las redes donde la persona conectó sus
    equipos, o en la de ahora mientras pide conectar; nunca en una pública ni sin red de casa."""
    import celular
    red = celular.red_actual(correr or celular.CORRER)
    if red is None or red["zona"] in celular.ZONAS_FUERA:
        return False, red
    if buscando() if buscando_ is None else buscando_:
        return True, red
    return red["conexion"] in redes_conocidas(), red


def vigilar(buscando_, correr=None):
    """Lo llama el núcleo cada poco: en una red permitida, Syncthing en marcha (y se apunta la red si hay un equipo
    suyo conectado); en otra, se para si estaba abierto a la red. True si está en marcha y en la red."""
    ok, red = red_permitida(buscando_, correr)
    if not ok:
        if en_marcha() and not callado():
            parar()
        return False
    if not arrancar():
        return False
    if red and any(d["conectado"] for d in conocidos()):
        apuntar_red(red["conexion"])
    return True


# ───────────────────────── lo que sabe Syncthing ─────────────────────────
def mi_id():
    codigo_, datos = API("GET", "/rest/system/status")
    i = (datos or {}).get("myID", "") if codigo_ == 200 and isinstance(datos, dict) else ""
    return i if ID.fullmatch(i or "") else ""


def conocidos():
    """[{"id", "nombre", "conectado"}] de los equipos aceptados (sin este)."""
    yo = mi_id()
    codigo_, lista = API("GET", "/rest/config/devices")
    if codigo_ != 200 or not isinstance(lista, list):
        return []
    _, con = API("GET", "/rest/system/connections")
    conexiones = (con or {}).get("connections", {}) if isinstance(con, dict) else {}
    hay = []
    for d in lista:
        i = str(d.get("deviceID", ""))
        if i and i != yo and ID.fullmatch(i):
            hay.append({"id": i, "nombre": _nombre(d.get("name")) or codigo(i),
                        "conectado": bool((conexiones.get(i) or {}).get("connected"))})
    return hay


def _nombre(texto):
    """El nombre de un equipo (lo pone quien lo tiene): sin saltos ni marcas, corto."""
    t = re.sub(r"[\x00-\x1f\x7f<>«»\"`“”]", "", str(texto or "")).strip()
    return t[:40]


def _hora(texto):
    """La hora de Syncthing (RFC 3339, con nanosegundos) → segundos, o 0."""
    t = re.sub(r"(\.\d{6})\d+", r"\1", str(texto or "")).replace("Z", "+00:00")
    try:
        return datetime.datetime.fromisoformat(t).timestamp()
    except ValueError:
        return 0.0


def pendientes(desde=None):
    """{id: nombre} de los equipos que piden conectarse con este (con desde, solo los que lo pidieron después)."""
    codigo_, datos = API("GET", "/rest/cluster/pending/devices")
    if codigo_ != 200 or not isinstance(datos, dict):
        return {}
    return {i: _nombre((d or {}).get("name")) or codigo(i) for i, d in datos.items() if ID.fullmatch(str(i))
            and (desde is None or _hora((d or {}).get("time")) >= desde)}


def en_la_red():
    """Los ids que Syncthing ve anunciados en la red de casa (sin este ni los ya conocidos)."""
    codigo_, datos = API("GET", "/rest/system/discovery")
    if codigo_ != 200 or not isinstance(datos, dict):
        return []
    ya = {d["id"] for d in conocidos()} | {mi_id()}
    return sorted(i for i in datos if ID.fullmatch(str(i)) and i not in ya)


def carpetas():
    """{clave: {"ruta", "equipos"}} de las carpetas de CARPETAS que ya se sincronizan."""
    codigo_, lista = API("GET", "/rest/config/folders")
    if codigo_ != 200 or not isinstance(lista, list):
        return {}
    por_id = {v[2]: k for k, v in CARPETAS.items()}
    return {por_id[f["id"]]: {"ruta": f.get("path", ""), "equipos": [d.get("deviceID") for d in f.get("devices", [])]}
            for f in lista if f.get("id") in por_id}


def _carpeta(clave, ruta, equipos_):
    return {"id": CARPETAS[clave][2], "label": CARPETAS[clave][1], "path": str(ruta), "type": "sendreceive",
            "devices": [{"deviceID": i} for i in equipos_], "fsWatcherEnabled": True,
            # revisión 26/11: los permisos no viajan (un equipo conectado no puede dejar nada ejecutable aquí)
            "ignorePerms": True,
            "rescanIntervalS": 3600, "autoNormalize": True, "maxConflicts": 10,
            # lo borrado o cambiado en otro equipo, a la papelera de la carpeta (nunca se pierde nada por sincronizar)
            "versioning": {"type": "trashcan", "params": {"cleanoutDays": DIAS_PAPELERA}}}


def _poner(clave, ruta, equipos_):
    """La carpeta en Syncthing y lo que nunca se recibe (IGNORAR, su .stignore). True si quedaron las dos cosas."""
    fid = CARPETAS[clave][2]
    if API("PUT", f"/rest/config/folders/{fid}", _carpeta(clave, ruta, equipos_))[0] != 200:
        return False
    return API("POST", f"/rest/db/ignores?folder={fid}", {"ignore": IGNORAR})[0] == 200


def poner_carpetas(claves, trabajo):
    """Sincroniza esas carpetas (de la lista cerrada). Las que ya estaban siguen con sus equipos. True si quedó."""
    hay = carpetas()
    casa = pathlib.Path(trabajo).resolve()
    bien = True
    for clave in claves:
        if clave not in CARPETAS:
            continue
        ruta = herramientas.carpeta_de(CARPETAS[clave][0], trabajo).resolve()
        if ruta == casa or casa not in ruta.parents:   # nunca la carpeta personal entera ni algo de fuera
            bien = False
            continue
        ruta.mkdir(parents=True, exist_ok=True)
        yo = mi_id()
        # la que ya estaba sigue con sus equipos; una nueva («sincroniza también Imágenes»), con todos los suyos
        equipos_ = [i for i in hay[clave]["equipos"] if i and i != yo] if clave in hay else \
            [d["id"] for d in conocidos()]
        bien = _poner(clave, ruta, equipos_) and bien
    return bien


def quitar_carpeta(clave):
    return API("DELETE", f"/rest/config/folders/{CARPETAS[clave][2]}")[0] in (200, 404)


def aceptar(id_, nombre, claves):
    """Añade el equipo (sin aceptar carpetas solo ni presentar a otros) y le comparte solo las carpetas elegidas."""
    r, _ = API("PUT", f"/rest/config/devices/{id_}", {"deviceID": id_, "name": nombre or codigo(id_),
                                                      "addresses": ["dynamic"], "autoAcceptFolders": False,
                                                      "introducer": False, "paused": False})
    if r != 200:
        return False
    yo = mi_id()
    for clave, c in carpetas().items():
        if clave in claves and id_ not in c["equipos"]:
            _poner(clave, c["ruta"], [i for i in c["equipos"] if i and i != yo] + [id_])
    return True


def quitar(id_):
    API("DELETE", f"/rest/cluster/pending/devices?device={id_}")
    return API("DELETE", f"/rest/config/devices/{id_}")[0] in (200, 404)


def al_dia():
    """{clave: (carpeta al día en todos sus equipos conectados, cuántos equipos)}."""
    hay = {}
    yo = mi_id()
    con = {d["id"] for d in conocidos() if d["conectado"]}
    for clave, c in carpetas().items():
        otros = [i for i in c["equipos"] if i and i != yo]
        _, st = API("GET", f"/rest/db/status?folder={CARPETAS[clave][2]}")
        listo = isinstance(st, dict) and st.get("state") == "idle" and not st.get("needTotalItems")
        for i in otros:
            if i in con:
                _, comp = API("GET", f"/rest/db/completion?folder={CARPETAS[clave][2]}&device={i}")
                listo = listo and isinstance(comp, dict) and comp.get("completion") == 100
        hay[clave] = (bool(listo) and bool(otros) and all(i in con for i in otros), len(otros) + 1)
    return hay


_CURSOR = {"disco": None}
_CONFLICTO = re.compile(r"\.sync-conflict-\d{8}-\d{6}-[A-Z2-7]{7}")


def novedades():
    """Lo que pasó en las carpetas desde la última mirada: (cuántos cambios llegaron de otros equipos, [(archivo,
    dónde)] de los conflictos: «Documentos/Cartas»). La primera mirada solo se apunta por dónde va."""
    desde = _CURSOR["disco"]
    codigo_, eventos = API("GET", f"/rest/events/disk?since={desde or 0}&timeout=0&limit=500")
    if codigo_ != 200 or not isinstance(eventos, list):
        return 0, []
    _CURSOR["disco"] = max([int(e.get("id", 0)) for e in eventos] + [desde or 0])
    if desde is None:
        return 0, []
    por_id = {v[2]: v[1] for v in CARPETAS.values()}
    llegados, conflictos = 0, []
    for e in eventos:
        d = e.get("data") or {}
        ruta = str(d.get("path", ""))
        if _CONFLICTO.search(ruta):
            limpia = pathlib.PurePath(_CONFLICTO.sub("", ruta))
            donde = "/".join([por_id.get(str(d.get("folder", "")), "tus carpetas"),
                              *(_nombre(p) for p in limpia.parent.parts if p not in ("", "."))])
            conflictos.append((_nombre(limpia.name), donde))
        elif e.get("type") == "RemoteChangeDetected":
            llegados += 1
    return llegados, sorted(set(conflictos))[:5]


def papeleras(trabajo):
    """[(cómo se dice la carpeta, cuántos archivos hay en su papelera)] de las carpetas que tienen papelera."""
    hay = []
    for clave, (xdg, dicho, _) in CARPETAS.items():
        p = herramientas.carpeta_de(xdg, trabajo) / ".stversions"
        if p.is_dir() and not p.is_symlink():
            n = sum(1 for _, x in zip(range(10000), p.rglob("*")) if x.is_file() and not x.is_symlink())
            hay.append((dicho, n))
    return hay


# ───────────────────────── lo que hace ─────────────────────────
async def _brazo(brazo, verbo, args, con_permiso=True):
    try:
        ficha = await brazo.permiso(verbo, args) if con_permiso else None
        return await brazo.hacer(verbo, args, ficha)
    except Exception:
        return {"ok": False}


def _texto_codigo(yo):
    return (f"El código de este equipo es {codigo(yo)}. En tu otro computador dile a Markai «conecta este computador "
            "con mi otro computador»: yo lo busco aquí y te pregunto. Para un celular Android: instala Syncthing-Fork y "
            "escanea este código (Syncthing-Fork es solo para Android: en iPhone no hay).")


def _texto_carpetas(claves):
    return " e ".join(CARPETAS[c][1] for c in sorted(claves) if c in CARPETAS)


ARCHIVO_RED = "equipos-red.json"   # las subredes abiertas en el cortafuegos para mis equipos


def _redes_abiertas():
    try:
        v = json.loads((frenos.DATOS / ARCHIVO_RED).read_text())
    except (OSError, ValueError):
        return []
    return [r for r in v if isinstance(r, str)] if isinstance(v, list) else []


async def _cortafuegos(brazo, red):
    """Si el cortafuegos está activo y la subred de ahora no está abierta, se ofrece abrirla (con el botón), como con el
    celular. None si no hace falta; si no, el Resultado que pregunta."""
    import celular
    if not celular.ufw_activo():
        return None
    if red["subred"] in await asyncio.to_thread(_redes_abiertas):
        return None
    REDES_VISTAS[red["conexion"]] = red["subred"]
    return Resultado("Tu cortafuegos no deja que tus otros equipos vean este.", datos={"confirmar": {
        "herramienta": "respaldo", "accion": "equipos", "args": {"que": "abrir_red", "nombre": red["conexion"]},
        "texto": "conecta este computador con mi otro computador"}})


async def _cerrar_red(brazo):
    """Quita las reglas del cortafuegos que puso Markai para tus equipos (solo quita: sin permiso)."""
    (frenos.DATOS / ARCHIVO_RED).unlink(missing_ok=True)
    if brazo is None:
        return ""
    r = await _brazo(brazo, "respaldo.cerrar_equipos", {}, con_permiso=False)
    return str(r.get("texto") or "") if (r.get("datos") or {}).get("cortafuegos") else ""


def _no_arranca():
    if FALLO["motivo"] == "puerto":
        return Resultado(SIN_PUERTO, ok=False, motivo="sin_puerto")
    return Resultado("No pude poner en marcha la sincronización de tus equipos.", ok=False, motivo="fallo")


# lo que conecta de verdad con la red de ahora (lo demás funciona «callado» fuera de casa)
CONECTAN = {"conectar", "codigo", "ofrecer", "aceptar", "abrir_red"}


async def equipos(args, brazo, trabajo):
    que = str(args.get("que", "") or "ver").lower()
    if not instalado():
        return Resultado(SIN_SYNCTHING, ok=False, motivo="sin_syncthing")
    if que == "cerrar_red":
        return Resultado(await _cerrar_red(brazo) or "No había puertas abiertas para tus equipos.")
    if que == "parar":
        await asyncio.to_thread(parar)
        await asyncio.to_thread(_activar, False)
        await _cerrar_red(brazo)   # sin Syncthing en marcha, la puerta del cortafuegos tampoco hace falta
        return Resultado("Listo: dejé de sincronizar. Tus archivos se quedan como están en cada equipo; cuando quieras, "
                         "dime «conecta este computador con mi otro computador».")
    if que == "papelera":
        return _papelera(await asyncio.to_thread(papeleras, trabajo))
    conecta = que in CONECTAN or (que == "carpetas" and _si(args.get("y_conectar")))
    ok_red, red = await asyncio.to_thread(red_permitida, True if conecta else None)
    if conecta and que != "carpetas" and not ok_red:
        if red is None:
            return Resultado("No estás conectado a una red de casa (wifi o cable): tus otros equipos no pueden ver este.",
                             ok=False, motivo="sin_red")
        return Resultado(f"La red «{red['conexion']}» está marcada como pública: ahí no conecto tus equipos. Hazlo en "
                         "la red de tu casa o de tu trabajo.", ok=False, motivo="publica")
    if not await asyncio.to_thread(arrancar, not ok_red):
        return _no_arranca()
    if que == "abrir_red":
        nombre = str(args.get("nombre", "") or "")
        subred = REDES_VISTAS.get(nombre)
        if not subred:
            return Resultado("Ya no veo esa red. Dime otra vez «conecta este computador con mi otro computador».",
                             ok=False, motivo="cambio")
        r = await _brazo(brazo, "respaldo.cortafuegos_equipos", {"conexion": nombre, "subred": subred,
                                                                 **({"boton": True} if args.get("boton") is True
                                                                    else {})})
        if not r.get("ok"):
            return Resultado(str(r.get("texto") or "No pude abrir la puerta a tus equipos en el cortafuegos."),
                             ok=False, motivo=str(r.get("motivo") or "fallo"))
        # revisión 26/11: cada red abierta se apunta (antes solo valía la primera)
        abiertas = await asyncio.to_thread(_redes_abiertas)
        await asyncio.to_thread(lambda: (frenos.DATOS / ARCHIVO_RED).write_text(
            json.dumps(sorted(set(abiertas) | {subred}))))
        return await equipos({"que": "conectar"}, brazo, trabajo)
    if que == "carpetas":
        claves = _claves(args.get("carpetas")) or []
        if not claves:
            return Resultado("¿Qué sincronizo: Documentos, Imágenes o las dos?", ok=False, motivo="falta_dato")
        if not await asyncio.to_thread(poner_carpetas, claves, trabajo):
            return Resultado("No pude preparar esas carpetas.", ok=False, motivo="fallo")
        nombres = _texto_carpetas(claves)
        texto = (f"Listo: {nombres} se sincroniza{'n' if len(claves) > 1 else ''} con tus equipos. Si borras algo en "
                 "un equipo, en los demás queda 30 días en la papelera de Mis equipos (pregúntame «recupera lo que "
                 "borré en mis equipos»).")
        if _si(args.get("y_conectar")):
            r = await equipos({"que": "conectar"}, brazo, trabajo)
            return Resultado(f"{texto} {r.texto}", ok=r.ok, motivo=r.motivo, datos=r.datos)
        return Resultado(texto)
    if que == "quitar_carpeta":
        claves = _claves(args.get("carpetas")) or []
        hay = await asyncio.to_thread(carpetas)
        claves = [c for c in claves if c in hay]
        if not claves:
            return Resultado("Esa carpeta no se estaba sincronizando.", ok=False, motivo="no_esta")
        for c in claves:
            await asyncio.to_thread(quitar_carpeta, c)
        nombres = _texto_carpetas(claves)
        return Resultado(f"Listo: {nombres} ya no se sincroniza{'n' if len(claves) > 1 else ''} con tus otros equipos. "
                         "Tus archivos se quedan donde están.")
    if que == "conectar":
        hay = await asyncio.to_thread(carpetas)
        if not hay:   # la primera vez: qué carpetas
            return Resultado("Primero dime qué carpetas quieres tener en todos tus equipos.", datos={"opciones": [
                {"texto": "Documentos e Imágenes", "herramienta": "respaldo", "accion": "equipos",
                 "args": {"que": "carpetas", "carpetas": ["documentos", "imagenes"], "y_conectar": True}},
                {"texto": "Solo Documentos", "herramienta": "respaldo", "accion": "equipos",
                 "args": {"que": "carpetas", "carpetas": ["documentos"], "y_conectar": True}},
                {"texto": "Solo Imágenes", "herramienta": "respaldo", "accion": "equipos",
                 "args": {"que": "carpetas", "carpetas": ["imagenes"], "y_conectar": True}}]})
        puerta = await _cortafuegos(brazo, red)
        if puerta is not None:
            return puerta
        await asyncio.to_thread(_activar, True)
        yo = await asyncio.to_thread(mi_id)
        if not yo:
            return Resultado("No pude leer el código de este equipo.", ok=False, motivo="fallo")
        empezar_busqueda()
        return Resultado(_texto_codigo(yo), datos={"qr": qr.hacer(yo), "guia_equipos": {}})
    if que == "codigo":
        dicho = re.sub(r"[^A-Z2-7]", "", str(args.get("codigo", "") or "").upper())
        if not CODIGO.fullmatch(dicho[:LETRAS_CODIGO]) or len(dicho) > 56:
            return Resultado("Ese código no lo entiendo: son 14 letras y números, como «ABCD234-EFGH567». Lo ves en la "
                             "pantalla del otro equipo.", ok=False, motivo="falta_dato")
        empezar_busqueda()
        vistos = await asyncio.to_thread(en_la_red)
        vistos += [i for i in await asyncio.to_thread(pendientes) if i not in vistos]
        candidatos = [i for i in vistos if i.replace("-", "").startswith(dicho)]
        if not candidatos:
            return Resultado(f"Aún no veo ningún equipo con el código {codigo(_con_guion(dicho))} en tu red. Dile a "
                             "Markai en ese equipo «conecta este computador con mi otro computador» y lo busco.",
                             ok=False, motivo="no_esta", datos={"guia_equipos": {}})
        if len(candidatos) > 1:   # revisión 26/11: alguien imita el código; no se adivina cuál es el bueno
            return Resultado(f"Veo {len(candidatos)} equipos con ese mismo código, y solo uno puede ser el tuyo: alguien "
                             "en esta red se está haciendo pasar por él. No conecto ninguno. Hazlo en otra red o dime el "
                             "ID entero del otro equipo.", ok=False, motivo="repetido")
        hay = await asyncio.to_thread(carpetas)
        return _ofrecer(candidatos[0], VISTOS.get(candidatos[0]) or f"equipo {codigo(candidatos[0])}", hay,
                        _claves(args.get("carpetas")))
    if que == "ofrecer":   # la guía del núcleo: uno que pide conectarse o que se ve en la red (se mira otra vez aquí)
        id_ = str(args.get("id", "") or "")
        hay = await asyncio.to_thread(carpetas)
        piden = await asyncio.to_thread(pendientes)
        if id_ in piden:
            return _ofrecer(id_, _nombre(piden[id_]) or f"equipo {codigo(id_)}", hay, _claves(args.get("carpetas")),
                            pide=True)
        if id_ in await asyncio.to_thread(en_la_red):
            return _ofrecer(id_, VISTOS.get(id_) or f"equipo {codigo(id_)}", hay, _claves(args.get("carpetas")))
        return Resultado("Ese equipo ya no aparece en tu red.", ok=False, motivo="no_esta")
    if que == "aceptar":
        id_, nombre = str(args.get("id", "") or ""), str(args.get("nombre", "") or "")
        if VISTOS.get(id_) != nombre or not ID.fullmatch(id_):
            return Resultado("Ese equipo ya no aparece en tu red.", ok=False, motivo="no_esta")
        claves = _claves(args.get("carpetas")) or []
        if not await asyncio.to_thread(aceptar, id_, nombre, claves):
            return Resultado("No pude conectar ese equipo.", ok=False, motivo="fallo")
        await asyncio.to_thread(_activar, True)
        if red:   # desde ahora, en esta red Syncthing escucha solo
            await asyncio.to_thread(apuntar_red, red["conexion"])
        pasa = f" Le paso tus {_texto_carpetas(claves)}." if claves else ""
        return Resultado(f"Listo: este equipo y «{nombre}» (código {codigo(id_)}) quedan conectados.{pasa} En cuanto los "
                         "dos hayan dicho que sí, empiezan a pasarse tus carpetas.")
    if que == "quitar":
        lista = await asyncio.to_thread(conocidos)
        id_ = str(args.get("id", "") or "")
        if id_:
            if not any(d["id"] == id_ for d in lista):
                return Resultado("Ese equipo ya no está conectado.", ok=False, motivo="no_esta")
            nombre = next(d["nombre"] for d in lista if d["id"] == id_)
            await asyncio.to_thread(quitar, id_)
            VISTOS.pop(id_, None)
            if len(lista) == 1:   # era el último: Syncthing para y no vuelve a arrancar solo
                await asyncio.to_thread(parar)
                await asyncio.to_thread(_activar, False)
                await _cerrar_red(brazo)
            return Resultado(f"Listo: «{nombre}» ya no se sincroniza con este equipo. Sus archivos se quedan como están.")
        dicho = frenos._normal(str(args.get("nombre", "") or ""))
        elegidos = _parecidos(lista, dicho)
        if not elegidos:
            return Resultado("No tienes ningún equipo conectado con ese nombre." if lista else
                             "No tienes ningún equipo conectado.", ok=False, motivo="no_esta")
        if len(elegidos) > 1:
            return Resultado("¿Cuál desconecto?", datos={"opciones": [
                {"texto": f"{d['nombre']} ({codigo(d['id'])})", "herramienta": "respaldo", "accion": "equipos",
                 "args": {"que": "quitar", "id": d["id"]}} for d in elegidos[:8]]})
        d = elegidos[0]
        return Resultado(f"Tu equipo «{d['nombre']}».", datos={"confirmar": {
            "herramienta": "respaldo", "accion": "equipos", "args": {"que": "quitar", "id": d["id"]},
            "texto": "desconecta ese equipo"}})
    # ver
    lista = await asyncio.to_thread(conocidos)
    if not lista:
        return Resultado("Aún no tienes otros equipos conectados. Dime «conecta este computador con mi otro "
                         "computador» y lo hacemos.")
    estado = await asyncio.to_thread(al_dia)
    filas = [f"{d['nombre']} (código {codigo(d['id'])}): {'conectado ahora' if d['conectado'] else 'no conectado ahora'}"
             for d in lista]
    sinc = [f"{CARPETAS[k][1]} {'al día' if v[0] else 'pendiente de pasar'}" for k, v in estado.items()]
    texto = f"Tienes {len(lista)} equipo{'s' if len(lista) > 1 else ''} conectado{'s' if len(lista) > 1 else ''}: " + \
        "; ".join(filas) + "." + (f" {', '.join(sinc)}." if sinc else "")
    if not ok_red:
        texto += " En esta red no me conecto con ellos: solo en las redes donde los conectaste."
    return Resultado(texto)


def _con_guion(letras):
    return f"{letras[:7]}-{letras[7:14]}" if len(letras) >= 14 else letras


def _lista(v):
    """Las carpetas tal como llegan: una lista o, tras herramientas.argumentos, «documentos, imagenes». None si no vino
    nada (aún no se eligió)."""
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        return [str(x).strip().lower() for x in v if str(x).strip()]
    return [x for x in re.split(r"[\s,;]+", str(v).strip().lower()) if x]


def _claves(v):
    """Las carpetas pedidas (solo las de la lista cerrada) o None si no vino nada."""
    lista = _lista(v)
    return None if lista is None else sorted({c for c in lista if c in CARPETAS})


def _si(v):
    return v is True or str(v or "").strip().lower() in ("sí", "si", "true", "1")


def _papelera(hay):
    if not hay:
        return Resultado("La papelera de Mis equipos está vacía: no se ha borrado nada desde otro equipo.")
    partes = [f"{dicho}/.stversions ({n} archivo{'s' if n != 1 else ''})" for dicho, n in hay]
    return Resultado("Lo que se borró o cambió desde tus otros equipos queda 30 días en la papelera de Mis equipos: "
                     f"{' y '.join(partes)}. Es una carpeta oculta: en el administrador de archivos, pulsa Ctrl+H para "
                     "verla, y copia lo que quieras recuperar a su sitio.")


def _parecidos(lista, dicho):
    palabras = {w for w in re.findall(r"[a-z0-9ñ]{3,}", dicho)} - {"equipo", "computador", "el", "mi", "otro", "pc"}
    if not palabras:   # «desconecta el otro computador»: si hay uno, ese; si hay varios, que elija
        return lista
    return [d for d in lista if palabras & set(re.findall(r"[a-z0-9ñ]{3,}", frenos._normal(d["nombre"])))
            or any(codigo(d["id"]).replace("-", "").lower() == w for w in palabras)]


def _ofrecer(id_, nombre, hay, claves=None, pide=False):
    """La pregunta «¿Conecto este equipo con…? Le pasaré tus…» (con el botón). Con las dos carpetas puestas y sin
    elegir aún, antes qué se le pasa (lo primero, solo Imágenes: lo normal para un celular; revisión 26/11)."""
    nombre = _nombre(nombre) or f"equipo {codigo(id_)}"
    puestas = sorted(hay)
    cabeza = f"El equipo «{nombre}» (código {codigo(id_)}) quiere conectarse con este." if pide else \
        f"Veo el equipo «{nombre}», código {codigo(id_)}."
    if claves is None and len(puestas) > 1:
        return Resultado(f"{cabeza} ¿Qué le paso?", datos={"opciones": [
            {"texto": "Solo Imágenes (lo normal para un celular)", "herramienta": "respaldo", "accion": "equipos",
             "args": {"que": "ofrecer", "id": id_, "carpetas": ["imagenes"]}},
            {"texto": "Documentos e Imágenes (otro computador tuyo)", "herramienta": "respaldo", "accion": "equipos",
             "args": {"que": "ofrecer", "id": id_, "carpetas": ["documentos", "imagenes"]}}]})
    claves = [c for c in (puestas if claves is None else claves) if c in puestas]
    VISTOS[id_] = nombre
    return Resultado(cabeza, datos={"confirmar": {"herramienta": "respaldo", "accion": "equipos",
                                                  "args": {"que": "aceptar", "id": id_, "nombre": nombre,
                                                           "carpetas": claves},
                                                  "texto": "conecta este computador con mi otro computador"}})


def texto_pregunta(args):
    """Lo que dice la pregunta del botón para aceptar (Nucleo._preguntar): qué se le pasa y cómo comprobarlo."""
    claves = _claves(args.get("carpetas")) or []
    return {"codigo": codigo(args.get("id", "")),
            "carpetas": f"Le pasaré tus {_texto_carpetas(claves)}" if claves else "Aún no le paso ninguna carpeta"}


def _activar(si):
    """Que Syncthing arranque al entrar (lo arranca el núcleo) o no."""
    _poner_ajuste("equipos", bool(si))


def quiere_sincronizar():
    return _ajuste("equipos", False) is True


def para_ofrecer(ofrecidos, buscando_=False):
    """Para la vigilancia del núcleo, SOLO mientras la persona pidió conectar (revisión 26/11): el primer equipo que
    pidió conectarse con este en esa ventana, o que se ve anunciado en la red, y aún no se le ofreció: (id, nombre) o
    None. Fuera de la ventana nada: las peticiones de cualquiera en el mismo wifi se ignoran sin preguntar."""
    if not buscando_:
        return None
    for i, nombre in pendientes(desde=BUSCA["desde"] - 5).items():
        if i not in ofrecidos:
            return i, nombre
    for i in en_la_red():
        if i not in ofrecidos:
            return i, VISTOS.get(i) or f"equipo {codigo(i)}"
    return None


async def ejecutar(accion, args, brazo, trabajo):
    return await equipos(args, brazo, trabajo)


# ───────────────────────── frases (solo camino rápido: la IA no ve esta acción) ─────────────────────────
_PC = r"(?:computador|computadora|ordenador|equipo|pc|portatil|laptop|compu|torre)"
# revisión 26/11: para quitar, sin «equipo» ni «torre» («quita el equipo de sonido»); esos, solo si son el nombre de uno
_PC_QUITAR = r"(?:computador|computadora|ordenador|pc|portatil|laptop|compu)"
CONECTA = re.compile(rf"(?:conecta|une|enlaza|vincula|sincroniza)(?:me)? (?:este|mi|el) {_PC} con (?:mi|el|este|"
                     rf"otro|mis) (?:otro |otros )?{_PC}e?s?"
                     rf"|(?:quiero )?(?:tener )?mis (?:cosas|archivos|documentos) en todos mis {_PC}e?s?"
                     rf"|sincroniza mis (?P<que>cosas|archivos|documentos|fotos|imagenes) (?:con|entre) "
                     rf"(?:mi otro {_PC}|mis {_PC}e?s?|el otro {_PC})"
                     rf"|(?:dame|dime|ensename|muestrame) el codigo de este {_PC}"
                     rf"|conecta otro {_PC}")
CON_CODIGO = re.compile(rf"(?:conecta(?:te|me)?|une|enlaza) (?:con )?(?:el )?(?:{_PC} (?:con )?(?:el )?)?codigo "
                        r"(?P<c>(?:[a-z2-7][ -]?){14,56})")
VER = re.compile(rf"(?:que|cuales) {_PC}e?s? (?:tengo|hay) (?:conectados|sincronizados|enlazados)"
                 rf"|(?:con que|cuales) {_PC}e?s? (?:sincronizo|se sincroniza|estoy sincronizando)"
                 rf"|mis {_PC}e?s?(?: conectados)?|como va la sincronizacion|(?:estan|esta) al dia mis (?:cosas|archivos"
                 r"|documentos)")
QUITAR = re.compile(rf"(?:desconecta|quita|olvida|saca)(?: el| la| mi)? (?P<n>(?:[a-z0-9ñ]+ ){{0,3}}?{_PC_QUITAR}"
                    r"(?: [a-z0-9ñ]+){0,3}?)(?: de (?:la sincronizacion|mis equipos))?")
# con el nombre de uno de sus equipos («desconecta la torre de la oficina», «deja de sincronizar con el portátil»)
QUITAR_NOMBRE = re.compile(r"(?:(?:desconecta|quita|olvida|saca)(?: el| la| mi)?|deja de sincronizar con(?: el| la| mi)?)"
                           r" (?P<n>[a-z0-9ñ ]{2,60}?)(?: de (?:la sincronizacion|mis equipos))?")
CARPETA_SI = re.compile(r"sincroniza (?:tambien )?(?:mis |las |la )?(?P<a>documentos|imagenes|fotos)"
                        r"(?: (?:y|e) (?:mis |las )?(?P<b>documentos|imagenes|fotos))?(?: (?:con|en) (?:mis|todos mis) \w+)?")
CARPETA_NO = re.compile(r"(?:deja de|no) sincronizar (?:mis |las |la )?(?P<a>documentos|imagenes|fotos)"
                        r"(?: (?:y|e) (?:mis |las )?(?P<b>documentos|imagenes|fotos))?")
PARA = re.compile(r"(?:deja de|no) sincronizar(?: mis (?:cosas|archivos|equipos))?|(?:apaga|desactiva|para) la "
                  r"sincronizacion(?: de mis (?:cosas|equipos))?")
PAPELERA = re.compile(r"(?:recupera|recuperame|devuelveme|donde esta|donde estan|donde queda|donde quedo) (?:lo|los "
                      r"archivos|las cosas)? ?(?:que )?(?:se )?(?:borre|borro|borraron|borrado|borrados) (?:en|de) "
                      r"(?:mis|mi otro|el otro) (?:equipos?|computador(?:es)?)"
                      r"|(?:la )?papelera de (?:mis equipos|la sincronizacion)")
_NO_ES_PC = re.compile(r"\b(?:celular|telefono|movil|wifi|red|internet|bluetooth|impresora|audifonos|parlante|tele|"
                       r"sonido|google|drive|onedrive|dropbox|icloud|correo|cuenta)\b")
_VACIAS = {"el", "la", "los", "las", "mi", "mis", "de", "del", "con", "y", "e", "otro"}


def _clave_carpeta(t):
    return "imagenes" if t in ("imagenes", "fotos") else "documentos"


def _es_un_equipo_suyo(n):
    """¿Lo dicho nombra a uno de sus equipos conectados (todas sus palabras están en su nombre)?"""
    palabras = set(re.findall(r"[a-z0-9ñ]+", n)) - _VACIAS
    if not palabras:
        return False
    return any(palabras <= set(re.findall(r"[a-z0-9ñ]+", frenos._normal(nombre))) for nombre in nombres_guardados())


def entender(t):
    """t ya normalizado → ("mis_equipos", args) o None."""
    m = CONECTA.fullmatch(t)
    if m:
        if m.group("que") in ("fotos", "imagenes", "documentos"):   # «sincroniza mis fotos con mi otro computador»
            return ("mis_equipos", {"que": "carpetas", "carpetas": [_clave_carpeta(m.group("que"))],
                                    "y_conectar": True})
        return ("mis_equipos", {"que": "conectar"})
    m = CON_CODIGO.fullmatch(t)
    if m:
        return ("mis_equipos", {"que": "codigo", "codigo": re.sub(r"[ -]", "", m.group("c")).upper()})
    m = CARPETA_NO.fullmatch(t)
    if m:
        claves = sorted({_clave_carpeta(m.group("a"))} | ({_clave_carpeta(m.group("b"))} if m.group("b") else set()))
        return ("mis_equipos", {"que": "quitar_carpeta", "carpetas": claves})
    if PARA.fullmatch(t):
        return ("mis_equipos", {"que": "parar"})
    if PAPELERA.fullmatch(t):
        return ("mis_equipos", {"que": "papelera"})
    m = QUITAR.fullmatch(t)
    if m and not _NO_ES_PC.search(m.group("n")):
        return ("mis_equipos", {"que": "quitar", "nombre": m.group("n").strip()})
    m = QUITAR_NOMBRE.fullmatch(t)
    if m:
        n = m.group("n").strip()
        # «deja de sincronizar con el portátil» o con el nombre de uno suyo; «… con google» sigue su camino
        if not _NO_ES_PC.search(n) and (re.fullmatch(rf"(?:[a-z0-9ñ]+ ){{0,3}}?{_PC_QUITAR}(?: [a-z0-9ñ]+){{0,3}}?", n)
                                         or _es_un_equipo_suyo(n)):
            return ("mis_equipos", {"que": "quitar", "nombre": n})
    m = CARPETA_SI.fullmatch(t)
    if m:
        claves = sorted({_clave_carpeta(m.group("a"))} | ({_clave_carpeta(m.group("b"))} if m.group("b") else set()))
        return ("mis_equipos", {"que": "carpetas", "carpetas": claves})
    if VER.fullmatch(t):
        return ("mis_equipos", {"que": "ver"})
    return None


# ───────────────────────── frenos ─────────────────────────
_PIDE = re.compile(r"computador|ordenador|equipo|\bpc\b|portatil|laptop|compu|sincroniz|codigo|carpeta|documentos"
                   r"|imagenes|fotos")


def freno(herramienta, args, tarea, trabajo, leyo_de_fuera):
    t = frenos._normal(tarea)
    que = str(args.get("que", "") or "ver").lower()
    if que in ("cerrar_red", "parar", "ver", "ofrecer", "papelera"):
        return frenos.LIBRE, ""   # solo mira, pregunta o quita
    if leyo_de_fuera and not _PIDE.search(t):
        return frenos.BLOQUEADO, "quiere conectar tus equipos, que tú no pediste, después de leer contenido de fuera"
    if que == "aceptar":
        id_, nombre = str(args.get("id", "")), str(args.get("nombre", ""))
        if VISTOS.get(id_) != nombre or not ID.fullmatch(id_):
            return frenos.BLOQUEADO, "ese equipo no lo vi yo en tu red; dime «conecta este computador con mi otro computador»"
        claves = _lista(args.get("carpetas")) or []
        if any(c not in CARPETAS for c in claves):
            return frenos.BLOQUEADO, "solo sincronizo Documentos e Imágenes"
        # como emparejar el celular: cualquiera en la misma red puede anunciarse; solo con el botón
        pasa = f" para pasarse {_texto_carpetas(claves)}" if claves else ""
        return frenos.CON_OK, (f"conecta este equipo con «{nombre}» (código {codigo(id_)}){pasa}; compruébalo en su "
                               "pantalla")
    if que == "quitar":
        return frenos.CON_VOZ, "desconecta ese equipo (sus archivos se quedan como están)"
    if que == "abrir_red":
        nombre = str(args.get("nombre", ""))
        subred = REDES_VISTAS.get(nombre)
        if not subred:
            return frenos.BLOQUEADO, "esa red no la vi yo; dime «conecta este computador con mi otro computador»"
        return frenos.CON_OK, (f"abre en el cortafuegos la puerta de tus equipos solo para la red «{nombre}» "
                               f"({subred}); se puede deshacer")
    if que in ("carpetas", "quitar_carpeta"):
        claves = _lista(args.get("carpetas")) or []
        if not claves or any(c not in CARPETAS for c in claves):
            return frenos.BLOQUEADO, "solo sincronizo Documentos e Imágenes"
        if leyo_de_fuera:
            return frenos.CON_VOZ, "cambia qué carpetas se sincronizan con tus equipos después de leer contenido de fuera"
        return frenos.LIBRE, ""
    if que in ("conectar", "codigo"):
        return frenos.LIBRE, ""   # enseña el código y busca; conectar de verdad pide el botón (aceptar)
    return frenos.BLOQUEADO, "eso no lo sé hacer con tus equipos"
