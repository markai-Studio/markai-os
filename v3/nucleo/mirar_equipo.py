# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 02/12: lo que solo MIRA el equipo lo hace Markai directo, con datos de verdad, sin terminal ni permisos, y nunca
dice «no tengo acceso» si lo puede leer:
  · carpetas: qué carpetas de su carpeta personal ocupan más (con un tope de tiempo: el Asus tiene disco lento);
  · programas: qué programas gastan más memoria ahora (agrupados por programa, con su nombre de siempre);
  · lento: por qué va lento (memoria, procesador y disco, medidos ahora);
  · errores: los errores de hoy en el registro del sistema, resumidos (nunca las líneas tal cual).
Todo con permisos de la persona (sin el brazo): solo lee."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import time

CASA = pathlib.Path(os.environ.get("MARKAI_TRABAJO") or pathlib.Path.home())
PROC = pathlib.Path("/proc")


def tam(n):
    """Bytes → «12 GB», «1,4 GB», «350 MB» (como lo diría una persona)."""
    gb = n / 1024**3
    if gb >= 10:
        return f"{gb:.0f} GB"
    if gb >= 0.95:
        return f"{gb:.1f} GB".replace(".", ",")
    return f"{max(1, round(n / 1024**2))} MB"


def _lista(cosas):
    cosas = list(cosas)
    return cosas[0] if len(cosas) == 1 else ", ".join(cosas[:-1]) + " y " + cosas[-1]


# ---------- carpetas ----------
TEMPORALES = "archivos temporales de los programas"
PAPELERA = "la papelera"
OCULTOS = "datos ocultos de los programas"
SUELTOS = "archivos sueltos en tu carpeta personal"


def _grupo(nombre):
    if nombre == ".cache":
        return TEMPORALES
    if nombre.startswith(".") or nombre == "snap":
        return OCULTOS
    return nombre


def carpetas(casa=None, tope_s=8.0, tope_entradas=600_000):
    """Lo que ocupa cada carpeta de su carpeta personal (espacio real en el disco). Reparte el tiempo entre todas a la
    vez (un poco de cada una por turno): si no da tiempo a todo, ninguna se queda en cero. Nunca sigue enlaces ni entra
    en otros discos montados dentro (una nube montada sería lentísima)."""
    casa = pathlib.Path(casa or CASA)
    try:
        dev = casa.stat().st_dev
        entradas = list(os.scandir(casa))
    except OSError:
        return None
    tamanos, pilas = {}, {}
    for e in entradas:
        try:
            if e.is_symlink():
                continue
            if e.is_dir(follow_symlinks=False):
                if e.name == ".local":   # la papelera, aparte; lo demás de .local son datos de programas
                    pilas.setdefault(OCULTOS, []).extend(
                        p.path for p in os.scandir(e.path) if not p.is_symlink() and p.name != "share")
                    share = pathlib.Path(e.path) / "share"
                    if share.is_dir() and not share.is_symlink():
                        for p in os.scandir(share):
                            if p.is_symlink():
                                continue
                            g = PAPELERA if p.name == "Trash" else OCULTOS
                            if p.is_dir(follow_symlinks=False):
                                pilas.setdefault(g, []).append(p.path)
                            else:
                                tamanos[g] = tamanos.get(g, 0) + p.stat(follow_symlinks=False).st_blocks * 512
                    continue
                pilas.setdefault(_grupo(e.name), []).append(e.path)
            else:
                g = OCULTOS if e.name.startswith(".") else SUELTOS
                tamanos[g] = tamanos.get(g, 0) + e.stat(follow_symlinks=False).st_blocks * 512
        except OSError:
            continue
    fin, vistas = time.monotonic() + tope_s, 0
    while any(pilas.values()) and time.monotonic() < fin and vistas < tope_entradas:
        for g, pila in pilas.items():
            hechas = 0
            while pila and hechas < 400:
                ruta = pila.pop()
                hechas += 1   # una carpeta vacía también cuenta (miles de vacías no se saltan el tope de tiempo)
                try:
                    if os.stat(ruta, follow_symlinks=False).st_dev != dev:
                        continue
                    with os.scandir(ruta) as it:
                        for e in it:
                            hechas += 1
                            try:
                                if e.is_dir(follow_symlinks=False):
                                    pila.append(e.path)
                                else:
                                    tamanos[g] = tamanos.get(g, 0) + e.stat(follow_symlinks=False).st_blocks * 512
                            except OSError:
                                continue
                except OSError:
                    continue
            vistas += hechas
            if time.monotonic() >= fin:
                break
    for g in pilas:
        tamanos.setdefault(g, 0)
    return {"tamanos": tamanos, "completo": not any(pilas.values())}


