# SPDX-License-Identifier: GPL-3.0-or-later
"""cuenta · qué puede hacer Markai en ESTA cuenta (JC 29/11: el administrador y las cuentas estándar).

Quien instala el equipo es administrador. Las demás cuentas las crea él en Preferencias del sistema → Usuarios
(tipo «Estándar»); Markai no crea cuentas. Cada cuenta estándar tiene un nivel, que solo elige el administrador:

  «trabajo»      (de fábrica) abrir programas, archivos, correo, documentos, voz… Sin terminal, sin instalar ni quitar
                 nada (ni del sistema ni solo para ella: flatpak --user, pip, pipx, snap, AppImage) y sin repositorios.
  «verificados»  además, instalar y quitar SOLO para sí programas de Flathub verificados por su autor (flatpak --user,
                 con su «sí»). Sin terminal, sin apt, sin Flathub sin verificar, sin pip ni PPA.
  «admin»        todo, como siempre. Es la cuenta de administrador de verdad (grupo markai-brazo o sudo/admin/wheel);
                 no se «da» desde Markai.

De dónde sale (nunca de nada de la persona: ni de ~/.config/markai, ni de variables de entorno):
  - los grupos del sistema (/etc/group por pwd/grp, al momento: si el administrador quita a alguien de sudo, vale ya);
  - el nivel de las cuentas estándar, de /etc/markai/cuentas/niveles.json, que solo escribe el brazo (root) por su
    verbo cerrado «cuentas.nivel» y con el código del administrador. Si ese archivo (o su carpeta) no es de root o
    alguien más puede escribirlo, no vale nada: todas las cuentas estándar se quedan en «trabajo».

Alguien en sudo pero no en markai-brazo (por ejemplo, una segunda cuenta de «Administrador» creada en Preferencias):
es administrador. Ya puede instalar lo que quiera por su cuenta; quitarle la terminal de Markai no protege nada. Lo que
necesite root seguirá sin poder hacerlo el brazo hasta que esté en markai-brazo (polkit), y Markai se lo dirá.
"""
import json
import os
import pathlib
import re
import stat
import subprocess
import time

TRABAJO, VERIFICADOS, ADMIN = "trabajo", "verificados", "admin"
NIVELES = (TRABAJO, VERIFICADOS)   # los que se guardan (admin no: sale de los grupos)
GRUPO_BRAZO = "markai-brazo"
GRUPOS_ADMIN = frozenset({GRUPO_BRAZO, "sudo", "admin", "wheel"})
CARPETA = pathlib.Path("/etc/markai/cuentas")
ARCHIVO = CARPETA / "niveles.json"
DUENOS = frozenset({0})   # de quién tiene que ser el archivo (las pruebas lo cambian; la persona no puede)
UID_MIN, UID_MAX = 1000, 60000
LOGIN = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
LOGIN_RARO = re.compile(r"[\s:,/\x00-\x1f\x7f]|^[-+~]")   # lo que ni Ubuntu deja en un nombre de usuario
CADA = 20.0   # segundos que vale lo leído (los grupos y el archivo se leen al momento, no en cada palabra)

# Revisión 29/11: sin suponer quién administra («a él»), corto para la voz
MENSAJE = "Eso lo hace el administrador del equipo. Pídeselo a quien lo administra."
NOMBRE_NIVEL = {TRABAJO: "solo trabajo", VERIFICADOS: "programas verificados", ADMIN: "administrador"}

# Lo que solo hace el administrador (instalar, quitar, actualizar, repositorios, la terminal…)
SOLO_ADMIN = frozenset({
    ("terminal", "ejecutar"),
    ("paquetes", "instalar"), ("paquetes", "quitar"), ("paquetes", "actualizar"), ("paquetes", "instalar_oficial"),
    ("equipo", "controladores"), ("equipo", "complemento_hp"), ("equipo", "mejorar_ia"),
    ("respaldo", "volver_sistema"),   # vuelve a una foto del sistema: instala y quita paquetes
})
# Con «programas verificados»: esto sí, solo para la persona y solo de Flathub verificado
VERIFICADOS_PUEDE = frozenset({("paquetes", "instalar"), ("paquetes", "quitar")})

