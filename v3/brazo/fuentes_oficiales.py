# SPDX-License-Identifier: GPL-3.0-or-later
"""fuentes_oficiales · los programas que no están en la tienda, desde la web oficial de su fabricante (JC 30/11).

JC en el Asus (2912): «instala AnyDesk» y «instala Google Chrome» acababan en «solo Flathub / no verificado», en el
mismo programa ofrecido como «alternativa» o en «descárgalo de su web»; el repositorio que probó la IA falló y se rindió.
Regla (CORRECCIONES 30/11, «instalar de fuera»): lo que no está en la tienda se instala desde la fuente oficial del
fabricante (su repositorio de apt con su llave, o su .deb) y, si falla, se lee el error y se arregla.

Aquí va una LISTA CERRADA, escrita en el código (nunca la escribe la IA): de dónde viene cada programa. El núcleo la usa
para preguntar con un «sí» (enseñando la orden) y el brazo de root la usa para hacerlo (verbo «programa.oficial»): el
núcleo solo le pasa el nombre del programa; las direcciones, la llave y el paquete salen de la copia del brazo.

Este archivo es el MISMO en v3/brazo y en v3/nucleo (las pruebas lo comparan byte a byte), como formas_root.py.

Llaves (comprobado el 30/11/2026 bajando cada llave y la firma de su repositorio):
  - «huellas»: TODAS las llaves principales del archivo bajado tienen que estar aquí, con la huella entera (apt confía
    en todas las del llavero: un archivo con la de verdad más otra no vale). Si no, el brazo no la pone y lo dice.
  - Publicadas por el fabricante: Google (google.com/linuxrepositories) y Microsoft (learn.microsoft.com/linux/packages);
    de Spotify se publica el id largo (en el nombre de la llave) y la huella entera se comprobó el 30/11.
  - FIJADAS el 30/11/2026 sin huella publicada (AnyDesk, TeamViewer, Brave): las que traía su llave ese día (se confía
    en la primera vez). OJO: cuando un fabricante cambie o añada una llave, su receta dejará de poner la fuente (cae
    al .deb, si lo hay, o se dice) hasta que alguien compruebe la nueva y la ponga aquí. Lo mismo con Spotify, que
    cambia de llave cada cierto tiempo.
"""
import base64
import hashlib
import re
import unicodedata

LLAVEROS = "/etc/apt/keyrings/"
FUENTES = "/etc/apt/sources.list.d/"
TOPE_LLAVE = 1_000_000
TOPE_DEB = 600_000_000   # Zoom pesa unos 300 MB

