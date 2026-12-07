# SPDX-License-Identifier: GPL-3.0-or-later
"""celular · el celular de la persona, con KDE Connect (JC 24/11).

Con las herramientas oficiales de KDE Connect (kdeconnect-cli y su D-Bus de la sesión), sin nada propio:
  «empareja mi celular»            busca los celulares de la red con KDE Connect abierto; con uno, pregunta «¿lo
                                   emparejo?» con su nombre a la vista (si hay varios, una lista para tocar). Con el «sí»
                                   se le pide al celular, que también tiene que aceptar (y enseña el mismo código).
  «manda esto al celular»          comparte el archivo (lo que tiene delante o lo último que hizo Markai).
  «¿qué batería tiene mi celular?» la carga y si está cargando (plugin de batería de KDE Connect).
  «haz sonar mi celular»           para encontrarlo.
Ecosistema (JC 25/11), todo hablando con Markai, sin abrir nada de KDE Connect:
  avisos      los recordatorios, las alarmas y el resumen de la mañana llegan también al celular (un «ping» con texto
              de KDE Connect). «no me mandes avisos al celular» los apaga; «mándame los avisos al celular», otra vez.
  botones     en el celular salen tres botones de Markai (plugin «Ejecutar orden» de KDE Connect): «Resumen de hoy»,
              «Para todo» y «Mis recordatorios». Es una lista CERRADA que escribe este código (cada vez que arranca,
              borra cualquier otra): cada botón lanza v3/sistema/celular-boton con una palabra fija, y el núcleo hace
              un pedido fijo, nunca texto libre ni una shell. Nada de eso pide «sí»; lo delicado sigue con el botón de
              la pantalla del PC, y con la pantalla bloqueada solo «Para todo» (la respuesta llega al celular).
  recibir     lo que la persona comparte desde el celular llega a «Descargas/Del celular» y Markai avisa («Te llegó
              «foto.jpg» de tu celular»). Es contenido de fuera: sin permiso de ejecución y el nombre solo se enseña.
  ratón       el ratón y el teclado desde el celular siguen apagados; «usa mi celular como ratón» los enciende (con el
              botón de la pantalla: es control total) y se apagan solos a las 2 horas, al reiniciar y al desemparejar.
KDE Connect sigue sin arrancar solo en cualquier red: arranca al pedir algo del celular y, para que lleguen avisos y
archivos, al entrar solo en una red donde ya estuvo conectado el celular (REDES del ajuste celular_redes). Revisión 26/11:
al pasar a una red pública o desconocida se para (salvo los 10 minutos tras pedir algo del celular en esa red).
Solo se empareja un aparato que KDE Connect vio de verdad (VISTOS: su id y su nombre los pone este código, nunca la
IA), y solo con el botón de la pantalla (revisión 24/11: en un café cualquiera puede anunciarse «Mi celular»); el código
de verificación de KDE Connect sale en la respuesta, para compararlo con el del celular. Al emparejar se apagan el
ratón y el teclado a distancia, el portapapeles compartido, los comandos y el bloqueo desde el celular (se encienden en
KDE Connect si la persona los quiere).
iPhone (JC 26/11, mirado en el código de la app: invent.kde.org/network/kdeconnect-ios, y su README): la app de iOS
tiene batería, recibir archivos (fotos y vídeos a Fotos; lo demás a Archivos › KDE Connect), mandar archivos, los
botones, el ping y «hacer sonar» (alerta con sonido y vibración). Pero iOS duerme la app y su red cuando no está abierta
(el README: no hay forma prevista de tenerla de fondo): con la app cerrada no se alcanza, no suena ni le llegan los
avisos; y no hay avisos del celular en el equipo (iOS no deja leer los de otras apps). Con un iPhone que no se alcanza
se pide abrir la app y se reintenta solo un minuto (la guía del núcleo, con «tope»), sin un «no pude» seco.
KDE Connect no arranca solo al entrar (montar-sistema.sh y la actualización le quitan el arranque automático: anunciaba
el equipo en cualquier red): lo arranca este código cuando la persona pide algo del celular (arrancar()).
Puertos: si el cortafuegos (ufw) está activo, el celular no ve el equipo. Entonces se pregunta, con el botón y el
nombre de la red, si se abren los puertos de KDE Connect (1714-1764) solo para la subred de la conexión de ahora (nunca
en una red marcada como pública); se puede deshacer, y al desemparejar se cierran.
"""
import asyncio
import json
import logging
import os
import pathlib
import re
import shutil
import subprocess
import time

import frenos
import herramientas
from herramientas import Resultado

registro = logging.getLogger("markai.nucleo")

CLI = "kdeconnect-cli"
ID = re.compile(r"^[A-Za-z0-9_]{6,64}$")
LINEA = re.compile(r"^-\s+(?P<nombre>.+?):\s+(?P<id>[A-Za-z0-9_]{6,64})\s+\((?P<estado>[^)]*)\)\s*$")
VISTOS = {}        # id → nombre, tal como los dio KDE Connect (lo único que se deja emparejar)
REDES_VISTAS = {}  # nombre de la conexión → su subred, tal como las dio NetworkManager (lo único que se deja abrir)
UFW = pathlib.Path("/etc/ufw/ufw.conf")
DAEMON = "/usr/bin/kdeconnectd"
# Lo que se apaga al emparejar (revisión 24/11): manejar el ratón y el teclado del equipo desde el celular (y al revés),
# el portapapeles compartido (contraseñas copiadas), los comandos y el bloqueo de la sesión desde el celular
PLUGINS_APAGADOS = ("kdeconnect_mousepad", "kdeconnect_remotekeyboard", "kdeconnect_presenter", "kdeconnect_clipboard",
                    "kdeconnect_lockdevice")
