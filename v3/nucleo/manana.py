# SPDX-License-Identifier: GPL-3.0-or-later
"""manana · el resumen de cada mañana (fase 6, «guardia»; tarea de JC tras la auditoría 22/11).

A la hora que pidió la persona («dame un resumen cada mañana a las 8»; de fábrica, apagado), un resumen corto, hablado y
en tarjeta. Todo con datos del equipo, sin IA y sin nube obligatoria:
  - la agenda de hoy y mañana y los pendientes (secretaria.para_el_resumen),
  - los recordatorios y alarmas que suenan hoy (los de una vez y los que se repiten),
  - lo que queda en sus listas,
  - lo que gastó ayer,
  - el correo sin leer (si lo conectó; lo pone v3/sistema/resumen),
  - el equipo, SOLO si algo va mal: disco casi lleno, actualizaciones de seguridad esperando, batería gastada o baja,
    impresora con trabajos atascados,
  - el clima, solo si lo pidió («… con el clima») y hay internet (solo sale el nombre de su ciudad: clima.py).
Nunca hace nada por su cuenta: informa y, si algo va mal, ofrece lo que se le puede pedir («dime “vacía la papelera”»).
Los ajustes (clima sí o no, ciudad) viven en su carpeta de datos (~/.local/share/markai/manana.json, 0600).
"""
import datetime
import json
import os
import pathlib
import re
import shutil
import subprocess

import secretaria

RECORDATORIOS = pathlib.Path.home() / ".config" / "systemd" / "user"
DISCO_POCO_GB = 5          # menos de esto libre en su carpeta: «casi lleno»
DISCO_LLENO = 0.92         # o más de este tanto usado
BATERIA_GASTADA = 0.6      # aguanta menos del 60 % de cuando era nueva
BATERIA_BAJA = 15          # % y descargándose
ATASCO_MIN = 30            # un trabajo de impresión que lleva más de esto en la cola está atascado
TOPE = 900                 # letras: corto (la tarjeta del anuncio admite 1000)
_DIAS_SYSTEMD = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _datos():
    return pathlib.Path(os.environ.get("MARKAI_DATOS") or
                        pathlib.Path(os.environ.get("XDG_DATA_HOME", pathlib.Path.home() / ".local/share")) / "markai")


def _ruta_ajustes():
    return _datos() / "manana.json"


