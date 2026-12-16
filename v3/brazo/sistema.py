# SPDX-License-Identifier: GPL-3.0-or-later
"""sistema · las manos de verdad del brazo (Debian 13). Solo lo usa servicio.py; las pruebas usan uno falso.

- `correr`: órdenes de solo mirar, dentro del propio servicio (que va muy encerrado: ver markai-brazo.service).
- `tarea`: lo que cambia el sistema (apt, flatpak) corre en una unidad de systemd aparte, de usar y tirar, con
  la orden fija que construye verbos.py (nunca un texto para la shell). Su salida llega línea a línea.
- `candidato`: de dónde vendría un paquete (python3-apt, sin escribir nada).
- wifi: por D-Bus con NetworkManager, así la contraseña nunca va en una línea de órdenes (que otros ven en /proc).
"""
import http.client
import json
import logging
import os
import pathlib
import secrets
import shutil
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger("markai.brazo")

ENTORNO = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8", "LANG": "C.UTF-8",
           "DEBIAN_FRONTEND": "noninteractive", "APT_LISTCHANGES_FRONTEND": "none"}
ESTADO = pathlib.Path(os.environ.get("STATE_DIRECTORY", "/var/lib/markai-v3-brazo").split(":")[0])
BASE_ISO = pathlib.Path(__file__).with_name("base.list")  # la lista de lo que trae la ISO, si la hay

# La terminal con permiso (JC 27/11): la orden de administrador corre en esta unidad (una a la vez: verbos._uno), con
# lo de Markai en solo lectura (sus frenos, su lista de acciones, su llave, su registro y sus permisos). No es una
# frontera contra root decidido (podría deshacerlo), pero un «apt», un «cp» o un «rm» no los pisan.
UNIDAD_TERMINAL = "markai-terminal-root"
SOLO_LECTURA_TERMINAL = (
    "-/usr/lib/markai", "-/usr/lib/markai-v3", "-/usr/share/markai", "-/etc/markai", "-/usr/sbin/markai-actualizar",
    "-/var/log/markai-v3", "-/var/lib/markai-v3-brazo", "-/usr/share/polkit-1/actions/org.markai.brazo.policy",
    "-/etc/polkit-1/rules.d/50-markai-brazo.rules", "-/etc/polkit-1/rules.d/50-markai.rules",
    "-/usr/share/dbus-1/system.d/org.markai.Brazo.conf", "-/usr/share/dbus-1/system-services/org.markai.Brazo.service",
    "-/usr/lib/systemd/system/markai-brazo.service", "-/etc/systemd/system/markai-brazo.service.d",
)

NM = "org.freedesktop.NetworkManager"
NM_RUTA = "/org/freedesktop/NetworkManager"


def re_nombre(nombre):
    return bool(nombre) and nombre.isalnum()


# ---------- la foto del sistema (JC 24/11) ----------
# Sin dependencias del resto del brazo: markai-actualizar la usa tal cual antes de poner una actualización de Markai
# (python3 -I sistema.py foto markai "…"). Una carpeta por foto, solo de root:
#   paquetes.tsv  «paquete<TAB>versión» de lo instalado de verdad («ii»)
#   manuales.txt  lo marcado a mano (apt-mark showmanual)
#   info.json     {"tipo", "motivo", "cuando", "n", "paquetes"}
# Sin copia de /etc (revisión 24/11): volver a una foto solo vuelve los programas, nada devolvía /etc, y la copia
# guardaba aparte /etc/shadow, las claves del wifi y las llaves de ssh. Si algún día hay vuelta de /etc, se guardará
# entonces y sin esos secretos. Las copias de /etc de las fotos de antes se borran al tomar la siguiente.
# El id es la hora en UTC y un contador; el orden lo da el contador («n»), no el reloj (que puede ir mal). Se guardan
# las MAX_FOTOS últimas, pero nunca se echa la última de cada tipo: tomar fotos «a mano» no borra la de antes de los
# controladores ni la de antes de actualizar. Antes de tomarla se mira que queden al menos 300 MB libres.
FOTOS = ESTADO / "fotos"
MAX_FOTOS = 5
LIBRE_MIN_FOTO = 300_000_000
ORDEN_PAQUETES = ["dpkg-query", "-W", "-f", "${binary:Package}\t${Version}\t${db:Status-Abbrev}\n"]