def texto_carpetas(datos, disco=None):
    if datos is None:
        return "No pude mirar tu carpeta personal.", False
    grandes = sorted(((n, b) for n, b in datos["tamanos"].items() if b >= 1024**2), key=lambda x: -x[1])[:5]
    if not grandes:
        texto = "Tu carpeta personal casi no ocupa nada: no hay ninguna carpeta grande."
    else:
        texto = "Lo que más ocupa en tu carpeta personal: " + _lista(f"{n} ({tam(b)})" for n, b in grandes) + "."
    if not datos["completo"]:
        texto += " No me dio tiempo a mirarlo todo (el disco es lento): alguna puede ocupar algo más."
    if disco:
        texto += f" En el disco te quedan {tam(disco.free)} libres de {tam(disco.total)}."
    ideas = []
    papelera = datos["tamanos"].get(PAPELERA, 0)
    if papelera >= 100 * 1024**2:
        ideas.append(f"vacío la papelera (libera {tam(papelera)})")
    if any(n == "Descargas" and b >= 1024**3 for n, b in grandes):
        ideas.append("te enseño lo que hay en Descargas para ver qué sobra")
    if ideas:
        texto += " Si quieres, " + " o ".join(ideas) + "."
    return texto, True


# ---------- programas y memoria ----------
NOMBRES = {
    "firefox": "Firefox", "firefox-bin": "Firefox", "firefox-esr": "Firefox", "chrome": "Google Chrome",
    "google-chrome": "Google Chrome", "chromium": "Chromium", "chromium-browser": "Chromium", "brave": "Brave",
    "msedge": "Microsoft Edge", "opera": "Opera", "thunderbird": "Thunderbird", "soffice.bin": "LibreOffice",
    "soffice": "LibreOffice", "libreoffice": "LibreOffice", "plasmashell": "el escritorio (Plasma)",
    "kwin_wayland": "las ventanas (KWin)", "kwin_x11": "las ventanas (KWin)", "xwayland": "las ventanas (Xwayland)",
    "xorg": "las ventanas (Xorg)", "dolphin": "Archivos (Dolphin)", "konsole": "la Terminal", "okular": "Okular",
    "gwenview": "Gwenview", "kate": "Kate", "vlc": "VLC", "gimp": "GIMP", "inkscape": "Inkscape", "krita": "Krita",
    "obsidian": "Obsidian", "code": "Visual Studio Code", "spotify": "Spotify", "telegram-desktop": "Telegram",
    "telegram": "Telegram", "discord": "Discord", "slack": "Slack", "zoom": "Zoom", "teams": "Microsoft Teams",
    "steam": "Steam", "baloo_file": "el buscador de archivos (Baloo)",
    "baloo_file_extractor": "el buscador de archivos (Baloo)", "packagekitd": "las actualizaciones (PackageKit)",
    "plasma-discover": "Discover (la tienda)", "snapd": "Snap", "pipewire": "el sonido", "pipewire-pulse": "el sonido",
    "wireplumber": "el sonido", "pulseaudio": "el sonido", "networkmanager": "la red", "kdeconnectd": "KDE Connect",
    "syncthing": "Syncthing", "systemd": "el sistema", "systemd-journald": "el registro del sistema",
    "ollama": "Markai (la IA)", "llama-server": "Markai (la IA)", "fwupd": "las actualizaciones del equipo (fwupd)",
    "sddm": "la pantalla de entrada", "kwalletd6": "el llavero", "kwalletd5": "el llavero",
}
IA = "Markai (la IA)"
DE_MARKAI = {IA, "Markai (el asistente)"}
INTERPRETES = re.compile(r"^(?:python[\d.]*|perl|ruby|node|nodejs|java|bash|sh|dash|gjs|electron\d*)$")


