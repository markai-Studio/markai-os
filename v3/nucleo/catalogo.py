# SPDX-License-Identifier: GPL-3.0-or-later
"""catalogo · «busca un programa para…»: lo que se necesita → 2 o 3 programas buenos, explicados en una línea.

La investigación (research_notes/Rumbo v1 Markai escrita/agente.md §3) probó que buscar a ciegas en Flathub da malos
resultados («dibujo» no traía Krita). Aquí va una lista curada; si no hay nada, se busca en el catálogo del sistema
(appstreamcli). El modelo elige y redacta; los nombres de paquete salen de aquí, nunca se los inventa.
Paquetes de Ubuntu que son de verdad (no los que solo llevan a snap); lo que en Ubuntu es snap va por Flathub.
"""
import re

import rutas

# (palabras que lo piden, [(nombre, paquete, para qué en una línea)])
CATALOGO = [
    # JC 19/11: «instala un programa de diseño» → «no encuentro eso». Diseño = los tres de siempre
    (r"diseñ|disen|grafic|cartel|afiche|flyer|volante|canva|corel", [
        ("GIMP", "gimp", "retoque de fotos e imágenes, como Photoshop"),
        ("Inkscape", "inkscape", "logos, carteles e ilustración en vectores, como Illustrator"),
        ("Krita", "krita", "dibujo y pintura digital, ideal con tableta"),
    ]),
    (r"foto|imagen|retoc|photoshop|edit\w* (?:de )?imagen", [
        ("GIMP", "gimp", "retoque completo de fotos e imágenes, como Photoshop"),
        ("Darktable", "darktable", "revelar y ordenar las fotos de una cámara"),
    ]),
    (r"dibuj|pint|ilustr|comic|tableta", [
        ("Krita", "krita", "dibujo y pintura digital, ideal con tableta"),
        ("Inkscape", "inkscape", "ilustración y logos en vectores, como Illustrator"),
    ]),
    (r"vector|logo|illustrator|svg", [
        ("Inkscape", "inkscape", "ilustración y logos en vectores, como Illustrator"),
    ]),
    (r"video|pelicula|youtube|montaje|clip", [
        ("Kdenlive", "kdenlive", "editar video, completo y fácil de empezar"),
        ("Shotcut", "shotcut", "editar video, sencillo"),
        ("VLC", "vlc", "ver cualquier video o película"),
    ]),
    (r"grab\w* (?:la )?pantalla|transmit|stream|directo|\bobs\b", [
        ("OBS Studio", "obs-studio", "grabar la pantalla y transmitir en directo"),
    ]),
    (r"audio|sonido|podcast|grabar voz|grabar (?:mi )?voz", [
        ("Audacity", "audacity", "grabar y editar audio y podcasts"),
    ]),
    (r"(?:hacer|crear|producir|componer|grabar) musica|producci\w* musical|\bbeats?\b|\bdaw\b", [
        ("LMMS", "lmms", "crear música en el computador (ritmos, instrumentos)"),
        ("Audacity", "audacity", "grabar y editar audio"),
    ]),
    (r"musica|cancion|escuchar", [
        ("Elisa", "elisa", "escuchar tu música"),
        ("Spotify", "com.spotify.Client", "música por internet (necesita tu cuenta)"),
    ]),
    (r"\b3d\b|modelad|animaci", [
        ("Blender", "blender", "modelado y animación en 3D"),
        ("FreeCAD", "freecad", "diseño de piezas en 3D"),
    ]),
    (r"plano|\bcad\b|autocad|arquitect|pieza", [
        ("FreeCAD", "freecad", "diseño de piezas y planos en 3D"),
        ("LibreCAD", "librecad", "planos en 2D"),
    ]),
    (r"maquet|revista|folleto|publicaci", [
        ("Scribus", "scribus", "maquetar revistas, folletos y carteles"),
    ]),
    (r"oficina|ofimatic|office|documento|word|excel|hoja de calculo|presentaci|powerpoint|texto", [
        ("LibreOffice Writer", "libreoffice-writer", "documentos, como Word"),
        ("LibreOffice Calc", "libreoffice-calc", "hojas de cálculo, como Excel"),
        ("LibreOffice Impress", "libreoffice-impress", "presentaciones, como PowerPoint"),
    ]),
    (r"correo|email|mail|outlook", [
        ("Thunderbird", "org.mozilla.Thunderbird", "correo y calendario, como Outlook"),
    ]),
    # JC 30/11 (Asus): «instala Google Chrome» o «AnyDesk» ofrecían Chromium o Remmina. Un programa que la persona
    # nombra no se cambia por otro sin que lo pida: las marcas no van aquí (se instalan ellas, o por la terminal)
    (r"navegador", [
        ("Chromium", "org.chromium.Chromium", "otro navegador, la base de Chrome"),
    ]),
    (r"\bchat|mensajeria|whatsapp|telegram|signal", [
        ("Telegram", "org.telegram.desktop", "mensajes con Telegram"),
        ("Signal", "org.signal.Signal", "mensajes privados con Signal"),
    ]),
    (r"llamada|videollamada|reunion|discord", [
        ("Discord", "com.discordapp.Discord", "voz, video y chat en grupos"),
    ]),
    (r"libro|ebook|epub", [
        ("Calibre", "calibre", "ordenar y leer libros electrónicos"),
        ("Foliate", "foliate", "leer libros electrónicos, sencillo"),
    ]),
    (r"contrasena|password|gestor de claves", [
        ("KeePassXC", "keepassxc", "guardar tus contraseñas en tu equipo, cifradas"),
    ]),
    (r"cuentas|contabilidad|finanzas|gastos|dinero", [
        ("GnuCash", "gnucash", "contabilidad de casa o de un negocio pequeño"),
        ("KMyMoney", "kmymoney", "llevar tus gastos y cuentas"),
    ]),
    (r"programar|codigo|desarrollo|vs ?code|editor de codigo", [
        ("Visual Studio Code", "com.visualstudio.code", "escribir código"),
        ("Kate", "kate", "editor de texto y código, ya viene en el sistema"),
    ]),
    (r"juego|jugar|steam", [
        ("SuperTuxKart", "supertuxkart", "carreras para toda la familia"),
        ("Steam", "com.valvesoftware.Steam", "la tienda de juegos de Steam"),
    ]),
    (r"nino|infantil|educa|aprender", [
        ("GCompris", "gcompris-qt", "juegos educativos para niños"),
    ]),
    (r"estrella|astronom|cielo", [
        ("Stellarium", "stellarium", "el cielo de esta noche, como un planetario"),
    ]),
    (r"remoto|escritorio remoto", [
        ("Remmina", "remmina", "conectarte a otro computador"),
    ]),
    (r"descarg|torrent", [
        ("KTorrent", "ktorrent", "descargar archivos torrent"),
    ]),
    (r"comprimi|\bzip\b|\brar\b", [
        ("Ark", "ark", "abrir y crear archivos comprimidos, ya viene en el sistema"),
    ]),
    (r"escane|scanner", [
        ("Skanpage", "skanpage", "escanear documentos"),
    ]),
]
CATALOGO = [(re.compile(p), opciones) for p, opciones in CATALOGO]