def paquetes_dpkg(salida):
    """Salida de ORDEN_PAQUETES → {paquete: versión} (solo lo instalado de verdad)."""
    hay = {}
    for linea in salida.splitlines():
        partes = linea.split("\t")
        if len(partes) == 3 and partes[2].strip().startswith("ii") and partes[0] and partes[1]:
            hay[partes[0]] = partes[1]
    return hay


def _orden_foto(f):
    """Clave para ordenar fotos (la más nueva, la mayor): el contador; las de antes del contador, por su hora."""
    try:
        n = int(f.get("n", -1))
    except (TypeError, ValueError):
        n = -1
    try:
        cuando = float(f.get("cuando", 0))
    except (TypeError, ValueError):
        cuando = 0.0
    return (n, cuando, f.get("id", ""))


def _a_guardar(fotos, maximo):
    """Los ids que se quedan: la última de cada tipo y, hasta `maximo`, las más nuevas."""
    guardar = []
    for f in fotos:   # de la más nueva a la más vieja
        if f.get("tipo") not in {g.get("tipo") for g in fotos if g["id"] in guardar}:
            guardar.append(f["id"])
    for f in fotos:
        if len(guardar) >= maximo:
            break
        if f["id"] not in guardar:
            guardar.append(f["id"])
    return set(guardar)


def tomar_foto(base, tipo, motivo, correr, maximo=MAX_FOTOS, ahora=None, libre_min=LIBRE_MIN_FOTO):
    """Guarda una foto y devuelve su id («20261124-153000-0007», hora UTC y contador), o None si no se pudo (disco
    lleno, sin dpkg…). Lo que quede a medias se borra."""
    base = pathlib.Path(base)
    try:
        base.mkdir(parents=True, exist_ok=True, mode=0o700)
        if shutil.disk_usage(base).free < libre_min:
            log.warning("foto: poco disco libre")
            return None
    except OSError:
        log.exception("foto: carpeta")
        return None
    codigo, salida = correr(ORDEN_PAQUETES, 120)
    paquetes = paquetes_dpkg(salida or "") if codigo == 0 else {}
    if not paquetes:
        log.warning("foto: no pude leer los paquetes (%s)", codigo)
        return None
    _, manuales = correr(["apt-mark", "showmanual"], 120)
    antes = fotos_de(base)
    n = max([_orden_foto(f)[0] for f in antes] + [-1]) + 1
    cuando = float(ahora if ahora is not None else time.time())
    id_ = time.strftime("%Y%m%d-%H%M%S", time.gmtime(cuando)) + f"-{n % 0x10000:04x}"
    carpeta = base / id_
    try:
        carpeta.mkdir(mode=0o700)
        (carpeta / "paquetes.tsv").write_text("".join(f"{p}\t{v}\n" for p, v in sorted(paquetes.items())))
        (carpeta / "manuales.txt").write_text(manuales or "")
        (carpeta / "info.json").write_text(json.dumps(
            {"tipo": tipo, "motivo": str(motivo)[:80], "cuando": cuando, "n": n, "paquetes": len(paquetes)},
            ensure_ascii=False))
    except OSError:
        log.exception("foto: no se pudo guardar")
        shutil.rmtree(carpeta, ignore_errors=True)
        return None
    todas = fotos_de(base)
    quedan = _a_guardar(todas, maximo)
    for vieja in todas:
        if vieja["id"] not in quedan:
            shutil.rmtree(base / vieja["id"], ignore_errors=True)
    for f in todas:   # las copias de /etc de las fotos de antes del 24/11 (con /etc/shadow y las claves del wifi)
        try:
            (base / f["id"] / "etc.tar.gz").unlink(missing_ok=True)
        except OSError:
            pass
    return id_


def fotos_de(base):
    """Las fotos guardadas, de la más nueva a la más vieja (por su contador): [{"id", "tipo", "motivo", "cuando",
    "paquetes", "n"}]."""
    import re as _re
    salida = []
    try:
        carpetas = list(pathlib.Path(base).iterdir())
    except OSError:
        return []
    for c in carpetas:
        if not _re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{4}", c.name):
            continue
        try:
            info = json.loads((c / "info.json").read_text())
        except (OSError, ValueError):
            continue   # a medias: no cuenta
        if isinstance(info, dict):
            salida.append({**info, "id": c.name})
    return sorted(salida, key=_orden_foto, reverse=True)


def paquetes_de_foto(base, id_):
    try:
        texto = (pathlib.Path(base) / id_ / "paquetes.tsv").read_text()
    except OSError:
        return None
    return dict(l.split("\t", 1) for l in texto.splitlines() if "\t" in l)