# ───────────── ajustes ─────────────
def ajustes():
    try:
        d = json.loads(_ruta_ajustes().read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def guardar_ajustes(**cambios):
    d = {**ajustes(), **cambios}
    ruta = _ruta_ajustes()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    nuevo = ruta.with_suffix(".nuevo")
    fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(nuevo, ruta)
    return d


def con_clima(que):
    """Lo que dijo junto al resumen («con el clima», «y el clima de Cali») → (quiere clima, ciudad o "")."""
    t = str(que or "").lower()
    if not re.search(r"\b(?:clima|tiempo)\b", t):
        return False, ""
    m = re.search(r"\b(?:clima|tiempo)\s+(?:de|en)\s+([^\d,.;:!?¿¡]{2,40})", t)
    return True, (m.group(1).strip() if m else "")


# ───────────── las partes ─────────────
def _hora(h, m):
    return f"{h % 12 or 12}:{m:02d} {'a. m.' if h < 12 else 'p. m.'}"


def _repite_hoy(calendario, hoy):
    """OnCalendar de un «se repite» (repetir.calendario) → (h, m) si suena hoy, o None. Los de «cada N horas» no se
    cuentan (serían muchos)."""
    partes = calendario.split()
    dias = None
    if len(partes) == 3:
        dias, partes = partes[0].split(","), partes[1:]
    if len(partes) != 2:
        return None
    fecha, hora = partes
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", hora)
    if not m:
        return None
    if dias and _DIAS_SYSTEMD[hoy.weekday()] not in dias:
        return None
    if fecha == "*-*-*":
        pass
    elif fecha == "*-*~01":   # el último día de cada mes
        if (hoy + datetime.timedelta(days=1)).month == hoy.month:
            return None
    elif re.fullmatch(r"\*-\*-\d{2}", fecha):
        if int(fecha[-2:]) != hoy.day:
            return None
    else:
        return None
    return int(m.group(1)), int(m.group(2))


def recordatorios_de_hoy(hoy, carpeta=None, ya_dichos=()):
    """«a las 7:00 a. m., la pastilla; …» con los recordatorios y alarmas que suenan hoy, en orden de hora."""
    carpeta = carpeta or RECORDATORIOS
    del_dia = []
    for f in sorted(carpeta.glob("markai-recordatorio-*.timer")):
        try:
            texto = f.read_text()
        except OSError:
            continue
        cuando = re.search(r"OnCalendar=(\d{4}-\d\d-\d\d) (\d\d):(\d\d)", texto)
        que = re.search(r"recordatorio: (.*)", texto)
        if cuando and que and cuando.group(1) == hoy.isoformat():
            del_dia.append((int(cuando.group(2)), int(cuando.group(3)), que.group(1).replace("%%", "%")))
    for f in sorted(carpeta.glob("markai-repite-*.timer")):
        try:
            texto = f.read_text()
        except OSError:
            continue
        cal = re.search(r"OnCalendar=(.+)", texto)
        que = re.search(r"se repite \(.*?\): (.*)", texto)
        hm = _repite_hoy(cal.group(1).strip(), hoy) if cal else None
        if hm and que:
            del_dia.append((*hm, que.group(1).replace("%%", "%")))
    del_dia = [x for x in sorted(del_dia) if x[2] not in ya_dichos]
    if not del_dia:
        return ""
    return "Hoy te recuerdo: " + "; ".join(f"a las {_hora(h, m)}, {q}" for h, m, q in del_dia[:6]) + "."


def _y(cosas):
    return cosas[0] if len(cosas) == 1 else ", ".join(cosas[:-1]) + " y " + cosas[-1]


def listas(libreta):
    llenas = [(k, v) for k, v in libreta.leer().get("listas", {}).items() if isinstance(v, list) and v]
    if not llenas:
        return ""
    trozos = []
    for nombre, cosas in llenas[:3]:
        cosas = [str(c) for c in cosas]
        muestra = cosas[:3] + ([f"{len(cosas) - 3} más"] if len(cosas) > 3 else [])
        trozos.append(("En tu lista: " if nombre == "general" else f"En la lista {nombre}: ") + _y(muestra))
    return ". ".join(trozos) + "."


def gastos_de_ayer(libreta, hoy):
    ayer = (hoy - datetime.timedelta(days=1)).isoformat()
    del_dia = [m for m in libreta.leer().get("cuentas", [])
               if m.get("tipo") == "gasto" and str(m.get("fecha", ""))[:10] == ayer]
    if not del_dia:
        return ""
    suma = {}
    for m in del_dia:
        suma[m.get("moneda", "COP")] = suma.get(m.get("moneda", "COP"), 0) + (m.get("monto") or 0)
    total = _y([secretaria.cifra(v, mon) for mon, v in suma.items()])
    conceptos = list(dict.fromkeys(str(m.get("concepto", "")) for m in del_dia if m.get("concepto")))
    detalle = f" ({_y(conceptos[:3] + ([f'{len(conceptos) - 3} más'] if len(conceptos) > 3 else []))})" if conceptos else ""
    return f"Ayer gastaste {total}{detalle}."


# ───────────── el equipo: solo si algo va mal ─────────────
def _correr(argv, correr=subprocess.run, espera=60):
    try:
        r = correr(argv, capture_output=True, text=True, timeout=espera, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def disco(home=None, uso=shutil.disk_usage):
    try:
        u = uso(str(home or pathlib.Path.home()))
    except OSError:
        return ""
    libre = u.free / 1024 ** 3
    if libre >= DISCO_POCO_GB and (u.total - u.free) / max(u.total, 1) < DISCO_LLENO:
        return ""
    return (f"El disco está casi lleno: quedan {libre:.0f} GB libres." if libre >= 1 else
            "El disco está casi lleno: queda menos de 1 GB libre.") + \
        " Si quieres, dime «vacía la papelera»."


def seguridad(correr=subprocess.run):
    """Las actualizaciones de seguridad que esperan (se ponen solas cada día: si hay, algo las paró). Solo simula."""
    salida = _correr(["apt-get", "-s", "-q", "-o", "Debug::NoLocking=true", "--with-new-pkgs", "upgrade"], correr, 120)
    if salida is None:
        return ""
    n = len({m.group(1) for m in re.finditer(r"^Inst (\S+) .*-security", salida, re.M)})
    if not n:
        return ""
    return (f"Hay {n} actualizaci{'ón' if n == 1 else 'ones'} de seguridad esperando. Si quieres, dime "
            "«actualiza el sistema».")


def bateria(carpeta="/sys/class/power_supply"):
    base = pathlib.Path(carpeta)
    try:
        pilas = sorted(base.glob("BAT*"))
    except OSError:
        return ""
    for p in pilas:
        def leer(nombre):
            try:
                return (p / nombre).read_text().strip()
            except OSError:
                return ""
        lleno = leer("energy_full") or leer("charge_full")
        nueva = leer("energy_full_design") or leer("charge_full_design")
        if lleno.isdigit() and nueva.isdigit() and int(nueva) > 0 and int(lleno) / int(nueva) < BATERIA_GASTADA:
            return (f"La batería está gastada: aguanta como un {round(100 * int(lleno) / int(nueva))} % de cuando era "
                    "nueva. Conviene cambiarla pronto.")
        nivel, estado = leer("capacity"), leer("status")
        if nivel.isdigit() and int(nivel) <= BATERIA_BAJA and estado == "Discharging":
            return f"La batería está al {nivel} %: conéctalo a la corriente."
    return ""


# cómo pone la hora «lpstat -o» con LC_ALL=C (según la versión de CUPS)
_FECHAS_CUPS = ((re.compile(r"(\w{3} \d{1,2} \w{3} \d{4} \d{1,2}:\d{2}:\d{2} [AP]M)"), "%a %d %b %Y %I:%M:%S %p"),
                (re.compile(r"(\w{3} \w{3} +\d{1,2} \d\d:\d\d:\d\d \d{4})"), "%a %b %d %H:%M:%S %Y"))


def impresora(correr=subprocess.run, ahora=None):
    """Trabajos que llevan más de media hora en la cola (lpstat -o): atascados."""
    if not shutil.which("lpstat") and correr is subprocess.run:
        return ""
    salida = _correr(["lpstat", "-o"], correr, 10)
    if not salida:
        return ""
    ahora = ahora or datetime.datetime.now()
    atascados = 0
    for linea in salida.splitlines():
        if not linea.strip():
            continue
        cuando = None
        for patron, formato in _FECHAS_CUPS:
            m = patron.search(linea)
            if m:
                try:
                    cuando = datetime.datetime.strptime(re.sub(r" +", " ", m.group(1)), formato)
                    break
                except ValueError:
                    pass
        if cuando is None or ahora - cuando > datetime.timedelta(minutes=ATASCO_MIN):
            atascados += 1   # sin hora clara: a la hora del resumen, lo que sigue en la cola es de antes
    if not atascados:
        return ""
    return (f"La impresora tiene {atascados} trabajo{'s' if atascados != 1 else ''} atascado"
            f"{'s' if atascados != 1 else ''}. Si quieres, dime «la impresora no imprime» y la reviso.")


def problemas_del_equipo(correr=subprocess.run, home=None, uso=shutil.disk_usage, baterias="/sys/class/power_supply",
                         ahora=None):
    """Solo lo que va mal (si todo va bien, nada que decir). Cada revisión por separado: si una falla, las demás siguen."""
    salida = []
    for mirar in (lambda: disco(home, uso), lambda: seguridad(correr), lambda: bateria(baterias),
                  lambda: impresora(correr, ahora)):
        try:
            texto = mirar()
        except Exception:   # nunca tumba el resumen
            texto = ""
        if texto:
            salida.append(texto)
    return salida


def clima_si_lo_pidio(ajustes_=None, hay_red=None, consultar=None):
    """El clima solo si lo pidió y hay internet. Sin ciudad (ni en el ajuste ni en su ficha), nada."""
    a = ajustes() if ajustes_ is None else ajustes_
    if not a.get("clima"):
        return ""
    if hay_red is None:
        import puente
        hay_red = puente.hay_internet
    if not hay_red():
        return ""
    lugar = str(a.get("lugar") or "").strip()
    if not lugar:
        try:
            import perfil
            lugar = perfil.leer()["datos"].get("ciudad", "")
        except Exception:
            lugar = ""
    if not lugar:
        return ""
    if consultar is None:
        import clima
        consultar = clima.consultar
    try:
        texto, ok, _ = consultar(lugar, "hoy")
    except Exception:
        return ""
    return texto if ok else ""


def saludo(ahora):
    return "Buenos días" if ahora.hour < 12 else "Buenas tardes" if ahora.hour < 19 else "Buenas noches"


def componer(ahora=None, libreta=None, carpeta=None, correo="", problemas=None, clima=None):
    """El resumen entero, corto. `problemas` y `clima` se pueden dar ya mirados (pruebas); si no, se miran aquí."""
    ahora = ahora or datetime.datetime.now()
    hoy = ahora.date()
    lib = libreta or secretaria.Libreta()
    partes = []
    try:   # la agenda: hoy y mañana, y los pendientes hasta que estén hechos
        citas = {q for _, q in lib.agenda(hoy, hoy)}
        partes.append(secretaria.para_el_resumen(hoy, lib))
    except Exception:
        citas = set()
    for parte in (lambda: recordatorios_de_hoy(hoy, carpeta, citas), lambda: listas(lib),
                  lambda: gastos_de_ayer(lib, hoy)):
        try:
            partes.append(parte())
        except Exception:
            pass
    partes.append(correo)
    partes.append(clima_si_lo_pidio() if clima is None else clima)
    problemas = problemas_del_equipo(ahora=ahora) if problemas is None else problemas
    partes = [p for p in partes if p]
    texto = f"{saludo(ahora)}. " + (" ".join(partes) if partes else "No tienes nada pendiente para hoy.")
    if problemas:
        texto += " Ojo con el equipo: " + " ".join(problemas)
    if len(texto) > TOPE:   # corto: lo del equipo no se pierde (va al final y es lo que más importa si está)
        cola = (" Ojo con el equipo: " + " ".join(problemas)) if problemas else ""
        cabeza = texto[:TOPE - len(cola)] if len(cola) < TOPE else ""
        texto = cabeza.rsplit(" ", 1)[0].rstrip(" ,;") + "…" + cola
    return texto


# ───────────── al momento (JC 25/11) ─────────────
def frase_correo(total, lista):
    """«Tienes 3 correos sin leer, de Ana, Pedro.» (lo mismo en el de la mañana y en el de al momento)."""
    if not total:
        return "No tienes correos sin leer."
    quienes = list(dict.fromkeys(m["de"] for m in lista))[:3]
    return f"Tienes {total} correo{'s' if total != 1 else ''} sin leer, de {', '.join(quienes)}."


async def correo_del_resumen(leer_llave, espera=15):
    """La línea del correo sin leer, si lo conectó; "" si no (o sin su llave). Solo lee (BODY.PEEK)."""
    import asyncio
    import correo
    direccion = correo.direccion()
    if not (direccion and leer_llave and correo.clave_vale(direccion)):
        return ""
    try:
        clave = await asyncio.wait_for(leer_llave("correo"), 5)
    except Exception:
        return ""
    if not clave:
        return ""
    try:
        total, lista = await asyncio.wait_for(asyncio.to_thread(correo.leer, direccion, clave, cuantos=5), espera)
    except Exception:   # sin red o la clave cambió: el resumen sigue sin el correo
        return "No pude mirar tu correo."
    return frase_correo(total, lista)


async def al_momento(leer_llave=None, ahora=None, que=""):
    """JC 25/11: «dame el resumen de hoy» / «el brief» / «qué tengo hoy» → el mismo resumen de la mañana, ya.
    `que`: lo que dijo junto al pedido; «… con el clima» (o «y el clima de Cali») lo trae esta vez aunque el de la
    mañana no lo lleve (revisión 25/11), sin cambiar el ajuste. Devuelve (texto, lleva_correo): los nombres de quien
    escribe vienen de fuera."""
    import asyncio
    linea = await correo_del_resumen(leer_llave)
    quiere, ciudad = con_clima(que)
    clima_ = None
    if quiere:
        a = ajustes()
        clima_ = await asyncio.to_thread(clima_si_lo_pidio, {**a, "clima": True, "lugar": ciudad or a.get("lugar", "")})
    texto = await asyncio.to_thread(componer, ahora, None, None, linea, None, clima_)
    return texto, bool(linea) and linea != "No pude mirar tu correo."