_cache = {}


def limpiar():
    _cache.clear()


# ───────────────────────── los grupos del sistema ─────────────────────────
def grupos_de(uid):
    """Nombres de los grupos de esa cuenta (el principal y los demás), leídos del sistema ahora. None si no se sabe."""
    try:
        import grp
        import pwd
        p = pwd.getpwuid(uid)
        gids = set(os.getgrouplist(p.pw_name, p.pw_gid))
        nombres = set()
        for g in gids:
            try:
                nombres.add(grp.getgrgid(g).gr_name)
            except KeyError:
                pass
        return nombres
    except (ImportError, KeyError, OSError):
        return None


def es_admin_uid(uid, grupos=None):
    if uid == 0:
        return True
    grupos = grupos_de(uid) if grupos is None else grupos
    return bool(grupos and grupos & GRUPOS_ADMIN)


# ───────────────────────── el archivo de niveles (solo de root) ─────────────────────────
def _fiable(ruta, carpeta=False):
    """De root (DUENOS), sin enlaces y nadie más puede escribirlo."""
    try:
        st = os.lstat(ruta)
    except OSError:
        return False
    tipo = stat.S_ISDIR(st.st_mode) if carpeta else stat.S_ISREG(st.st_mode)
    return tipo and st.st_uid in DUENOS and not st.st_mode & 0o022


def niveles(ruta=None):
    """{login: nivel} del archivo del sistema; {} si no está, no es de fiar o no es JSON bueno."""
    ruta = pathlib.Path(ruta or ARCHIVO)
    if not (_fiable(ruta.parent, carpeta=True) and _fiable(ruta)):
        return {}
    try:
        with open(ruta, encoding="utf-8") as f:
            datos = json.loads(f.read(65536))
    except (OSError, ValueError):
        return {}
    if not isinstance(datos, dict):
        return {}
    return {k: v for k, v in datos.items() if isinstance(k, str) and LOGIN.fullmatch(k) and v in NIVELES}


# ───────────────────────── el nivel de esta cuenta ─────────────────────────
def nivel(uid=None):
    """«admin», «verificados» o «trabajo». Lo de esta cuenta, por su uid real (no por el entorno)."""
    uid = os.getuid() if uid is None else uid
    ahora = time.monotonic()
    guardado = _cache.get(uid)
    if guardado and guardado[1] > ahora:
        return guardado[0]
    try:
        n = _calcular(uid)
    except Exception:   # del lado seguro: si algo falla, solo trabajo
        n = TRABAJO
    _cache[uid] = (n, ahora + CADA)
    return n


def _calcular(uid):
    grupos = grupos_de(uid)
    if es_admin_uid(uid, grupos):
        return ADMIN
    try:
        import pwd
        login = pwd.getpwuid(uid).pw_name
    except (ImportError, KeyError):
        return TRABAJO
    return niveles().get(login, TRABAJO)


def es_admin():
    return nivel() == ADMIN


def es_estandar():
    return nivel() != ADMIN


def puede(herramienta, accion, args=None):
    """None si esta cuenta puede pedir eso; si no, el mensaje para la persona. Lo de instalar con «verificados» se
    comprueba luego (que sea de Flathub y verificado): aquí solo si la acción entra en su nivel."""
    par = (herramienta, accion)
    if par not in SOLO_ADMIN:
        return None
    n = nivel()
    if n == ADMIN:
        return None
    if n == VERIFICADOS and par in VERIFICADOS_PUEDE:
        return None
    return MENSAJE


def mio(herramienta, accion):
    """¿Esto se hace solo para la persona (flatpak --user) y no en el sistema? Solo con «programas verificados»."""
    return (herramienta, accion) in VERIFICADOS_PUEDE and nivel() == VERIFICADOS