# id (el nombre del paquete de apt) → receta. «dice»: cómo lo llama la persona (sin tildes, en minúsculas).
# «flatpak»: su id en Flathub, por si la IA lo pide así. «tienda»: True si la lista curada lo trae de la tienda
# (Flathub): entonces la receta solo se usa si la tienda falla.
RECETAS = {
    "google-chrome-stable": {
        "nombre": "Google Chrome", "dice": r"(?:el )?(?:navegador )?(?:google )?chrome(?: de google)?",
        "flatpak": "com.google.Chrome", "web": "google.com",
        "llave": "https://dl.google.com/linux/linux_signing_key.pub",
        "llave_ruta": "/etc/apt/keyrings/google-chrome.asc",
        # publicadas en https://www.google.com/linuxrepositories/ (la de 2016 es la que trae hoy la llave; su subllave
        # 0E225917… firma el repositorio)
        "huellas": ("EB4C1BFD4F042F6DDDCCEC917721F63BD38B4796", "4CCA1EAF950CEE4AB83976DCA040830F7FAC5991"),
        # mismo nombre de archivo que usa el paquete de Chrome (lo mantiene él después; así no quedan dos)
        "lista": "/etc/apt/sources.list.d/google-chrome.list",
        "linea": "deb [arch=amd64 signed-by=/etc/apt/keyrings/google-chrome.asc] "
                 "https://dl.google.com/linux/chrome/deb/ stable main",
        "deb": "https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb",
    },
    "anydesk": {
        "nombre": "AnyDesk", "dice": r"any ?desk", "flatpak": "com.anydesk.Anydesk", "web": "anydesk.com",
        # https://deb.anydesk.com/howto.html (30/11): la llave, la ruta y la línea, tal cual
        "llave": "https://keys.anydesk.com/repos/DEB-GPG-KEY",
        "llave_ruta": "/etc/apt/keyrings/keys.anydesk.com.asc",
        # FIJADA el 30/11/2026 (AnyDesk no publica la huella): la que traía su llave ese día y firma el repositorio
        # «all». Si AnyDesk cambia de llave, no se pone (se dice) hasta renovar esto
        "huellas": ("06B5EA2FAE208E7CDA9761DCA2FB21D5A8772835",),
        "lista": "/etc/apt/sources.list.d/anydesk-stable.list",
        "linea": "deb [signed-by=/etc/apt/keyrings/keys.anydesk.com.asc] https://deb.anydesk.com all main",
        "deb": "",   # su .deb lleva la versión en la dirección (anydesk_7.1.0-1_amd64.deb): no hay una fija
    },
    "code": {
        "nombre": "Visual Studio Code", "dice": r"(?:el )?(?:visual studio code|vs ?code|vscode)",
        "flatpak": "com.visualstudio.code", "web": "code.visualstudio.com", "tienda": True,
        "llave": "https://packages.microsoft.com/keys/microsoft.asc",
        "llave_ruta": "/etc/apt/keyrings/microsoft.asc",
        # publicada en https://learn.microsoft.com/linux/packages (firma los repositorios code y edge)
        "huellas": ("BC528686B50D79E339D3721CEB3E94ADBE1229CF",),
        # TODO: el paquete «code» puede añadir su propio vscode.sources con otra ruta de llave; si apt se queja de
        # «Signed-By» distintos, el arreglo es quitar uno de los dos
        "lista": "/etc/apt/sources.list.d/vscode.list",
        "linea": "deb [arch=amd64,arm64,armhf signed-by=/etc/apt/keyrings/microsoft.asc] "
                 "https://packages.microsoft.com/repos/code stable main",
        "deb": "https://update.code.visualstudio.com/latest/linux-deb-x64/stable",
    },
    "spotify-client": {
        "nombre": "Spotify", "dice": r"spotify", "flatpak": "com.spotify.Client", "web": "spotify.com", "tienda": True,
        # https://www.spotify.com/download/linux/ (30/11). TODO: Spotify cambia de llave cada cierto tiempo (cambia
        # el nombre del archivo); entonces hay que poner aquí la nueva
        "llave": "https://download.spotify.com/debian/pubkey_5384CE82BA52C83A.asc",
        "llave_ruta": "/etc/apt/keyrings/spotify.asc",
        # Spotify publica el id largo (en el nombre de la llave); la huella entera, comprobada el 30/11/2026
        "huellas": ("E1096BCBFF6D418796DE78515384CE82BA52C83A",),
        "lista": "/etc/apt/sources.list.d/spotify.list",
        "linea": "deb [signed-by=/etc/apt/keyrings/spotify.asc] https://repository.spotify.com stable non-free",
        "deb": "",
    },
    "zoom": {
        "nombre": "Zoom", "dice": r"zoom(?: meetings?| workplace)?", "flatpak": "us.zoom.Zoom", "web": "zoom.us",
        # Zoom no tiene repositorio de apt: solo su .deb (unos 300 MB; pasa a cdn.zoom.us). TODO: Zoom firma el .deb
        # con su llave, pero apt no lo comprueba; vale lo que da https desde zoom.us
        "llave": "", "llave_ruta": "", "huellas": (), "lista": "", "linea": "",
        "deb": "https://zoom.us/client/latest/zoom_amd64.deb",
    },
    "teamviewer": {
        "nombre": "TeamViewer", "dice": r"team ?viewer", "flatpak": "", "web": "teamviewer.com",
        "llave": "https://linux.teamviewer.com/pubkey/currentkey.asc",
        "llave_ruta": "/etc/apt/keyrings/teamviewer.asc",
        # FIJADA el 30/11/2026 (TeamViewer no publica la huella en su web): «TeamViewer for Linux, 2023»; su subllave
        # EF9DBDC73B7D1A07 firma el repositorio. Si cambia de llave («currentkey»), renovar esto
        "huellas": ("AB2985BDE164897BA46EA69A234FAACB575B15D1",),
        "lista": "/etc/apt/sources.list.d/teamviewer.list",   # el mismo nombre que usa su paquete
        "linea": "deb [signed-by=/etc/apt/keyrings/teamviewer.asc] https://linux.teamviewer.com/deb stable main",
        "deb": "https://download.teamviewer.com/download/linux/teamviewer_amd64.deb",
    },
    "brave-browser": {
        "nombre": "Brave", "dice": r"(?:el )?(?:navegador )?brave(?: browser)?", "flatpak": "com.brave.Browser",
        "web": "brave.com",
        # https://brave.com/linux/ (30/11): llave binaria (.gpg) y repositorio «stable»
        "llave": "https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg",
        "llave_ruta": "/etc/apt/keyrings/brave-browser.gpg",
        # FIJADAS el 30/11/2026 (brave.com/linux solo publica la huella de su install.sh, no la de apt): su llavero
        # trae tres llaves principales; DBF1A116… firma «stable». Si Brave cambia o añade una, renovar esto
        "huellas": ("DBF1A116C220B8C7164F98230686B78420038257", "47D32A74E9A9E013A4B4926C68D513D36A73CD96",
                    "B2A3DCA350E67256740DF904DE4EC67BE4B0DCA0"),
        "lista": "/etc/apt/sources.list.d/brave-browser.list",
        "linea": "deb [arch=amd64,arm64 signed-by=/etc/apt/keyrings/brave-browser.gpg] "
                 "https://brave-browser-apt-release.s3.brave.com/ stable main",
        "deb": "",
    },
    "microsoft-edge-stable": {
        "nombre": "Microsoft Edge", "dice": r"(?:el )?(?:navegador )?(?:microsoft )?edge(?: de microsoft)?",
        "flatpak": "com.microsoft.Edge", "web": "microsoft.com",
        "llave": "https://packages.microsoft.com/keys/microsoft.asc",
        "llave_ruta": "/etc/apt/keyrings/microsoft.asc",
        "huellas": ("BC528686B50D79E339D3721CEB3E94ADBE1229CF",),   # la misma de VS Code (publicada por Microsoft)
        "lista": "/etc/apt/sources.list.d/microsoft-edge.list",   # el mismo nombre que usa su paquete
        "linea": "deb [arch=amd64 signed-by=/etc/apt/keyrings/microsoft.asc] "
                 "https://packages.microsoft.com/repos/edge stable main",
        "deb": "",   # su .deb directo va por un enlace con «?»: no se usa
    },
}