def nombre_programa(cmdline, comm=""):
    """De la línea con la que arrancó un proceso, el nombre del programa como lo diría la persona."""
    partes = [p for p in cmdline if p]
    if partes and " " in partes[0] and len(partes) == 1:   # algunos programas reescriben su línea en una sola
        partes = partes[0].split()
    if not partes:
        base = comm
    else:
        base = os.path.basename(partes[0])
        ruta = partes[0]
        if INTERPRETES.match(base):
            # revisión 2912g: «python3 -c "…"» / «node -e "…"»: el código no es un nombre (podría llevar una llave)
            guion, saltar = "", False
            for p in partes[1:]:
                if saltar:
                    saltar = False
                    continue
                if p in ("-c", "-e", "-m", "--eval", "-p", "--print"):
                    saltar = True
                    continue
                if not p.startswith("-"):
                    guion = p
                    break
            ruta = guion or ruta
            base = os.path.basename(guion) or base
        if "/markai/" in ruta or ruta.startswith("/usr/lib/markai"):
            return IA if base in ("ia", "llama-server") or "/llama/" in ruta else "Markai (el asistente)"
    base = re.sub(r"\.(?:py|sh|js|bin|AppImage)$", "", base, flags=re.I) if base != "soffice.bin" else base
    clave = base.lower()
    if clave in NOMBRES:
        return NOMBRES[clave]
    if clave.startswith("kwin"):
        return "las ventanas (KWin)"
    if not re.fullmatch(r"[\w.+-]{1,40}", base or ""):
        return "otro programa"   # revisión 2912g: nada raro llega a la voz, la pantalla ni la IA
    return base[:1].upper() + base[1:]


def _leer_meminfo(proc=None):
    datos = {}
    for linea in (pathlib.Path(proc or PROC) / "meminfo").read_text().splitlines():
        clave, _, valor = linea.partition(":")
        try:
            datos[clave.strip()] = int(valor.split()[0]) * 1024
        except (ValueError, IndexError):
            continue
    return datos


def procesos(proc=None, pagina=None):
    """[(pid, nombre, bytes de memoria, ticks de procesador)] de los procesos que se ven (los de la persona y los del
    sistema: su memoria se lee sin permisos). La memoria propia (Pss) si se puede leer; si no, la residente."""
    proc = pathlib.Path(proc or PROC)
    pagina = pagina or (os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096)
    salida = []
    for d in proc.iterdir():
        if not d.name.isdigit():
            continue
        try:
            cmdline = (d / "cmdline").read_bytes().split(b"\0")
            if not any(cmdline):
                continue   # los hilos del núcleo del sistema: no son programas
            comm = (d / "comm").read_text().strip()
            cmd = [c.decode("utf-8", "replace") for c in cmdline]
            memoria = None
            try:
                m = re.search(r"^Pss:\s+(\d+)", (d / "smaps_rollup").read_text(), re.M)
                memoria = int(m.group(1)) * 1024 if m else None
            except OSError:
                pass
            if memoria is None:
                memoria = int((d / "statm").read_text().split()[1]) * pagina
            stat = (d / "stat").read_text()
            campos = stat[stat.rindex(")") + 2:].split()
            ticks = int(campos[11]) + int(campos[12])
        except (OSError, ValueError, IndexError):
            continue   # el proceso acabó mientras se miraba
        salida.append((d.name, nombre_programa(cmd, comm), memoria, ticks))
    return salida


def _por_programa(lista):
    suma = {}
    for _, nombre, memoria, _ in lista:
        suma[nombre] = suma.get(nombre, 0) + memoria
    return sorted(suma.items(), key=lambda x: -x[1])


def texto_programas(lista, meminfo):
    total, libre = meminfo.get("MemTotal", 0), meminfo.get("MemAvailable", 0)
    if not lista or not total:
        return "No pude mirar los programas en este equipo.", False
    top = [x for x in _por_programa(lista) if x[1] >= 20 * 1024**2][:5]
    texto = f"Ahora usas {tam(total - libre)} de {tam(total)} de memoria (quedan {tam(libre)} libres)."
    if top:
        texto += " Lo que más gasta: " + _lista(f"{n} ({tam(b)})" for n, b in top) + "."
        if top[0][0] == IA:
            texto += (" La que más gasta es mi propia IA del equipo: la tengo cargada para contestarte sin internet; "
                      "es normal.")
        if libre < 0.12 * total:
            otro = next(((n, b) for n, b in top if n not in DE_MARKAI and not n.startswith(("el ", "la ", "las "))),
                        None)
            texto += " La memoria está casi llena" + (
                f": si cierras {otro[0]} (o algunas pestañas) liberas hasta {tam(otro[1])}." if otro else ".")
    return texto, True


def programas(proc=None, pagina=None):
    try:
        return texto_programas(procesos(proc, pagina), _leer_meminfo(proc))
    except OSError:
        return "No pude mirar los programas en este equipo.", False