# JC 25/11: los comandos desde el celular (kdeconnect_runcommand) sí, pero solo los botones de Markai (BOTONES), que
# escribe preparar() antes de encenderlo. El ratón (kdeconnect_mousepad) solo si la persona lo pide.
RATON = "kdeconnect_mousepad"
ZONAS_FUERA = {"public", "external", "block", "drop", "dmz"}   # zonas de NetworkManager donde nunca se abre
SIN_KDECONNECT = "Me falta KDE Connect, el programa que une el equipo con el celular. Llega con la próxima actualización."
# JC 24/11: sin celular emparejado no se manda a la persona a decir otra frase: la guía arranca ahí mismo. Un QR que
# lleva a KDE Connect en Google Play (el enlace oficial, con el id de la app de KDE: org.kde.kdeconnect_tp; también está
# en F-Droid: https://f-droid.org/packages/org.kde.kdeconnect_tp/) y, mientras tanto, el núcleo lo busca en la red y
# ofrece emparejarlo en cuanto lo ve (nucleo._guia_celular).
URL_APP = "https://play.google.com/store/apps/details?id=org.kde.kdeconnect_tp"
# JC 26/11: para un iPhone, la app de KDE en la App Store (el enlace de kdeconnect.kde.org/download.html)
URL_APP_IPHONE = "https://apps.apple.com/app/kde-connect/id1580245991"
# El QR de URL_APP (versión 5, corrección M), sin margen: lo hizo el generador de QR de macOS (CoreImage) y lo leyó su
# lector; prueba_jc2511 comprueba su forma y su información de formato. Sin paquetes ni imágenes en el equipo.
QR_KDECONNECT = (
    "1111111000111000001011001100101111111",
    "1000001001010100111100001111101000001",
    "1011101011100000000111101010001011101",
    "1011101011101010111110100111001011101",
    "1011101011101111101110110100101011101",
    "1000001010111110001000100111101000001",
    "1111111010101010101010101010101111111",
    "0000000011010101000000010010100000000",
    "1011111000111110001011110110001111100",
    "0000100010101001110001010000100100010",
    "0010111100010010010011101111101111011",
    "0011100100110000100001000011101011001",
    "1010101111110110110010101111011110111",
    "0100010001001100111111011100100100000",
    "0001111010000101010001000111111111011",
    "1101010010101101111001100000101110011",
    "1000111100110100100001010111011010100",
    "1111110000100001001010110100100100110",
    "0000011100111111100100100011010010011",
    "1001100011111011001111110001101110001",
    "0000001110101011010110111111011011100",
    "0110000011101100101110110100100001000",
    "1011111001011001101010100111011111011",
    "0001110110010011000000010000111110010",
    "1100001011010110001011110110001010110",
    "1000010011010011100001000000100000100",
    "1001011100010110000010001011101110111",
    "1010110110001100100001000010011100010",
    "1001111001110010010000101100111110101",
    "0000000011100100110111010001100011010",
    "1111111000010001110011000010101010101",
    "1000001010010011011111111011100011010",
    "1011101010010011100101000111111110101",
    "1011101011010101001011110100011011001",
    "1011101011110111100101100111110001111",
    "1000001001111001001111111001110010001",
    "1111111011110001010100001110000011111",
)
# El QR de URL_APP_IPHONE (versión 4, corrección M), hecho y leído igual (CoreImage de macOS).
QR_KDECONNECT_IPHONE = (
    "111111101001000010111101001111111",
    "100000101010101001000111001000001",
    "101110100010011000101011101011101",
    "101110101110000100110001101011101",
    "101110100101100010100001001011101",
    "100000100011011110100010001000001",
    "111111101010101010101010101111111",
    "000000001110000111110010100000000",
    "101101110101100111000101001001011",
    "110010001101110011111111101101101",
    "011011100100010010100011110111011",
    "100010001001000111000001001101001",
    "011010111110101010001010010111011",
    "001011000111111000001011000000110",
    "110100110111100001111011001010100",
    "111110000010000100000100111001100",
    "001011101110011000101110111011100",
    "001010000011001100001001111011011",
    "111111111101010110100100101110110",
    "000010000100010111110011011010010",
    "100011111110111110000010000101110",
    "111010001010000110001101101001001",
    "001000100110110101011001001111111",
    "011100010000001100101010000011000",
    "101110111001000001010010111110001",
    "000000001101011100111100100011000",
    "111111101011110011111101101010000",
    "100000101000001101101001100011110",
    "101110100001011011100011111110110",
    "101110101111011010010110000101011",
    "101110101001011110101110111101100",
    "100000100000111001001000011110001",
    "111111101110010001110100010010100",
)
GUIA = ("Vamos a unir tu celular. Escanea este código con la cámara del celular e instala KDE Connect (gratis, de "
        "Google Play; también está en F-Droid. Con un iPhone, búscala en la App Store como «KDE Connect»). Luego "
        "conéctalo al mismo wifi que este equipo y ábrelo: yo lo busco mientras tanto y te aviso en cuanto lo vea.")
GUIA_IPHONE = ("Vamos a unir tu iPhone. Escanea este código con la cámara del iPhone e instala KDE Connect de la App "
               "Store (gratis). Luego conéctalo al mismo wifi que este equipo y abre la app: yo lo busco mientras tanto "
               "y te aviso en cuanto lo vea. En iPhone la app tiene que estar abierta para que lo alcance.")
IPHONE = re.compile(r"\bi(?:phone|pad)\b", re.I)
# Lo que solo trae un Android (la app de iOS no lo tiene): si el celular conectado no trae nada de esto, es un iPhone
SOLO_ANDROID = {"kdeconnect_sftp", "kdeconnect_notifications", "kdeconnect_telephony", "kdeconnect_sms"}
REINTENTO = 60.0   # JC 26/11: si no se alcanza, se reintenta solo este rato (la guía del núcleo) mientras aparece
SIN_EMPAREJAR = "Aún no tengo tu celular emparejado; lo hacemos ahora."


def _correr(argv, espera=15):
    # en inglés: «(paired and reachable)» sale traducido según el idioma del sistema y así se lee siempre igual
    entorno = {**os.environ, "LANGUAGE": "C", "LC_MESSAGES": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=espera, stdin=subprocess.DEVNULL, env=entorno)
        return p.returncode, p.stdout
    except (OSError, subprocess.SubprocessError):
        return None, ""


def leer_lista(salida):
    """La salida de «kdeconnect-cli -l» → [{"id", "nombre", "emparejado", "alcanzable"}]."""
    hay = []
    for linea in salida.splitlines():
        m = LINEA.match(linea.strip())
        if not m:
            continue
        estado = m.group("estado").lower()
        hay.append({"id": m.group("id"), "nombre": m.group("nombre").strip()[:60],
                    "emparejado": "paired" in estado and "unpaired" not in estado,
                    "alcanzable": "reachable" in estado and "unreachable" not in estado})
    return hay


ESPERA_RED = 2.0   # tras pedir que busque, lo que tardan en contestar los celulares


ESPERA_DAEMON = 0.25   # entre mirada y mirada mientras arranca (como mucho 20)


def arrancar(correr=_correr):
    """KDE Connect no arranca solo al entrar: se arranca aquí, cuando la persona pide algo del celular. True si está."""
    if correr(["busctl", "--user", "status", "org.kde.kdeconnect"], 5)[0] == 0:
        return True
    correr(["systemd-run", "--user", "--quiet", "--collect", "--unit=markai-kdeconnect",
            "--description=Markai OS · KDE Connect (lo pidió la persona)", DAEMON], 10)
    for _ in range(20):
        time.sleep(ESPERA_DAEMON)
        if correr(["busctl", "--user", "status", "org.kde.kdeconnect"], 5)[0] == 0:
            RATON_APAGADO.clear()
            SIN_RESPUESTA.clear()
            raton_apagado(emparejados(), correr)   # Asus 26/11: antes de que el celular pueda mandar nada
            return True
    return False


def aparatos(refrescar=True, correr=_correr):
    """Los celulares que conoce KDE Connect (None si no está instalado). Refrescar: busca otra vez en la red."""
    if correr is _correr and shutil.which(CLI) is None:
        return None
    PEDIDO["cuando"], PEDIDO["red"] = time.monotonic(), None   # lo pidió ella: mantener() no lo para en esta red
    arrancar(correr)
    if refrescar:
        correr([CLI, "--refresh"], 10)
        time.sleep(ESPERA_RED)
    codigo, salida = correr([CLI, "-l"], 15)
    if codigo is None:
        return None
    lista = leer_lista(salida)
    VISTOS.update({a["id"]: a["nombre"] for a in lista})
    return lista


def _el_suyo(lista):
    """El celular emparejado (y conectado, si hay alguno conectado)."""
    suyos = [a for a in lista if a["emparejado"]]
    return next((a for a in suyos if a["alcanzable"]), suyos[0] if suyos else None)


def bateria(id_, correr=_correr):
    """(carga 0-100, cargando) por el D-Bus de KDE Connect, o None."""
    if not ID.fullmatch(id_):
        return None
    ruta = f"/modules/kdeconnect/devices/{id_}/battery"
    datos = []
    for prop in ("charge", "isCharging"):
        codigo, salida = correr(["busctl", "--user", "get-property", "org.kde.kdeconnect", ruta,
                                 "org.kde.kdeconnect.device.battery", prop], 8)
        if codigo != 0:
            return None
        datos.append(salida.split()[-1] if salida.split() else "")
    try:
        carga = int(datos[0])
    except ValueError:
        return None
    return (carga, datos[1] == "true") if 0 <= carga <= 100 else None