def _normal(texto):
    t = unicodedata.normalize("NFD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9.]+", " ", t).split())


# JC 01/12 (2912d): el dictado escribe lo que oye: «instala AnyDesk» llegó como «instala Anides» y Markai se enredó
# («otras versiones», «como administrador no…»). Las formas oídas de cada programa, en una tabla CERRADA escrita a mano:
# nada de parecidos difusos («anidar», «zumo» o «crema» no son ningún programa). Valen igual que su nombre: con el
# nombre entero (de_nombre) y tras un verbo de instalar (nombrado).
OIDOS = {
    "anydesk": r"(?:an[iy]|en[iy]) ?(?:desk|desc|dex|des)",              # anides, ani desk, enidesk, any des
    "teamviewer": r"t(?:ea|ee|i)m ?(?:viewer|viuer|biuer|vier|vuer|bier|biewer)",   # team viewer, tim biuer
    "google-chrome-stable": r"(?:el )?(?:navegador )?(?:(?:google|gugel|gugle|gogle) )?(?:crom|crome|chrom|krom)",
    "brave-browser": r"(?:el )?(?:navegador )?(?:breiv|breif|breib)",
    "zoom": r"zum(?: meetings?)?",
    "spotify-client": r"e?spotif(?:ai|y|i)",
    "code": r"(?:el )?(?:visual estudio code|visual studio cod|bisual studio code)",
}
_DICE = {k: re.compile(rf"(?:{r['dice']})" + (rf"|(?:{OIDOS[k]})" if k in OIDOS else "")) for k, r in RECETAS.items()}


def de_nombre(texto):
    """Lo que la persona o la IA llama «texto» («AnyDesk», «google chrome», «com.google.Chrome», «anydesk») → el id
    de la receta, o None. Solo el nombre entero: «chrome remote desktop» no es Chrome."""
    crudo = str(texto or "").strip()
    if not crudo or len(crudo) > 60:
        return None
    for k, r in RECETAS.items():
        if crudo == k or (r["flatpak"] and crudo.lower() == r["flatpak"].lower()):
            return k
    t = _normal(crudo)
    for k, patron in _DICE.items():
        if patron.fullmatch(t) or t == k.replace("-", " "):
            return k
    return None