def lento(proc=None, espera=0.6, disco=None):
    """«¿Por qué va lento?»: la memoria, el procesador (medido ahora, unos segundos) y el disco, dichos claro."""
    proc = pathlib.Path(proc or PROC)
    try:
        antes = {pid: t for pid, _, _, t in procesos(proc)}
        time.sleep(espera)
        ahora = procesos(proc)
        meminfo = _leer_meminfo(proc)
    except OSError:
        return "No pude mirar el equipo por dentro.", False
    hz = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
    nucleos = os.cpu_count() or 1
    uso = {}
    for pid, nombre, _, t in ahora:
        if pid in antes:
            uso[nombre] = uso.get(nombre, 0) + max(0, t - antes[pid]) / hz / max(espera, 0.01) * 100
    return texto_lento(uso, meminfo, nucleos, _por_programa(ahora), disco)


def texto_lento(uso_cpu, meminfo, nucleos, memoria_top, disco=None):
    """uso_cpu: {programa: % de UN núcleo}; memoria_top: [(programa, bytes)] de mayor a menor."""
    total, libre = meminfo.get("MemTotal", 0), meminfo.get("MemAvailable", 0)
    swap = meminfo.get("SwapTotal", 0) - meminfo.get("SwapFree", 0)
    causas = []
    if total and libre < 0.12 * total:
        causas.append(f"la memoria está casi llena (quedan {tam(libre)} de {tam(total)})"
                      + (" y usa el disco para lo que no cabe, que es mucho más lento" if swap > 300 * 1024**2 else ""))
    cpu = sorted(((n, p) for n, p in uso_cpu.items() if p >= 40), key=lambda x: -x[1])
    total_cpu = sum(uso_cpu.values()) / max(nucleos, 1)
    if cpu and (total_cpu >= 60 or cpu[0][1] >= 80):
        n, p = cpu[0]
        if n == IA:
            causas.append("mi IA está pensando y ocupa el procesador (en un equipo de pocos núcleos se nota)")
        else:
            causas.append(f"{n} está usando mucho el procesador ({min(100, round(p / nucleos))} % del total)")
    if disco and disco.total and disco.free < 0.05 * disco.total:
        causas.append(f"el disco está casi lleno (quedan {tam(disco.free)})")
    if causas:
        texto = "Va lento porque " + _lista(causas) + "."
    else:
        texto = (f"Ahora mismo no veo nada raro: quedan {tam(libre)} de memoria libre y el procesador está tranquilo. "
                 "Si va lento en algo concreto (una web, un programa), dime cuál.")
    top = [x for x in memoria_top if x[1] >= 50 * 1024**2][:3]
    if top:
        texto += " Lo que más memoria gasta: " + _lista(f"{n} ({tam(b)})" for n, b in top) + "."
    return texto, True


# ---------- errores de hoy en el registro ----------
# Avisos que salen en casi todos los equipos y no hacen daño: se cuentan aparte, sin asustar
INOFENSIVOS = [
    re.compile(r"ACPI (?:BIOS )?Error|ACPI Exception|AE_NOT_FOUND|AE_ALREADY_EXISTS", re.I),
    re.compile(r"gkr-pam: unable to locate daemon control file|pam_kwallet|kwalletd.*no such", re.I),
    re.compile(r"canberra-gtk-module|Failed to load module \"(?:canberra|pk)-gtk-module\"", re.I),
    re.compile(r"Bluetooth: hci\d: (?:Malformed MSFT|unexpected event)|Bluetooth: hci\d: Opcode .* failed", re.I),
    re.compile(r"\bRAS: Correctable Errors collector\b|Spectre|TSC.*unstable|clocksource", re.I),
    re.compile(r"sd-umoun|Failed to (?:start|connect to) .*(?:snapd\.seeded|apport)|wpa_supplicant.*(?:bgscan|"
               r"nl80211: kernel reports)", re.I),
]
NOMBRES_REGISTRO = {
    "kernel": "el núcleo del sistema", "systemd": "el arranque del sistema", "networkmanager": "la red",
    "wpa_supplicant": "el wifi", "bluetoothd": "el bluetooth", "cupsd": "la impresora", "cups": "la impresora",
    "sddm": "la pantalla de entrada", "sddm-helper": "la pantalla de entrada", "kwin_wayland": "las ventanas",
    "kwin_x11": "las ventanas", "plasmashell": "el escritorio", "pipewire": "el sonido", "wireplumber": "el sonido",
    "pulseaudio": "el sonido", "packagekitd": "las actualizaciones", "snapd": "Snap", "fwupd": "las actualizaciones del "
    "equipo", "gnome-keyring-daemon": "el llavero", "kwalletd6": "el llavero", "udisksd": "los discos",
    "polkitd": "los permisos", "sudo": "los permisos de administrador", "gdm": "la pantalla de entrada",
    "xorg": "las ventanas", "baloo_file": "el buscador de archivos", "kded6": "los servicios del escritorio",
}
SIN_ACCESO = re.compile(r"not seeing messages from other users and the system|No journal files were opened due to "
                        r"insufficient permissions", re.I)


