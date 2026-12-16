"""canal · las actualizaciones de Markai por internet, firmadas (beta pública, 25/11). Sin tocar nada del sistema.

Hasta ahora solo se actualizaba con «sudo markai-actualizar ARCHIVO.sh» desde una memoria. Ahora, en una carpeta web
(la URL base, en un solo sitio: /etc/markai/actualizaciones.conf) Markai Studio publica dos archivos:

    ultima.json          un solo archivo con dos campos (revisión 25/11: antes la firma iba aparte y, entre subir una y
                         otro, los equipos veían una firma que no cuadraba; ahora se sube de una vez):
                           «manifiesto»  el texto exacto del manifiesto (JSON): versión, fecha, hasta cuándo vale
                                         («caduca»), URL https del .sh, su sha256, su tamaño, la versión mínima desde
                                         la que se puede poner y unas notas cortas en español
                           «firma»       la firma Ed25519 (en base64) del mensaje «markai-manifiesto / sha256 de ese
                                         texto», con la misma llave que firma los .sh (la pública ya va en el sistema).
                                         El mensaje empieza distinto que el de los .sh («markai-actualizacion»): una
                                         firma de uno no vale para el otro.
    markai-VERSION.sh    la actualización de siempre (hacer-actualizacion.sh), con su propia firma en la última línea

Lo usan dos: `v3/sistema/novedades` (de la persona, de vez en cuando: ¿hay una nueva? → la pregunta en la barra) y el
brazo (root, verbo «markai.actualizar», tras el «sí»: lo vuelve a bajar y comprobar todo él, sin fiarse de nada de la
sesión). Y `sistema/actualizacion/publicar.sh` en el Mac, para hacer y comprobar el manifiesto.

Contra quien se ponga en medio (o una web de descargas tomada):
  - firma: sin la llave de Markai Studio no hay manifiesto bueno; el .sh se compara con el sha256 firmado y además
    lleva su firma, que markai-actualizar vuelve a mirar antes de correrlo;
  - bajada de versión: nunca una versión menor o igual que la puesta (/etc/markai/actualizacion);
  - repetición: nunca un manifiesto con fecha más vieja que el último bueno que se vio (una copia vieja y firmada
    no sirve para esconder la nueva ni para volver a ofrecer una vieja);
  - congelado (revisión 25/11): cada manifiesto caduca (publicar.sh: a los 30 días; hay que volver a publicarlo
    aunque no haya versión nueva). Uno caducado no se pone, y si un equipo lleva días viendo solo caducados (quien
    sirve la web le esconde las nuevas, o Markai Studio se olvidó de publicar), lo dice con suavidad (novedades);
  - solo https (también en las redirecciones: sistema.bajar_https) y tope de tamaño en cada descarga.
Llave de reserva (JC 26/11): la firma vale si la comprueba la llave principal (LLAVE) o la de reserva (RESERVA, si
está; su privada vive solo en las memorias USB de JC). Así se puede rotar la principal si se pierde (v3/CONTRATO.md).
Errores: una excepción `Rechazo` con su motivo; el texto para personas lo pone quien llama.
"""
import base64
import hashlib
import json
import os
import re
import tempfile
import time
import urllib.parse

CONF = "/etc/markai/actualizaciones.conf"
POR_DECIDIR = "[por decidir]"        # el valor de fábrica: el canal apagado hasta que JC diga dónde se aloja
LLAVE = "/usr/share/markai/firma/actualizaciones.pem"
RESERVA = "/usr/share/markai/firma/reserva.pem"   # la llave de reserva (JC 26/11); si no está, solo vale la principal
LLAVES = (LLAVE, RESERVA)
INSTALADA = "/etc/markai/actualizacion"   # «VERSION COMMIT», la escribe plantilla.sh al terminar
MANIFIESTO = "ultima.json"
TOPE_MANIFIESTO = 64 * 1024
TOPE_ARCHIVO = 1_000_000_000          # hoy el .sh ronda los 60 MB (los vídeos de los protectores)
TOPE_NOTAS = 200
FORMATO = 2                           # 2 (25/11): con «caduca», dentro del sobre con su firma
VIGENCIA_MAX = 90 * 86400             # un manifiesto vale como mucho 90 días desde su fecha (publicar.sh: 30)

