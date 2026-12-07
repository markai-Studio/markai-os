# SPDX-License-Identifier: GPL-3.0-or-later
"""tamano · todo un poco más pequeño o más grande (JC 22/11, Asus de 15,6" a 1366 × 768 y 101 ppp: «todo se ve muy
grande»).

Un solo número guardado, el tamaño (0,85–1,15, de 5 en 5 %), que mueve a la vez:
  · lo de Markai: la barra, el panel, el modo agente y el inicio (el núcleo le manda {"tipo": "tamano", "factor"} a la
    cara al conectar y al cambiar) y el dock (lo lee de la letra de Plasma, ver abajo);
  · la letra de Plasma (kdeglobals: 10 pt × tamaño, redondeada a medio punto; los programas de KDE la cambian al
    momento) y la barra de arriba (su alto y la letra de la hora, por el guion de plasmashell);
  · Internet (Firefox: layout.css.devPixelsPerPx en user.js de cada perfil; vale al volver a abrirlo).
Sin escala fraccionaria de la pantalla: la letra se dibuja a su tamaño en píxeles enteros, nítida.

De serie (la primera vez que arranca el núcleo, sin nada guardado): 0,9 en pantallas de pocos puntos y grandes
(≤ 110 ppp y ≥ 14", sin escala de Plasma), que es donde todo se ve enorme; 1 en las demás (las de muchos puntos no
cambian). Lo dice la propia pantalla (kscreen-doctor -j: milímetros y píxeles); si los milímetros no cuadran con los
píxeles (paneles que dicen un tamaño falso), 1.
Se cambia diciendo «hazlo todo más pequeño», «más grande» o «tamaño normal» (el de serie para esta pantalla).

Guardado en ~/.config/markai/tamano.json  {"factor": 0.9, "serie": 0.9, "escritorio": true}
("escritorio": ya se le dijo a plasmashell; si aún no estaba, se reintenta al arrancar).
Si la persona cambió la letra de Plasma en Ajustes (otra familia), su letra no se toca.
"""
import glob
import json
import logging
import math
import os
import pathlib
import subprocess

registro = logging.getLogger("markai.nucleo")

PASOS = (0.85, 0.9, 0.95, 1.0, 1.05, 1.1, 1.15)
MINIMO, MAXIMO = PASOS[0], PASOS[-1]
PEQUENO = 0.9                 # de serie en pantallas grandes de pocos puntos
PPP_MAX, PULGADAS_MIN, PULGADAS_MAX = 110, 14, 32   # más de 32": una tele (se mira de lejos), no se toca
_CONFIG = lambda: pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config"))   # noqa: E731
MARCA_FF = "// markai-tamano"

# Las letras de Markai OS (sistema/debian/tema/crear-tema.sh → /etc/xdg/kdeglobals): grupo, clave, familia, puntos, peso
LETRAS = (("General", "font", "Schibsted Grotesk", 10, 400), ("General", "menuFont", "Schibsted Grotesk", 10, 400),
          ("General", "toolBarFont", "Schibsted Grotesk", 9, 400),
          ("General", "smallestReadableFont", "Schibsted Grotesk", 8, 400),
          ("General", "fixed", "JetBrains Mono", 10, 500), ("WM", "activeFont", "Schibsted Grotesk", 10, 500))
NUESTRAS = ("Schibsted Grotesk", "JetBrains Mono")

# La barra de arriba (sistema/debian/tema/lnf/…/org.kde.plasma.desktop-layout.js): alto 28 px a 768 de alto y 38 a
# 1080, por el tamaño; la hora, 10 pt (11 en pantallas altas), sin segundos (JC 22/11: «12:21:18 PM»; el «Never» de
# antes no lo entendía esta versión de Plasma: 0 = nunca).
GUION_PANEL = """var f = %F%;
panels().forEach(function (p) {
    if (p.location !== "top") return;
    var alto = 768;
    try { alto = screenGeometry(p.screen).height || 768; } catch (err) {}
    p.height = Math.round(Math.max(28, Math.min(38, 28 + (alto - 768) * 10 / 312)) * f);
    p.widgets("org.kde.plasma.digitalclock").forEach(function (w) {
        w.currentConfigGroup = ["Appearance"];
        w.writeConfig("showSeconds", 0);
        w.writeConfig("fontSize", Math.max(8, Math.round((alto < 900 ? 10 : 11) * f)));
    });
});"""


