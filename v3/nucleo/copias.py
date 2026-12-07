# SPDX-License-Identifier: GPL-3.0-or-later
"""copias · la copia de seguridad de las cosas de la persona en su memoria USB o disco externo (JC 24/11).

«Haz una copia de mis cosas en la memoria USB»:
  - Copia Documentos, Imágenes y Escritorio (y Descargas si lo dice: «con las descargas») y los datos de Markai (su
    lista, sus gastos, su ficha y sus notas) a «Copias de Markai/<su usuario>» en la memoria elegida.
  - Con rsync (el de siempre en Linux): solo copia lo nuevo o lo cambiado. Nunca borra nada en la memoria: lo que
    cambió desde la copia anterior no se pisa, se guarda antes en «Versiones anteriores/<fecha>».
  - Sin root: la memoria la monta udisks a nombre de la persona. Sin enlaces ni archivos ocultos (configuración, claves).
  - Cuenta cómo va (el % de rsync) y al final un resumen corto.
«Recupera de la copia la carpeta Facturas»: la trae a su sitio. Si allí ya hay algo, eso va antes a la papelera (y por
eso se pregunta «¿lo hago?», frenos). Nunca trae lanzadores de programas ni deja nada con permiso de ejecutar.
Formatear no existe. Un aviso suave una vez por semana si hay una memoria de copias conectada (v3/sistema/copias).
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import time

import frenos
import herramientas
import rutas
from herramientas import Resultado

DESTINO = "Copias de Markai"
VERSIONES = "Versiones anteriores"
DATOS_MARKAI = "Datos de Markai"
CARPETAS = ("DOCUMENTS", "PICTURES", "DESKTOP")          # siempre
CON_DESCARGAS = ("DOWNLOAD",)                              # si lo pide
DATOS = ("secretaria.json", "perfil.json", "memoria.json")   # lista y gastos, ficha, notas (nunca llaves.json)
CADA = 7 * 24 * 3600            # el aviso: una vez por semana como mucho
VALE_OFRECIDA = 5 * 60          # «sí» al aviso: solo en los 5 minutos siguientes
MAX_ARCHIVOS_MIRAR = 300_000
ESTADO = pathlib.Path(os.environ.get("XDG_STATE_HOME", pathlib.Path.home() / ".local" / "state")) / "markai" / \
    "copias.json"
PROGRESO = re.compile(rb"\s(\d{1,3})%\s")


def _usuario():
    return os.environ.get("USER") or pathlib.Path.home().name or "persona"


# ───────────────────────── estado (la última copia y el último aviso) ─────────────────────────
def estado():
    try:
        d = json.loads(ESTADO.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _apuntar(**cambios):
    d = {**estado(), **cambios}
    try:
        ESTADO.parent.mkdir(parents=True, exist_ok=True)
        ESTADO.write_text(json.dumps(d, ensure_ascii=False))
    except OSError:
        pass


def hace_dias(momento, ahora=None):
    return int(((ahora or time.time()) - float(momento or 0)) // 86400)


# ───────────────────────── la memoria ─────────────────────────
def carpeta_copias(memoria):
    return pathlib.Path(memoria) / DESTINO / _usuario()


def con_copias():
    """Las memorias conectadas que ya tienen copias de esta persona."""
    return [m for m in frenos.memorias() if carpeta_copias(m).is_dir()]


def _elegir(nombre=""):
    """(memoria, None) o (None, Resultado) con lo que falta: ninguna, cuál de varias (lista para tocar)."""
    hay = frenos.memorias()
    if nombre:
        n = rutas.normal(str(nombre))
        dichas = [m for m in hay if rutas.normal(m.name) == n or n in rutas.normal(m.name)]
        if dichas:
            hay = dichas
    if not hay:
        return None, Resultado("No veo ninguna memoria USB ni disco externo conectado. Conéctalo, espera a que aparezca y "
                               "pídemelo otra vez.", ok=False, motivo="sin_memoria")
    if len(hay) > 1:
        ya = [m for m in hay if carpeta_copias(m).is_dir()]
        if len(ya) == 1:
            return ya[0], None   # la de siempre
        return None, Resultado("Tienes varias memorias conectadas. ¿En cuál hago la copia?", motivo="varias", datos={
            "opciones": [{"texto": m.name, "herramienta": "respaldo", "accion": "copia", "args": {"nombre": m.name}}
                         for m in hay]})
    return hay[0], None


def _fuentes(trabajo, descargas=False):
    """[(nombre de la carpeta en la casa)] de lo que se copia (las que existen)."""
    casa = pathlib.Path(trabajo).resolve()
    salida = []
    for clave in CARPETAS + (CON_DESCARGAS if descargas else ()):
        rel = herramientas._carpeta_xdg(casa, clave)
        if rel and (casa / rel).is_dir():
            salida.append(rel)
    return salida


def _visibles(raiz):
    """Los archivos normales de una carpeta, sin ocultos ni enlaces (lo mismo que copia rsync)."""
    n = 0
    for base, carpetas, archivos in os.walk(raiz, followlinks=False):
        carpetas[:] = [c for c in carpetas if not c.startswith(".")]
        for a in archivos:
            if a.startswith("."):
                continue
            ruta = os.path.join(base, a)
            n += 1
            if n > MAX_ARCHIVOS_MIRAR:
                return
            yield ruta


def falta_espacio(casa, fuentes, destino):
    """Cuántos bytes harían falta de más (0 si cabe): lo nuevo o cambiado más lo que se guarda como versión anterior."""
    hace_falta = 0
    for rel in fuentes:
        for ruta in _visibles(casa / rel):
            try:
                st = os.lstat(ruta)
            except OSError:
                continue
            if not os.path.isfile(ruta) or os.path.islink(ruta):
                continue
            ya = destino / os.path.relpath(ruta, casa)
            try:
                d = ya.stat()
                if d.st_size == st.st_size and abs(d.st_mtime - st.st_mtime) <= 2:
                    continue
                hace_falta += d.st_size   # la versión de antes se guarda aparte
            except OSError:
                pass
            hace_falta += st.st_size
    libre = shutil.disk_usage(destino if destino.exists() else destino.parent.parent).free
    margen = 50_000_000
    return max(0, hace_falta + margen - libre)


def _bonito(n):
    return f"{n / 1e9:.1f} GB".replace(".", ",") if n >= 1e9 else f"{max(1, round(n / 1e6))} MB"


# ───────────────────────── copiar ─────────────────────────
def orden_rsync(casa, fuentes, destino, fecha):
    return ["rsync", "-rt", "--relative", "--no-perms", "--no-owner", "--no-group", "--modify-window=2",
            "--exclude=.*", "--exclude=*.part", "--exclude=*.crdownload", "--backup",
            f"--backup-dir={VERSIONES}/{fecha}", "--info=progress2", "--no-inc-recursive",
            *[f"{casa}/./{rel}" for rel in fuentes], f"{destino}/"]


def _correr_rsync(orden, al_paso=None):
    """(código, errores). Va contando el % (cada 5 %)."""
    with tempfile.TemporaryFile() as err:
        try:
            p = subprocess.Popen(orden, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err,
                                 env={**os.environ, "LC_ALL": "C.UTF-8"})
        except OSError:
            return None, ""
        with p:
            ultimo, resto = -5, b""
            while True:
                trozo = p.stdout.read1(4096)
                if not trozo:
                    break
                resto += trozo
                partes = re.split(rb"[\r\n]", resto)
                resto = partes.pop()
                for linea in partes:
                    m = PROGRESO.search(b" " + linea + b" ")
                    if m and al_paso:
                        por = min(100, int(m.group(1)))
                        if por >= ultimo + 5:
                            ultimo = por
                            al_paso(f"Copiando tus cosas… {por} %", por / 100)
            codigo = p.wait()
        err.seek(0)
        return codigo, err.read().decode(errors="replace")[-20000:]


def _copiar_datos(destino, fecha):
    """Los datos de Markai (pocos y pequeños), con su versión anterior guardada si cambiaron."""
    hechos = 0
    for nombre in DATOS:
        for base in {frenos.DATOS, pathlib.Path(os.environ.get("XDG_DATA_HOME", pathlib.Path.home() / ".local/share"))
                     / "markai"}:
            o = base / nombre
            if not o.is_file() or o.is_symlink():
                continue
            d = destino / DATOS_MARKAI / nombre
            try:
                d.parent.mkdir(parents=True, exist_ok=True)
                if d.exists():
                    if d.read_bytes() == o.read_bytes():
                        hechos += 1
                        break
                    vieja = destino / VERSIONES / fecha / DATOS_MARKAI / nombre
                    vieja.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(d, vieja)
                shutil.copy2(o, d)
                hechos += 1
            except OSError:
                pass
            break
    return hechos


def sin_enlaces(base, ruta):
    """¿`ruta` cuelga de `base` sin ningún enlace simbólico en ningún tramo (desde base, sin contarla) y su ruta real
    sigue dentro de la real de `base`? Revisión 24/11: una memoria con «Copias de Markai» o una carpeta intermedia que
    fuera un enlace hacía copiar fuera de la memoria o traer a casa lo de otro sitio."""
    base, ruta = pathlib.Path(base), pathlib.Path(ruta)
    try:
        partes = ruta.relative_to(base).parts
    except ValueError:
        return False
    if ".." in partes:
        return False
    actual = base
    for parte in partes:
        actual = actual / parte
        if actual.is_symlink():
            return False
    try:
        real_base, real = base.resolve(), ruta.resolve()
    except (OSError, RuntimeError):
        return False
    return real == real_base or real_base in real.parents


def copiar(trabajo, nombre="", descargas=False, al_paso=None, ahora=None):
    memoria, falta = _elegir(nombre)
    if falta:
        return falta
    casa = pathlib.Path(trabajo).resolve()
    fuentes = _fuentes(casa, descargas)
    destino = carpeta_copias(memoria)
    if shutil.which("rsync") is None:
        return Resultado("Me falta el programa de copias (rsync). Llega con la próxima actualización de Markai.",
                         ok=False, motivo="sin_rsync")
    raro = Resultado(f"En tu memoria {memoria.name}, la carpeta «{DESTINO}» no es una carpeta normal (es un enlace a "
                     "otro sitio). Por seguridad no copio ahí.", ok=False, motivo="enlace")
    if not sin_enlaces(memoria, destino):
        return raro
    try:
        destino.mkdir(parents=True, exist_ok=True)
        if not sin_enlaces(memoria, destino):   # y otra vez, ya creada
            return raro
    except OSError:
        return Resultado(f"No puedo escribir en tu memoria {memoria.name}. ¿Está protegida contra escritura?",
                         ok=False, motivo="no_escribe")
    if al_paso:
        al_paso("Mirando qué hay que copiar…", -1.0)
    sobra = falta_espacio(casa, fuentes, destino)
    if sobra:
        return Resultado(f"No cabe: a tu memoria {memoria.name} le faltan unos {_bonito(sobra)}. Libera espacio en ella "
                         "o usa otra más grande.", ok=False, motivo="sin_espacio")
    fecha = time.strftime("%Y-%m-%d %H.%M", time.localtime(ahora))
    codigo, errores = (0, "") if not fuentes else _correr_rsync(orden_rsync(casa, fuentes, destino, fecha), al_paso)
    if codigo is None:
        return Resultado("No pude empezar la copia.", ok=False, motivo="fallo")
    if codigo not in (0, 23, 24):
        if not memoria.exists() or not frenos.memoria_de(memoria.resolve()):
            return Resultado(f"Se desconectó la memoria {memoria.name} a mitad de la copia. Conéctala y pídemelo otra "
                             "vez: seguiré donde iba.", ok=False, motivo="desconectada")
        if "No space left" in errores:
            return Resultado(f"Tu memoria {memoria.name} se llenó a mitad de la copia. Lo copiado queda; libera espacio "
                             "y pídemelo otra vez.", ok=False, motivo="sin_espacio")
        return Resultado("La copia no terminó bien. Lo copiado queda en la memoria; pídemelo otra vez.", ok=False,
                         motivo="fallo")
    datos = _copiar_datos(destino, fecha)
    _apuntar(ultima=ahora or time.time(), memoria=memoria.name)
    nombres = [pathlib.PurePath(f).name for f in fuentes] + (["tus datos de Markai"] if datos else [])
    que = ", ".join(nombres[:-1]) + " y " + nombres[-1] if len(nombres) > 1 else (nombres[0] if nombres else "nada")
    texto = f"Listo: copia hecha en tu memoria {memoria.name} ({que}), en la carpeta «{DESTINO}»."
    malos = len(re.findall(r"failed|error", errores, re.I)) if codigo == 23 else 0
    if malos:
        texto += (f" {malos} archivo{'s' if malos != 1 else ''} no se {'pudieron' if malos != 1 else 'pudo'} copiar "
                  "(nombres con signos que la memoria no acepta o archivos muy grandes para ella).")
    if (destino / VERSIONES / fecha).exists():
        texto += f" Lo que había cambiado quedó guardado en «{VERSIONES}»."
    texto += " La próxima vez solo copiaré lo nuevo."
    return Resultado(texto, datos={"memoria": memoria.name})


def ver(ahora=None):
    e = estado()
    if not e.get("ultima"):
        return Resultado("Todavía no he hecho ninguna copia de tus cosas. Conecta una memoria y dime «haz una copia de "
                         "mis cosas».")
    dias = hace_dias(e["ultima"], ahora)
    cuando = "hoy" if dias == 0 else "ayer" if dias == 1 else f"hace {dias} días"
    return Resultado(f"Tu última copia fue {cuando}, en la memoria {e.get('memoria', '')}.")


# ───────────────────────── recuperar ─────────────────────────
def _relativa(trabajo, archivo):
    casa = pathlib.Path(trabajo).resolve()
    real = frenos.dentro_de(casa, archivo) if archivo else None
    if real is None or real == casa:
        return None
    rel = real.relative_to(casa)
    return None if any(p.startswith(".") for p in rel.parts) else rel


def pisaria(trabajo, archivo):
    """¿Recuperar esto pondría algo encima de lo que ya hay? (los frenos preguntan entonces)."""
    rel = _relativa(trabajo, archivo)
    if rel is None:
        return False
    ruta = pathlib.Path(trabajo).resolve() / rel
    return ruta.exists() or ruta.is_symlink()


def _buscar_en_copia(raiz, nombre, tope=5):
    n = rutas.normal(nombre)
    halladas = []
    for base, carpetas, archivos in os.walk(raiz, followlinks=False):
        carpetas[:] = [c for c in carpetas if not c.startswith(".") and not (pathlib.Path(base) == raiz and
                                                                              c in (VERSIONES, DATOS_MARKAI))]
        for x in carpetas + archivos:
            if rutas.normal(x) == n or rutas.normal(pathlib.PurePath(x).stem) == n:
                halladas.append(pathlib.Path(base) / x)
                if len(halladas) > tope:
                    return halladas
    return halladas


def _sin_lanzadores(carpeta, nombres):
    return [n for n in nombres if pathlib.PurePath(n).suffix.lower() in frenos.LANZADORES or n.startswith(".")
            or os.path.islink(os.path.join(carpeta, n))]


def restaurar(trabajo, archivo, nombre=""):
    casa = pathlib.Path(trabajo).resolve()
    rel = _relativa(casa, archivo)
    if rel is None:
        return Resultado("¿Qué archivo o carpeta recupero de la copia? Dime su nombre.", ok=False, motivo="falta_dato")
    memorias = [m for m in con_copias() if not nombre or rutas.normal(str(nombre)) in rutas.normal(m.name)]
    if not memorias:
        return Resultado("No veo conectada ninguna memoria con copias de Markai. Conéctala y pídemelo otra vez.",
                         ok=False, motivo="sin_memoria")
    raiz = carpeta_copias(memorias[0])
    origen = raiz / rel
    if not (origen.exists() and not origen.is_symlink()):
        halladas = _buscar_en_copia(raiz, rel.name)
        if not halladas:
            return Resultado(f"«{rel.name}» no está en la copia de tu memoria {memorias[0].name}.", ok=False,
                             motivo="no_esta")
        if len(halladas) > 1:
            lista = "; ".join(str(h.relative_to(raiz)) for h in halladas[:5])
            return Resultado(f"En la copia hay varias cosas que se llaman así: {lista}. ¿Cuál recupero?", ok=False,
                             motivo="varias")
        nueva = halladas[0].relative_to(raiz)
        if nueva != rel and (casa / nueva).exists():
            # la de verdad es otra ruta y ahí ya hay algo: que lo vea y diga «sí» (frenos)
            return Resultado(f"La encontré en la copia como «{nueva}».", datos={"confirmar": {
                "herramienta": "respaldo", "accion": "restaurar", "args": {"archivo": str(nueva)},
                "texto": "recupera de la copia"}})
        rel, origen = nueva, halladas[0]
    if origen.is_file() and origen.suffix.lower() in frenos.LANZADORES:
        return Resultado("Eso es un lanzador de programas: no lo traigo de la memoria (desde ahí podría ejecutar "
                         "cualquier cosa).", ok=False, motivo="lanzador")
    destino = casa / rel
    # Revisión 24/11: ni en la memoria ni en casa vale un enlace en ningún tramo (llevaría fuera de la copia o de casa)
    if not sin_enlaces(memorias[0], origen) or not sin_enlaces(casa, destino.parent):
        return Resultado("Eso pasa por un enlace a otro sitio (en la memoria o en tus carpetas). Por seguridad no lo "
                         "traigo.", ok=False, motivo="enlace")
    a_la_papelera = None
    try:
        if destino.exists() or destino.is_symlink():
            a_la_papelera = herramientas._a_papelera(casa, destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        if not sin_enlaces(casa, destino.parent):
            raise OSError("enlace en el camino")
        if origen.is_dir():
            shutil.copytree(origen, destino, symlinks=False, ignore=_sin_lanzadores)
        else:
            herramientas._copiar_archivo(origen, destino)
        herramientas._sin_ejecutar(destino)
    except OSError:
        return Resultado("No pude traerlo de la copia. Lo de antes sigue en su sitio o en la papelera.", ok=False,
                         motivo="fallo")
    texto = f"Listo: recuperé «{rel}» de la copia de tu memoria {memorias[0].name}."
    if a_la_papelera:
        texto += " Lo que tenías antes está en la papelera."
    return Resultado(texto, datos={"archivo": str(rel)})


# ───────────────────────── el aviso semanal ─────────────────────────
def toca_avisar(ahora=None):
    """(memoria, días desde la última copia) si toca el aviso suave; si no, None."""
    ahora = ahora or time.time()
    e = estado()
    if ahora - float(e.get("ofrecida") or 0) < CADA or ahora - float(e.get("ultima") or 0) < CADA:
        return None
    hay = con_copias()
    if not hay:
        return None
    return hay[0], (hace_dias(e["ultima"], ahora) if e.get("ultima") else None)


def texto_aviso(memoria, dias):
    cuando = f"tu última copia fue hace {dias} días" if dias else "hace tiempo que no hago una copia"
    return f"Tu memoria {pathlib.Path(memoria).name} está conectada y {cuando}. ¿Hago la copia? Di «sí» y la empiezo."


def aviso_de(memoria, ahora=None):
    """El texto del aviso para esta memoria (con los días desde la última copia)."""
    e = estado()
    return texto_aviso(memoria, hace_dias(e["ultima"], ahora) if e.get("ultima") else None)


def ofrecida(ahora=None):
    _apuntar(ofrecida=ahora or time.time())


# ───────────────────────── frases (camino rápido, sin IA) ─────────────────────────
_MIS = r"(?:mis cosas|mis archivos|todo|todas mis cosas|lo mio|mis documentos(?: y (?:mis )?fotos)?|mi computador|el computador|mi equipo|el equipo)"
_MEM = r"(?:memoria(?: usb| externa)?|usb|pendrive|llave(?: usb)?|disco(?: duro)? externo)"
_EN = rf"(?: (?:en|a) (?:la |mi |el |una |un )?{_MEM}(?: [\w-]{{2,30}})?)?"
NOMBRE_MEM = re.compile(rf"{_MEM} (?P<n>[\w-]{{2,30}})(?: (?:con|incluyendo|y) (?:las |mis )?descargas)?$")
_DESC = r"(?: (?:con|incluyendo|y) (?:las |mis )?descargas)?"
COPIA = re.compile(
    r"(?:haz|hazme|haga|hacer|crea|creame|saca|sacame|guarda|guardame|quiero)(?: una| la| mi)? (?:copia(?: de seguridad)?|respaldo|backup)"
    rf"(?: de {_MIS})?{_DESC}{_EN}{_DESC}"
    rf"|(?:respalda|respaldame|copia|copiame|guarda) {_MIS}{_DESC}{_EN}{_DESC}"
    rf"|copia de seguridad{_EN}")
VER = re.compile(r"(?:cuando|que dia) (?:fue|hice|hiciste|se hizo) (?:mi |la )?(?:ultima )?(?:copia|respaldo)(?: de seguridad)?"
                 r"|(?:tengo|hay) (?:alguna )?copia(?: de seguridad)?(?: hecha)?")
RESTAURA = re.compile(r"(?:recupera|recuperame|restaura|restaurame|trae|traeme|saca|sacame|devuelveme|devuelve)"
                      r"(?: de (?:la|mi) (?:copia|respaldo)(?: de seguridad)?)? (?P<a>.+?)"
                      r"(?: de (?:la|mi) (?:copia|respaldo)(?: de seguridad)?(?: de la memoria)?)?")
_DE_COPIA = re.compile(r"\b(?:copia|respaldo|backup)\b")
_DICHA = {"documentos": "DOCUMENTS", "fotos": "PICTURES", "imagenes": "PICTURES", "escritorio": "DESKTOP",
          "descargas": "DOWNLOAD"}


def _limpiar_nombre(a):
    a = re.sub(r"^(?:mi |mis |la |el |los |las |tu )?(?:carpeta |archivo |documento )?(?:de |del )?", "", a).strip()
    return a


def entender(t, ahora=None):
    """La frase ya normalizada (rutas.normal) → lo que hace el camino rápido, o None.
    El «sí» al aviso semanal ya no pasa por aquí (revisión 24/11): el aviso es una pregunta del núcleo con su tarjeta
    y solo el «sí» a ESA tarjeta vale (ok, listo o un «sí» que contestaba otra cosa lanzaban la copia)."""
    if VER.fullmatch(t):
        return ("hacer", "respaldo", "copia", {"que": "ver"})
    m = COPIA.fullmatch(t)
    if m:
        args = {}
        if "descargas" in t:
            args["que"] = "con_descargas"
        n = NOMBRE_MEM.search(t)
        if n and n.group("n") not in ("usb", "externa", "externo", "con", "y"):
            args["nombre"] = n.group("n")
        return ("hacer", "respaldo", "copia", args)
    m = RESTAURA.fullmatch(t)
    if m and _DE_COPIA.search(t):
        a = _limpiar_nombre(m.group("a"))
        if not a or _DE_COPIA.fullmatch(a):
            return None
        clave = _DICHA.get(a)
        if clave:
            a = herramientas.CARPETAS[clave][0]
        return ("hacer", "respaldo", "restaurar", {"archivo": a})
    return None


# ───────────────────────── frenos ─────────────────────────
_PIDE_COPIA = re.compile(r"copia|respald|backup")
_PIDE_RESTAURAR = re.compile(r"recuper|restaur|trae|devuelv|saca")


def freno(herramienta, args, tarea, trabajo, leyo_de_fuera):
    t = frenos._normal(tarea)
    if herramienta == "copia_seguridad":
        if leyo_de_fuera and not _PIDE_COPIA.search(t):
            return frenos.BLOQUEADO, "quiere copiar tus cosas a una memoria, que tú no pediste, después de leer contenido de fuera"
        return frenos.LIBRE, ""   # copiar es cotidiano: no borra nada, ni en el equipo ni en la memoria
    if herramienta == "restaurar_copia":
        if leyo_de_fuera and not _PIDE_RESTAURAR.search(t):
            return frenos.BLOQUEADO, "quiere traer algo de la copia, que tú no pediste, después de leer contenido de fuera"
        if pisaria(trabajo, args.get("archivo", "")):
            return frenos.CON_VOZ, (f"lo que tienes ahora en «{args.get('archivo', '')}» va a la papelera y pongo el de "
                                    "la copia")
        if leyo_de_fuera:
            return frenos.CON_VOZ, "trae algo de la copia después de leer contenido de fuera"
        return frenos.LIBRE, ""
    return None


# ───────────────────────── el núcleo ─────────────────────────
def con_paso(brazo):
    """Una función para contar el % desde otro hilo (la que usa el brazo para la tarjeta de progreso)."""
    import asyncio
    al_paso = getattr(brazo, "al_paso", None)
    if not al_paso:
        return None
    bucle = asyncio.get_running_loop()
    return lambda texto, fraccion=-1.0: bucle.call_soon_threadsafe(al_paso, texto, fraccion)


async def ejecutar(accion, args, brazo, trabajo):
    import asyncio
    if accion == "copia":
        if str(args.get("que", "")).lower() in ("ver", "estado", "cuando"):
            return ver()
        descargas = "descarga" in str(args.get("que", "")).lower()
        return await asyncio.to_thread(copiar, pathlib.Path(trabajo), str(args.get("nombre", "") or ""), descargas,
                                       con_paso(brazo))
    return await asyncio.to_thread(restaurar, pathlib.Path(trabajo), str(args.get("archivo", "") or ""),
                                   str(args.get("nombre", "") or ""))