# Versiones del canal: números con puntos, de 2 a 4 trozos («1.1», «1.2.3»). Las de antes del canal («2411»,
# «prueba») no tienen punto: cuentan como más viejas que cualquiera del canal.
VERSION = re.compile(r"\d{1,6}(?:\.\d{1,6}){1,3}")
SHA256 = re.compile(r"[0-9a-f]{64}")
FIRMA_B64 = re.compile(r"[A-Za-z0-9+/]{86}==")   # 64 bytes de Ed25519 en base64
CAMPOS = {"formato", "version", "fecha", "caduca", "archivo", "sha256", "tamano", "minima", "notas"}
SOBRE = {"manifiesto", "firma"}


class Rechazo(Exception):
    """motivo: canal (apagado), red, web, tope, disco, formato, firma, repetido, caducado, vieja, minima, a_medias,
    hash."""

    def __init__(self, motivo, detalle=""):
        super().__init__(f"{motivo}: {detalle}" if detalle else motivo)
        self.motivo = motivo


# ---------- la configuración y las versiones ----------
# 07/12: las actualizaciones se bajan sin decir «Mozilla». A un navegador SourceForge le da su página «tu descarga
# empezará pronto» (HTML) en vez del archivo; a un programa, la redirección https al espejo con el archivo.
AGENTE = "MarkaiOS/3 (actualizaciones)"

def url_https(url):
    """¿Es una URL https limpia (con nombre de servidor, sin usuario ni contraseña, sin espacios)?"""
    if not isinstance(url, str) or not url or len(url) > 1000 or any(ord(c) <= 32 or ord(c) == 127 for c in url):
        return False
    try:
        partes = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    return partes.scheme == "https" and bool(partes.hostname) and "@" not in partes.netloc and not partes.fragment


def url_base(texto_conf):
    """El texto de actualizaciones.conf → la URL base (sin «/» al final), o None si el canal está apagado: falta,
    sigue «[por decidir]» o no es https."""
    base = None
    for linea in (texto_conf or "").splitlines():
        linea = linea.strip()
        if linea.startswith("URL_BASE="):
            base = linea.split("=", 1)[1].strip().strip('"').strip("'")
    if not base or base == POR_DECIDIR or not url_https(base):
        return None
    return base.rstrip("/")


def version(texto):
    """«1.2.3» → (1, 2, 3); None si no tiene la forma de las versiones del canal."""
    if not isinstance(texto, str) or not VERSION.fullmatch(texto):
        return None
    return tuple(int(x) for x in texto.split("."))


def instalada(texto):
    """El contenido de /etc/markai/actualizacion («VERSION COMMIT») → la versión puesta. Sin archivo o con una versión
    de antes del canal (sin puntos): (0,), más vieja que todas las del canal."""
    primera = (texto or "").split()
    return version(primera[0]) if primera and version(primera[0]) else (0,)