class _SoloHttps(urllib.request.HTTPRedirectHandler):
    """Sigue redirecciones solo a https (lo mismo que curl --proto-redir =https)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise urllib.error.HTTPError(newurl, code, "redirección fuera de https", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


AGENTE_NAVEGADOR = "Mozilla/5.0 (X11; Linux x86_64) MarkaiOS/3"   # las actualizaciones usan canal.AGENTE


def bajar_https(url, destino, tope, espera=600, abrir=None, agente=AGENTE_NAVEGADOR):
    """Ver Sistema.bajar. `abrir` solo para las pruebas (un opener falso)."""
    if urllib.parse.urlsplit(url).scheme != "https":
        return "web"
    if abrir is None:
        contexto = ssl.create_default_context()   # verifica certificado y nombre con los del sistema
        abrir = urllib.request.build_opener(urllib.request.HTTPSHandler(context=contexto), _SoloHttps,
                                            urllib.request.ProxyHandler({})).open
    limite = time.monotonic() + espera
    try:
        fd = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except OSError:
        log.exception("bajar: no pude crear %s", destino)
        return "disco"
    motivo, hecho = None, 0
    try:
        pedido = urllib.request.Request(url, headers={"User-Agent": agente})
        with os.fdopen(fd, "wb") as f, abrir(pedido, timeout=min(60, espera)) as r:
            largo = r.headers.get("Content-Length")
            if urllib.parse.urlsplit(r.geturl()).scheme != "https":
                motivo = "web"
            elif largo and largo.isdigit() and int(largo) > tope:
                motivo = "tope"
            while motivo is None:
                if time.monotonic() > limite:
                    motivo = "red"
                    break
                trozo = r.read(1 << 20)
                if not trozo:
                    break
                hecho += len(trozo)
                if hecho > tope:
                    motivo = "tope"
                    break
                f.write(trozo)
    except urllib.error.HTTPError as e:
        log.warning("bajar %s: la web contestó %s %s", url, e.code, e.reason)
        motivo = "web"
    except urllib.error.URLError as e:
        # Certificado malo = alguien en medio o la web mal: no es «no hay internet»
        motivo = "web" if isinstance(e.reason, ssl.SSLError) else "red"
        log.warning("bajar %s: %r", url, e.reason)
    except (TimeoutError, ConnectionError, http.client.HTTPException) as e:
        log.warning("bajar %s: %r", url, e)
        motivo = "red"
    except ssl.SSLError as e:
        log.warning("bajar %s: %r", url, e)
        motivo = "web"
    except OSError as e:
        log.warning("bajar %s: %r", url, e)
        motivo = "disco" if e.errno in (28, 30, 13) else "red"
    if motivo:
        try:
            os.unlink(destino)
        except OSError:
            pass
    return motivo


DESCOMPRIMIDO_TOPE = 400_000_000   # lo que puede ocupar abierto un complemento (el de HP 3.24.4: 32 MB)
PIEZAS_TOPE = 2000


def abrir_makeself(run, destino, tope=DESCOMPRIMIDO_TOPE):
    """Ver Sistema.abrir_makeself."""
    import io
    import tarfile
    import reglas
    if not hasattr(tarfile, "data_filter"):
        log.warning("abrir_makeself: este Python no tiene el filtro «data» de tarfile")
        return False
    try:
        with open(run, "rb") as f:
            total = os.fstat(f.fileno()).st_size
            trozo = reglas.makeself(f.read(65536), total)
            if trozo is None:
                log.warning("abrir_makeself: %s no tiene la forma de un makeself", run)
                return False
            f.seek(trozo[0])
            datos = f.read(trozo[1])
        os.mkdir(destino, 0o700)   # nueva: nunca dentro de algo que ya estaba
        with tarfile.open(fileobj=io.BytesIO(datos), mode="r:gz") as tar:
            piezas = tar.getmembers()
            if len(piezas) > PIEZAS_TOPE or sum(max(p.size, 0) for p in piezas) > tope:
                log.warning("abrir_makeself: demasiado grande (%d piezas)", len(piezas))
                return False
            # «data»: sin rutas absolutas ni «..», sin enlaces que salgan, sin aparatos, sin dueños ni setuid
            tar.extractall(destino, filter="data")
        return True
    except (OSError, tarfile.TarError, EOFError, ValueError) as e:
        log.warning("abrir_makeself %s: %r", run, e)
        return False


class Sistema:
    def __init__(self):
        self._cache_apt, self._cache_hora = None, 0.0
        self._base = None

    # ---------- órdenes ----------
    def correr(self, argv, espera=30):
        if not shutil.which(argv[0], path=ENTORNO["PATH"]):
            return None, ""
        try:
            p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               env=ENTORNO, timeout=espera)
            return p.returncode, p.stdout.decode(errors="replace")[-200_000:]
        except subprocess.TimeoutExpired:
            log.warning("%s tardó más de %s s", argv[0], espera)
            return -1, ""
        except OSError as e:
            log.warning("%s no se pudo ejecutar: %r", argv[0], e)
            return -1, ""

    def tarea(self, argv, al_linea, espera=3600, entrada=None, carpeta=None):
        """Ejecuta argv en una unidad transitoria de systemd y devuelve su código de salida. `entrada`: lo que se le
        contesta (el complemento de HP pregunta por su licencia); `carpeta`: dónde trabaja."""
        self._cache_apt = None  # lo instalado va a cambiar
        unidad = f"markai-brazo-tarea-{secrets.token_hex(4)}"
        orden = ["systemd-run", "--quiet", "--wait", "--pipe", "--collect", "--service-type=exec",
                 f"--unit={unidad}", "--description=Markai OS · brazo",
                 *([f"--working-directory={carpeta}"] if carpeta else []),
                 "-p", "ProtectHome=read-only", "-p", "PrivateTmp=yes", "-p", f"RuntimeMaxSec={espera}",
                 *[f"--setenv={k}={v}" for k, v in ENTORNO.items()], "--", *argv]
        if os.environ.get("MARKAI_BRAZO_SIN_UNIDAD") == "1" or not shutil.which("systemd-run"):
            orden = argv  # solo para probar fuera de systemd
        log.info("tarea %s: %s", unidad, " ".join(argv))
        try:
            p = subprocess.Popen(orden, stdin=subprocess.DEVNULL if entrada is None else subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENTORNO,
                                 cwd=carpeta if orden is argv else None)
            if entrada is not None:
                try:
                    p.stdin.write(entrada.encode())
                    p.stdin.close()
                except OSError:
                    pass
        except OSError as e:
            log.warning("tarea no arrancó: %r", e)
            return -1
        cola = []
        for crudo in p.stdout:
            linea = crudo.decode(errors="replace").rstrip("\n")
            cola = (cola + [linea])[-40:]
            try:
                al_linea(linea)
            except Exception:
                log.exception("al_linea")
        codigo = p.wait()
        if codigo != 0:
            log.warning("tarea %s acabó con %s:\n%s", unidad, codigo, "\n".join(cola))
        return codigo

    def terminal(self, argv, espera=1800, tope=200_000, entrada=None):
        """Un paso de la terminal de administrador (revisión 28/11, A4): `argv` lo construye verbos con
        formas_root (nunca una shell) → (código de salida, lo que salió). Sin teclado (salvo `entrada`, el texto fijo
        de una fuente de apt), en /tmp propio, sin ver las casas (ProtectHome=yes) y con lo de Markai en solo lectura.
        HOME=/tmp (prueba en Linux 28/11): con ProtectHome, /root es de solo lectura y add-apt-repository no podía
        guardar la caché de Launchpad (~/.launchpadlib): ningún PPA se añadía."""
        orden_sd = ["systemd-run", "--quiet", "--wait", "--pipe", "--collect", "--service-type=exec",
                    f"--unit={UNIDAD_TERMINAL}", "--description=Markai OS · terminal (administrador)",
                    "--working-directory=/tmp", "-p", "ProtectHome=yes", "-p", "PrivateTmp=yes",
                    "-p", f"RuntimeMaxSec={espera}", "-p", "ReadOnlyPaths=" + " ".join(SOLO_LECTURA_TERMINAL),
                    *[f"--setenv={k}={v}" for k, v in {**ENTORNO, "HOME": "/tmp"}.items()], "--", *argv]
        if os.environ.get("MARKAI_BRAZO_SIN_UNIDAD") == "1" or not shutil.which("systemd-run"):
            orden_sd = list(argv)  # solo para probar fuera de systemd
        log.info("terminal (root): %s", argv)
        try:
            p = subprocess.Popen(orden_sd, stdin=subprocess.DEVNULL if entrada is None else subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={**ENTORNO, "HOME": "/root"})
            if entrada is not None:
                try:
                    p.stdin.write(entrada.encode())
                    p.stdin.close()
                except OSError:
                    pass
        except OSError as e:
            log.warning("terminal no arrancó: %r", e)
            return -1, ""
        cabeza, cola, total = bytearray(), bytearray(), 0
        for trozo in iter(lambda: p.stdout.read(65536), b""):   # principio y final, sin guardarlo todo
            total += len(trozo)
            falta = tope // 2 - len(cabeza)
            if falta > 0:
                cabeza += trozo[:falta]
                trozo = trozo[falta:]
            cola = (cola + trozo)[-(tope // 2):]
        codigo = p.wait()
        perdido = total - len(cabeza) - len(cola)
        texto = cabeza.decode(errors="replace") + ("\n[…]\n" if perdido > 0 else "") + cola.decode(errors="replace")
        return codigo, texto

    def parar_terminal(self):
        """«Para»: la orden de administrador se corta en el acto."""
        return self.correr(["systemctl", "kill", "--signal=SIGKILL", UNIDAD_TERMINAL + ".service"])[0] == 0 or \
            self.correr(["systemctl", "stop", "--no-block", UNIDAD_TERMINAL + ".service"])[0] == 0

    def lanzar(self, unidad, argv, propiedades=()):
        """Arranca argv en una unidad transitoria de systemd con nombre fijo, de fondo (sin esperar a que acabe)."""
        descripcion = {"markai-actualizar-canal": "Markai OS · poner la actualización de Markai"}.get(
            unidad, "Markai OS · bajar una IA")
        orden = ["systemd-run", "--quiet", "--no-block", "--collect", "--service-type=exec", f"--unit={unidad}",
                 f"--description={descripcion}", *[x for p in propiedades for x in ("-p", p)],
                 *[f"--setenv={k}={v}" for k, v in ENTORNO.items()], "--", *argv]
        codigo, salida = self.correr(orden, 30)
        if codigo != 0:
            log.warning("no arrancó %s: %s", unidad, salida[-400:])
        return codigo == 0

    def activa(self, unidad):
        _, salida = self.correr(["systemctl", "is-active", unidad + ".service"])
        return salida.strip() in ("active", "activating", "reloading", "deactivating")

    # ---------- paquetes ----------
    def _apt(self):
        if self._cache_apt is None or time.monotonic() - self._cache_hora > 60:
            import apt  # python3-apt
            self._cache_apt = apt.Cache(memonly=True)  # sin escribir nada en /var/cache
            self._cache_hora = time.monotonic()
        return self._cache_apt

    def candidato(self, nombre):
        """{"existe", "instalado", "origenes": [origen firmado de la versión candidata]} o None."""
        try:
            cache = self._apt()
            if nombre not in cache:
                return {"existe": False, "instalado": False, "origenes": []}
            paquete = cache[nombre]
            version = paquete.candidate
            if version is None:
                return {"existe": False, "instalado": paquete.is_installed, "origenes": []}
            return {"existe": True, "instalado": paquete.is_installed,
                    "origenes": sorted({o.origin for o in version.origins if o.trusted})}
        except Exception:
            log.exception("candidato %s", nombre)
            return None

    def base(self):
        """Lo que trae el sistema (no se quita): la lista de la ISO o, si no hay, una foto tomada la primera vez."""
        if self._base is None:
            foto = ESTADO / "base.list"
            if BASE_ISO.exists():
                texto = BASE_ISO.read_text()
            elif foto.exists():
                texto = foto.read_text()
            else:
                _, apt = self.correr(["dpkg-query", "-W", "-f", "${Package}\n"])
                _, fp = self.correr(["flatpak", "list", "--system", "--app", "--columns=application"])
                texto = apt + "".join(f"flatpak:{l.strip()}\n" for l in fp.splitlines() if l.strip())
                try:
                    foto.write_text(texto)
                except OSError:
                    log.exception("no pude guardar la foto de lo que trae el sistema")
            self._base = {l.strip() for l in texto.splitlines() if l.strip()}
        return self._base

    # ---------- estado propio ----------
    def guardar(self, nombre, datos):
        try:
            (ESTADO / f"{nombre}.json").write_text(json.dumps(datos, ensure_ascii=False))
        except OSError:
            log.exception("guardar %s", nombre)

    def leer(self, nombre):
        try:
            return json.loads((ESTADO / f"{nombre}.json").read_text())
        except (OSError, ValueError):
            return None

    def carpeta_nueva(self, nombre):
        """Una carpeta vacía y solo de root dentro del estado del brazo (lo bajado, antes de comprobarlo)."""
        if not re_nombre(nombre):
            return None
        ruta = ESTADO / nombre
        try:
            shutil.rmtree(ruta, ignore_errors=True)
            ruta.mkdir(mode=0o700)
            return str(ruta)
        except OSError:
            log.exception("carpeta %s", nombre)
            return None

    def borrar_carpeta(self, ruta):
        if ruta and pathlib.Path(ruta).parent == ESTADO:
            shutil.rmtree(ruta, ignore_errors=True)

    def borrar(self, ruta):
        """Borra un archivo suelto de una carpeta de las suyas (lo bajado a medias)."""
        if ruta and pathlib.Path(ruta).parent.parent == ESTADO:
            try:
                os.unlink(ruta)
            except OSError:
                pass

    def escribir(self, ruta, datos):
        try:
            fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(datos)
            return True
        except OSError:
            log.exception("escribir %s", ruta)
            return False

    def bajar(self, url, destino, tope, espera=600, agente=AGENTE_NAVEGADOR):
        """Baja `url` (solo https, también en las redirecciones) a `destino` (nuevo, nunca pisa nada), con un tope de
        tamaño y de tiempo y los certificados del sistema. Sin programas aparte: el sistema no trae curl (Asus 22/11:
        «no bajó (…)» sin más y Markai dijo «¿hay internet?» con internet). Devuelve None si bajó, o el motivo:
        "red" (sin conexión, DNS, tiempo), "web" (la web contestó con un error), "tope" o "disco"."""
        return bajar_https(url, destino, tope, espera, agente=agente)

    def abrir_makeself(self, run, destino):
        """Saca lo que lleva dentro un archivo makeself (el complemento de HP, ya con su firma comprobada) en
        `destino` (nueva), sin ejecutar su guion de shell: tarfile con el filtro «data» y topes. True si salió."""
        return abrir_makeself(run, destino)

    def existe(self, ruta):
        return os.path.exists(ruta)

    def archivo(self, ruta):
        try:
            with open(ruta, encoding="utf-8", errors="replace") as f:
                return f.read(65536)
        except OSError:
            return ""

    def bytes_de(self, ruta, tope=1_000_000):
        """El archivo tal cual (una llave .gpg es binaria), como mucho `tope` bytes; b"" si no se puede leer."""
        try:
            with open(ruta, "rb") as f:
                return f.read(tope)
        except OSError:
            return b""

    def disco(self, ruta):
        u = shutil.disk_usage(ruta)
        return u.total, u.free

    # ---------- las cuentas (JC 29/11: el nivel de las cuentas estándar) ----------
    @staticmethod
    def _grupos_de(nombre, gid):
        import grp
        fuera = set()
        for g in os.getgrouplist(nombre, gid):
            try:
                fuera.add(grp.getgrgid(g).gr_name)
            except KeyError:
                pass
        return fuera

    def grupos(self, uid):
        """Los grupos de esa cuenta, del sistema (no de lo que diga quien llama). None si no existe."""
        import pwd
        try:
            p = pwd.getpwuid(uid)
            return self._grupos_de(p.pw_name, p.pw_gid)
        except (KeyError, OSError):
            return None

    def cuenta(self, nombre):
        """{"uid", "grupos"} de esa cuenta, o None si no existe."""
        import pwd
        try:
            p = pwd.getpwnam(nombre)
            return {"uid": p.pw_uid, "grupos": self._grupos_de(p.pw_name, p.pw_gid)}
        except (KeyError, OSError):
            return None

    def escribir_cuentas(self, ruta, texto):
        """Escribe el archivo de niveles de una vez (uno nuevo al lado y se cambia): de root, 0644, sin seguir enlaces."""
        ruta = pathlib.Path(ruta)
        nuevo = ruta.with_name(f".{ruta.name}.{secrets.token_hex(4)}")
        try:
            fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    os.fchmod(f.fileno(), 0o644)   # el brazo corre con UMask=0077: se pone a mano
                    f.write(texto)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(nuevo, ruta)
            finally:
                if nuevo.exists():
                    nuevo.unlink()
            return True
        except OSError:
            log.exception("escribir los niveles de las cuentas")
            return False

    # ---------- la foto del sistema (JC 24/11) ----------
    def foto_tomar(self, tipo, motivo):
        return tomar_foto(FOTOS, tipo, motivo, self.correr)

    def fotos(self):
        return fotos_de(FOTOS)

    def foto_paquetes(self, id_):
        return paquetes_de_foto(FOTOS, id_)

    def paquetes_instalados(self):
        codigo, salida = self.correr(ORDEN_PAQUETES, 120)
        return paquetes_dpkg(salida) if codigo == 0 else None

    def disponible(self, paquete, version):
        """¿Se puede poner esa versión exacta desde las fuentes (o lo bajado que sigue en el disco)?"""
        try:
            cache = self._apt()
            if paquete not in cache:
                return False
            return any(v.version == version and v.downloadable for v in cache[paquete].versions)
        except Exception:
            log.exception("disponible %s", paquete)
            return False

    # ---------- wifi por NetworkManager (D-Bus) ----------
    def _gio(self):
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
        return Gio, GLib, Gio.bus_get_sync(Gio.BusType.SYSTEM, None)

    def _nm(self, bus, GLib, ruta, interfaz, metodo, args=None, firma=None, espera=10000):
        return bus.call_sync(NM, ruta, interfaz, metodo, args, GLib.VariantType(firma) if firma else None,
                             0, espera, None).unpack()

    def _prop(self, bus, GLib, ruta, interfaz, nombre):
        return self._nm(bus, GLib, ruta, "org.freedesktop.DBus.Properties", "Get",
                        GLib.Variant("(ss)", (interfaz, nombre)), "(v)")[0]

    def _wifi_dispositivo(self, bus, GLib):
        for ruta in self._nm(bus, GLib, NM_RUTA, NM, "GetDevices", None, "(ao)")[0]:
            if self._prop(bus, GLib, ruta, NM + ".Device", "DeviceType") == 2:  # 2 = wifi
                return ruta
        return None

    def wifi_actual(self):
        try:
            _, GLib, bus = self._gio()
            dispositivo = self._wifi_dispositivo(bus, GLib)
            if not dispositivo:
                return None
            ap = self._prop(bus, GLib, dispositivo, NM + ".Device.Wireless", "ActiveAccessPoint")
            if ap == "/":
                return None
            return bytes(self._prop(bus, GLib, ap, NM + ".AccessPoint", "Ssid")).decode(errors="replace")
        except Exception:
            log.exception("wifi_actual")
            return None

    def _buscar_ap(self, bus, GLib, dispositivo, ssid):
        for ap in self._nm(bus, GLib, dispositivo, NM + ".Device.Wireless", "GetAllAccessPoints", None, "(ao)")[0]:
            if bytes(self._prop(bus, GLib, ap, NM + ".AccessPoint", "Ssid")) == ssid:
                return ap
        return None

    def wifi_conectar(self, red, clave=None):
        """→ "ok" | "sin_wifi" | "no_encontrada" | "clave" | "fallo". La clave va a NetworkManager y a ningún sitio más."""
        try:
            _, GLib, bus = self._gio()
            if not self._prop(bus, GLib, NM_RUTA, NM, "WirelessEnabled"):
                return "sin_wifi"
            dispositivo = self._wifi_dispositivo(bus, GLib)
            if not dispositivo:
                return "sin_wifi"
            ssid = red.encode()
            ap = self._buscar_ap(bus, GLib, dispositivo, ssid)
            if ap is None:
                try:
                    self._nm(bus, GLib, dispositivo, NM + ".Device.Wireless", "RequestScan",
                             GLib.Variant("(a{sv})", ({},)))
                except Exception:
                    pass
                for _ in range(8):  # espera acotada a que termine la búsqueda (como mucho 8 s)
                    time.sleep(1)
                    ap = self._buscar_ap(bus, GLib, dispositivo, ssid)
                    if ap:
                        break
            if ap is None:
                return "no_encontrada"
            rsn = self._prop(bus, GLib, ap, NM + ".AccessPoint", "RsnFlags")
            wpa = self._prop(bus, GLib, ap, NM + ".AccessPoint", "WpaFlags")
            protegida = bool(rsn or wpa or self._prop(bus, GLib, ap, NM + ".AccessPoint", "Flags") & 0x1)
            creada = None
            if clave is None:
                if protegida and not self._conexion_guardada(bus, GLib, ssid):
                    return "clave"
                guardada = self._conexion_guardada(bus, GLib, ssid)
                if guardada:
                    activa = self._nm(bus, GLib, NM_RUTA, NM, "ActivateConnection",
                                      GLib.Variant("(ooo)", (guardada, dispositivo, ap)), "(o)")[0]
                else:
                    creada, activa = self._nm(bus, GLib, NM_RUTA, NM, "AddAndActivateConnection",
                                              GLib.Variant("(a{sa{sv}}oo)", ({}, dispositivo, ap)), "(oo)")
            else:
                gestion = "sae" if (rsn & 0x400 and not rsn & 0x100) else "wpa-psk"
                ajustes = {"802-11-wireless-security": {"key-mgmt": GLib.Variant("s", gestion),
                                                        "psk": GLib.Variant("s", clave)}}
                creada, activa = self._nm(bus, GLib, NM_RUTA, NM, "AddAndActivateConnection",
                                          GLib.Variant("(a{sa{sv}}oo)", (ajustes, dispositivo, ap)), "(oo)")
            for _ in range(80):  # hasta 40 s a que quede conectada (NM tarda unos segundos)
                time.sleep(0.5)
                try:
                    estado = self._prop(bus, GLib, activa, NM + ".Connection.Active", "State")
                except Exception:
                    estado = 4  # la conexión activa desapareció: falló
                if estado == 2:
                    return "ok"
                if estado == 4:
                    break
            if creada:  # la que acabamos de crear y no sirvió no se queda guardada con una clave mala
                try:
                    self._nm(bus, GLib, creada, NM + ".Settings.Connection", "Delete")
                except Exception:
                    pass
            return "clave" if protegida else "fallo"
        except Exception:
            log.exception("wifi_conectar")  # el mensaje de GLib no lleva la clave
            return "fallo"

    def red_actual(self):
        """La conexión principal de ahora, por D-Bus con NetworkManager: {"conexion": su nombre, "subredes": ["192.168.1.0/24"],
        "zona": la zona que tenga puesta («home», «public»…; casi siempre vacía)} o None."""
        import ipaddress
        try:
            _, GLib, bus = self._gio()
            activa = self._prop(bus, GLib, NM_RUTA, NM, "PrimaryConnection")
            if not activa or activa == "/":
                return None
            nombre = self._prop(bus, GLib, activa, NM + ".Connection.Active", "Id")
            ip4 = self._prop(bus, GLib, activa, NM + ".Connection.Active", "Ip4Config")
            subredes = []
            if ip4 and ip4 != "/":
                for d in self._prop(bus, GLib, ip4, NM + ".IP4Config", "AddressData"):
                    try:
                        red = ipaddress.ip_interface(f"{d['address']}/{int(d['prefix'])}").network
                        subredes.append(str(red))
                    except (KeyError, ValueError, TypeError):
                        continue
            ajustes_ruta = self._prop(bus, GLib, activa, NM + ".Connection.Active", "Connection")
            ajustes = self._nm(bus, GLib, ajustes_ruta, NM + ".Settings.Connection", "GetSettings", None,
                               "(a{sa{sv}})")[0]
            zona = str(ajustes.get("connection", {}).get("zone", "") or "")
            return {"conexion": str(nombre), "subredes": subredes, "zona": zona}
        except Exception:
            log.exception("red_actual")
            return None

    def _conexion_guardada(self, bus, GLib, ssid):
        for ruta in self._nm(bus, GLib, NM_RUTA + "/Settings", NM + ".Settings", "ListConnections", None, "(ao)")[0]:
            ajustes = self._nm(bus, GLib, ruta, NM + ".Settings.Connection", "GetSettings", None, "(a{sa{sv}})")[0]
            if bytes(ajustes.get("802-11-wireless", {}).get("ssid", b"")) == ssid:
                return ruta
        return None


def _correr_suelto(argv, espera=30):
    """Como Sistema.correr, para la orden de abajo (fuera del servicio)."""
    if not shutil.which(argv[0], path=ENTORNO["PATH"]):
        return None, ""
    try:
        p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           env=ENTORNO, timeout=espera)
        return p.returncode, p.stdout.decode(errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return -1, ""


if __name__ == "__main__":
    # markai-actualizar (root), antes de poner una actualización de Markai:  python3 -I sistema.py foto markai "motivo"
    import sys
    if len(sys.argv) == 4 and sys.argv[1] == "foto" and sys.argv[2] in ("markai", "actualizar", "controladores",
                                                                        "manual"):
        if os.geteuid() != 0:
            sys.exit("solo root")
        hecha = tomar_foto(FOTOS, sys.argv[2], sys.argv[3][:80], _correr_suelto)
        print(hecha or "")
        sys.exit(0 if hecha else 1)
    sys.exit("uso: sistema.py foto markai|actualizar|controladores|manual MOTIVO")
