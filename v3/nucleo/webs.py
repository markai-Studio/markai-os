# SPDX-License-Identifier: GPL-3.0-or-later
"""webs · las webs que la persona abre por su nombre (JC 24/11).

«Abre Cloud» (quería Claude; el dictado escribió «Cloud»): una vez la IA abrió claude.ai y otra dijo «no puedo abrir
directamente Cloud, indícame la página». Ahora:
  1. si el nombre se parece claramente a UNA web conocida («cloud» → claude.ai), se abre directo y se recuerda
     (JC 24/11, segunda vez: abrir una web nunca lleva confirmación; «¿abro claude.ai?» sobraba);
  2. solo si duda de verdad entre varias (dos igual de parecidas), las enseña para elegir (tocar o «la primera»);
  3. lo que ya abrió con ese nombre se abre directo la próxima vez.

Recuerdo pequeño y seguro: solo un nombre corto → «https://dominio» (sin ruta, sin «?…»), nunca de algo leído de
fuera (lo decide el núcleo: solo tras sus palabras y su «sí», o lo que abrió sin haber leído nada de fuera). Vive en
~/.local/state/markai/webs.json (0600), de cada persona; como mucho 60 nombres.
"""
import difflib
import json
import os
import pathlib
import re
import time
import unicodedata
import urllib.parse

MAXIMO = 60
# Revisión 24/11: 3 letras o más y nunca una palabra de todos los días: un nombre recordado abre su web sin preguntar
# (y cuenta como «nombrada» en los frenos tras leer algo de fuera), así que «mi» o «correo» lo abrirían todo
NOMBRE = re.compile(r"[a-z0-9][a-z0-9 .\-]{2,29}")
COMUNES = {"correo", "correos", "mail", "email", "mi", "mis", "tu", "tus", "su", "sus", "la", "el", "los", "las", "un",
           "una", "uno", "lo", "eso", "esto", "esa", "esta", "ese", "este", "aqui", "ahi", "alla", "pagina", "paginas",
           "web", "webs", "sitio", "internet", "navegador", "buscador", "google", "inicio", "banco", "tienda", "chat",
           "noticias", "musica", "videos", "video", "juegos", "juego", "red", "redes", "app", "aplicacion", "otra",
           "otro", "nueva", "nuevo", "esa pagina", "esta pagina", "la pagina", "mi correo", "mi banco", "que", "con",
           "por", "para", "del", "de", "y", "o", "ya", "todo", "nada", "algo", "cosa", "cosas", "link", "enlace"}
DOMINIO = re.compile(r"(?=.{4,80}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")

# Las webs que se conocen por su nombre (las mismas que rapido.SITIOS, en dominio) y cómo las escribe a veces el dictado
CONOCIDAS = {"claude": "https://claude.ai", "chatgpt": "https://chatgpt.com", "gemini": "https://gemini.google.com",
             "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com",
             "whatsapp": "https://web.whatsapp.com", "facebook": "https://www.facebook.com",
             "instagram": "https://www.instagram.com", "netflix": "https://www.netflix.com",
             "spotify": "https://open.spotify.com", "linkedin": "https://www.linkedin.com",
             "tiktok": "https://www.tiktok.com", "wikipedia": "https://es.wikipedia.org",
             "outlook": "https://outlook.live.com", "canva": "https://www.canva.com",
             "mercadolibre": "https://www.mercadolibre.com.co", "notion": "https://www.notion.so",
             "perplexity": "https://www.perplexity.ai", "deepseek": "https://chat.deepseek.com"}
PARECIDOS = {"cloud": "claude", "clod": "claude", "claud": "claude", "cloude": "claude", "clode": "claude",
             "claudio": "claude", "clow": "claude", "chat gpt": "chatgpt", "chat ge pe te": "chatgpt",
             "chatgepete": "chatgpt", "yutub": "youtube", "you tube": "youtube", "yutu": "youtube",
             "guasap": "whatsapp", "wasap": "whatsapp", "whatsap": "whatsapp", "jimeil": "gmail", "g mail": "gmail",
             "feisbuk": "facebook", "feis": "facebook", "insta": "instagram", "tik tok": "tiktok",
             "linkdin": "linkedin", "linked in": "linkedin", "mercado libre": "mercadolibre", "nocion": "notion",
             "geminis": "gemini", "yemini": "gemini", "perplexiti": "perplexity"}


def ruta():
    if os.environ.get("MARKAI_WEBS"):
        return pathlib.Path(os.environ["MARKAI_WEBS"])
    estado = os.environ.get("XDG_STATE_HOME") or pathlib.Path.home() / ".local" / "state"
    return pathlib.Path(estado) / "markai" / "webs.json"


def normal(nombre):
    t = "".join(c for c in unicodedata.normalize("NFD", str(nombre or "").lower()) if unicodedata.category(c) != "Mn")
    t = re.sub(r"^(?:la |el |mi )?(?:pagina |web |sitio )?(?:de |del )?", "", " ".join(t.split()).strip(" .,;:!¡¿?"))
    return t.strip()


def origen(url):
    """«https://claude.ai/new?x=1» → «https://claude.ai»; None si no es https ni un dominio de verdad."""
    try:
        partes = urllib.parse.urlsplit(str(url or "").strip())
    except ValueError:
        return None
    host = (partes.hostname or "").lower().rstrip(".")
    if partes.scheme != "https" or not DOMINIO.fullmatch(host) or partes.username or partes.password or partes.port:
        return None
    return f"https://{host}"


