# SPDX-License-Identifier: GPL-3.0-or-later
"""dock · las aplicaciones fijas del dock (JC 27/11: «que sea fácil quitar y meter iconos»).

Un solo sitio para la lista: ~/.config/markai/dock.json  {"version": 1, "apps": ["org.kde.dolphin", "firefox", …]}
(los nombres de los lanzadores, sin «.desktop»). La escriben:
  · el dock (v3/dock): arrastrar un programa al dock, sacarlo arrastrando fuera o «Quitar del dock» con el
    clic derecho, y reordenar arrastrando (JC 30/11: id_de_url, poner(…, en), mover y quitar siguen sus mismas reglas);
  · el núcleo: «pon la calculadora en el dock», «quita Firefox del dock» (rapido.py → nucleo._dock), y el clic derecho
    «Poner en el dock» del inicio (v3/cara/qml/Inicio.qml manda {"tipo": "dock.poner", "app": ruta}).
El dock vigila el archivo (inotify, sin preguntar en bucle) y se recoloca solo. Sin archivo: las de serie.
El agente (la esfera, Markai) tampoco es una app, pero SÍ se mueve (JC 01/12): "agente": N = cuántas apps quedan a su
izquierda (3 de serie; las demás van a su derecha). No se puede quitar. Se guarda junto a la lista.
La papelera no se guarda: va siempre al final (JC 19/11: «la papelera es básica: visible»).
Solo cambia cómo se ve el dock y se deshace diciendo lo contrario: no pide «sí».
"""
import json
import os
import pathlib
import re
import unicodedata
import urllib.parse

import apps_uso

SERIE = ("org.kde.dolphin", "firefox", "org.kde.okular", "org.kde.kate", "systemsettings")   # las mismas que Dock.qml
PAPELERA = "markai-papelera"
AGENTE_SERIE = 3     # apps a la izquierda de la esfera de serie (las mismas que antesDeLaEsfera de Dock.qml)
MAXIMO = 14          # más no caben a 1366 de ancho con la esfera en el centro
# Los nombres sencillos que enseña el dock (Dock.qml, «nombres»): «quita Notas del dock» también vale
NOMBRES = {"archivos": "org.kde.dolphin", "internet": "firefox", "documentos": "org.kde.okular",
           "notas": "org.kde.kate", "preferencias": "systemsettings", "ajustes": "systemsettings",
           "configuracion": "systemsettings", "papelera": PAPELERA}


def ruta():
    if os.environ.get("MARKAI_DOCK"):
        return pathlib.Path(os.environ["MARKAI_DOCK"])
    config = os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config"
    return pathlib.Path(config) / "markai" / "dock.json"


def leer():
    """Las apps fijas, en su orden (sin la papelera). Sin archivo o con uno roto: las de serie."""
    try:
        d = json.loads(ruta().read_text())
    except (OSError, ValueError):
        return list(SERIE)
    apps = d.get("apps") if isinstance(d, dict) else None
    if not isinstance(apps, list):
        return list(SERIE)
    limpio = []
    for a in apps:
        if isinstance(a, str) and apps_uso.id_de(a) == a and a != PAPELERA and a not in limpio:
            limpio.append(a)
    return limpio[:MAXIMO]


def _agente_guardado():
    """El «agente» tal como está en el archivo (un entero ≥ 0) o None si no hay."""
    try:
        d = json.loads(ruta().read_text())
    except (OSError, ValueError):
        return None
    a = d.get("agente") if isinstance(d, dict) else None
    return a if isinstance(a, int) and not isinstance(a, bool) and a >= 0 else None


def leer_agente():
    """Cuántas apps fijas quedan a la izquierda del agente (la esfera): de serie 3; nunca más que las que hay."""
    a = _agente_guardado()
    return max(0, min(AGENTE_SERIE if a is None else a, len(leer())))


def guardar(apps, agente=None):
    """Guarda las fijas y, si se da, dónde está el agente (None: se deja como estaba)."""
    existia = _agente_guardado() is not None
    if agente is None:
        agente = _agente_guardado()
    r = ruta()
    r.parent.mkdir(parents=True, exist_ok=True)
    nuevo = r.with_name(r.name + ".nuevo")
    d = {"version": 1, "apps": list(apps)}
    if agente is not None and (existia or agente != AGENTE_SERIE):
        d["agente"] = max(0, min(int(agente), len(apps)))
    fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(nuevo, r)   # de una vez: el dock nunca lee un archivo a medias