def _dispositivo(id_):
    return f"/modules/kdeconnect/devices/{id_}"


def verificacion(id_, correr=_correr):
    """El código de verificación de KDE Connect para ese aparato (el mismo que enseña el celular), o "". Desde KDE
    Connect 24 lleva la hora del pedido: solo vale después de pedir emparejar."""
    if not ID.fullmatch(id_):
        return ""
    codigo, salida = correr(["busctl", "--user", "get-property", "org.kde.kdeconnect", _dispositivo(id_),
                             "org.kde.kdeconnect.device", "verificationKey"], 8)
    m = re.fullmatch(r's "([0-9A-Za-z]{4,64})"', (salida or "").strip()) if codigo == 0 else None
    return m.group(1) if m else ""


def es_iphone(id_, nombre="", correr=_correr):
    """JC 26/11: si ese celular es un iPhone (o iPad). Por su nombre («iPhone di Marco») o, conectado, porque
    KDE Connect no ve en él nada de lo que solo trae Android (SOLO_ANDROID); lo visto se apunta (celular_iphone) para
    cuando no se alcanza (KDE Connect no dice el sistema del aparato)."""
    if IPHONE.search(str(nombre or "")):
        return True
    if not ID.fullmatch(id_ or ""):
        return False
    sabidos = [i for i in (_ajuste("celular_iphone", []) or []) if isinstance(i, str)]
    if id_ in sabidos:
        return True
    codigo, salida = correr(["busctl", "--user", "get-property", "org.kde.kdeconnect", _dispositivo(id_),
                             "org.kde.kdeconnect.device", "supportedPlugins"], 8)
    plugins = set(re.findall(r'"(kdeconnect_[a-z_]+)"', salida or "")) if codigo == 0 else set()
    if "kdeconnect_ping" in plugins and "kdeconnect_share" in plugins and not plugins & SOLO_ANDROID:
        _poner_ajuste("celular_iphone", (sabidos + [id_])[-MAX_REDES:])
        return True
    return False


def hay_iphone():
    """Si alguno de los celulares emparejados es un iPhone (sin arrancar KDE Connect ni preguntar a nadie)."""
    sabidos = _ajuste("celular_iphone", []) or []
    return any(IPHONE.search(n) or i in sabidos for i, n in emparejados().items())


def no_alcanzable(suyo, que, despues, correr=_correr):
    """JC 26/11: su celular está emparejado pero no contesta. Nada de «no pude» seco: se le dice qué hacer (en un
    iPhone, abrir la app: iOS la duerme) y la guía del núcleo lo reintenta sola REINTENTO segundos (`despues`)."""
    nombre = suyo["nombre"]
    if es_iphone(suyo["id"], nombre, correr):
        texto = (f"Tu iPhone «{nombre}» no me contesta: iOS duerme la app KDE Connect cuando no está abierta. Abre la "
                 "app en tu iPhone y vuelvo a intentarlo (te espero un minuto).")
        if que in ("sonar", "buscar_celular", "encontrar"):
            texto += (" Si lo perdiste, usa «Buscar» de Apple: con la app cerrada, KDE Connect no puede hacerlo "
                      "sonar.")
    else:
        texto = (f"Tu celular «{nombre}» no me contesta. Abre KDE Connect en tu celular, en el mismo wifi que este "
                 "equipo, y vuelvo a intentarlo (te espero un minuto).")
    return Resultado(texto, ok=False, motivo="no_alcanzable",
                     datos={"guia_celular": {"despues": despues, "tope": REINTENTO}})


def apagar_plugins(id_, correr=_correr):
    """Apaga en KDE Connect (para ese aparato) lo de PLUGINS_APAGADOS. True si se apagaron todos."""
    if not ID.fullmatch(id_):
        return False
    return all(correr(["busctl", "--user", "call", "org.kde.kdeconnect", _dispositivo(id_), "org.kde.kdeconnect.device",
                       "setPluginEnabled", "sb", p, "false"], 8)[0] == 0 for p in PLUGINS_APAGADOS)


def _campos(linea):
    """Una línea de «nmcli -t» → sus campos (los «:» y las barras de dentro vienen escapados con una barra)."""
    return [re.sub(r"\\(.)", r"\1", c) for c in re.split(r"(?<!\\):", linea)]