# ---------- el manifiesto ----------
def abrir_sobre(datos):
    """Los bytes de ultima.json → (bytes exactos del manifiesto, texto de la firma). Rechazo("formato") si no es el
    sobre: un JSON con «manifiesto» (texto) y «firma» (texto), nada más."""
    if not isinstance(datos, bytes) or len(datos) > TOPE_MANIFIESTO:
        raise Rechazo("formato", "demasiado grande")
    try:
        s = json.loads(datos.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Rechazo("formato", "no es JSON") from None
    if (not isinstance(s, dict) or set(s) != SOBRE or not isinstance(s["manifiesto"], str)
            or not isinstance(s["firma"], str)):
        raise Rechazo("formato", "no es el sobre del manifiesto")
    return s["manifiesto"].encode("utf-8"), s["firma"]


def hacer_sobre(manifiesto, firma_texto):
    """El ultima.json que se sube: el manifiesto (bytes) y su firma (base64) en un solo archivo."""
    datos = (json.dumps({"manifiesto": manifiesto.decode("utf-8"), "firma": firma_texto.strip()}, ensure_ascii=False,
                        sort_keys=True, indent=1) + "\n").encode()
    abrir_sobre(datos)
    return datos


def leer(datos):
    """Los bytes del manifiesto → dict comprobado campo a campo (nada de más, nada de menos). Rechazo("formato")."""
    if not isinstance(datos, bytes) or len(datos) > TOPE_MANIFIESTO:
        raise Rechazo("formato", "demasiado grande")
    try:
        m = json.loads(datos.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Rechazo("formato", "no es JSON") from None
    if not isinstance(m, dict) or set(m) != CAMPOS:
        raise Rechazo("formato", "campos distintos de los del formato")
    if m["formato"] != FORMATO:
        raise Rechazo("formato", "formato desconocido")
    if not version(m["version"]):
        raise Rechazo("formato", "versión rara")
    if not (version(m["minima"]) or m["minima"] == "0"):
        raise Rechazo("formato", "versión mínima rara")
    if type(m["fecha"]) is not int or not 1_700_000_000 <= m["fecha"] < 10_000_000_000:
        raise Rechazo("formato", "fecha rara")
    if type(m["caduca"]) is not int or not m["fecha"] < m["caduca"] <= m["fecha"] + VIGENCIA_MAX:
        raise Rechazo("formato", "caducidad rara")
    if not url_https(m["archivo"]):
        raise Rechazo("formato", "el archivo no es https")
    if not isinstance(m["sha256"], str) or not SHA256.fullmatch(m["sha256"]):
        raise Rechazo("formato", "sha256 raro")
    if type(m["tamano"]) is not int or not 0 < m["tamano"] <= TOPE_ARCHIVO:
        raise Rechazo("formato", "tamaño raro")
    notas = m["notas"]
    if (not isinstance(notas, str) or not notas.strip() or len(notas) > TOPE_NOTAS
            or any(ord(c) < 32 or 127 <= ord(c) < 160 for c in notas)):
        raise Rechazo("formato", "notas raras")
    return m


def mensaje(datos):
    """Lo que se firma de un manifiesto: «markai-manifiesto» y el sha256 de sus bytes exactos."""
    return f"markai-manifiesto\nsha256={hashlib.sha256(datos).hexdigest()}\n".encode()


def llaves_de(llave):
    """Una llave (ruta PEM) o varias (LLAVES: la principal y la de reserva) → la lista que se prueba. La primera se
    prueba siempre; las de detrás (la de reserva), solo si están: sin reserva.pem, solo vale la principal."""
    if isinstance(llave, (str, os.PathLike)):
        return [os.fspath(llave)]
    llaves = [os.fspath(x) for x in llave]
    return llaves[:1] + [x for x in llaves[1:] if os.path.isfile(x)]


def firma_buena(datos, firma_texto, llave, correr):
    """¿`firma_texto` (base64, el campo «firma» de ultima.json) firma `datos` con la llave pública `llave` (PEM) o
    con alguna de `llave` si es una lista (LLAVES: la principal o la de reserva)?
    `correr(argv) → código` ejecuta openssl (el brazo usa el suyo; en la sesión y en las pruebas, subprocess)."""
    firma_texto = (firma_texto or "").strip()
    if not FIRMA_B64.fullmatch(firma_texto):
        return False
    with tempfile.TemporaryDirectory(prefix="markai-canal-") as d:
        m, f = os.path.join(d, "mensaje"), os.path.join(d, "firma")
        with open(m, "wb") as x:
            x.write(mensaje(datos))
        with open(f, "wb") as x:
            x.write(base64.b64decode(firma_texto))
        return any(correr(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", una, "-rawin", "-in", m,
                           "-sigfile", f]) == 0 for una in llaves_de(llave))


def decidir(m, puesta, fecha_vista, ahora=None):
    """Con el manifiesto ya firmado y leído: ¿se ofrece? Rechazo si no.
    repetido: su fecha es más vieja que la del último bueno visto (alguien sirve uno viejo);
    caducado: ya pasó su «caduca» (alguien sirve uno viejo para esconder las nuevas, o no se volvió a publicar);
    vieja: su versión es menor o igual que la puesta (nunca se baja ni se repite);
    minima: la puesta es demasiado vieja para saltar directamente a esta."""
    if m["fecha"] < (fecha_vista or 0):
        raise Rechazo("repetido", f"{m['fecha']} < {fecha_vista}")
    if (time.time() if ahora is None else ahora) > m["caduca"]:
        raise Rechazo("caducado", f"caducó en {m['caduca']}")
    if version(m["version"]) <= puesta:
        raise Rechazo("vieja", f"{m['version']} <= {'.'.join(map(str, puesta))}")
    if m["minima"] != "0" and puesta < version(m["minima"]):
        raise Rechazo("minima", m["minima"])


def buscar(base, carpeta, bajar, correr, llave, puesta, fecha_vista, ahora=None):
    """Baja ultima.json (el manifiesto con su firma, un solo archivo) a `carpeta` (vacía, de quien llama), lo comprueba
    y decide. bajar(url, destino, tope) → None o el motivo (sistema.bajar_https). Devuelve el manifiesto (dict).
    Rechazo con el motivo si algo no cuadra: la fecha nueva solo se apunta si la firma es buena (quien llama)."""
    sobre = _bajar_corto(bajar, f"{base}/{MANIFIESTO}", os.path.join(carpeta, MANIFIESTO), TOPE_MANIFIESTO)
    datos, firma = abrir_sobre(sobre)
    if not firma_buena(datos, firma, llave, correr):
        raise Rechazo("firma", "el manifiesto no lleva la firma de Markai Studio")
    m = leer(datos)
    try:
        decidir(m, puesta, fecha_vista, ahora)
    except Rechazo as e:
        e.manifiesto = m   # firmado: quien llama puede apuntar su fecha igual
        raise
    return m


def _bajar_corto(bajar, url, destino, tope):
    motivo = bajar(url, destino, tope)
    if motivo:
        raise Rechazo(motivo if motivo in ("red", "web", "tope", "disco") else "red", url)
    try:
        with open(destino, "rb") as f:
            return f.read(tope + 1)
    except OSError:
        raise Rechazo("disco", destino) from None


def bajar_archivo(m, destino, bajar):
    """Baja el .sh del manifiesto a `destino` (nuevo) y comprueba tamaño y sha256. Rechazo: red, web, tope, disco,
    a_medias (llegó menos de lo firmado) o hash (llegó otra cosa). Si no vale, no queda nada en el disco."""
    try:
        motivo = bajar(m["archivo"], destino, m["tamano"])
        if motivo:
            raise Rechazo(motivo if motivo in ("red", "web", "tope", "disco") else "red", m["archivo"])
        h, total = hashlib.sha256(), 0
        try:
            with open(destino, "rb") as f:
                for trozo in iter(lambda: f.read(1 << 20), b""):
                    h.update(trozo)
                    total += len(trozo)
        except OSError:
            raise Rechazo("disco", destino) from None
        if total != m["tamano"]:
            raise Rechazo("a_medias", f"{total} de {m['tamano']} bytes")
        if h.hexdigest() != m["sha256"]:
            raise Rechazo("hash", "no es el archivo firmado")
    except Rechazo:
        try:
            os.unlink(destino)
        except OSError:
            pass
        raise


def version_del_sh(cabeza):
    """La versión que escribe el .sh al ponerse (su línea «VERSION=…»): tiene que ser la del manifiesto."""
    m = re.search(r"^VERSION=(\S+)$", cabeza or "", re.M)
    return m.group(1) if m else ""


# ---------- la red: solo con internet y sin conexión de pago ----------
def red(metered, conectividad):
    """Las respuestas de NetworkManager (busctl get-property … Metered / Connectivity: «u 4») → "ok", "medida" (de
    pago: NM_METERED_YES=1 o GUESS_YES=3, p. ej. datos del celular o un punto de acceso Android) o "sin_red"
    (conectividad conocida y no completa: NM_CONNECTIVITY_FULL=4). Si NetworkManager no contesta, "ok": la
    descarga dirá luego si hay internet."""
    def numero(salida):
        m = re.fullmatch(r"\s*u\s+(\d+)\s*", salida or "")
        return int(m.group(1)) if m else None
    if numero(metered) in (1, 3):
        return "medida"
    c = numero(conectividad)
    if c is not None and c != 0 and c != 4:
        return "sin_red"
    return "ok"


ORDEN_METERED = ["busctl", "get-property", "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
                 "org.freedesktop.NetworkManager", "Metered"]
ORDEN_CONECTIVIDAD = ORDEN_METERED[:-1] + ["Connectivity"]


# ---------- para publicar.sh (en el Mac) ----------
def hacer_manifiesto(version_, archivo_url, sha256, tamano, minima, notas, fecha, caduca):
    """Los bytes del manifiesto (lo que se firma), comprobados con `leer` (lo que no aceptaría un equipo no sale)."""
    m = {"formato": FORMATO, "version": version_, "fecha": int(fecha), "caduca": int(caduca), "archivo": archivo_url,
         "sha256": sha256, "tamano": int(tamano), "minima": minima, "notas": notas}
    datos = (json.dumps(m, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode()
    leer(datos)
    return datos


def _main(argv):
    """python3 -I canal.py manifiesto VERSION URL SHA256 TAMANO MINIMA NOTAS FECHA CADUCA > manifiesto.json
       python3 -I canal.py mensaje manifiesto.json > mensaje         (lo que firma firmar.sh)
       python3 -I canal.py sobre manifiesto.json FIRMA_BASE64 > ultima.json   (los dos en un solo archivo)
       python3 -I canal.py comprobar ultima.json LLAVE.pem [RESERVA.pem]   (sale 0 si vale: firma buena de
                                                          cualquiera de las dos y sin caducar; sin RESERVA.pem, solo
                                                          la primera)"""
    import subprocess
    import sys
    try:
        if len(argv) == 9 and argv[0] == "manifiesto":
            sys.stdout.buffer.write(hacer_manifiesto(*argv[1:]))
            return 0
        if len(argv) == 2 and argv[0] == "mensaje":
            with open(argv[1], "rb") as f:
                sys.stdout.buffer.write(mensaje(f.read()))
            return 0
        if len(argv) == 3 and argv[0] == "sobre":
            with open(argv[1], "rb") as f:
                datos = f.read()
            with open(argv[2], encoding="ascii", errors="replace") as f:
                firma = f.read()
            leer(datos)
            sys.stdout.buffer.write(hacer_sobre(datos, firma))
            return 0
        if len(argv) in (3, 4) and argv[0] == "comprobar":
            with open(argv[1], "rb") as f:
                datos, firma = abrir_sobre(f.read())
            m = leer(datos)
            if time.time() > m["caduca"]:
                raise Rechazo("caducado", str(m["caduca"]))
            bien = firma_buena(datos, firma, argv[2:], lambda a: subprocess.run(
                a, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode)
            return 0 if bien else 1
    except (Rechazo, OSError, ValueError) as e:
        print(f"canal: {e}", file=sys.stderr)
        return 1
    print(_main.__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    import sys
    sys.exit(_main(sys.argv[1:]))