def _reajusta(ag, antes, despues, app):
    """Cuántas apps quedan a la izquierda del agente tras tocar `app` (ponerla, moverla o quitarla). Las demás siguen a
    su lado de la esfera; `app` queda a la izquierda si en la lista nueva va antes de la primera de las de la derecha
    (o, si no hay ninguna a la derecha, antes de alguna de las de la izquierda): entrar al final no mueve a nadie."""
    izq = [a for a in antes[:ag] if a != app]
    der = [a for a in antes[ag:] if a != app]
    if app not in despues:
        return len(izq)
    j = despues.index(app)
    if der:
        a_la_izquierda = j < despues.index(der[0])      # antes de la primera de las de la derecha
    else:
        a_la_izquierda = any(despues.index(a) > j for a in izq)   # nada a la derecha: entre las de la izquierda
    return len(izq) + (1 if a_la_izquierda else 0)


def id_de_url(url):
    """Lo que se suelta en el dock → el nombre del lanzador, o None (las mismas reglas que idDeUrl de v3/dock/main.cpp,
    JC 30/11): «file:///usr/share/applications/org.kde.kcalc.desktop» (Dolphin, el menú de Plasma, el inicio),
    «applications:org.kde.kcalc.desktop» (los favoritos de Plasma) o la ruta suelta. Un documento no es un programa."""
    t = str(url or "").strip()
    if t.startswith("applications:"):
        nombre = t[len("applications:"):]
        if "/" in nombre:          # un nombre de lanzador, nunca una ruta
            return None
    elif t.startswith("file://"):
        nombre = urllib.parse.unquote(urllib.parse.urlsplit(t).path)
    elif t.startswith("/"):
        nombre = t
    else:
        return None
    if not nombre.endswith(".desktop"):
        return None
    return apps_uso.id_de(nombre.rsplit("/", 1)[-1])


def _mismo(apps, app):
    """El nombre tal como está en la lista (sin distinguir mayúsculas: el gestor de tareas a veces lo da en minúsculas)."""
    return next((a for a in apps if a.lower() == app.lower()), None)


def poner(lanzador, en=None):
    """Añade la app a las fijas: al final o en la posición `en` (soltarla en el dock, JC 30/11). Si ya estaba, con
    `en` se mueve allí. Devuelve "puesta", "movida", "ya", "lleno" o "no_vale"."""
    app = apps_uso.id_de(lanzador) or id_de_url(lanzador)
    if not app:
        return "no_vale"
    if app == PAPELERA:
        return "ya"
    apps = leer()
    if _mismo(apps, app):
        return "ya" if en is None else mover(app, en)
    if len(apps) >= MAXIMO:
        return "lleno"
    en = len(apps) if en is None else max(0, min(int(en), len(apps)))
    nueva = apps[:en] + [app] + apps[en:]
    guardar(nueva, _reajusta(leer_agente(), apps, nueva, app))
    return "puesta"


def mover(lanzador, en):
    """Cambia de sitio una fija (arrastrarla dentro del dock). Devuelve "movida", "ya" (ya estaba ahí) o "no_esta"."""
    app = apps_uso.id_de(lanzador)
    apps = leer()
    app = _mismo(apps, app) if app else None
    if not app:
        return "no_esta"
    resto = [a for a in apps if a != app]
    en = max(0, min(int(en), len(resto)))
    nuevo = resto[:en] + [app] + resto[en:]
    if nuevo == apps:
        return "ya"
    guardar(nuevo, _reajusta(leer_agente(), apps, nuevo, app))
    return "movida"


def mover_agente(en):
    """Cambia de sitio al agente (la esfera): `en` = cuántas apps quedan a su izquierda. El agente no se quita: solo se
    mueve, y las demás pueden ir a su derecha. Devuelve "movido" o "ya"."""
    apps = leer()
    en = max(0, min(int(en), len(apps)))
    if en == leer_agente():
        return "ya"
    guardar(apps, en)
    return "movido"