# Lo que se le dice a la persona (cuenta con «programas verificados» y el administrador). Revisión 29/11: sin
# tecnicismos («Flathub»), corto para la voz
NO_VERIFICADO = ("Ese programa no está verificado, así que no lo puedo instalar en tu cuenta. Pídeselo al "
                 "administrador.")
SIN_COMPROBAR = ("No pude comprobar si ese programa es seguro. Mira si tienes internet y pídemelo otra vez en un "
                 "rato.")
NO_MIO = "Ese programa no lo pusiste tú en tu cuenta, así que no lo puedo quitar. Pídeselo al administrador."


def texto_nivel(c):
    """«jose está en «solo trabajo»: …». Revisión 29/11: siempre con el nombre de usuario (el nombre visible lo pone
    cada uno a su gusto: alguien podía llamarse «José» en la suya) y honesto con lo que de verdad se cierra (en una
    cuenta estándar no abre la consola de comandos ni Alt+F2, sistema/terminal-solo-admin.sh; un programa que la
    persona baje y ejecute ella misma, eso todavía no)."""
    if c["admin"]:
        return f"{c['login']} es administrador del equipo: puede hacerlo todo."
    if c["nivel"] == VERIFICADOS:
        return (f"{c['login']} está en «programas verificados»: trabaja normal y además puede pedirme programas "
                "verificados, solo para su cuenta. No tiene consola de comandos.")
    return (f"{c['login']} está en «solo trabajo»: usa sus programas, archivos y correo. Markai no le instala "
            "programas y su cuenta no tiene consola de comandos.")


def texto_porque(n, que):
    """Lo que se le dice a una cuenta estándar que pregunta «¿por qué no puedo instalar / usar la terminal / quitar…?»."""
    if n == VERIFICADOS and que in ("instalar", "quitar"):
        return ("Tu cuenta está en «programas verificados»: te instalo programas verificados, solo para ti, y te quito "
                "los que pusiste tú. Los demás los decide el administrador del equipo: pídeselo a quien lo administra.")
    if n == VERIFICADOS:
        return ("Tu cuenta está en «programas verificados»: no tiene consola de comandos. Eso lo decide el administrador "
                "del equipo: pídeselo a quien lo administra.")
    return ("Tu cuenta está en «solo trabajo»: Markai no instala ni quita programas en ella y no tiene consola de "
            "comandos. Eso lo decide el administrador del equipo: pídeselo a quien lo administra.")


# ───────────────────────── las cuentas del equipo (para el administrador) ─────────────────────────
def _normal(texto):
    import rutas
    return rutas.normal(str(texto or "")).strip()


def cuentas():
    """Las cuentas de personas del equipo: [{"login", "nombre", "uid", "admin", "nivel"}]."""
    try:
        import pwd
        todas = pwd.getpwall()
    except ImportError:
        return []
    tabla = niveles()
    fuera = []
    for p in todas:
        # JC 30/11 («¿qué permisos tiene José Pérez?» → «no encuentro»): Preferencias del sistema → Usuarios propone un
        # nombre de usuario con lo escrito (tildes, puntos, mayúsculas) y Ubuntu lo acepta. Para encontrarla y decir
        # sus permisos vale cualquier cuenta de persona (uid de persona y consola de entrada); cambiarle el nivel, solo
        # con un nombre de usuario sencillo (`cambiable`: lo único que acepta el brazo)
        if not (UID_MIN <= p.pw_uid < UID_MAX) or not p.pw_name or LOGIN_RARO.search(p.pw_name) \
                or p.pw_shell.endswith(("nologin", "/false")):
            continue
        admin = es_admin_uid(p.pw_uid)
        cambiable = bool(LOGIN.fullmatch(p.pw_name))
        fuera.append({"login": p.pw_name, "nombre": (p.pw_gecos or "").split(",")[0].strip() or p.pw_name,
                      "uid": p.pw_uid, "admin": admin, "cambiable": cambiable,
                      "nivel": ADMIN if admin else tabla.get(p.pw_name, TRABAJO) if cambiable else TRABAJO})
    return fuera