def leer():
    try:
        d = json.loads(ruta().read_text())
    except (OSError, ValueError):
        return {}
    webs = d.get("webs") if isinstance(d, dict) else None
    if not isinstance(webs, dict):
        return {}
    limpio = {}
    for k, v in webs.items():
        if isinstance(k, str) and nombre_vale(k) and isinstance(v, dict) and origen(v.get("url")) == v.get("url") \
                and isinstance(v.get("t"), (int, float)):
            limpio[k] = {"url": v["url"], "t": float(v["t"])}
    return limpio


def nombre_vale(n):
    """¿Sirve «n» (ya en forma normal) como nombre de una web? 3 letras o más, hasta 4 palabras, no una palabra común."""
    return bool(NOMBRE.fullmatch(n)) and len(n.split()) <= 4 and n not in COMUNES and len(n.replace(" ", "")) >= 3 \
        and not all(w in COMUNES for w in n.split())


def lleva_el_nombre(nombre, url):
    """¿La web lleva el nombre que dijo la persona? («dian» → www.dian.gov.co sí; «cloud» → otra.com no). Para no
    recordar una web que la IA eligió sola con un nombre que no es el suyo."""
    n = re.sub(r"[^a-z0-9]", "", normal(nombre))
    host = (urllib.parse.urlsplit(str(url or "")).hostname or "").lower()
    etiquetas = [e.replace("-", "") for e in host.split(".")[:-1] if e not in ("www", "m")]
    return bool(n) and n in etiquetas


def recordar(nombre, url):
    """Apunta «nombre» → su dominio. False (y nada guardado) si el nombre o la dirección no valen."""
    n, u = normal(nombre), origen(url)
    if not u or not nombre_vale(n):
        return False
    webs = leer()
    webs[n] = {"url": u, "t": time.time()}
    if len(webs) > MAXIMO:
        for viejo in sorted(webs, key=lambda k: webs[k]["t"])[:len(webs) - MAXIMO]:
            del webs[viejo]
    r = ruta()
    try:
        r.parent.mkdir(parents=True, exist_ok=True)
        nuevo = r.with_suffix(".tmp")
        fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"webs": webs}, f, ensure_ascii=False)
        os.replace(nuevo, r)
    except OSError:
        return False
    return True


def _escribir(webs_):
    r = ruta()
    try:
        r.parent.mkdir(parents=True, exist_ok=True)
        nuevo = r.with_suffix(".tmp")
        fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"webs": webs_}, f, ensure_ascii=False)
        os.replace(nuevo, r)
    except OSError:
        return False
    return True


def olvidar(nombre):
    """JC 26/11 («Markai aprende»): «olvida la web cloud». La dirección que tenía, o None si no la recordaba."""
    webs_ = leer()
    w = webs_.pop(normal(nombre), None)
    if w is None or not _escribir(webs_):
        return None
    return w["url"]


def olvidar_todas():
    return _escribir({}) if ruta().exists() else True


def recordada(nombre):
    """La web que ya abrió con ese nombre, o None."""
    w = leer().get(normal(nombre))
    return w["url"] if w else None


PARECIDO_MIN = 0.8    # lo parecido que tiene que ser para contar (difflib)
EMPATE = 0.06         # dos webs a menos de esto una de otra: duda de verdad


def _web(clave):
    url = CONOCIDAS[clave]
    return urllib.parse.urlsplit(url).hostname.removeprefix("www."), url


def candidatas(nombre):
    """Las webs conocidas a las que se parece el nombre sin serlo: [(«claude.ai», "https://claude.ai")] si está claro
    (una de la tabla de parecidos, o la más parecida con distancia sobre la segunda); varias si duda de verdad; [] si
    no se parece a ninguna."""
    n = normal(nombre)
    if not n or n in CONOCIDAS or len(n) < 3:
        return []
    clave = PARECIDOS.get(n) or PARECIDOS.get(n.replace(" ", ""))
    if clave:
        return [_web(clave)]
    if len(n) < 5:
        return []
    plano = n.replace(" ", "")
    notas = sorted(((difflib.SequenceMatcher(None, plano, c).ratio(), c) for c in CONOCIDAS), reverse=True)
    notas = [(r, c) for r, c in notas if r >= PARECIDO_MIN]
    if not notas:
        return []
    empatadas = [c for r, c in notas if r >= notas[0][0] - EMPATE][:3]
    return [_web(c) for c in empatadas]


def probable(nombre):
    """(«claude.ai», "https://claude.ai") si el nombre se parece claramente a UNA web conocida; si no, None."""
    c = candidatas(nombre)
    return c[0] if len(c) == 1 else None


def nombrada(host, tarea):
    """¿La persona nombró esta web con un nombre que ya tiene recordado («abre cloud» → claude.ai) o con uno de la tabla
    de parecidos de aquí (fija, en el código: lo leído de fuera no la cambia)? Para los frenos."""
    host = str(host or "").lower().removeprefix("www.")
    t = normal(tarea)
    for nombre, w in leer().items():
        h = urllib.parse.urlsplit(w["url"]).hostname.removeprefix("www.")
        if (host == h or host.endswith("." + h)) and re.search(rf"(?<![\w.-]){re.escape(nombre)}(?![\w-])", t):
            return True
    for nombre, clave in PARECIDOS.items():
        h = _web(clave)[0]
        if (host == h or host.endswith("." + h)) and re.search(rf"(?<![\w.-]){re.escape(nombre)}(?![\w-])", t):
            return True
    return False
