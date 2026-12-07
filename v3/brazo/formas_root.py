# SPDX-License-Identifier: GPL-3.0-or-later
"""formas_root · lo único que la terminal hace como administrador (revisión de seguridad 28/11, A4).

Una LISTA CERRADA de formas, revisada en el núcleo (antes de preguntar) y otra vez en el brazo (antes de hacerlo),
siempre sobre los trozos ya sin comillas. El brazo no le pasa la orden a una shell: con los pasos que salen de aquí
construye él cada orden (argv fijo). Lo que no encaja en una forma no se hace como root, ni con código.

  apt / apt-get  install | update | upgrade      (solo -y, -q, --no-install-recommends; nombres de paquete, sin -o)
  add-apt-repository [-y] ppa:dueño/nombre | "deb https://… suite componentes"
  echo "deb [signed-by=/etc/apt/keyrings/x.gpg] https://… suite comp" | tee /etc/apt/sources.list.d/NOMBRE.list
  curl -fsSL https://… -o /etc/apt/keyrings/NOMBRE.asc|.gpg     (o wget -qO …; o «| gpg --dearmor -o …»)
  install -m 0755 -d /etc/apt/keyrings · mkdir -p /etc/apt/keyrings · chmod a+r /etc/apt/keyrings/NOMBRE
  flatpak remote-add [--if-not-exists] NOMBRE https://….flatpakrepo · flatpak install [-y] REMOTO ID
  add-apt-repository -r ppa:dueño/nombre · rm /etc/apt/sources.list.d/NOMBRE.list   (quitar: solo lo que añadió la
  terminal, con su pin markai-terminal-*; lo mira el brazo)
  systemctl restart|start|stop|enable|disable|reload [--now] UNIDAD   (solo de UNIDADES_PERMITIDAS)
Varias, solo unidas con «&&». «sudo» delante de cada una se ignora (lo hace el brazo).

Este archivo es el MISMO en v3/brazo y en v3/nucleo (la prueba lo compara byte a byte): el núcleo y el brazo no se
importan entre sí.
"""
import re
import shlex