def candidatas(dicho, lista=None):
    """Las cuentas que pueden ser «dicho»: por su nombre de usuario, su nombre visible, la primera palabra de ese nombre
    o sus palabras. «usuario jose» (o «el usuario jose»): solo por el nombre de usuario, tal cual."""
    quiero = _normal(dicho)
    lista = cuentas() if lista is None else lista
    m = re.fullmatch(r"(?:el |la )?(?:usuario|cuenta(?: de usuario)?) (.+)", quiero)
    if m:
        exacta = [c for c in lista if _normal(c["login"]) == m.group(1)]
        if exacta or len(m.group(1).split()) == 1:
            return exacta
        quiero = m.group(1)   # «el usuario José Pérez»: lo que dijo es su nombre visible, se busca como siempre
    if not quiero:
        return []
    fuera = []
    for c in lista:
        nombre = _normal(c["nombre"]).split()
        if quiero in (_normal(c["login"]), " ".join(nombre)) or (nombre and quiero == nombre[0]) \
                or set(quiero.split()) <= set(nombre):
            fuera.append(c)
    return fuera


def buscar(dicho, lista=None):
    """«José», «jose», «José Pérez» → la cuenta, o None (ninguna) o "varias" (revisión 29/11: el nombre visible lo
    pone cada uno, así que si más de una cuenta encaja por el nombre de usuario, el nombre visible o su primera
    palabra, se pregunta cuál, por su nombre de usuario)."""
    hay = candidatas(dicho, lista)
    if not hay:
        return None
    return hay[0] if len(hay) == 1 else "varias"


# ───────────────────────── lo que se le entiende a la persona ─────────────────────────
_VERBO = r"(?:crea|creo|crear|creamos|hago|hacer|hacemos|agrego|agregar|anado|anadir|pongo|poner|abro|abrir|doy de alta|dar de alta|configuro|configurar)"
_PARA = (r"(?:emplead[oa]s?|trabajador(?:a|es|as)?|colaborador(?:a|es|as)?|secretari[oa]|otra persona|una persona"
         r"|alguien|mi hij[oa]|un hij[oa]|los ninos|nuevo usuario|mi (?:esposa|esposo|mujer|marido|pareja|novi[oa]|mama|"
         r"madre|papa|padre|herman[oa]|abuel[oa]|ti[oa]|prim[oa]|sobrin[oa]|suegr[oa]|amig[oa]|socio|socia|jefe|jefa))")
# «una cuenta de netflix para mi esposa», «una cuenta en el banco para mi mamá»: eso no (nunca_cuentas)
COMO_CREAR = re.compile(rf"\b{_VERBO}\b.*\b(?:cuentas?|usuarios?)\b(?! de cobro| por cobrar| de gastos)"
                        rf"(?! (?:en|de|del) (?!usuario\b)\w).*\b{_PARA}\b"
                        rf"|\b{_VERBO}\b (?:una |un |otra |otro )?(?:cuenta|usuario) (?:nuev[oa] )?(?:de )?usuario\b"
                        rf"|\b{_VERBO}\b (?:un |otro )?(?:nuevo )?usuario\b")
_NOMBRE = (r"(?P<n>(?:(?:el |la )?usuario )?[a-zñ][a-zñ0-9_-]*"
           r"(?: (?!(?:solo|solamente|para|en|que|instalar|poner|ya|no|puede|pueda|como|sea|aqui|de|administrador|administradora)\b)[a-zñ][a-zñ0-9_-]*)?)")


def _n(i):
    """El mismo patrón del nombre con otro grupo (n2, n3…)."""
    return _NOMBRE.replace("<n>", f"<n{i}>")