def buscar(texto):
    """Lo que pide la persona → hasta 3 opciones (nombre, paquete, para qué), sin repetir."""
    t = rutas.normal(texto)
    vistas, opciones = set(), []
    for patron, lista in CATALOGO:
        if patron.search(t):
            for o in lista:
                if o[1] not in vistas:
                    vistas.add(o[1])
                    opciones.append(o)
    return opciones[:3]


def appstream(salida, tope=3):
    """`appstreamcli search` → [(nombre, paquete, resumen)] de programas con paquete del sistema."""
    opciones = []
    for bloque in salida.split("---"):
        campos = {}
        for linea in bloque.splitlines():
            if ":" in linea:
                k, v = linea.split(":", 1)
                campos[k.strip()] = v.strip()
        paquete = campos.get("Package", "").split()[0] if campos.get("Package") else ""
        if "desktop-application" in campos.get("Identifier", "") and paquete and campos.get("Name"):
            opciones.append((campos["Name"], paquete, campos.get("Summary", "")))
        if len(opciones) >= tope:
            break
    return opciones


def texto(opciones):
    """Para la persona: nombres de programa, sin nombres técnicos de paquete (paquete_de los traduce al instalar)."""
    if not opciones:   # JC 19/11: nada de «dímelo con otras palabras»: qué tipos de programas hay
        from idioma import frase
        return frase("apps_categorias")
    filas = "; ".join(f"{n}, para {d}" if not d.startswith(("para ", "la ", "el ", "otro ")) else f"{n}: {d}"
                      for n, _, d in opciones)
    return f"Te recomiendo {filas}. ¿Instalo alguno?"