NOMBRE_APT = re.compile(r"^[a-z0-9][a-z0-9.+-]{0,100}$")
ID_FLATPAK = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$")
NOMBRE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$")
URL = re.compile(r"^https://[A-Za-z0-9.-]+(?::\d{1,5})?(?:/[A-Za-z0-9._~%/+-]*)?$")
PPA = re.compile(r"^ppa:[a-z0-9][a-z0-9.+-]{0,60}/[a-z0-9][a-z0-9.+-]{0,60}$")
# M-a (revisión 28/11): las llaves nuevas, solo en /etc/apt/keyrings (nunca en /usr/share/keyrings, donde están las del
# sistema); y nunca sobre un archivo que ya existe (lo comprueban el núcleo y el brazo)
LLAVEROS = ("/etc/apt/keyrings/",)
LLAVE = re.compile(r"^/etc/apt/keyrings/[A-Za-z0-9][A-Za-z0-9._-]{0,60}\.(?:asc|gpg)$")
FUENTE = re.compile(r"^/etc/apt/sources\.list\.d/[A-Za-z0-9][A-Za-z0-9._-]{0,60}\.list$")
# Una línea de fuente de apt: deb, opciones solo arch= y signed-by= (un llavero de los de arriba), https, suite y
# componentes con letras normales
LINEA_DEB = re.compile(r"^deb(?:-src)? (?:\[(?:arch=[a-z0-9,]{1,40}|signed-by=(?:/etc/apt/keyrings/|/usr/share/keyrings/)"
                       r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}\.(?:asc|gpg))(?: (?:arch=[a-z0-9,]{1,40}|signed-by=(?:/etc/apt/"
                       r"keyrings/|/usr/share/keyrings/)[A-Za-z0-9][A-Za-z0-9._-]{0,60}\.(?:asc|gpg)))?\] )?"
                       r"https://[A-Za-z0-9.-]+(?::\d{1,5})?(?:/[A-Za-z0-9._~%/+-]*)? [A-Za-z0-9._/-]{1,40}"
                       r"(?: [A-Za-z0-9._-]{1,40}){0,6}$")
# H4 (revisión 28/11): LISTA CERRADA de servicios que se pueden encender, apagar o reiniciar (programas que la persona
# instala: Docker, impresoras, bases de datos, servidores web, VPN…). Nada más: ni debug-shell, ni getty, ni montajes,
# ni swap, ni escritorios remotos, ni nada de Markai o del arranque.
UNIDADES_PERMITIDAS = re.compile(
    r"^(?:docker|containerd|podman|cups|cups-browsed|bluetooth|avahi-daemon|smbd|nmbd|nginx|apache2|lighttpd|caddy"
    r"|mysql|mariadb|postgresql(?:@[0-9]{1,2}-[a-z]{1,20})?|redis-server|mongod|memcached|php[0-9.]{0,4}-fpm|tlp"
    r"|power-profiles-daemon|thermald|fwupd|libvirtd|virtlogd|virtqemud|ollama|tailscaled|wg-quick@[a-z0-9]{1,15}"
    r"|openvpn@[a-z0-9_-]{1,30}|syncthing@[a-z][a-z0-9_-]{0,31}|jellyfin|plexmediaserver|minidlna|transmission-daemon"
    r"|clamav-daemon|clamav-freshclam|vboxdrv|vboxweb-service|saned|ipp-usb"
    r"|colord|geoclue|cron|anacron|atd|chrony|ntp|zram-config|earlyoom)(?:\.service)?$")
UNIDAD = re.compile(r"^[A-Za-z0-9][A-Za-z0-9@._-]{0,80}$")
ESENCIALES = re.compile(r"^(?:.*markai.*|systemd-.*|dbus.*|polkit.*|sddm.*|display-manager.*|gdm.*|getty@.*|user@.*"
                        r"|user-runtime-dir@.*|apparmor.*|ufw.*|NetworkManager.*|network-manager.*|wpa_supplicant.*"
                        r"|ssh.*|accounts-daemon.*|udisks2.*|upower.*|snapd.*|packagekit.*|unattended-upgrades.*"
                        r"|apt-daily.*|rsyslog.*|journald.*|logind.*|init.*|emergency.*|rescue.*|default.*"
                        r"|graphical.*|multi-user.*|.*\.target|.*\.slice|.*\.socket|-.*)$", re.IGNORECASE)
VERBOS_SYSTEMCTL = {"restart", "start", "stop", "enable", "disable", "reload", "try-restart", "reload-or-restart"}
AYUDA = ("como administrador solo hago: instalar o actualizar programas con apt, añadir un repositorio (PPA o "
         "fuente de apt) y su llave, flatpak para todo el equipo, y encender, apagar o reiniciar un servicio")


def _trozos(orden):
    lex = shlex.shlex(orden, posix=True, punctuation_chars=";&|<>()")
    lex.whitespace_split, lex.commenters = True, ""
    t = list(lex)
    # «> /dev/null» y «2>&1» no cambian nada
    limpio, i = [], 0
    while i < len(t):
        if t[i] in (">", "1>", ">>") and i + 1 < len(t) and t[i + 1] == "/dev/null":
            i += 2
            continue
        if t[i] in (">&", "2>&1") or (t[i] == "2" and i + 2 < len(t) and t[i + 1] == ">&"):
            i += 3 if t[i] == "2" else (2 if t[i] == ">&" else 1)
            continue
        limpio.append(t[i])
        i += 1
    return limpio


def analizar(orden):
    """La orden → ([pasos], "") si cada trozo es una forma de la lista; si no, ([], motivo)."""
    if not isinstance(orden, str) or not orden.strip() or "\n" in orden or len(orden) > 500:
        return [], AYUDA
    try:
        trozos = _trozos(orden)
    except ValueError:
        return [], AYUDA
    grupos, actual = [], []
    for t in trozos + ["&&"]:
        if t == "&&":
            if not actual:
                return [], AYUDA
            grupos.append(actual)
            actual = []
        elif t and set(t) <= set(";&|<>()") and t != "|":
            return [], AYUDA   # «;», «||», «&», redirecciones, subshells: fuera
        else:
            actual.append(t)
    pasos = []
    for g in grupos:
        tuberia, parte = [], []
        for t in g + ["|"]:
            if t == "|":
                if not parte:
                    return [], AYUDA
                tuberia.append([w for w in parte])
                parte = []
            else:
                parte.append(t)
        tuberia = [p[1:] if p and p[0] == "sudo" else p for p in tuberia]
        if any(not p or p[0] in ("sudo",) for p in tuberia):
            return [], AYUDA
        paso = _forma(tuberia)
        if paso is None:
            return [], AYUDA
        pasos.append(paso)
    return pasos, ""


def _forma(tuberia):
    if len(tuberia) == 1:
        return _sola(tuberia[0])
    if len(tuberia) != 2:
        return None
    a, b = tuberia
    # echo "deb …" | tee /etc/apt/sources.list.d/x.list
    if a[0] == "echo" and len(a) == 2 and b[0] == "tee" and len(b) == 2 and FUENTE.match(b[1]):
        linea = " ".join(a[1].split())
        if LINEA_DEB.match(linea):
            return {"tipo": "fuente", "ruta": b[1], "contenido": linea + "\n"}
        return None
    # curl -fsSL URL | gpg --dearmor -o /etc/apt/keyrings/x.gpg
    url = _bajada(a, sin_salida=True)
    if url and b[0] == "gpg":
        opciones, ruta = set(), None
        i = 1
        while i < len(b):
            if b[i] in ("-o", "--output") and i + 1 < len(b):
                ruta = b[i + 1]
                i += 2
                continue
            if b[i] in ("--dearmor", "--yes", "--batch"):
                opciones.add(b[i])
                i += 1
                continue
            return None
        if "--dearmor" in opciones and ruta and LLAVE.match(ruta):
            return {"tipo": "llave", "url": url, "ruta": ruta, "dearmor": True}
    return None


def _bajada(p, sin_salida=False):
    """curl/wget de una llave: → la URL (con sin_salida, que no escriba a ningún archivo) o None."""
    if p[0] == "curl":
        url, i = None, 1
        while i < len(p):
            w = p[i]
            if re.fullmatch(r"-[fsSL]+", w) or w in ("--fail", "--silent", "--show-error", "--location"):
                i += 1
            elif URL.match(w) and url is None:
                url = w
                i += 1
            else:
                return None
        return url if url and sin_salida else None
    if p[0] == "wget":
        if sin_salida and len(p) in (3, 4) and p[1] in ("-qO-", "-O-", "-qO", "-O") and (
                p[1].endswith("-") and URL.match(p[2]) and len(p) == 3 or p[2] == "-" and len(p) == 4 and URL.match(p[3])):
            return p[-1]
        return None
    return None


def _sola(p):
    cmd, args = p[0], p[1:]
    if cmd in ("apt", "apt-get"):
        if not args:
            return None
        sub = args[0]
        opciones = [a for a in args[1:] if a.startswith("-")]
        nombres = [a for a in args[1:] if not a.startswith("-")]
        if any(o not in ("-y", "--yes", "-q", "-qq", "--no-install-recommends", "--assume-yes") for o in opciones):
            return None
        if sub == "install" and nombres and all(NOMBRE_APT.match(n) for n in nombres):
            return {"tipo": "apt", "accion": "install", "paquetes": nombres}
        if sub in ("update", "upgrade") and not nombres:
            return {"tipo": "apt", "accion": sub, "paquetes": []}
        return None
    if cmd == "add-apt-repository":
        resto = [a for a in args if a not in ("-y", "--yes")]
        # quitar un PPA (solo uno que añadió la terminal: lo comprueba el brazo por su pin markai-terminal-*)
        if len(resto) == 2 and resto[0] in ("-r", "--remove") and PPA.match(resto[1]):
            return {"tipo": "quitar_repositorio", "fuente": resto[1]}
        if len(resto) == 1 and (PPA.match(resto[0]) or LINEA_DEB.match(" ".join(resto[0].split()))):
            return {"tipo": "repositorio", "fuente": " ".join(resto[0].split())}
        return None
    if cmd == "rm" and [a for a in args if a not in ("-f", "--force")] and len(
            [a for a in args if a not in ("-f", "--force")]) == 1 and FUENTE.match(
            [a for a in args if a not in ("-f", "--force")][0]):
        # quitar una fuente .list (solo una que añadió la terminal: el brazo mira su pin markai-terminal-*)
        return {"tipo": "quitar_fuente", "ruta": [a for a in args if a not in ("-f", "--force")][0]}
    if cmd in ("curl", "wget"):
        if cmd == "curl":
            url, ruta, i = None, None, 0
            while i < len(args):
                w = args[i]
                if re.fullmatch(r"-[fsSL]+", w) or w in ("--fail", "--silent", "--show-error", "--location"):
                    i += 1
                elif w in ("-o", "--output") and i + 1 < len(args):
                    ruta = args[i + 1]
                    i += 2
                elif URL.match(w) and url is None:
                    url = w
                    i += 1
                else:
                    return None
        else:
            url = ruta = None
            if len(args) == 3 and args[0] in ("-qO", "-O"):
                ruta, url = args[1], args[2]
            if not (url and URL.match(url)):
                return None
        if url and ruta and LLAVE.match(ruta):
            return {"tipo": "llave", "url": url, "ruta": ruta, "dearmor": False}
        return None
    if cmd == "install" and sorted(args) in (sorted(["-m", "0755", "-d", "/etc/apt/keyrings"]),
                                             sorted(["-m", "755", "-d", "/etc/apt/keyrings"]),
                                             sorted(["-d", "-m", "0755", "/etc/apt/keyrings"])):
        return {"tipo": "llavero"}
    if cmd == "mkdir" and args in (["-p", "/etc/apt/keyrings"], ["-m", "0755", "-p", "/etc/apt/keyrings"]):
        return {"tipo": "llavero"}
    if cmd == "chmod" and len(args) == 2 and args[0] in ("a+r", "644", "0644") and LLAVE.match(args[1]):
        return {"tipo": "leer_llave", "ruta": args[1]}
    if cmd == "flatpak" and args:
        sub, resto = args[0], [a for a in args[1:] if a not in ("--system", "-y", "--noninteractive", "--assumeyes")]
        if sub == "remote-add":
            resto = [a for a in resto if a != "--if-not-exists"]
            if len(resto) == 2 and NOMBRE.match(resto[0]) and URL.match(resto[1]) and resto[1].endswith(".flatpakrepo"):
                return {"tipo": "flatpak_remoto", "nombre": resto[0], "url": resto[1]}
            return None
        if sub == "install" and len(resto) == 2 and NOMBRE.match(resto[0]) and ID_FLATPAK.match(resto[1]):
            return {"tipo": "flatpak", "remoto": resto[0], "id": resto[1]}
        return None
    if cmd == "systemctl" and args:
        verbo = args[0]
        resto = [a for a in args[1:] if a != "--now"]
        if "--now" in args[1:] and verbo not in ("enable", "disable"):
            return None
        if verbo in VERBOS_SYSTEMCTL and 1 <= len(resto) <= 4 and all(
                UNIDAD.match(u) and UNIDADES_PERMITIDAS.match(u) and not ESENCIALES.match(u) for u in resto):
            return {"tipo": "servicio", "verbo": verbo, "ahora": "--now" in args[1:], "unidades": resto}
        return None
    return None


def dominios(pasos):
    """Los dominios de donde vendrán programas o llaves (para enseñarlos en grande en la tarjeta, revisión 28/11 M-c)."""
    salida = []
    for p in pasos:
        if p.get("tipo", "").startswith("quitar"):
            continue   # quitar no añade nada de ningún sitio
        textos = [p.get("url", ""), p.get("fuente", ""), p.get("contenido", "")]
        for t in textos:
            for m in re.finditer(r"https://([A-Za-z0-9.-]+)", t or ""):
                if m.group(1) not in salida:
                    salida.append(m.group(1))
            m = re.match(r"^ppa:([a-z0-9.+-]+)/", t or "")
            if m:
                d = f"ppa.launchpadcontent.net/{m.group(1)}"
                if d not in salida:
                    salida.append(d)
    return salida


def rutas_nuevas(pasos):
    """Los archivos que crearía (fuentes y llaves): tienen que no existir (M-a)."""
    return [p["ruta"] for p in pasos if p["tipo"] in ("fuente", "llave")]


def pin_de(paso):
    """(nombre para el archivo, la línea «Pin:») del repositorio que añade un paso, o None (M-2)."""
    fuente = paso.get("fuente") or paso.get("contenido") or ""
    m = re.match(r"^ppa:([a-z0-9.+-]+)/([a-z0-9.+-]+)$", fuente.strip())
    if m:
        # el «Origin» de Launchpad es LP-PPA-<dueño>-<nombre>, salvo el PPA llamado «ppa»: LP-PPA-<dueño> (prueba en
        # Linux 28/11: con ppa:git-core/ppa el pin no casaba y lo del PPA quedaba a 500, por encima del sistema)
        origen = f"LP-PPA-{m.group(1)}" if m.group(2) == "ppa" else f"LP-PPA-{m.group(1)}-{m.group(2)}"
        return (re.sub(r"[^a-z0-9-]", "-", f"ppa-{m.group(1)}-{m.group(2)}"), f"release o={origen}")
    m = re.search(r"https://([A-Za-z0-9.-]+)", fuente)
    if m:
        return re.sub(r"[^a-z0-9-]", "-", m.group(1).lower()), f'origin "{m.group(1)}"'
    return None