def _correr(orden, timeout=10):
    try:
        return subprocess.run(orden, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None


def _archivo():
    return _CONFIG() / "markai" / "tamano.json"


def leer():
    try:
        d = json.loads(_archivo().read_text())
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _guardar(d):
    archivo = _archivo()
    archivo.parent.mkdir(parents=True, exist_ok=True)
    tmp = archivo.with_name(f".tamano.json.{os.getpid()}.tmp")   # de una vez: un corte no deja un archivo roto
    tmp.write_text(json.dumps(d))
    tmp.replace(archivo)


def ajustar(f):
    """El paso más cercano (0,85–1,15)."""
    try:
        f = float(f)
    except (TypeError, ValueError):
        return 1.0
    if not math.isfinite(f):
        return 1.0
    return min(PASOS, key=lambda p: abs(p - f))


def factor():
    d = leer()
    return ajustar(d["factor"]) if "factor" in d else 1.0


# ---------- la pantalla ----------
def de_serie(salidas):
    """0,9 si la pantalla principal es grande y de pocos puntos (≤ 110 ppp y 14–32"), sin escala; si no, 1."""
    vivas = [o for o in salidas or [] if isinstance(o, dict) and o.get("connected") and o.get("enabled")]
    if not vivas:
        return 1.0
    o = min(vivas, key=lambda o: o.get("priority") or 99)   # la principal (prioridad 1)
    modo = next((m for m in o.get("modes") or [] if str(m.get("id")) == str(o.get("currentModeId"))), None) or {}
    ancho, alto = (int((modo.get("size") or {}).get(k) or 0) for k in ("width", "height"))
    mm = o.get("sizeMM") or {}
    mm_ancho, mm_alto = float(mm.get("width") or 0), float(mm.get("height") or 0)
    if min(ancho, alto, mm_ancho, mm_alto) <= 0 or float(o.get("scale") or 1) > 1.0:
        return 1.0
    # milímetros que no cuadran con los píxeles (p. ej. 160×90 mm «de proporción» o una pantalla girada): no se sabe
    if abs((mm_ancho / mm_alto) / (ancho / alto) - 1) > 0.1:
        return 1.0
    ppp = alto / (mm_alto / 25.4)
    pulgadas = math.hypot(mm_ancho, mm_alto) / 25.4
    return PEQUENO if ppp <= PPP_MAX and PULGADAS_MIN <= pulgadas <= PULGADAS_MAX else 1.0


def salidas():
    r = _correr(["kscreen-doctor", "-j"], timeout=20)
    if not r or r.returncode != 0 or "{" not in (r.stdout or ""):
        return []
    try:
        datos, _ = json.JSONDecoder().raw_decode(r.stdout[r.stdout.index("{"):])
    except ValueError:
        return []
    return [o for o in datos.get("outputs", []) if isinstance(o, dict)]


# ---------- aplicar ----------
def _puntos(p, f):
    return f"{round(p * f * 2) / 2:g}"   # de medio en medio punto: 9, 9.5…


def _kdeglobals():
    """{(grupo, clave): valor} de ~/.config/kdeglobals (solo lo que hay escrito en el de la persona)."""
    vistos, grupo = {}, ""
    try:
        texto = (_CONFIG() / "kdeglobals").read_text(errors="ignore")
    except OSError:
        return vistos
    for linea in texto.splitlines():
        s = linea.strip()
        if s.startswith("[") and s.endswith("]"):
            grupo = s[1:-1]
        elif "=" in s and grupo:
            k, v = s.split("=", 1)
            vistos[(grupo, k.strip())] = v.strip()
    return vistos


def poner_letras(f, correr=None):
    """La letra de Plasma a 10 pt × f (y las demás a su proporción). Una letra que la persona cambió en Ajustes a otra
    familia no se toca. f = 1: se quita lo escrito y vale la de serie (/etc/xdg/kdeglobals)."""
    correr = correr or _correr
    ya = _kdeglobals()
    cambiadas = 0
    for grupo, clave, familia, pt, peso in LETRAS:
        actual = ya.get((grupo, clave), "")
        if actual and actual.split(",")[0] not in NUESTRAS:
            continue   # la eligió la persona
        if f == 1.0:
            if actual:
                correr(["kwriteconfig6", "--file", "kdeglobals", "--group", grupo, "--key", clave, "--delete"])
                cambiadas += 1
            continue
        valor = f"{familia},{_puntos(pt, f)},-1,5,{peso},0,0,0,0,0,0,0,0,0,0,1"
        if actual != valor:
            correr(["kwriteconfig6", "--file", "kdeglobals", "--group", grupo, "--key", clave, valor])
            cambiadas += 1
    if cambiadas:   # los programas de KDE cambian la letra al momento (KGlobalSettings: FontChanged = 1)
        correr(["dbus-send", "--session", "--type=signal", "/KGlobalSettings", "org.kde.KGlobalSettings.notifyChange",
                "int32:1", "int32:0"])
    return cambiadas


def poner_panel(f, correr=None):
    """La barra de arriba (alto y hora) por el guion de plasmashell. False si plasmashell aún no está."""
    correr = correr or _correr
    guion = GUION_PANEL.replace("%F%", f"{f:g}")
    r = correr(["dbus-send", "--session", "--print-reply", "--dest=org.kde.plasmashell", "/PlasmaShell",
                "org.kde.PlasmaShell.evaluateScript", "string:" + guion], timeout=15)
    return bool(r) and r.returncode == 0


def perfiles_firefox():
    casa = pathlib.Path.home()
    vistos = []
    for base in (casa / ".mozilla/firefox", casa / "snap/firefox/common/.mozilla/firefox"):
        for d in sorted(glob.glob(str(base / "*"))):
            p = pathlib.Path(d)
            if p.is_dir() and not p.is_symlink() and (p / "prefs.js").is_file():
                vistos.append(p)
    return vistos


def poner_firefox(f):
    """layout.css.devPixelsPerPx en user.js de cada perfil (con la marca de Markai; f = 1: se quita). Firefox lo toma
    al volver a abrirlo. Cuántos perfiles se tocaron."""
    n = 0
    for perfil in perfiles_firefox():
        archivo = perfil / "user.js"
        try:
            lineas = archivo.read_text(errors="ignore").splitlines() if archivo.exists() else []
        except OSError:
            continue
        nuevas = [linea for linea in lineas if MARCA_FF not in linea]
        if f != 1.0:
            nuevas.append(f'user_pref("layout.css.devPixelsPerPx", "{f:g}"); {MARCA_FF}')
        if nuevas == lineas:
            continue
        try:
            tmp = archivo.with_name(f".user.js.{os.getpid()}.tmp")
            tmp.write_text("\n".join(nuevas) + ("\n" if nuevas else ""))
            tmp.replace(archivo)
            n += 1
        except OSError:
            continue
    return n


def aplicar(f, correr=None):
    """Pone el tamaño en Plasma (letra y barra) y en Firefox. Devuelve si plasmashell lo recibió."""
    correr = correr or _correr
    poner_letras(f, correr)
    poner_firefox(f)
    return poner_panel(f, correr)


# ---------- lo que se dice ----------
def cambiar(orden, correr=None):
    """orden: «menos», «mas» o «normal» (el de serie de esta pantalla). Guarda, aplica y devuelve
    {"antes", "factor", "tope"} («tope»: ya estaba en el borde y no cambió nada)."""
    correr = correr or _correr
    d = leer()
    antes = ajustar(d.get("factor", 1.0))
    serie = ajustar(d.get("serie", 1.0))
    i = PASOS.index(antes)
    if orden == "menos":
        nuevo = PASOS[max(0, i - 1)]
    elif orden == "mas":
        nuevo = PASOS[min(len(PASOS) - 1, i + 1)]
    else:
        nuevo = serie
    tope = nuevo == antes and orden in ("menos", "mas")
    if not tope:
        d.update({"factor": nuevo, "serie": serie, "escritorio": aplicar(nuevo, correr)})
        _guardar(d)
    return {"antes": antes, "factor": nuevo, "tope": tope}


def al_arrancar(correr=None, pantallas=None):
    """La primera vez (sin tamano.json): el de serie según la pantalla, y se aplica. Si plasmashell aún no lo recibió
    (arranca después que el núcleo), se repite. Devuelve True si ya no queda nada por hacer."""
    correr = correr or _correr
    d = leer()
    if "factor" not in d:
        vistas = salidas() if pantallas is None else pantallas
        if not any(isinstance(o, dict) and o.get("connected") and o.get("enabled") for o in vistas or []):
            # Revisión 22/11 (B5): KScreen aún no contesta (o no ve la pantalla). No se guarda nada: si se guardara el
            # 1,0 de serie ya no se volvería a mirar nunca. Se reintenta (y si no, al arrancar la próxima vez)
            registro.info("tamaño: la pantalla aún no se puede medir; se reintenta")
            return False
        serie = de_serie(vistas)
        d = {"factor": serie, "serie": serie, "escritorio": False}
        registro.info("tamaño de serie para esta pantalla: %s", serie)
        poner_letras(serie, correr)
        poner_firefox(serie)
        _guardar(d)
    if not d.get("escritorio"):
        if poner_panel(ajustar(d["factor"]), correr):
            d["escritorio"] = True
            _guardar(d)
    return bool(d.get("escritorio"))


def por_ciento(f):
    return round(ajustar(f) * 100)