def elegir(que, opciones):
    """Las opciones como lista para tocar o nombrar («GIMP», «el segundo»); instalar sigue pidiendo su «sí»."""
    from idioma import frase
    que = re.sub(r"^(?:(?:un|una|el|la|los|las|algo|para|de)\s+)+", "", str(que or "").strip()) or "eso"
    return {"ok": True, "texto": frase("apps_elige", que=que),
            "datos": {"opciones": [{"texto": f"{n} · {d}", "herramienta": "paquetes", "accion": "instalar",
                                    "args": {"nombre": p}} for n, p, d in opciones]}}


_NOMBRES = {rutas.normal(n): p for _, lista in CATALOGO for n, p, _ in lista}


_PAQUETES = {p for _, lista in CATALOGO for _, p, _ in lista}


_NOMBRE_DE = {p: n for _, lista in CATALOGO for n, p, _ in lista}


def nombre_de(paquete):
    """«gimp» → «GIMP», para lo que lee la persona; lo que no está en la lista se queda igual (o con el nombre que se
    le encontró al buscarlo: «us.zoom.Zoom» → «Zoom»)."""
    return _NOMBRE_DE.get(paquete) or (_RESUELTOS.get(paquete) or {}).get("nombre") or paquete


def nombre_amigable(paquete):
    """Revisión 25/11: lo que se le dice a la persona de un paquete, sin su nombre técnico: «GIMP» (entre comillas), «el
    controlador de NVIDIA» o, si no se sabe, «ese programa». Un nombre de una sola palabra se queda como lo dijo."""
    p = str(paquete or "").strip()
    if p in _RESUELTOS:
        return f"«{_RESUELTOS[p]['nombre']}»"
    if p in _NOMBRE_DE:
        return f"«{_NOMBRE_DE[p]}»"
    if rutas.normal(p) in _NOMBRES:
        return f"«{_NOMBRE_DE[_NOMBRES[rutas.normal(p)]]}»"
    if re.match(r"(?:lib)?nvidia|xserver-xorg-video-nvidia", p, re.I):
        return "el controlador de NVIDIA"
    if re.fullmatch(r"[A-Za-zÁÉÍÓÚáéíóúÑñ]{2,30}", p):
        return f"«{p}»"
    return "ese programa"


# Flathub: un id al revés como un dominio (org.videolan.VLC); con alguna mayúscula es de Flathub. Los pocos que son
# todo minúsculas van en una lista cerrada (revisión 25/11: Telegram y VS Code se trataban como paquetes del sistema y
# se marcaban «no lo vuelvo a ofrecer»). Igual que en el brazo (v3/brazo/reglas.py).
NOMBRE_FLATPAK = re.compile(r"[A-Za-z][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+){2,}")
FLATHUB_MINUSCULAS = frozenset({"org.telegram.desktop", "com.visualstudio.code"})


def es_flathub(nombre):
    nombre = str(nombre or "")
    return bool(NOMBRE_FLATPAK.fullmatch(nombre)) and (any(c.isupper() for c in nombre)
                                                      or nombre.lower() in FLATHUB_MINUSCULAS)


def conocido(nombre):
    """¿Es un programa de la lista (por su nombre o por su paquete)?"""
    return rutas.normal(nombre) in _NOMBRES or nombre in _PAQUETES