def red_actual(correr=_correr):
    """La conexión de ahora (wifi o cable), por nmcli: {"conexion", "subred", "zona"} o None."""
    import ipaddress
    codigo, salida = correr(["nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "connection", "show", "--active"], 8)
    if codigo != 0:
        return None
    for linea in (salida or "").splitlines():
        campos = _campos(linea)
        if len(campos) != 3 or campos[1] not in ("802-11-wireless", "802-3-ethernet") or not campos[2]:
            continue
        nombre, dispositivo = campos[0], campos[2]
        codigo, direcciones = correr(["nmcli", "-t", "-g", "IP4.ADDRESS", "device", "show", dispositivo], 8)
        if codigo != 0:
            continue
        for d in re.split(r"\s*\|\s*", (direcciones or "").strip()):
            try:
                red = ipaddress.IPv4Interface(d).network
            except ValueError:
                continue
            if red.is_private and not red.is_link_local and 16 <= red.prefixlen <= 30:
                _, zona = correr(["nmcli", "-t", "-g", "connection.zone", "connection", "show", "id", nombre], 8)
                return {"conexion": nombre[:100], "subred": str(red), "zona": (zona or "").strip().lower()}
    return None


def ufw_activo():
    try:
        return bool(re.search(r"^\s*ENABLED\s*=\s*yes\s*$", UFW.read_text(), re.M | re.I))
    except OSError:
        return False


# ───────────────────────── el ecosistema (JC 25/11) ─────────────────────────
CONFIG = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "kdeconnect"
BOTON = "/usr/lib/markai/v3/sistema/celular-boton"
# Los botones de Markai en el celular: lista CERRADA (clave en KDE Connect → (lo que ve la persona, palabra fija))
BOTONES = {"markai_resumen": ("Resumen de hoy", "resumen"),
           "markai_para": ("Para todo", "para"),
           "markai_recordatorios": ("Mis recordatorios", "recordatorios")}
DEL_CELULAR = "Del celular"
PREPARADOS = set()   # ids ya preparados en esta sesión (preparar() escribe sus archivos una vez)
MAX_REDES = 5


def _ajuste(clave, defecto=None):
    try:
        v = json.loads((frenos.DATOS / "ajustes.json").read_text()).get(clave)
    except (OSError, ValueError, AttributeError):
        return defecto
    return defecto if v is None else v


def _poner_ajuste(clave, valor):
    archivo = frenos.DATOS / "ajustes.json"
    try:
        d = json.loads(archivo.read_text())
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    d[clave] = valor
    archivo.parent.mkdir(parents=True, exist_ok=True)
    temporal = archivo.with_name(f".ajustes.json.{os.getpid()}.cel")
    temporal.write_text(json.dumps(d))
    os.replace(temporal, archivo)


def avisos_activos():
    return _ajuste("celular_avisos", True) is True


def emparejados():
    """{id: nombre} de los celulares emparejados, leídos del archivo de KDE Connect (sin arrancarlo)."""
    import configparser
    c = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        c.read(CONFIG / "trusted_devices", encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return {}
    return {g: str(c[g].get("name", "") or g)[:60] for g in c.sections() if ID.fullmatch(g)}


def _ini(valor):
    """Un valor para un archivo INI de Qt (QSettings): entre comillas, con \\ y " escapados."""
    return '"' + str(valor).replace("\\", "\\\\").replace('"', '\\"') + '"'


def carpeta_del_celular(casa=None):
    """«Descargas/Del celular» (la Descargas de verdad de la persona)."""
    return herramientas.carpeta_de("DOWNLOAD", casa) / DEL_CELULAR


def ordenes():
    """El JSON de los botones, tal como lo guarda KDE Connect (clave → nombre y orden)."""
    return json.dumps({k: {"name": nombre, "command": f"{BOTON} {palabra}"} for k, (nombre, palabra) in BOTONES.items()},
                      sort_keys=True)


def preparar(id_, correr=_correr, casa=None):
    """Para ese celular: sus botones (solo los de Markai, cualquier otro se borra), lo recibido a «Descargas/Del
    celular» y el plugin de comandos encendido. True si quedó."""
    if not ID.fullmatch(id_ or ""):
        return False
    try:
        for plugin, linea in (("kdeconnect_runcommand", f"commands={_ini('@ByteArray(' + ordenes() + ')')}"),
                              ("kdeconnect_share", f"incoming_path={_ini(carpeta_del_celular(casa))}")):
            d = CONFIG / id_ / plugin
            d.mkdir(parents=True, exist_ok=True)
            temporal = d / ".config.markai"
            temporal.write_text(f"[General]\n{linea}\n", encoding="utf-8")
            os.replace(temporal, d / "config")
        carpeta_del_celular(casa).mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    ok = correr(["busctl", "--user", "call", "org.kde.kdeconnect", _dispositivo(id_), "org.kde.kdeconnect.device",
                 "setPluginEnabled", "sb", "kdeconnect_runcommand", "true"], 8)[0] == 0
    # que el plugin lo vuelva a leer y le mande la lista al celular (señal de KDE Connect «configChanged»)
    for plugin in ("kdeconnect_runcommand", "kdeconnect_share"):
        correr(["busctl", "--user", "emit", f"/kdeconnect/{id_}/{plugin}", "org.kde.kdeconnect.config",
                "configChanged"], 5)
    PREPARADOS.add(id_)
    return ok


def _en_marcha(correr=_correr):
    return correr(["busctl", "--user", "status", "org.kde.kdeconnect"], 5)[0] == 0


def suyo_conectado(correr=_correr):
    """El celular emparejado y conectado ahora, sin arrancar KDE Connect ni buscar en la red; o None."""
    if not emparejados() or not _en_marcha(correr):
        return None
    codigo, salida = correr([CLI, "-l"], 10)
    if codigo != 0:
        return None
    suyo = _el_suyo(leer_lista(salida))
    return suyo if suyo and suyo["alcanzable"] else None


def avisar(texto, correr=_correr):
    """Manda un aviso de Markai al celular (si la persona no los apagó y está conectado). True si salió."""
    texto = re.sub(r"\s+", " ", str(texto or "")).strip()
    if not texto or not avisos_activos():
        return False
    suyo = suyo_conectado(correr)
    if suyo is None:
        return False
    if len(texto) > 400:
        texto = texto[:399].rsplit(" ", 1)[0] + "…"
    return correr([CLI, "-d", suyo["id"], "--ping-msg", texto], 15)[0] == 0


PEDIDO = {"cuando": -1e9, "red": None}   # la última vez que la persona pidió algo del celular, y en qué red
PEDIDO_VALE = 600.0     # tras pedir algo del celular, KDE Connect sigue en esa red aunque no sea conocida (10 min)
RATON_TOPE = 2 * 3600   # el ratón a distancia se apaga solo a las 2 horas (revisión 26/11: da control total)
RATON_HASTA = {}        # id → hasta cuándo (monotonic) sigue encendido el ratón
RATON_APAGADO = set()   # ids con el ratón a distancia ya apagado (y comprobado) desde que arrancó KDE Connect


def parar_kdeconnect(correr=_correr):
    """Revisión 26/11: KDE Connect deja de anunciarse y de escuchar (al pasar a una red pública o desconocida)."""
    correr(["systemctl", "--user", "stop", "markai-kdeconnect.service"], 15)
    if _en_marcha(correr):   # lo arrancó otro (a mano, o una versión de antes): se le pide salir
        correr(["pkill", "-x", "-U", str(os.getuid()), "kdeconnectd"], 10)
    PREPARADOS.clear()   # al volver a arrancar, sus botones otra vez (y el ratón, apagado)
    RATON_APAGADO.clear()
    RATON_HASTA.clear()   # el ratón encendido con su botón no sobrevive a que KDE Connect se pare
    SIN_RESPUESTA.clear()


def mantener(correr=_correr):
    """Lo llama el núcleo cada poco: con un celular emparejado, KDE Connect arranca si la red de ahora es una donde ya
    estuvo conectado el celular (nunca en otra), sus botones se preparan una vez y se apunta la red. Revisión 26/11: si
    la red de ahora es pública o no es de las conocidas, se para (salvo los 10 minutos tras pedir ella algo del
    celular en esa misma red), y el ratón a distancia se apaga al arrancar y a las 2 horas."""
    pares = emparejados()
    if not pares:
        return False
    red = red_actual(correr)
    redes = [r for r in (_ajuste("celular_redes", []) or []) if isinstance(r, str)]
    conocida = red is not None and red["conexion"] in redes and red["zona"] not in ZONAS_FUERA
    if not _en_marcha(correr):
        if not conocida or not arrancar(correr):
            return False
    elif not conocida:
        ahora = time.monotonic()
        nombre = red["conexion"] if red else None
        if ahora - PEDIDO["cuando"] < PEDIDO_VALE and PEDIDO["red"] is None:
            PEDIDO["red"] = nombre   # la red donde lo pidió
        suyo = suyo_conectado(correr)
        if suyo and red and red["zona"] not in ZONAS_FUERA:   # el celular está ahí: es una red de casa más
            _poner_ajuste("celular_redes", (redes + [red["conexion"]])[-MAX_REDES:])
        elif not (ahora - PEDIDO["cuando"] < PEDIDO_VALE and PEDIDO["red"] == nombre and nombre is not None):
            parar_kdeconnect(correr)
            return False
    for id_ in pares:
        if id_ not in PREPARADOS:
            preparar(id_, correr)
    for id_, hasta in list(RATON_HASTA.items()):
        if time.monotonic() > hasta:   # las 2 horas: fuera, y raton_apagado() lo apaga
            RATON_HASTA.pop(id_, None)
            RATON_APAGADO.discard(id_)
    # el ratón a distancia, apagado para todo emparejado (también el que se emparejó desde el celular), salvo el que
    # la persona encendió con su botón; lo que no salió se reintenta en cada vuelta
    raton_apagado(pares, correr)
    suyo = suyo_conectado(correr)
    if suyo and red and red["zona"] not in ZONAS_FUERA and red["conexion"] not in redes:
        _poner_ajuste("celular_redes", (redes + [red["conexion"]])[-MAX_REDES:])
    return True


_LLEGADOS = {}   # carpeta → nombres ya vistos


def llegados(casa=None):
    """Los archivos nuevos en «Descargas/Del celular» desde la última mirada (la primera solo apunta lo que hay). Se les
    quita el permiso de ejecución: es contenido de fuera."""
    carpeta = carpeta_del_celular(casa)
    try:
        hay = {e.name for e in os.scandir(carpeta) if e.is_file(follow_symlinks=False)
               and not e.name.startswith(".") and not e.name.endswith((".part", ".kdeconnect-tmp"))}
    except OSError:
        return []
    clave = str(carpeta)
    primera = clave not in _LLEGADOS
    nuevos = sorted(hay - _LLEGADOS.get(clave, set()))
    _LLEGADOS[clave] = hay
    # revisión 26/11: también lo que ya estaba al arrancar (pudo llegar con Markai apagado)
    for n in nuevos:
        try:
            ruta = carpeta / n
            fd = os.open(ruta, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
            try:
                modo = os.fstat(fd).st_mode
                if modo & 0o111:
                    os.fchmod(fd, modo & 0o7777 & ~0o111)
            finally:
                os.close(fd)
        except OSError:
            pass
    return [] if primera else nuevos   # la primera mirada solo apunta lo que hay (no se avisa de lo viejo)


def nombre_visible(nombre):
    """El nombre de un archivo que llegó (lo puso el celular o quien se lo mandó): sin marcas ni saltos, corto."""
    t = re.sub(r"[\x00-\x1f\x7f<>«»\"`]", "", str(nombre or "")).strip()
    return t if len(t) <= 60 else t[:40] + "…" + t[-15:]


def raton(id_, si, correr=_correr):
    if not ID.fullmatch(id_ or ""):
        return False
    ok = correr(["busctl", "--user", "call", "org.kde.kdeconnect", _dispositivo(id_), "org.kde.kdeconnect.device",
                 "setPluginEnabled", "sb", RATON, "true" if si else "false"], 8)[0] == 0
    if si or not ok:
        RATON_APAGADO.discard(id_)
    return ok


def _encendido(id_, plugin, correr=_correr):
    """True/False según KDE Connect (isPluginEnabled), o None si no lo dice."""
    codigo, salida = correr(["busctl", "--user", "call", "org.kde.kdeconnect", _dispositivo(id_),
                             "org.kde.kdeconnect.device", "isPluginEnabled", "s", plugin], 8)
    s = (salida or "").strip() if codigo == 0 else ""
    return True if s == "b true" else False if s == "b false" else None


def _raton_encendido(id_, correr=_correr):
    return _encendido(id_, RATON, correr)


SIN_RESPUESTA_TOPE = 10   # vueltas de mantener() sin que KDE Connect diga si quedó apagado: se apunta y se deja
SIN_RESPUESTA = {}        # id → vueltas sin respuesta


def raton_apagado(ids, correr=_correr):
    """Asus 26/11: el iPhone de JC movió el ratón (kdeconnect.plugin.mousepad, 12:34) aunque nadie lo encendió: se
    había emparejado desde el celular (apagar_plugins solo corría al emparejar con Markai) y KDE Connect lo trae
    encendido. Ahora, para cada aparato emparejado, se apaga al arrancar KDE Connect y se comprueba; si no sale (aún no
    está su objeto en D-Bus), se reintenta en la siguiente vuelta de mantener(). Salvo el que la persona encendió con su
    botón (RATON_HASTA, hasta las 2 horas).

    Revisión 26/11: no solo el ratón, todo PLUGINS_APAGADOS (el teclado, el portapapeles compartido, el presentador y
    el bloqueo), que un celular emparejado desde el propio celular también trae encendido. Si KDE Connect no contesta
    si quedó apagado (None), no se da por hecho: se reintenta en la próxima vuelta, con un tope y apuntado en el
    registro."""
    for id_ in ids:
        if id_ in RATON_APAGADO or not ID.fullmatch(id_ or ""):
            continue
        boton = id_ in RATON_HASTA and time.monotonic() <= RATON_HASTA[id_]
        estados = []
        for p in PLUGINS_APAGADOS:
            if boton and p == RATON:
                continue   # el ratón que ella encendió con su botón sigue hasta las 2 horas
            ok = correr(["busctl", "--user", "call", "org.kde.kdeconnect", _dispositivo(id_),
                         "org.kde.kdeconnect.device", "setPluginEnabled", "sb", p, "false"], 8)[0] == 0
            estados.append(_encendido(id_, p, correr) if ok else True)
        if all(e is False for e in estados):
            RATON_APAGADO.add(id_)
            SIN_RESPUESTA.pop(id_, None)
            if not boton:
                RATON_HASTA.pop(id_, None)
        elif True not in estados:   # apagado, pero KDE Connect no dice cómo quedó
            n = SIN_RESPUESTA[id_] = SIN_RESPUESTA.get(id_, 0) + 1
            if n >= SIN_RESPUESTA_TOPE:
                registro.warning("celular: KDE Connect no confirma lo apagado tras %d vueltas; se deja de mirar", n)
                RATON_APAGADO.add(id_)
                SIN_RESPUESTA.pop(id_, None)
            else:
                registro.info("celular: KDE Connect no confirma lo apagado (vuelta %d); se reintenta", n)


# ───────────────────────── lo que hace ─────────────────────────
async def _brazo(brazo, verbo, args, con_permiso=True):
    try:
        ficha = await brazo.permiso(verbo, args) if con_permiso else None
        return await brazo.hacer(verbo, args, ficha)
    except Exception:
        return {"ok": False}


async def _abrir_red(args, brazo, correr):
    """Con el botón: el brazo abre los puertos de KDE Connect solo para la subred de esa conexión (y lo comprueba)."""
    nombre = str(args.get("nombre", "") or "")
    subred = REDES_VISTAS.get(nombre)
    if not subred:   # revisión 25/11: nada de «dime otra vez…»: se vuelve a mirar y la guía sigue
        return await _de_nuevo("Ya no veo esa red; lo miro otra vez.", brazo, correr)
    r = await _brazo(brazo, "respaldo.cortafuegos_celular", {"conexion": nombre, "subred": subred,
                                                             **({"boton": True} if args.get("boton") is True else {})})
    if not r.get("ok"):
        return Resultado(str(r.get("texto") or "No pude abrir los puertos del celular en tu cortafuegos."), ok=False,
                         motivo=str(r.get("motivo") or "fallo"))
    if (r.get("datos") or {}).get("cortafuegos"):
        herramientas.PASOS.append({"tipo": "accion", "herramienta": "respaldo", "accion": "celular",
                                   "args": {"que": "cerrar_red"}})
    return Resultado((str(r.get("texto") or "") + " Ahora abre KDE Connect en tu celular: lo busco y te aviso en cuanto "
                      "lo vea.").strip(), datos={"guia_celular": {}})


async def _de_nuevo(cabeza, brazo, correr):
    """Lo que se vio ya no está (otra red, el celular se fue): se vuelve a buscar ahí mismo, como «empareja mi
    celular» (si lo ve, «¿lo emparejo?»; si no, la guía sigue buscando), sin mandar a decir otra frase."""
    r = await celular({"que": "emparejar"}, brazo, correr)
    return Resultado(f"{cabeza} {r.texto}".strip(), ok=r.ok, motivo=r.motivo, datos=r.datos)


async def _cerrar_red(brazo):
    """Quita del cortafuegos las reglas del celular que puso Markai (deshacer, desemparejar). Sin permiso: solo quita."""
    r = await _brazo(brazo, "respaldo.cerrar_celular", {}, con_permiso=False)
    if r.get("ok"):
        return " " + str(r.get("texto") or "") if (r.get("datos") or {}).get("cortafuegos") else ""
    return " No pude cerrar los puertos del celular en tu cortafuegos."


async def celular(args, brazo, correr=_correr):
    que = str(args.get("que", "") or "").lower()
    if que == "cerrar_red":
        extra = (await _cerrar_red(brazo)).strip()
        return Resultado(extra or "No había puertos del celular abiertos en tu cortafuegos.")
    if que == "abrir_red":
        return await _abrir_red(args, brazo, correr)
    if que in ("avisos_no", "avisos_si"):   # JC 25/11: sin buscar el celular (es un ajuste de Markai)
        await asyncio.to_thread(_poner_ajuste, "celular_avisos", que == "avisos_si")
        if que == "avisos_no":
            return Resultado("Listo: ya no te mando avisos al celular. Cuando quieras, dime «mándame los avisos al "
                             "celular».")
        extra = (" En iPhone solo llegan con la app KDE Connect abierta (iOS la duerme cuando no lo está)."
                 if await asyncio.to_thread(hay_iphone) else "")
        return Resultado("Listo: tus recordatorios, alarmas y el resumen de la mañana también llegarán a tu celular "
                         "cuando esté conectado." + extra)
    lista = await asyncio.to_thread(aparatos, que in ("emparejar", "buscar", "listar", ""), correr)
    if lista is None:
        return Resultado(SIN_KDECONNECT, ok=False, motivo="sin_kdeconnect")
    if que == "desemparejar":
        id_, nombre = str(args.get("id", "") or ""), str(args.get("nombre", "") or "")
        if not id_:
            suyo = _el_suyo(lista)
            if suyo is None:
                return Resultado("No tengo ningún celular emparejado.", ok=False, motivo="sin_celular")
            return Resultado(f"Tu celular es «{suyo['nombre']}».", datos={"confirmar": {
                "herramienta": "respaldo", "accion": "celular",
                "args": {"que": "desemparejar", "id": suyo["id"], "nombre": suyo["nombre"]},
                "texto": "desempareja mi celular"}})
        if VISTOS.get(id_) != nombre or not ID.fullmatch(id_):
            return Resultado("Ese celular ya no aparece.", ok=False, motivo="no_esta")
        await asyncio.to_thread(raton, id_, False, correr)   # revisión 26/11: el ratón a distancia, apagado antes
        RATON_HASTA.pop(id_, None)
        codigo, _ = await asyncio.to_thread(correr, [CLI, "--unpair", "-d", id_], 15)
        if codigo != 0:
            return Resultado(f"No pude desemparejar «{nombre}».", ok=False, motivo="fallo")
        extra = await _cerrar_red(brazo)
        return Resultado(f"Listo: «{nombre}» ya no está emparejado con este equipo.{extra}")
    if que == "emparejar":
        id_, nombre = str(args.get("id", "") or ""), str(args.get("nombre", "") or "")
        if id_:   # ya con el botón (los frenos miraron que es uno que vio KDE Connect, con ese nombre)
            if VISTOS.get(id_) != nombre or not ID.fullmatch(id_):   # revisión 25/11: se busca otra vez, sin «dime…»
                return await _de_nuevo("Ese celular ya no aparece; lo busco otra vez.", brazo, correr)
            apagados = await asyncio.to_thread(apagar_plugins, id_, correr)
            await asyncio.to_thread(preparar, id_, correr)   # JC 25/11: sus botones (lista cerrada) y «Del celular»
            codigo, _ = await asyncio.to_thread(correr, [CLI, "--pair", "-d", id_], 20)
            if codigo != 0:
                return Resultado(f"No pude pedirle a «{nombre}» que se empareje. ¿Sigue con KDE Connect abierto y en el "
                                 "mismo wifi?", ok=False, motivo="fallo")
            clave = await asyncio.to_thread(verificacion, id_, correr)
            if clave:
                texto = (f"Le pedí a «{nombre}» que se empareje: acepta en tu celular solo si enseña este mismo código: "
                         f"{clave}.")
            else:
                texto = (f"Le pedí a «{nombre}» que se empareje: acepta en tu celular (el código tiene que ser el mismo "
                         "en los dos).")
            if apagados:
                texto += (" Por seguridad dejé apagados el ratón y el teclado a distancia y el portapapeles compartido "
                          "(si quieres manejar el computador desde el celular, dime «usa mi celular como ratón»).")
            return Resultado(texto)
        nuevos = [a for a in lista if a["alcanzable"] and not a["emparejado"]]
        if not nuevos:
            suyo = _el_suyo(lista)
            if suyo and suyo["alcanzable"]:
                return Resultado(f"Tu celular «{suyo['nombre']}» ya está emparejado y conectado.")
            if ufw_activo():   # el cortafuegos no deja verlo: se ofrece abrir, con el botón, solo para esta red
                red = await asyncio.to_thread(red_actual, correr)
                if red is None:
                    return Resultado("Tu cortafuegos está activo y no sé a qué red estás conectado, así que el celular "
                                     "no puede ver este equipo.", ok=False, motivo="sin_red")
                if red["zona"] in ZONAS_FUERA:
                    return Resultado(f"Tu cortafuegos está activo y la red «{red['conexion']}» está marcada como "
                                     "pública: ahí no abro los puertos del celular.", ok=False, motivo="publica")
                REDES_VISTAS[red["conexion"]] = red["subred"]
                return Resultado("Tu cortafuegos no deja que el celular vea este equipo.", datos={"confirmar": {
                    "herramienta": "respaldo", "accion": "celular",
                    "args": {"que": "abrir_red", "nombre": red["conexion"]}, "texto": "empareja mi celular"}})
            # JC 24/11: nada de «dime otra vez…»: el QR para la app y la búsqueda siguen solos (el núcleo). JC 26/11:
            # si dijo «iPhone», el de la App Store (el de Google Play no le sirve)
            if args.get("iphone") is True:
                return Resultado(GUIA_IPHONE, datos={"guia_celular": {}, "qr": list(QR_KDECONNECT_IPHONE)})
            return Resultado(GUIA, datos={"guia_celular": {}, "qr": list(QR_KDECONNECT)})
        if len(nuevos) == 1:
            a = nuevos[0]
            return Resultado(f"Veo el celular «{a['nombre']}».", datos={"confirmar": {
                "herramienta": "respaldo", "accion": "celular",
                "args": {"que": "emparejar", "id": a["id"], "nombre": a["nombre"]}, "texto": "empareja mi celular"}})
        return Resultado("Veo varios celulares. ¿Cuál es el tuyo?", datos={"opciones": [
            {"texto": a["nombre"], "herramienta": "respaldo", "accion": "celular",
             "args": {"que": "emparejar", "id": a["id"], "nombre": a["nombre"]}} for a in nuevos[:8]]})
    suyo = _el_suyo(lista)
    if suyo is None:   # JC 24/11: la guía arranca aquí, y lo pedido se hace en cuanto quede emparejado
        return await sin_emparejar({"herramienta": "respaldo", "accion": "celular", "args": {"que": que}}, brazo,
                                   correr)
    if not suyo["alcanzable"]:   # JC 26/11: qué hacer, y se reintenta solo un minuto
        return await asyncio.to_thread(no_alcanzable, suyo, que, {"herramienta": "respaldo", "accion": "celular",
                                                                  "args": {"que": que}}, correr)
    if que in ("bateria", "carga"):
        b = await asyncio.to_thread(bateria, suyo["id"], correr)
        if b is None:
            if await asyncio.to_thread(es_iphone, suyo["id"], suyo["nombre"], correr):
                return Resultado(f"Tu iPhone «{suyo['nombre']}» aún no me dice su batería: deja la app KDE Connect "
                                 "abierta un momento y vuelvo a mirarla.", ok=False, motivo="sin_bateria")
            return Resultado(f"Tu celular «{suyo['nombre']}» no me dice su batería. En KDE Connect del celular, deja "
                             "activado «Informe de batería».", ok=False, motivo="sin_bateria")
        return Resultado(f"Tu celular «{suyo['nombre']}» tiene {b[0]} % de batería" +
                         (" y está cargando." if b[1] else "."))
    if que in ("raton_si", "raton_no"):   # JC 25/11: el ratón y el teclado desde el celular, solo si lo pide
        if not await asyncio.to_thread(raton, suyo["id"], que == "raton_si", correr):
            return Resultado("No pude cambiarlo en tu celular.", ok=False, motivo="fallo")
        if que == "raton_no":
            RATON_HASTA.pop(suyo["id"], None)
            return Resultado(f"Listo: «{suyo['nombre']}» ya no maneja el ratón ni el teclado de este equipo.")
        RATON_HASTA[suyo["id"]] = time.monotonic() + RATON_TOPE
        return Resultado(f"Listo: abre la app en tu celular «{suyo['nombre']}» y toca «Entrada remota» para mover el ratón y "
                         "escribir. La primera vez el computador te pedirá permiso en la pantalla. Se apaga solo en 2 "
                         "horas, al reiniciar o al desemparejarlo; antes, dime «deja de usar el celular como ratón».")
    if que in ("sonar", "buscar_celular", "encontrar"):
        iphone = await asyncio.to_thread(es_iphone, suyo["id"], suyo["nombre"], correr)
        codigo, _ = await asyncio.to_thread(correr, [CLI, "-d", suyo["id"], "--ring"], 15)
        if codigo != 0:
            return Resultado("No pude hacerlo sonar.", ok=False, motivo="fallo")
        if iphone:
            # la app de iOS (FindMyPhone de kdeconnect-ios): aviso con sonido y vibración cada 4 s, con la app abierta
            return Resultado(f"Haciendo sonar «{suyo['nombre']}»: suena y vibra mientras la app KDE Connect está "
                             "abierta, hasta que toques su aviso.")
        return Resultado(f"Haciendo sonar «{suyo['nombre']}».")
    return Resultado(f"Tu celular «{suyo['nombre']}» está emparejado y conectado.")


async def enviar(args, trabajo, correr=_correr):
    casa = pathlib.Path(trabajo).resolve()
    dicho = str(args.get("archivo", "") or "").strip()
    if not dicho:
        dicho = herramientas.recien_hecho(casa) or ""
    if not dicho:
        return Resultado("¿Qué archivo le mando a tu celular? Dime su nombre.", ok=False, motivo="falta_dato")
    real = herramientas._real(casa, dicho)
    if real is None or not real.exists():
        parecido = await asyncio.to_thread(herramientas.archivo_parecido, casa, dicho)
        real = herramientas._real(casa, parecido) if parecido else None
    if real is None or not real.exists():
        return Resultado(f"No encuentro «{dicho}» en tus carpetas.", ok=False, motivo="no_esta")
    if real.is_dir():
        return Resultado("Al celular le mando archivos, no carpetas enteras. Si quieres, la comprimo antes («comprime la "
                         f"carpeta {real.name}») y te mando el .zip.", ok=False, motivo="carpeta")
    lista = await asyncio.to_thread(aparatos, False, correr)
    if lista is None:
        return Resultado(SIN_KDECONNECT, ok=False, motivo="sin_kdeconnect")
    suyo = _el_suyo(lista)
    if suyo is None:   # JC 24/11: la guía arranca aquí; con el celular ya emparejado, se manda solo
        return await sin_emparejar({"herramienta": "respaldo", "accion": "enviar_celular",
                                    "args": {"archivo": str(real.relative_to(casa))}}, None, correr)
    if not suyo["alcanzable"]:   # JC 26/11: «una vez sí y otra no» era el iPhone dormido: qué hacer, y se reintenta
        return await asyncio.to_thread(no_alcanzable, suyo, "enviar", {
            "herramienta": "respaldo", "accion": "enviar_celular", "args": {"archivo": str(real.relative_to(casa))}},
            correr)
    iphone = await asyncio.to_thread(es_iphone, suyo["id"], suyo["nombre"], correr)
    codigo, _ = await asyncio.to_thread(correr, [CLI, "-d", suyo["id"], "--share", str(real)], 30)
    if codigo != 0:
        return Resultado("No pude mandarlo al celular.", ok=False, motivo="fallo")
    donde = "queda en sus Descargas"
    if iphone:
        donde = "en el iPhone, las fotos y los vídeos quedan en Fotos y lo demás en Archivos › KDE Connect"
    return Resultado(f"Listo: mandé «{real.name}» a tu celular «{suyo['nombre']}» ({donde}).",
                     datos={"archivo": str(real.relative_to(casa))})


async def sin_emparejar(despues, brazo, correr=_correr):
    """Lo pidió del celular y no hay ninguno emparejado (JC 24/11): la guía de emparejar empieza ya (si ve uno, «¿lo
    emparejo?»; si no, el QR de la app) y `despues` (lo que pidió, puesto por este código) queda para cuando lo esté."""
    r = await celular({"que": "emparejar"}, brazo, correr)
    datos = dict(r.datos or {}) if isinstance(r.datos, dict) else {}
    guia = dict(datos.get("guia_celular") or {})
    guia["despues"] = despues
    datos["guia_celular"] = guia
    texto = r.texto if r.texto.startswith(SIN_EMPAREJAR) else f"{SIN_EMPAREJAR} {r.texto}"
    return Resultado(texto, ok=r.ok, motivo=r.motivo, datos=datos)


CORRER = _correr   # las pruebas ponen uno falso


async def ejecutar(accion, args, brazo, trabajo):
    if accion == "enviar_celular":
        return await enviar(args, trabajo, CORRER)
    return await celular(args, brazo, CORRER)


# ───────────────────────── frases (camino rápido, sin IA) ─────────────────────────
_CEL = r"(?:celular|telefono|movil|cel|smartphone|android|iphone)"
EMPAREJA = re.compile(rf"(?:empareja|emparejame|emparejar|conecta|conectame|vincula|vinculame|enlaza|enlazame|sincroniza)"
                      rf"(?: el| mi| este| un)? {_CEL}(?: con (?:el|este|mi) (?:computador|equipo|pc|portatil|compu))?"
                      r"(?: (?:con|por) kde ?connect)?")
BATERIA = re.compile(rf"(?:(?:que|cuanta|cuanto de|como esta la|como va la) (?:bateria|carga) "
                     rf"(?:tiene|le queda a|le queda al|hay en|lleva) (?:mi|el) {_CEL}"
                     rf"|(?:la )?(?:bateria|carga) (?:de|del) (?:mi )?{_CEL}|(?:mi|el) {_CEL} (?:tiene|esta con) "
                     r"(?:bateria|carga)|cuanta (?:bateria|carga) le queda (?:a|al) (?:mi )?(?:celular|telefono|movil))")
SONAR = re.compile(rf"(?:haz|has|hacer|pon a) sonar (?:a )?(?:mi|el) {_CEL}"
                   rf"|(?:donde esta|no encuentro|busca|buscame|encuentra|encuentrame) (?:mi|el) {_CEL}")
DESEMPAREJA = re.compile(rf"(?:desempareja|desemparejar|desvincula|desvinculame|olvida)(?: el| mi)? {_CEL}"
                         r"(?: de(?:l| este)? (?:computador|equipo|pc|portatil|compu))?")
ESTA = re.compile(rf"(?:esta|tengo) (?:conectado|emparejado|vinculado) (?:mi|el) {_CEL}")
ENVIA = re.compile(rf"(?:manda|mandalo|mandala|mandame|mandamelo|mandamela|envia|envialo|enviala|enviame|enviamelo"
                   rf"|pasa|pasalo|pasala|pasame|pasamelo|pasamela|comparte|compartelo|compartela)(?: (?P<a>.+?))? "
                   rf"(?:al|a mi|a el|para el|para mi|en el|en mi) {_CEL}")
# JC 25/11: los avisos al celular y el celular como ratón (antes de ENVIA: «mándame los avisos al celular»)
_AVISOS = r"(?:los |mis )?(?:avisos|recordatorios|alarmas|notificaciones)"
AVISOS_NO = re.compile(rf"(?:no|ya no) (?:me )?(?:mandes|envies|pases|pongas) {_AVISOS} (?:al|a mi|en el|en mi) {_CEL}"
                       rf"|(?:deja de|para de) (?:mandarme|enviarme|mandar|enviar) {_AVISOS} (?:al|a mi) {_CEL}"
                       rf"|(?:apaga|quita|desactiva) {_AVISOS} (?:del|al|en el|de mi|en mi) {_CEL}")
AVISOS_SI = re.compile(rf"(?:mandame|enviame|pasame|manda|envia) (?:tambien )?{_AVISOS} (?:tambien )?(?:al|a mi) {_CEL}"
                       rf"|avisame (?:tambien )?(?:en|por) (?:el|mi) {_CEL}"
                       rf"|(?:enciende|activa|pon|prende) {_AVISOS} (?:del|al|en el|de mi|en mi) {_CEL}")
_RATON = r"(?:raton|mouse|teclado|control(?: remoto)?|touchpad|panel tactil)"
RATON_SI = re.compile(rf"(?:usa|quiero usar|deja usar|dejame usar|pon) (?:mi|el) {_CEL} (?:como|de) {_RATON}"
                      rf"(?: y (?:como |de )?{_RATON})?"
                      rf"|(?:quiero )?(?:manejar|controlar|mover) (?:el|este) (?:computador|equipo|pc|raton|portatil) "
                      rf"(?:con|desde) (?:mi|el) {_CEL}"
                      rf"|(?:activa|enciende|prende) el (?:control remoto|raton) (?:del|desde el|con el) {_CEL}")
RATON_NO = re.compile(rf"(?:deja de|no) usar (?:mi|el) {_CEL} (?:como|de) {_RATON}(?: y (?:como |de )?{_RATON})?"
                      rf"|(?:apaga|quita|desactiva) el (?:control remoto|raton) (?:del|desde el|con el) {_CEL}"
                      rf"|(?:que )?(?:mi|el) {_CEL} (?:ya )?no (?:maneje|controle|mueva) (?:el|este) "
                      r"(?:computador|equipo|pc|raton)")
_ESTO = re.compile(r"(?:esto|eso|esta|este|esa|ese|estas|estos)(?: (?:fotos?|imagen(?:es)?|archivos?|documentos?|pdf"
                   r"|carta))?|lo|la")


def entender(t):
    for regla, que in ((AVISOS_NO, "avisos_no"), (AVISOS_SI, "avisos_si"), (RATON_NO, "raton_no"),
                       (RATON_SI, "raton_si")):
        if regla.fullmatch(t):
            return ("hacer", "respaldo", "celular", {"que": que})
    if EMPAREJA.fullmatch(t):   # JC 26/11: «empareja mi iPhone» → el QR de la App Store
        return ("hacer", "respaldo", "celular", {"que": "emparejar", **({"iphone": True} if IPHONE.search(t) else {})})
    if DESEMPAREJA.fullmatch(t):
        return ("hacer", "respaldo", "celular", {"que": "desemparejar"})
    if BATERIA.fullmatch(t):
        return ("hacer", "respaldo", "celular", {"que": "bateria"})
    if SONAR.fullmatch(t):
        return ("hacer", "respaldo", "celular", {"que": "sonar"})
    if ESTA.fullmatch(t):
        return ("hacer", "respaldo", "celular", {"que": "buscar"})
    m = ENVIA.fullmatch(t)
    if m:
        a = (m.group("a") or "").strip()
        if _ESTO.fullmatch(a) or not a:
            return None   # «esto»: lo de delante lo sabe el núcleo (de_contexto); sin él, la IA pregunta
        a = re.sub(r"^(?:el|la|los|las|mi|mis) (?:archivo |documento |foto |imagen |pdf )?(?:de |del )?(?:la |el )?", "",
                   a)
        return ("hacer", "respaldo", "enviar_celular", {"archivo": a})
    return None


def de_contexto(t, delante):
    """«Manda esto al celular» con algo delante (lo que abrió o hizo Markai)."""
    m = ENVIA.fullmatch(t)
    if not m:
        return None
    a = (m.group("a") or "").strip()
    if a and not _ESTO.fullmatch(a):
        return None   # con su nombre: lo entiende entender()
    # sin nada delante: lo último que hizo Markai (enviar() lo busca) o se le pregunta cuál
    return ("hacer", "respaldo", "enviar_celular", {"archivo": str(delante or "")})


# ───────────────────────── frenos ─────────────────────────
_PIDE_CELULAR = re.compile(r"celular|telefono|movil|\bcel\b|smartphone|android|iphone|kde")


def freno(herramienta, args, tarea, trabajo, leyo_de_fuera):
    t = frenos._normal(tarea)
    if herramienta == "celular":
        que = str(args.get("que", "")).lower()
        if que in ("cerrar_red", "avisos_no", "raton_no"):
            return frenos.LIBRE, ""   # solo quita: reglas suyas del cortafuegos, los avisos o el ratón a distancia
        if leyo_de_fuera and not _PIDE_CELULAR.search(t):
            return frenos.BLOQUEADO, "quiere usar tu celular, que tú no pediste, después de leer contenido de fuera"
        if que in ("emparejar", "desemparejar") and args.get("id"):
            id_, nombre = str(args.get("id")), str(args.get("nombre", ""))
            if VISTOS.get(id_) != nombre:
                return frenos.BLOQUEADO, "ese celular no lo vi yo en tu red; dime «empareja mi celular» y lo busco"
            if que == "desemparejar":
                return frenos.CON_VOZ, f"desempareja «{nombre}» (y cierra sus puertos en el cortafuegos)"
            # revisión 24/11: cualquiera puede llamar «Mi celular» a su teléfono en un café: solo con el botón
            return frenos.CON_OK, (f"empareja «{nombre}» con este equipo; tu celular también tiene que aceptar y los "
                                   "dos enseñan el mismo código")
        if que == "raton_si":
            # JC 25/11: el celular maneja el ratón y el teclado de este equipo. Revisión 26/11: eso es control total
            # del equipo: siempre con el botón de la pantalla (una voz no basta), y se apaga solo (RATON_TOPE)
            return frenos.CON_OK, "deja que tu celular maneje el ratón y el teclado de este equipo (control total)"
        if que == "avisos_si" and leyo_de_fuera:
            return frenos.CON_VOZ, "manda tus avisos también al celular después de leer contenido de fuera"
        if que == "abrir_red":
            nombre = str(args.get("nombre", ""))
            subred = REDES_VISTAS.get(nombre)
            if not subred:
                return frenos.BLOQUEADO, "esa red no la vi yo; dime «empareja mi celular» y la miro"
            return frenos.CON_OK, (f"abre en el cortafuegos los puertos de KDE Connect (1714 a 1764) solo para la red "
                                   f"«{nombre}» ({subred}); se puede deshacer")
        return frenos.LIBRE, ""
    if herramienta == "enviar_celular":
        archivo = str(args.get("archivo", "") or "")
        if leyo_de_fuera:
            if not _PIDE_CELULAR.search(t):
                return frenos.BLOQUEADO, ("quiere mandar un archivo tuyo al celular, que tú no pediste, después de leer "
                                          "contenido de fuera")
            nombrado = any(w in frenos._palabras_sin_tildes(tarea) for w in
                           frenos._palabras_sin_tildes(pathlib.PurePath(archivo).stem) if len(w) >= 4)
            if not nombrado:
                return frenos.CON_VOZ, f"manda «{pathlib.PurePath(archivo).name}» a tu celular después de leer contenido de fuera"
        return frenos.LIBRE, ""   # su celular, ya emparejado con su «sí»: como pasarlo a su memoria USB
    return None