_COSAS = r"(?:cosas|programas|aplicaciones|apps)(?: verificad[oa]s)?"
A_VERIFICADOS = re.compile(
    rf"(?:a |al )?{_NOMBRE} (?:dejale|deja que|permitele|dale permiso (?:de|para)) (?:instalar|poner) (?:sus )?programas"
    rf"(?: verificados)?|(?:deja|dejale|permite|permitele) (?:a |al )?{_n(2)} (?:instalar|poner) "
    rf"(?:sus )?programas(?: verificados)?"
    # revisión 29/11: «que José pueda instalar cosas», «dale permiso a José para instalar», «déjale instalar
    # programas a José», «José puede instalar programas»
    rf"|(?:quiero )?que {_n(3)} pueda (?:instalar|poner) {_COSAS}"
    rf"|(?:dale|da|dar|darle) (?:el )?permiso a(?:l)? {_n(4)} (?:para|de) (?:instalar|poner)(?: {_COSAS})?"
    rf"|(?:dejale|permitele) (?:instalar|poner) {_COSAS} a(?:l)? {_n(5)}"
    rf"|{_n(6)} (?:ya )?puede (?:instalar|poner) {_COSAS}")
A_TRABAJO = re.compile(
    rf"(?:deja|pon|dejalo|dejala) (?:a |al )?{_NOMBRE} (?:solo )?(?:para|en) (?:trabajar|trabajo|solo trabajo)"
    rf"|(?:a |al )?{_n(2)} (?:quitale|no le dejes) (?:el permiso de )?instalar(?: programas)?"
    # revisión 29/11: «quítale los permisos a José», «que José no pueda instalar», «José ya no puede instalar»,
    # «José solo trabajo»
    rf"|quitale (?:los |el )?permisos? (?:de instalar |para instalar )?a(?:l)? {_n(3)}"
    rf"|(?:quiero )?que {_n(4)} (?:ya )?no pueda (?:instalar|poner)(?: {_COSAS}| nada)?"
    rf"|{_n(5)} ya no (?:puede|podra|va a poder) (?:instalar|poner)(?: {_COSAS}| nada)?"
    rf"|{_n(6)} (?:solo|solamente) (?:trabajo|para trabajar|a trabajar)")
VER = re.compile(rf"(?:que|cuales) permisos tiene (?:la cuenta de |el usuario )?{_NOMBRE}"
                 rf"|que puede hacer {_n(2)} en (?:este|el) (?:equipo|computador|ordenador|compu)")
# Revisión 29/11: «¿qué puede hacer José?» sin «en este equipo» (solo si hay una cuenta que se llame así: «¿qué puede
# hacer Markai?» o «¿qué puede hacer la IA?» no son de cuentas)
VER_CORTO = re.compile(rf"que (?:puede|podra) hacer {_NOMBRE}(?: aqui)?")
# JC 30/11: «usuario José Pérez», «los permisos de José Pérez», «¿qué permisos tiene la cuenta José?» (también solo si
# hay una cuenta que se llame así)
VER_SOLO = re.compile(rf"(?:y )?(?:(?:el|la) )?(?:usuario|cuenta(?: de usuario)?) (?:de )?(?P<n>[a-zñ][a-zñ0-9_ .-]{{0,40}})"
                      rf"|(?:dime |muestrame |ver )?(?:los |sus )?permisos (?:de(?:l usuario| la cuenta de)?|que tiene) "
                      rf"(?P<n2>[a-zñ][a-zñ0-9_ .-]{{0,40}})"
                      rf"|(?:que|cuales) permisos tiene (?:la cuenta|el usuario) (?P<n3>[a-zñ][a-zñ0-9_ .-]{{0,40}})")
# «pon a José como administrador», «dale permisos de administrador a José»: se hace en Preferencias del sistema
HACER_ADMIN = re.compile(
    rf"(?:pon|ponle|haz|hazle|convierte|vuelve|deja)(?:lo|la)? (?:a |al )?{_NOMBRE} (?:como |de |en )?administrador(?:a)?"
    rf"|(?:dale|da|darle|dar) (?:los )?permisos? de administrador(?:a)? a(?:l)? {_n(2)}"
    rf"|(?:quiero )?que {_n(3)} sea administrador(?:a)?"
    rf"|(?:como|puedo) (?:hago|hacer|poner|pongo) (?:a |al )?{_n(4)} (?:como |de )?administrador(?:a)?")