def flatpak_instalado(nombre, correr=None):
    """VM 2912g («desinstala obsidian»): el id de una app de Flathub YA instalada que se llama así («Obsidian» →
    «md.obsidian.Obsidian»), o "". Solo lee la lista (`flatpak list`, sin root ni red)."""
    import subprocess
    buscado = rutas.normal(str(nombre or ""))
    if not buscado:
        return ""
    try:
        salida = (correr or (lambda: subprocess.run(
            ["flatpak", "list", "--app", "--columns=application,name"], capture_output=True, text=True,
            timeout=5).stdout))()
    except (OSError, subprocess.SubprocessError):
        return ""
    for linea in str(salida or "").splitlines():
        partes = linea.split("\t")
        app_id = partes[0].strip()
        nombre_app = partes[1].strip() if len(partes) > 1 else ""
        if es_flathub(app_id) and buscado in (rutas.normal(nombre_app), rutas.normal(app_id.rsplit(".", 1)[-1])):
            return app_id
    return ""


# JC 04/12 (Asus): el dictado escribe las siglas como las oye: «quita VLC» llegó como «quita BLC» o «uve ele ce», y
# Markai decía «no está instalado» o «¿a qué te refieres?». Regla CERRADA, no parecidos difusos: las letras
# deletreadas se juntan y la B y la V valen igual; solo cuenta si así sale exactamente un programa de la lista.
LETRAS = {"a": "a", "be": "b", "ce": "c", "de": "d", "e": "e", "efe": "f", "ge": "g", "hache": "h", "i": "i",
          "jota": "j", "ka": "k", "ele": "l", "eme": "m", "ene": "n", "o": "o", "pe": "p", "cu": "q", "erre": "r",
          "ere": "r", "ese": "s", "te": "t", "u": "u", "uve": "v", "ve": "v", "equis": "x", "ye": "y", "zeta": "z"}


def oido(nombre):
    """El nombre de la lista que la persona dijo, aunque el dictado lo escribiera como lo oyó: «BLC», «uve ele ce» o
    «ve ele ce» → «vlc». None si no es ninguno de la lista."""
    t = rutas.normal(str(nombre or "")).replace("doble ve", "w").replace("doble u", "w")
    palabras = t.split()
    if len(palabras) >= 2 and all(p in LETRAS or (len(p) == 1 and p.isalpha()) for p in palabras):
        t = "".join(LETRAS.get(p, p) for p in palabras)
    for v in (t, t.replace("b", "v"), t.replace("v", "b")):
        if v and conocido(v):
            return v
    return None


def paquete_de(nombre):
    """«GIMP», «gimp» u «OBS Studio» → su paquete; lo que no está en la lista se queda como venía."""
    return _NOMBRES.get(rutas.normal(nombre), nombre)


# JC 25/11 (Asus): la IA ofreció un paquete de NVIDIA que no existe, «sí», y el brazo dijo «no_esta». Antes de preguntar
# «¿lo instalo?» se mira si está en los programas del sistema (apt-cache, sin root y sin red: lee su lista).
NOMBRE_APT = re.compile(r"[a-z0-9][a-z0-9+.-]{0,99}")


def en_repos(nombre, correr=None):
    """True si el paquete se puede instalar (tiene versión candidata), False si no está en los programas del sistema,
    None si no se puede saber (sin apt-cache, un nombre de Flathub o un fallo): entonces se pregunta como siempre."""
    import os
    import shutil
    import subprocess
    nombre = str(nombre or "").strip()
    if not NOMBRE_APT.fullmatch(nombre) or es_flathub(nombre):
        return None
    if correr is None:
        if os.environ.get("MARKAI_SIN_APT") or not shutil.which("apt-cache"):   # las pruebas: sin la lista del equipo
            return None
        correr = subprocess.run
    try:
        r = correr(["apt-cache", "policy", "--", nombre], capture_output=True, text=True, timeout=15,
                   env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    m = re.search(r"^\s*Candidate:\s*(\S+)", r.stdout, re.M)
    if not r.stdout.strip() or (m and m.group(1) == "(none)"):
        return False
    return True if m else None


# ---------- cualquier programa de las fuentes oficiales (amigo de JC 27/11) ----------
# «Instálame Zoom» → «no está en los programas de este sistema»: solo se miraba el nombre tal cual en apt. JC: instalar
# cualquier programa de los repositorios oficiales de Ubuntu o de Flathub (verificado si se puede), con su «sí» de
# siempre. Nunca PPAs, .deb sueltos ni scripts de internet. Aquí solo se averigua QUÉ paquete es (un nombre); el brazo
# sigue comprobando por su cuenta que viene de una fuente oficial (apt: origen Ubuntu/Debian; Flathub: su remoto).
NOMBRE_PEDIDO = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9][A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9 .+_-]{0,59}")
FLATHUB_API = "https://flathub.org/api/v2"
_RESUELTOS = {}   # paquete → {"nombre", "fuente", "verificado"}: para decirlo bonito en la pregunta