# Lupa 5 (30/11): tras leer de fuera, «quita el zoom» no es pedir Zoom, ni «code» o «edge» sueltos son VS Code o Edge.
# Cuenta solo un verbo de instalar seguido del nombre del programa (o un alias claro), con como mucho palabras de
# relleno en medio («instálame el programa AnyDesk, porfa»; «instala Chrome y Zoom»). Los ids genéricos, solo con su
# contexto entero («visual studio code», «microsoft edge»). «Pon»/«baja» no cuentan: «pon el zoom» es otra cosa.
_INSTALAR = r"(?:re)?instal[a-z]*|descarg[a-z]*"
_NOMBRES = {k: {"code": r"(?:visual studio code|vs ?code|vscode)",
                "microsoft-edge-stable": r"(?:microsoft edge|edge de microsoft)"}.get(k, r["dice"])
            + (f"|{OIDOS[k]}" if k in OIDOS else "") for k, r in RECETAS.items()}
_RELLENO = (r"(?:el|la|los|las|lo|un|una|me|nos|tambien|ademas|y|e|de|del|por|favor|porfa|programa|programas|app|"
            r"apps|aplicacion|aplicaciones|navegador|" + "|".join(f"(?:{n})" for n in _NOMBRES.values()) + ")")


def nombrado(k, texto):
    """¿Pidió la persona instalar ESE programa, con sus palabras? («instálame AnyDesk, porfa» → sí; «quita el zoom»
    o «abre code» → no)."""
    if k not in RECETAS:
        return False
    return bool(re.search(rf"(?<![a-z0-9])(?:{_INSTALAR}) (?:{_RELLENO} ){{0,8}}(?:{_NOMBRES[k]})(?![a-z0-9])",
                          _normal(texto)))


def ordenes(k):
    """Lo que se enseña antes del «sí» (lo mismo que hará el brazo): [la orden del repositorio, la del .deb]. La del
    repositorio está escrita con las formas de formas_root (las pruebas lo comprueban)."""
    r = RECETAS[k]
    salida = []
    if r["linea"]:
        salida.append(f"install -m 0755 -d /etc/apt/keyrings && curl -fsSL {r['llave']} -o {r['llave_ruta']} && "
                      f"chmod a+r {r['llave_ruta']} && echo \"{r['linea']}\" | tee {r['lista']} && apt-get update && "
                      f"apt-get install -y {k}")
    if r["deb"]:
        salida.append(f"curl -fsSL {r['deb']} -o /tmp/{k}.deb && apt-get install -y /tmp/{k}.deb")
    return salida


def dominios(k):
    """De dónde vendrá (para la pregunta): «dl.google.com», «deb.anydesk.com»…"""
    r = RECETAS[k]
    salida = []
    for u in (r["linea"], r["llave"], r["deb"]):
        m = re.search(r"https://([A-Za-z0-9.-]+)", u or "")
        if m and m.group(1) not in salida:
            salida.append(m.group(1))
    return salida


# ---------- las huellas de una llave (OpenPGP v4/v5, sin gpg: el brazo lo mira antes de ponerla) ----------
def _desarmar(datos):
    if isinstance(datos, str):
        datos = datos.encode("latin-1", "replace")
    if b"-----BEGIN PGP PUBLIC KEY BLOCK-----" not in datos:
        return [bytes(datos)]
    bloques = []
    texto = datos.decode("latin-1")
    for m in re.finditer(r"-----BEGIN PGP PUBLIC KEY BLOCK-----\r?\n(.*?)-----END PGP PUBLIC KEY BLOCK-----", texto, re.S):
        cuerpo = re.split(r"\r?\n\r?\n", m.group(1), maxsplit=1)
        cuerpo = cuerpo[1] if len(cuerpo) == 2 else cuerpo[0]
        lineas = [l.strip() for l in cuerpo.splitlines() if l.strip() and not l.strip().startswith("=")]
        try:
            bloques.append(base64.b64decode("".join(lineas), validate=False))
        except ValueError:
            continue
    return bloques