# Desde una cuenta estándar: «¿por qué no puedo instalar / usar la terminal / quitar …?»
PORQUE = re.compile(r"(?:y )?por ?que (?:yo )?no (?:puedo|me dejas?|me deja) (?P<q>instalar|poner|quitar|desinstalar|borrar|"
                    r"usar|abrir|entrar)(?: (?:a |en |la |el |los |las |un |una |programas?|nada).*| .*)?")
_NO_NOMBRES = {"me", "mi", "yo", "tu", "el", "la", "lo", "le", "eso", "esto", "todo", "todos", "nadie", "alguien",
               "usted", "ella", "ellos", "ellas", "uno", "una", "un", "markai", "ia", "la ia", "esto", "aqui", "nada",
               "cualquiera", "cada uno", "otro", "otra", "que", "quien", "quienes", "como", "cual", "cuales", "hoy",
               "manana", "ahora", "siempre", "nunca", "aqui"}


def _grupo(m):
    """(nombre del grupo, lo dicho) del nombre que encajó."""
    for k, v in m.groupdict().items():
        if k.startswith("n") and v:
            return k, v
    return None, None


def _nombre(m):
    _, v = _grupo(m)
    if not v or v in _NO_NOMBRES:
        return None
    primera = v.split()[0]
    if primera in ("el", "la"):   # solo «el usuario jose»; «la contraseña», «el programa» no son cuentas
        return v if re.match(r"(?:el|la) usuario ", v) else None
    return None if primera in _NO_NOMBRES else v


# Las formas sin «a» delante del nombre («José ya no puede instalar», «José solo trabajo», «José puede instalar
# programas»): solo si hay una cuenta que se llame así (si no, «hoy solo trabajo» sería de cuentas)
_SOLO_SI_EXISTE = {("trabajo", "n5"), ("trabajo", "n6"), ("verificados", "n6")}


def entender(t, original=""):
    """Texto ya normal (rutas.normal) → ("decir_cuenta",) · ("decir_admin",) · ("decir_porque", texto) · ("cuentas",
    "nivel", nombre, nivel) · ("cuentas", "ver", nombre) · None. `original`: lo dicho tal cual (para ver si era una
    pregunta: «¿José puede instalar programas?» es ver, no cambiar)."""
    if COMO_CREAR.search(t):
        return ("decir_cuenta",)
    m = HACER_ADMIN.fullmatch(t)
    if m and _nombre(m):
        return ("decir_admin",)
    m = PORQUE.fullmatch(t)
    if m and es_estandar():   # al administrador, esto lo piensa la IA (puede ser un fallo de verdad)
        q = m.group("q")
        que = "instalar" if q in ("instalar", "poner") else "quitar" if q in ("quitar", "desinstalar", "borrar") \
            else "terminal"
        if que != "terminal" or re.search(r"\b(?:terminal|consola|comandos?|ordenes|konsole)\b", t):
            return ("decir_porque", texto_porque(nivel(), que))
    pregunta = "?" in str(original or "")
    for patron, n in ((A_VERIFICADOS, VERIFICADOS), (A_TRABAJO, TRABAJO)):
        m = patron.fullmatch(t)
        if m and _nombre(m):
            grupo = _grupo(m)[0]
            if (n, grupo) in _SOLO_SI_EXISTE and not candidatas(_nombre(m)):
                continue
            if pregunta and (n, grupo) == (VERIFICADOS, "n6"):   # «¿José puede instalar programas?»
                return ("cuentas", "ver", _nombre(m))
            return ("cuentas", "nivel", _nombre(m), n)
    m = VER.fullmatch(t)
    if m and _nombre(m):
        return ("cuentas", "ver", _nombre(m))
    m = VER_CORTO.fullmatch(t)
    if m and _nombre(m) and candidatas(_nombre(m)):
        return ("cuentas", "ver", _nombre(m))
    m = VER_SOLO.fullmatch(t)
    if m and _nombre(m) and candidatas(_nombre(m)):
        return ("cuentas", "ver", _nombre(m).strip())
    nombre = _ver_por_nombre(t)
    if nombre:
        return ("cuentas", "ver", nombre)
    return None


