# SPDX-License-Identifier: GPL-3.0-or-later
"""apps_uso · las aplicaciones más usadas, para el inicio (JC 20/11: «solo uso la Consola y siempre tengo que ir a
"todas"»).

Cada vez que se abre una aplicación desde el inicio, el dock o el agente («abre la consola»), se le suma un punto. Los
puntos se van gastando con el tiempo (la mitad cada 14 días): lo que se usó mucho hace meses baja y lo de esta semana
sube. El inicio enseña las 6 primeras en la fila «Más usadas»; sin nada guardado, unas de serie (Navegador, Archivos,
Terminal…: las pone Inicio.qml, que sabe cuáles hay instaladas).

Vive en ~/.local/state/markai/apps-uso.json (0600), de cada persona. Solo guarda el nombre del lanzador (por ejemplo
«org.kde.konsole»), cuántas veces y cuándo: nada de lo que se hace dentro de cada aplicación.
"""
import json
import math
import os
import pathlib
import re
import time

MEDIA_VIDA = 14 * 24 * 3600   # s: a los 14 días un uso vale la mitad
MAXIMO = 60                   # aplicaciones recordadas como mucho (las de menos puntos se olvidan)
CUANTAS = 6                   # las que enseña el inicio
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,119}")   # el nombre del lanzador, sin «.desktop» ni carpetas


def ruta():
    if os.environ.get("MARKAI_APPS_USO"):
        return pathlib.Path(os.environ["MARKAI_APPS_USO"])
    estado = os.environ.get("XDG_STATE_HOME") or pathlib.Path.home() / ".local" / "state"
    return pathlib.Path(estado) / "markai" / "apps-uso.json"


def id_de(lanzador):
    """«/usr/share/applications/org.kde.konsole.desktop» o «org.kde.konsole.desktop» → «org.kde.konsole»; None si no
    parece un lanzador (nada de rutas raras ni textos largos en el archivo)."""
    texto = str(lanzador or "").strip()
    if "/" in texto and not texto.endswith(".desktop"):
        return None
    nombre = texto.rsplit("/", 1)[-1].removesuffix(".desktop")
    return nombre if ID.fullmatch(nombre) else None


def leer():
    try:
        d = json.loads(ruta().read_text())
    except (OSError, ValueError):
        return {}
    apps = d.get("apps") if isinstance(d, dict) else None
    if not isinstance(apps, dict):
        return {}
    limpio = {}
    for k, v in apps.items():
        if id_de(k) == k and isinstance(v, dict) and isinstance(v.get("n"), (int, float)) \
                and isinstance(v.get("t"), (int, float)) and math.isfinite(v["n"]) and math.isfinite(v["t"]):
            limpio[k] = {"n": max(0.0, float(v["n"])), "t": float(v["t"])}
    return limpio


def _guardar(apps):
    r = ruta()
    r.parent.mkdir(parents=True, exist_ok=True)
    nuevo = r.with_suffix(".nuevo")
    fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"version": 1, "apps": apps}, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(nuevo, r)


def puntos(entrada, ahora):
    """Los puntos de hoy: cada uso pierde la mitad de su valor cada MEDIA_VIDA."""
    return entrada["n"] * 0.5 ** (max(0.0, ahora - entrada["t"]) / MEDIA_VIDA)


def sumar(lanzador, ahora=None):
    """Un uso más de esa aplicación. Devuelve la lista nueva de las más usadas (o None si el nombre no vale)."""
    app = id_de(lanzador)
    if not app:
        return None
    ahora = time.time() if ahora is None else ahora
    apps = leer()
    antes = apps.get(app)
    apps[app] = {"n": round((puntos(antes, ahora) if antes else 0.0) + 1, 4), "t": ahora}
    if len(apps) > MAXIMO:
        for viejo in sorted(apps, key=lambda k: puntos(apps[k], ahora))[:len(apps) - MAXIMO]:
            del apps[viejo]
    try:
        _guardar(apps)
    except OSError:
        pass   # sin disco donde escribir, el inicio sigue con lo de serie
    return mas_usadas(ahora=ahora, apps=apps)


def mas_usadas(cuantas=CUANTAS * 2, ahora=None, apps=None):
    """Los lanzadores con más puntos, de más a menos (a igualdad, el más reciente primero). Van el doble de las que
    se enseñan: el inicio salta las que ya no están instaladas."""
    ahora = time.time() if ahora is None else ahora
    apps = leer() if apps is None else apps
    orden = sorted(apps, key=lambda k: (-puntos(apps[k], ahora), -apps[k]["t"]))
    return [k for k in orden if puntos(apps[k], ahora) >= 0.05][:cuantas]