def solo_snap(nombre, correr=None):
    """¿Es un paquete de Ubuntu que solo trae el snap (chromium-browser, thunderbird en 24.04…)? Markai OS no usa
    snap: esos van por Flathub. None si no se sabe."""
    import os
    import shutil
    import subprocess
    if correr is None:
        if os.environ.get("MARKAI_SIN_APT") or not shutil.which("apt-cache"):
            return None
        correr = subprocess.run
    try:
        r = correr(["apt-cache", "show", "--no-all-versions", "--", nombre], capture_output=True, text=True,
                   timeout=15, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return bool(re.search(r"^(?:Pre-)?Depends:.*\bsnapd\b", r.stdout, re.M))


def _flathub_api(texto, abrir=None):
    """Busca en Flathub (su API pública) → [{"app_id", "name", "verificado", "instalaciones"}]. [] si no hay red."""
    import json
    import urllib.request
    abrir = abrir or urllib.request.urlopen
    pedido = urllib.request.Request(f"{FLATHUB_API}/search", data=json.dumps({"query": texto}).encode(),
                                    headers={"Content-Type": "application/json", "User-Agent": "markai"})
    try:
        with abrir(pedido, timeout=8) as r:
            datos = json.loads(r.read(2_000_000))
    except (OSError, ValueError):
        return []
    hits = datos.get("hits") if isinstance(datos, dict) else None
    return [{"app_id": str(h.get("app_id") or ""), "name": str(h.get("name") or ""),
             "verificado": h.get("verification_verified") if isinstance(h.get("verification_verified"), bool) else None,
             "instalaciones": h.get("installs_last_month") or 0}
            for h in (hits or [])[:20] if isinstance(h, dict) and h.get("type", "desktop-application") == "desktop-application"]


def _flathub_local(texto, correr=None):
    """Sin red hacia la API: lo que sabe flatpak del catálogo de Flathub guardado en el equipo (sin verificación)."""
    import shutil
    import subprocess
    if correr is None:
        if not shutil.which("flatpak"):
            return []
        correr = subprocess.run
    try:
        r = correr(["flatpak", "search", "--columns=application,name,remotes", "--", texto], capture_output=True,
                   text=True, timeout=8)   # revisión 30/11: 20 s callado era demasiado; sin respuesta, se sigue
    except (OSError, subprocess.SubprocessError):
        return []
    hits = []
    for linea in (r.stdout or "").splitlines():
        partes = linea.split("\t")
        if len(partes) >= 3 and "flathub" in partes[2].split(","):
            hits.append({"app_id": partes[0].strip(), "name": partes[1].strip(), "verificado": None, "instalaciones": 0})
    return hits


def _elegir_de_flathub(texto, hits):
    """El que es de verdad lo pedido: mismo nombre, o todas sus palabras en el nombre («chrome» → «Google Chrome»).
    Entre ellos: el nombre exacto, luego el verificado, luego el más instalado. Nada parecido → None."""
    quiero = rutas.normal(texto)
    palabras = set(quiero.split())
    buenos = []
    for h in hits:
        if not NOMBRE_FLATPAK.fullmatch(h["app_id"]):
            continue
        nombre = rutas.normal(h["name"])
        exacto = nombre == quiero or h["app_id"].rsplit(".", 1)[-1].lower() == quiero.replace(" ", "")
        if exacto or (palabras and palabras <= set(nombre.split())):
            buenos.append((exacto, h["verificado"] is True, h["instalaciones"] or 0, h))
    if not buenos:
        return None
    return max(buenos, key=lambda b: b[:3])[3]


def resolver(nombre, apt=None, snap=None, flathub=None):
    """Lo que la persona llama «nombre» → {"paquete", "nombre", "fuente": "ubuntu"|"flathub", "verificado"} o None.
    Primero la lista curada; luego el paquete de Ubuntu con ese nombre (si no es solo un snap); luego Flathub.
    apt/snap/flathub: para las pruebas (por defecto en_repos, solo_snap y la API de Flathub o, sin red, flatpak)."""
    import os
    texto = " ".join(str(nombre or "").split())
    if not NOMBRE_PEDIDO.fullmatch(texto):
        return None
    if conocido(texto):
        paquete = paquete_de(texto)
        return {"paquete": paquete, "nombre": nombre_de(paquete), "fuente": "flathub" if es_flathub(paquete) else "ubuntu",
                "verificado": None}
    if es_flathub(texto):
        return {"paquete": texto, "nombre": texto, "fuente": "flathub", "verificado": None}
    apt = apt or en_repos
    snap = snap or solo_snap
    base = rutas.normal(texto)
    for candidato in dict.fromkeys((base.replace(" ", "-"), base.replace(" ", ""), texto.lower())):
        if NOMBRE_APT.fullmatch(candidato) and apt(candidato) is True and snap(candidato) is not True:
            r = {"paquete": candidato, "nombre": texto, "fuente": "ubuntu", "verificado": None}
            _RESUELTOS[candidato] = r
            return r
    if flathub is None:
        if os.environ.get("MARKAI_SIN_FLATHUB"):
            return None
        hits = _flathub_api(texto) or _flathub_local(texto)
    else:
        hits = flathub(texto)
    h = _elegir_de_flathub(texto, hits)
    if not h:
        return None
    r = {"paquete": h["app_id"], "nombre": h["name"], "fuente": "flathub", "verificado": h["verificado"]}
    _RESUELTOS[h["app_id"]] = r
    return r


_VERIFICADOS = {}   # app_id → (True/False/None, hasta cuándo vale)


def verificado_flathub(app_id, abrir=None, ahora=None):
    """JC 29/11 (cuentas «programas verificados»): ¿Flathub dice que ese programa está verificado por su autor? Se
    pregunta por ESE id a su API (/verification/<id>/status). True · False · None (sin red o respuesta rara: no vale)."""
    import json
    import time
    import urllib.parse
    import urllib.request
    app_id = str(app_id or "")
    if not NOMBRE_FLATPAK.fullmatch(app_id):
        return False
    ahora = time.monotonic() if ahora is None else ahora
    guardado = _VERIFICADOS.get(app_id)
    if guardado and guardado[1] > ahora:
        return guardado[0]
    abrir = abrir or urllib.request.urlopen
    url = f"{FLATHUB_API}/verification/{urllib.parse.quote(app_id, safe='')}/status"
    try:
        with abrir(urllib.request.Request(url, headers={"User-Agent": "markai"}), timeout=8) as r:
            datos = json.loads(r.read(200_000))
    except (OSError, ValueError):
        return None
    v = datos.get("verified") if isinstance(datos, dict) else None
    v = v if isinstance(v, bool) else None
    if v is not None:
        _VERIFICADOS[app_id] = (v, ahora + 600)
    return v


def flathub_de(nombre, flathub=None):
    """Para una cuenta con «programas verificados»: lo que la persona llama «nombre» → su id de Flathub, o None. Los de la
    lista que en Ubuntu son de apt («GIMP» → gimp) se buscan en Flathub por su nombre («GIMP» → org.gimp.GIMP)."""
    import os
    texto = " ".join(str(nombre or "").split())
    if es_flathub(texto):
        return texto
    if conocido(texto):
        paquete = paquete_de(texto)
        if es_flathub(paquete):
            return paquete
        texto = nombre_de(paquete)
    if not NOMBRE_PEDIDO.fullmatch(texto):
        return None
    if flathub is None:
        if os.environ.get("MARKAI_SIN_FLATHUB"):
            return None
        flathub = _flathub_api
    h = _elegir_de_flathub(texto, flathub(texto))
    if not h:
        return None
    _RESUELTOS.setdefault(h["app_id"], {"paquete": h["app_id"], "nombre": h["name"], "fuente": "flathub",
                                        "verificado": h["verificado"]})
    return h["app_id"]


def apuntar_flathub(app_id):
    """JC 02/12: un id de Flathub que llegó sin buscarlo (la orden de terminal que propuso la IA): para la pregunta, su
    nombre corto («md.obsidian.Obsidian» → «Obsidian») y de dónde viene. Lo ya encontrado buscando no se toca."""
    app_id = str(app_id or "")
    if es_flathub(app_id) and app_id not in _RESUELTOS and app_id not in _NOMBRE_DE:
        _RESUELTOS[app_id] = {"paquete": app_id, "nombre": app_id.rsplit(".", 1)[-1], "fuente": "flathub",
                              "verificado": None}


FLATHUB_QUE_ES = "de Flathub, la tienda de apps de Linux"   # JC 02/12: de dónde viene, dicho para cualquiera


def de_donde(paquete):
    """Para la pregunta «¿lo instalo?»: «de Flathub, la tienda de apps de Linux» (y si lo verificó su autor), «de los
    programas oficiales de Ubuntu» o ""."""
    paquete = str(paquete or "")
    r = _RESUELTOS.get(paquete)
    if not r:
        return FLATHUB_QUE_ES if es_flathub(paquete) and paquete not in _NOMBRE_DE else ""
    if r["fuente"] == "flathub":
        if r["verificado"] is True:
            return f"{FLATHUB_QUE_ES}; verificado por su autor"
        if r["verificado"] is False:
            return f"{FLATHUB_QUE_ES}; sin verificar por su autor"
        return FLATHUB_QUE_ES
    return "de los programas oficiales de Ubuntu"


# JC 03/12 (Asus 2912g): «instala DaVinci Resolve» → tres preguntas, «busco otro método» y al final «no está en
# Flathub». Programas conocidos que Markai no puede instalar: el porqué de verdad y uno parecido y gratis que sí. Se
# mira ANTES de buscar en la tienda o la terminal: una respuesta, a la primera. Solo lo que se sabe seguro (03/12).
# (nombres que dice la persona, nombre visible, porqué (frase no_se_instala_<clave>), paquete parecido o "", extra o "")
NO_SE_INSTALA = [
    # su descarga pide un registro con nombre, correo y teléfono: Markai no rellena datos personales ni crea cuentas
    (r"(?:blackmagic )?davinci(?: resolve)?(?: studio)?", "DaVinci Resolve", "registro_blackmagic", "kdenlive", ""),
    (r"(?:adobe )?photoshop", "Photoshop", "sin_linux", "gimp", ""),
    (r"(?:adobe )?premiere(?: pro)?", "Premiere", "sin_linux", "kdenlive", ""),
    (r"(?:adobe )?illustrator", "Illustrator", "sin_linux", "inkscape", ""),
    (r"(?:adobe )?lightroom(?: classic)?", "Lightroom", "sin_linux", "darktable", ""),
    (r"(?:adobe )?indesign", "InDesign", "sin_linux", "scribus", ""),
    (r"(?:microsoft |ms )?office(?: 365)?|microsoft 365", "Microsoft Office", "sin_linux", "libreoffice-writer",
     "office_web"),
    (r"(?:microsoft |ms )?word", "Word", "sin_linux", "libreoffice-writer", "office_web"),
    (r"(?:microsoft |ms )?excel", "Excel", "sin_linux", "libreoffice-calc", "office_web"),
    (r"(?:microsoft |ms )?power ?point", "PowerPoint", "sin_linux", "libreoffice-impress", "office_web"),
    (r"(?:apple )?itunes", "iTunes", "sin_linux", "", "itunes_web"),
    # JC 03/12: Microsoft retiró su app de Linux (2022); va en el navegador. Nunca un clon no oficial en su lugar
    (r"(?:microsoft |ms )?teams", "Microsoft Teams", "sin_app_linux", "web:https://teams.microsoft.com", ""),
    (r"(?:apple )?final ?cut(?: pro)?", "Final Cut", "sin_linux", "kdenlive", ""),
    (r"cap ?cut", "CapCut", "sin_linux", "kdenlive", ""),
    (r"(?:sony |magix )?vegas(?: pro)?", "Vegas", "sin_linux", "kdenlive", ""),
    (r"(?:wondershare )?filmora", "Filmora", "sin_linux", "kdenlive", ""),
]
_NO_SE_INSTALA = [(re.compile(p), n, porque, alt, extra) for p, n, porque, alt, extra in NO_SE_INSTALA]


def _no_se_instala_dato(visible, porque, alt, extra):
    return {"nombre": visible, "porque": porque, "alternativa": alt, "extra": extra}


def no_se_instala(nombre):
    """«davinci resolve» → {"nombre", "porque", "alternativa", "extra"} si es uno de NO_SE_INSTALA; si no, None. Solo
    el nombre entero (con o sin su fabricante), nunca una palabra suelta dentro de otro nombre."""
    t = rutas.normal(" ".join(str(nombre or "").split())).strip(" .,!¡?¿")
    t = re.sub(r"^(?:(?:el|la|los|programa|aplicacion|app|de) )+", "", t)
    for patron, visible, porque, alt, extra in _NO_SE_INSTALA:
        if patron.fullmatch(t):
            return _no_se_instala_dato(visible, porque, alt, extra)
    return None


# Revisión 03/12: lo que cuenta es lo que se pide INSTALAR, no cualquier palabra de la frase. «Instala el driver de mi
# impresora, la necesito para imprimir un Excel» no es pedir Excel. Un verbo de instalar y, justo detrás (con como
# mucho palabras de relleno), el nombre del programa
# auditoría 03/12: «descarga el excel que me mandaron» o «ponme un excel con mis gastos» no piden instalar Excel:
# descargar, bajar o poner valen solo con «programa / app»
_PIDE = (r"(?:re)?instal[a-z]*|(?:descarg[a-z]*|baja|bajame|pon|ponme) (?:el |la |me |un |una )?"
         r"(?:programa|app|aplicacion)(?: de| del)?")
_RELLENO = (r"(?:el|la|los|las|lo|un|una|me|nos|tambien|ademas|y|e|de|del|por|favor|porfa|programa|programas|app|apps"
            r"|aplicacion|aplicaciones|" + "|".join(f"(?:{p})" for p, *_ in NO_SE_INSTALA) + ")")


def no_se_instala_pedido(texto):
    """El de NO_SE_INSTALA que la persona pide instalar en «texto» («instálame Microsoft Teams» → Teams), o None.
    Nunca uno que solo se nombra («…para imprimir un Excel», «…para las reuniones de Teams»)."""
    t = " ".join(re.sub(r"[^a-z0-9ñ ]", " ", rutas.normal(str(texto or ""))).split())
    for patron, visible, porque, alt, extra in _NO_SE_INSTALA:
        if re.search(rf"(?<![a-z0-9])(?:{_PIDE}) (?:{_RELLENO} ){{0,6}}(?:{patron.pattern})(?![a-z0-9])", t):
            return _no_se_instala_dato(visible, porque, alt, extra)
    return None


def no_se_instala_en(texto):
    """El de NO_SE_INSTALA que se nombra en «texto» (la frase de la persona), o None."""
    t = rutas.normal(str(texto or ""))
    for patron, visible, porque, alt, extra in _NO_SE_INSTALA:
        if re.search(rf"(?<![a-z0-9])(?:{patron.pattern})(?![a-z0-9])", t):
            return _no_se_instala_dato(visible, porque, alt, extra)
    return None