def _paquetes(datos):
    """([(tag, huella)] de las llaves principales (6) y subllaves (14) de un archivo de llave, ¿se entendió entero?).
    «Entero»: cada bloque se leyó hasta el final, paquete a paquete (si no, podría esconder otra llave)."""
    salida, entero = [], True
    bloques = _desarmar(datos)
    if isinstance(datos, (bytes, bytearray)) and b"-----BEGIN PGP PUBLIC KEY BLOCK-----" in datos and \
            len(bloques) != datos.count(b"-----BEGIN PGP PUBLIC KEY BLOCK-----"):
        entero = False   # un bloque que no se pudo leer
    for b in bloques:
        i = 0
        while i < len(b):
            c = b[i]
            i += 1
            if not c & 0x80:
                entero = False
                break
            try:
                if c & 0x40:
                    tag, l = c & 0x3F, b[i]
                    i += 1
                    if 192 <= l < 224:
                        l, i = ((l - 192) << 8) + b[i] + 192, i + 1
                    elif l == 255:
                        l, i = int.from_bytes(b[i:i + 4], "big"), i + 4
                    elif l >= 224:
                        entero = False
                        break   # trozos parciales: una llave no los usa
                else:
                    tag, n = (c >> 2) & 0x0F, {0: 1, 1: 2, 2: 4}.get(c & 3)
                    if n is None:
                        entero = False
                        break
                    l, i = int.from_bytes(b[i:i + n], "big"), i + n
            except IndexError:
                entero = False
                break
            if i + l > len(b):
                entero = False
                break
            cuerpo = b[i:i + l]
            i += l
            if tag in (6, 14) and cuerpo:
                if cuerpo[0] == 4:
                    salida.append((tag, hashlib.sha1(b"\x99" + len(cuerpo).to_bytes(2, "big") + cuerpo).hexdigest()
                                   .upper()))
                elif cuerpo[0] == 5:
                    salida.append((tag, hashlib.sha256(b"\x9a" + len(cuerpo).to_bytes(4, "big") + cuerpo).hexdigest()
                                   .upper()))
                else:
                    entero = False   # una versión de llave que no se sabe leer
    return salida, entero


def huellas(datos):
    """Las huellas (en mayúsculas) de las llaves y subllaves públicas que trae un archivo de llave (.asc o .gpg).
    Lo que no se entiende se ignora: un archivo raro da []."""
    return [h for _, h in _paquetes(datos)[0]]


def principales(datos):
    """Las huellas de las llaves PRINCIPALES (no las subllaves) del archivo."""
    return [h for tag, h in _paquetes(datos)[0] if tag == 6]


def llave_buena(k, datos):
    """¿La llave bajada es la del fabricante? (Lupa 5, 30/11) TODAS las llaves principales del archivo tienen que estar
    en la lista de la receta, comparando la huella ENTERA (40 o 64 cifras, nunca un trozo): apt confía en todas las
    llaves del llavero, así que un archivo con la de verdad MÁS otra (la del que cambió el archivo en el servidor) no
    vale. Un archivo que no se entiende entero, tampoco. Una receta sin huellas no pone ninguna llave."""
    llaves, entero = _paquetes(datos)
    tiene = {h for tag, h in llaves if tag == 6}
    vale = {str(p).upper() for p in RECETAS[k]["huellas"]}
    if not entero or not tiene or not vale:
        return False
    return tiene <= vale


# ---------- cuando falla: qué pasó, en corto (para la persona y para la IA que lo intente arreglar) ----------
_CAUSAS = [
    ("llave", re.compile(r"NO_PUBKEY|is not signed|EXPKEYSIG|BADSIG|signatures (?:were )?invalid|not valid|Signed-By|"
                         r"Conflicting values|OpenPGP|llave", re.I)),
    ("version", re.compile(r"does not have a Release file|no longer has a Release file|404\s+Not Found|"
                           r"doesn't support architecture|Unable to locate package|has no installation candidate", re.I)),
    ("dependencias", re.compile(r"unmet dependencies|Depends:|broken packages|dpkg was interrupted|"
                                r"dependency problems|held broken", re.I)),
    ("red", re.compile(r"Could not resolve|Temporary failure|Failed to fetch|Connection timed out|sin_red|"
                       r"Network is unreachable", re.I)),
    ("espacio", re.compile(r"No space left|not enough free space", re.I)),
]


def causa(salida):
    """«llave», «version», «dependencias», «red», «espacio» o "" (no se sabe)."""
    for nombre, patron in _CAUSAS:
        if patron.search(str(salida or "")):
            return nombre
    return ""