def quitar(lanzador):
    """Quita la app de las fijas. Devuelve "quitada", "no_esta" o "papelera" (esa se queda siempre)."""
    app = apps_uso.id_de(lanzador) or id_de_url(lanzador)
    if app == PAPELERA:
        return "papelera"
    apps = leer()
    app = _mismo(apps, app) if app else None
    if not app:
        return "no_esta"
    nueva = [a for a in apps if a != app]
    guardar(nueva, _reajusta(leer_agente(), apps, nueva, app))
    return "quitada"


def _normal(t):
    t = unicodedata.normalize("NFKD", str(t).lower())
    return "".join(c for c in t if not unicodedata.combining(c)).strip(" .,;:!¡¿?")


def del_dock(nombre):
    """La app del dock que la persona llama por el nombre que enseña el dock («Notas», «Archivos»), o None."""
    return NOMBRES.get(re.sub(r"^(?:el|la|los|las|mi|mis) ", "", _normal(nombre)))


# ── lo que dice la persona (rapido.py lo llama) ──
_DOCK = r"(?:dock|muelle|barra de abajo|barra inferior|barra de (?:las )?aplicaciones|barra de (?:los )?programas)"
_PONER = r"(?:pon|ponme|ponle|ponlo|ponla|agrega|agregame|añade|añademe|anade|anademe|mete|meteme|fija|fijame|ancla|anclame|coloca|colocame|deja|dejame|quiero|necesito)"
_QUITAR = r"(?:quita|quitame|quitale|saca|sacame|elimina|eliminame|borra|borrame|remueve|retira)"
_ART = r"(?:(?:el|la|los|las|un|una|mi|el programa|la app|la aplicacion|el icono de(?: la| el)?) )?"
PONER = re.compile(_PONER + " " + _ART + r"(?P<app>.+?) (?:en|a|al) (?:el |la )?" + _DOCK
                   + r"|" + _PONER + r" (?:en|a|al) (?:el |la )?" + _DOCK + " " + _ART + r"(?P<app2>.+)")
QUITAR = re.compile(_QUITAR + " " + _ART + r"(?P<app>.+?) (?:del|de la|de el|de) (?:la )?" + _DOCK
                    + r"|" + _QUITAR + r" (?:del|de la|de el) (?:la )?" + _DOCK + " " + _ART + r"(?P<app2>.+)")


# JC 30/11: «déjame un acceso de calculadora», «un acceso directo de la calculadora en el escritorio». Markai no tiene
# accesos sueltos en el escritorio: el acceso rápido es el dock. La frase va al dock y la respuesta lo dice claro.
_ACCESO = r"(?:un |el )?(?:acceso(?: directo| rapido)?|atajo|icono|lanzador)"
_DONDE = r"(?: (?:en|a|al) (?:el |la |mi )?(?P<donde>escritorio|pantalla|inicio|" + _DOCK + r"))?"
ACCESO = re.compile(_PONER + " " + _ACCESO + r" (?:de|a|para|con) " + _ART + r"(?P<app>.+?)" + _DONDE)
QUIERO_ACCESO = re.compile(r"(?:hazme|crea|creame|crear|haz|genera|generame) " + _ACCESO + r" (?:de|a|para|con) " + _ART
                           + r"(?P<app>.+?)" + _DONDE)


def entender(t):
    """«pon la calculadora en el dock» → ("dock", "poner", "calculadora"); «quita Firefox del dock» → ("dock",
    "quitar", "firefox"); None si no es eso. `t` ya viene normalizado (rutas.normal)."""
    for patron, accion in ((QUITAR, "quitar"), (ACCESO, "poner"), (QUIERO_ACCESO, "poner"), (PONER, "poner")):
        m = patron.fullmatch(t)
        if m:
            app = (m.group("app") or m.group("app2") or "").strip()
            if app and len(app) <= 60 and accion == "poner" and "donde" in m.re.groupindex \
                    and m.group("donde") in ("escritorio", "pantalla"):
                # revisión 30/11: pidió el escritorio, no el dock: no se pone en otro sitio sin decirlo (_dock lo explica)
                return ("dock", "escritorio", app)
            if app and len(app) <= 60:
                return ("dock", accion, app)
    return None