# JC 30/11 (Asus, 2912): «qué permisos tiene José Pérez» dicho de otra forma («¿y qué permisos tiene José Pérez?»,
# «dime qué permisos tiene José Pérez en este equipo», «cuáles son los permisos de José Pérez») no encajaba en las
# formas fijas y lo pensaba la IA, que no ve las cuentas: contestaba a lo de antes y decía «el único usuario es José».
# Si pregunta por permisos y nombra una cuenta de verdad (por su nombre completo, su nombre de usuario o su primer
# nombre), es «ver» esa cuenta, sin IA. Cambiar permisos nunca sale de aquí (eso solo con las formas de arriba).
_PREGUNTA_PERMISOS = re.compile(r"\b(?:permisos?|nivel|que puede hacer|que (?:le )?deja(?:s)? hacer|puede instalar)\b")
_CAMBIA = re.compile(r"\b(?:dale|da|dar|darle|dele|quita\w*|pon|ponle|ponlo|ponla|deja|dejale|dejalo|dejala|permite\w*"
                     r"|cambia\w*|haz|hazle|convierte\w*|vuelve\w*|sea|pueda|quiero que|ya no)\b")


def _ver_por_nombre(t):
    if not _PREGUNTA_PERMISOS.search(t) or _CAMBIA.search(t) or len(t.split()) > 14:
        return None
    palabras = f" {t} "
    hallados = {}   # login → lo dicho que la nombra (lo más largo)
    for c in cuentas():
        nombre = _normal(c["nombre"])
        formas = {nombre, _normal(c["login"])} | ({nombre.split()[0]} if nombre.split() else set())
        for f in formas:
            if f and f not in _NO_NOMBRES and f" {f} " in palabras and len(f) > len(hallados.get(c["login"], "")):
                hallados[c["login"]] = f
    if not hallados:
        return None
    # la que encaja con más palabras («josé pérez» antes que «josé»); si varias encajan igual, `buscar` pregunta cuál
    return max(hallados.values(), key=len)


# ───────────────────────── programas solo para la persona (nivel «verificados») ─────────────────────────
FLATHUB_REPO = "https://dl.flathub.org/repo/flathub.flatpakrepo"
ESPERA_FLATPAK = 1800


def _flatpak(argv, correr=None, espera=ESPERA_FLATPAK):
    correr = correr or subprocess.run
    try:
        r = correr(["flatpak", *argv], capture_output=True, text=True, timeout=espera,
                   env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError):
        return None, ""
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def instalado_mio(app_id, correr=None):
    codigo, salida = _flatpak(["list", "--user", "--app", "--columns=application"], correr, 60)
    return codigo == 0 and app_id in salida.split()


def instalar_mio(app_id, correr=None):
    """flatpak --user de Flathub (y nada más): → True si quedó instalado."""
    import catalogo
    if not catalogo.es_flathub(app_id):
        return False
    codigo, _ = _flatpak(["remote-add", "--user", "--if-not-exists", "flathub", FLATHUB_REPO], correr, 120)
    if codigo != 0:
        return False
    codigo, _ = _flatpak(["install", "--user", "--noninteractive", "-y", "flathub", app_id], correr)
    return codigo == 0 and instalado_mio(app_id, correr)


def quitar_mio(app_id, correr=None):
    """Quita un programa que la persona puso para sí (flatpak --user). → "ok" · "no_mio" · "fallo"."""
    import catalogo
    if not catalogo.es_flathub(app_id) or not instalado_mio(app_id, correr):
        return "no_mio"
    codigo, _ = _flatpak(["uninstall", "--user", "--noninteractive", "-y", app_id], correr, 600)
    return "ok" if codigo == 0 and not instalado_mio(app_id, correr) else "fallo"