def _nombre_registro(entrada):
    crudo = (entrada.get("_SYSTEMD_UNIT") or entrada.get("_SYSTEMD_USER_UNIT") or entrada.get("SYSLOG_IDENTIFIER")
             or entrada.get("_COMM") or "")
    if isinstance(crudo, list):
        crudo = ""
    crudo = re.sub(r"\.(?:service|scope|socket|timer|mount)$", "", str(crudo))
    if crudo.startswith("user@") or crudo.startswith("session-"):
        crudo = str(entrada.get("SYSLOG_IDENTIFIER") or entrada.get("_COMM") or "")
    crudo = re.sub(r"^app-|@\S*$", "", crudo)
    if not re.fullmatch(r"[\w.+-]{1,40}", crudo or ""):   # un nombre raro (pudo ponerlo cualquiera): no se repite
        return "otro programa"
    clave = crudo.lower()
    if clave.startswith("markai"):
        return "Markai"
    return NOMBRES_REGISTRO.get(clave, crudo)


def _mensaje(entrada):
    m = entrada.get("MESSAGE", "")
    if isinstance(m, list):   # mensaje en bytes
        try:
            m = bytes(m).decode("utf-8", "replace")
        except (TypeError, ValueError):
            m = ""
    return str(m)


def leer_registro(correr=None, tope_s=10):
    """(entradas, ve_todo). ve_todo es False si solo pudo leer el registro de la persona (no está en el grupo que
    deja leer el del sistema)."""
    orden = ["journalctl", "--since", "today", "-p", "err", "-o", "json", "--no-pager", "-n", "3000"]
    if correr is None:
        if not shutil.which("journalctl"):
            return None, False
        try:
            p = subprocess.run(orden, capture_output=True, text=True, timeout=tope_s,
                               env={**os.environ, "LC_ALL": "C", "SYSTEMD_COLORS": "0"})
        except (OSError, subprocess.TimeoutExpired):
            return None, False
        salida, errores = p.stdout, p.stderr
    else:
        salida, errores = correr(orden)
    entradas = []
    for linea in salida.splitlines():
        try:
            entradas.append(json.loads(linea))
        except ValueError:
            continue
    return entradas, not SIN_ACCESO.search(errores or "")


def texto_errores(entradas, ve_todo):
    if entradas is None:
        return "No pude leer el registro del sistema en este equipo.", False
    grupos, inofensivos = {}, 0
    for e in entradas:
        if any(p.search(_mensaje(e)) for p in INOFENSIVOS):
            inofensivos += 1
            continue
        n = _nombre_registro(e)
        grupos[n] = grupos.get(n, 0) + 1
    total = sum(grupos.values())
    donde = "en el registro del sistema" if ve_todo else "en el registro de tu sesión"
    if not total:
        texto = f"Hoy no hay errores {donde}."
    else:
        orden = sorted(grupos.items(), key=lambda x: -x[1])
        partes = [f"{n} ({c} {'vez' if c == 1 else 'veces'})" for n, c in orden[:4]]
        if len(orden) > 4:
            partes.append(f"{len(orden) - 4} más")
        texto = (f"Hoy hay {total} {'error' if total == 1 else 'errores'} {donde}, de "
                 + _lista(partes) + ".")
        repetido = orden[0]
        if repetido[1] >= 10:
            texto += f" El que más se repite es {repetido[0]}: si notas que algo de eso falla, dime y lo reviso."
        else:
            texto += " Si algo de eso te está fallando, dime cuál y lo reviso."
    if inofensivos:
        texto += (f" Aparte hay {inofensivos} {'aviso' if inofensivos == 1 else 'avisos'} de los que salen en casi "
                  "todos los equipos y no hacen daño.")
    if not ve_todo:
        texto += (" Ojo: solo pude ver lo de tu sesión; lo del sistema (arranque, red, discos) tu usuario no lo puede "
                  "leer.")
    return texto, True


def errores(correr=None):
    return texto_errores(*leer_registro(correr))
