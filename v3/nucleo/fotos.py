# SPDX-License-Identifier: GPL-3.0-or-later
"""fotos · lo de cada día con una foto (JC 16/11): achicarla para mandarla, agrandarla, girarla y pasarla a JPG o PNG.

Con Pillow (python3-pil, viene en la ISO); las del iPhone (.heic) con pillow_heif o, si no está, pasándolas antes a
PNG con heif-dec (libheif-examples, viene en la ISO). Nunca se pisa nada:
  reducir    una copia más pequeña al lado («foto (pequeña).jpg»), sin los datos de dentro (ni el GPS).
  girar      la misma foto girada; la de antes va a la papelera (se puede deshacer).
  convertir  una copia en .jpg, .png, .webp o .pdf al lado.
"""
import pathlib
import re
import shutil
import subprocess
import tempfile

import frenos
from frenos import dentro_de
import herramientas as h

LADO = 1600   # «achícala»: el lado largo, en píxeles (se ve bien en el celular y pesa poco)
FOTOS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic", ".heif"}
FORMATOS = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP", "pdf": "PDF"}


def _pil():
    """(Image, ImageOps) o None si el equipo no tiene Pillow. Las .heic, si está pillow_heif."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return None
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except Exception:
        pass
    return Image, ImageOps


SIN_PIL = h.Resultado("Este equipo no tiene la herramienta de fotos (python3-pil). Dime «instala python3-pil».",
                      ok=False, motivo="sin_fotos")


def _tamano(n):
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB".replace(".", ",")


def _abrir(trabajo, archivo):
    """(ruta, imagen ya derecha según la cámara, Image) o (None, Resultado)."""
    pil = _pil()
    if pil is None:
        return None, SIN_PIL
    Image, ImageOps = pil
    ruta = dentro_de(trabajo, archivo)
    if ruta is None:
        return None, h._fuera(archivo)
    if ruta.is_dir():
        return None, h._es_carpeta(archivo)
    if not ruta.is_file():
        return None, h._no_encuentro(trabajo, archivo, consejo="No he tocado ninguna foto.")
    fuente = ruta
    with tempfile.TemporaryDirectory(prefix="markai-heic-") as temporal:
        if ruta.suffix.lower() in (".heic", ".heif"):
            try:
                import pillow_heif  # noqa: F401
            except ImportError:
                fuente = _de_heic(ruta, pathlib.Path(temporal))
                if fuente is None:
                    return None, h.Resultado("Las fotos .heic (las del iPhone) no las sé abrir en este equipo todavía.",
                                             ok=False, motivo="sin_heic")
        try:
            imagen = Image.open(fuente)
            imagen.load()
            imagen = ImageOps.exif_transpose(imagen)
        except Exception:   # no es una foto, está dañada o es enorme (Pillow corta las «bombas» de píxeles)
            return None, h.Resultado(f"«{ruta.name}» no la puedo abrir como foto.", ok=False, motivo="no_es_foto")
    return (ruta, imagen, Image), None


def _de_heic(ruta, carpeta):
    """La .heic pasada a PNG con heif-dec (o heif-convert, su nombre de antes), sin shell. None si no se pudo."""
    programa = shutil.which("heif-dec") or shutil.which("heif-convert")
    if not programa:
        return None
    salida = carpeta / "foto.png"
    try:
        # rutas absolutas: nunca empiezan por «-» (no se confunden con una opción)
        r = subprocess.run([programa, str(ruta.resolve()), str(salida)], capture_output=True, timeout=120,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return salida if r.returncode == 0 and salida.is_file() else None


def _guardar(imagen, destino, formato, **extra):
    if formato in ("JPEG", "PDF") and imagen.mode not in ("RGB", "L"):
        fondo = imagen.convert("RGBA")
        from PIL import Image
        blanco = Image.new("RGB", fondo.size, (255, 255, 255))
        blanco.paste(fondo, mask=fondo.getchannel("A"))
        imagen = blanco
    opciones = {"JPEG": {"quality": 85, "optimize": True}, "PNG": {"optimize": True}, "WEBP": {"quality": 85}}
    base = {k: v for k, v in opciones.get(formato, {}).items() if not ("qtables" in extra and k == "quality")}
    imagen.save(destino, formato, **{**base, **extra})


def _como_estaba(ruta, formato, Image):
    """Para reescribir la misma foto (girarla): su exif (fecha, cámara; la orientación ya va aplicada) y su calidad
    (las tablas del JPEG de origen). Revisión 16/11: girar la guardaba sin exif y a calidad 85."""
    extra = {}
    try:
        with Image.open(ruta) as original:
            exif = original.getexif()
            if exif:
                exif.pop(0x0112, None)   # la orientación: la foto ya sale derecha
                extra["exif"] = exif.tobytes()
            if formato == "JPEG" and getattr(original, "quantization", None):
                extra["qtables"] = original.quantization   # la misma calidad que tenía
                try:
                    from PIL import JpegImagePlugin
                    muestreo = JpegImagePlugin.get_sampling(original)
                    if muestreo is not None and muestreo >= 0:
                        extra["subsampling"] = muestreo
                except Exception:
                    pass
    except Exception:   # sin exif o un formato raro: se guarda como siempre
        pass
    if formato in ("JPEG", "WEBP") and "qtables" not in extra:
        extra["quality"] = 95
    return extra


def _formato_de(ruta):
    return {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}.get(ruta.suffix.lower())


def reducir(trabajo, archivo, texto=""):
    trabajo = pathlib.Path(trabajo)
    abierto, fallo = _abrir(trabajo, archivo)
    if fallo:
        return fallo
    ruta, imagen, Image = abierto
    lado = _lado(texto, imagen.size, LADO)
    if max(imagen.size) <= lado and ruta.stat().st_size < 1024 * 1024:
        return h.Resultado(f"«{ruta.name}» ya es pequeña ({imagen.size[0]}×{imagen.size[1]}, "
                           f"{_tamano(ruta.stat().st_size)}).", datos={"archivo": h._relativa(trabajo.resolve(), ruta)})
    copia = imagen.copy()
    copia.thumbnail((lado, lado), Image.LANCZOS)
    formato = "PNG" if _formato_de(ruta) == "PNG" and copia.mode in ("RGBA", "LA", "P") else "JPEG"
    import comprimidos
    destino = comprimidos.libre(ruta.parent, f"{ruta.stem} (pequeña)", ".png" if formato == "PNG" else ".jpg")
    _guardar(copia, destino, formato)   # sin exif: ni la ubicación ni el modelo del celular
    h.PASOS.append({"tipo": "nuevo", "ruta": str(destino)})
    frenos.archivo_creado(destino)
    dicho = h._relativa(trabajo.resolve(), destino)
    return h.Resultado(f"Listo: {dicho}, de {_tamano(ruta.stat().st_size)} a {_tamano(destino.stat().st_size)} "
                       f"({copia.size[0]}×{copia.size[1]}). La original sigue igual.",
                       datos={"archivo": dicho, "ruta": str(destino)})


def _lado(texto, tamano, defecto, minimo=50):
    """El lado largo que pidió: «de 1200», «la mitad», «al 25 %» / «un 50 %». Revisión pre-ISO 17/11: «que pese menos
    de 500 KB» la dejaba de 500 píxeles y «la foto de 2024», de 2024: un número con KB, MB, %, años o que es un año no
    son píxeles."""
    t = " ".join(h._plano(texto or "").split())
    largo = max(tamano)
    if re.search(r"\bla mitad\b|\bmitad\b", t):
        return max(minimo, largo // 2) if minimo <= largo // 2 else defecto
    if re.search(r"\bel doble\b", t):
        return largo * 2
    m = re.search(r"(\d{1,3})\s*(?:%|por ?ciento)", t)
    if m and 1 <= int(m.group(1)) <= 400:
        lado = round(largo * int(m.group(1)) / 100)
        return lado if minimo <= lado <= 8000 else defecto
    for m in re.finditer(r"(?<![\d.,])(\d{3,4})(?![\d.,])(?!\s*(?:kb|mb|gb|k\b|megas?|kilos?|%|por ?ciento|anos?|dias?))", t):
        n = int(m.group(1))
        if re.fullmatch(r"(?:19|20)\d\d", m.group(1)) and not re.search(r"pixel|px|ancho|alto|lado", t):
            continue   # «la foto de 2024»: un año
        if minimo <= n <= 8000 and n >= 200:
            return n
    return defecto


GRANDE_MAX = 4000   # «hazla más grande»: como mucho este lado largo (más ya no se ve mejor y pesa mucho)


def agrandar(trabajo, archivo, texto=""):
    """Una copia más grande al lado («foto (grande).jpg»): el doble, o el lado que dijo. Se dice la verdad: agrandar
    no inventa detalle (se verá algo más suave)."""
    trabajo = pathlib.Path(trabajo)
    abierto, fallo = _abrir(trabajo, archivo)
    if fallo:
        return fallo
    ruta, imagen, Image = abierto
    lado = _lado(texto, imagen.size, max(imagen.size) * 2, minimo=max(imagen.size) + 1)
    lado = min(lado, GRANDE_MAX)
    if max(imagen.size) >= lado:
        return h.Resultado(f"«{ruta.name}» ya es grande ({imagen.size[0]}×{imagen.size[1]}); más grande no se vería "
                           "mejor.", ok=False, motivo="ya_estaba", datos={"archivo": h._relativa(trabajo.resolve(), ruta)})
    escala = lado / max(imagen.size)
    copia = imagen.resize((round(imagen.size[0] * escala), round(imagen.size[1] * escala)), Image.LANCZOS)
    formato = "PNG" if _formato_de(ruta) == "PNG" else "JPEG"
    import comprimidos
    destino = comprimidos.libre(ruta.parent, f"{ruta.stem} (grande)", ".png" if formato == "PNG" else ".jpg")
    _guardar(copia, destino, formato)   # sin exif, como al achicarla
    h.PASOS.append({"tipo": "nuevo", "ruta": str(destino)})
    frenos.archivo_creado(destino)
    dicho = h._relativa(trabajo.resolve(), destino)
    return h.Resultado(f"Listo: {dicho} ({copia.size[0]}×{copia.size[1]}). Es más grande, pero no gana detalle: se "
                       "verá algo más suave. La original sigue igual.", datos={"archivo": dicho, "ruta": str(destino)})


def _grados(dicho):
    """«90», «derecha» → 90 (como las agujas del reloj); «izquierda», «-90» → -90; «180», «al revés» → 180."""
    t = h._simple(dicho or "")
    if re.search(r"180|reves|vuelta|patas", t):
        return 180
    if re.search(r"izq|-90|270|contrario|antihorario", t):
        return -90
    return 90


def girar(trabajo, archivo, grados=""):
    trabajo = pathlib.Path(trabajo)
    abierto, fallo = _abrir(trabajo, archivo)
    if fallo:
        return fallo
    ruta, imagen, Image = abierto
    g = _grados(grados)
    girada = imagen.rotate(-g, expand=True)   # Pillow gira al revés de las agujas del reloj
    formato = _formato_de(ruta)
    sentido = {90: "a la derecha", -90: "a la izquierda", 180: "media vuelta"}[g]
    if formato is None:   # .heic, .bmp…: no se reescriben; sale una copia en .jpg
        import comprimidos
        destino = comprimidos.libre(ruta.parent, ruta.stem, ".jpg")
        _guardar(girada, destino, "JPEG")
        h.PASOS.append({"tipo": "nuevo", "ruta": str(destino)})
        frenos.archivo_creado(destino)
        dicho = h._relativa(trabajo.resolve(), destino)
        return h.Resultado(f"Girada {sentido}: la guardé como {dicho}.", datos={"archivo": dicho, "ruta": str(destino)})
    extra = _como_estaba(ruta, formato, Image)
    h._guardar_copia(trabajo, ruta)   # la de antes, a la papelera: «deshaz» la devuelve
    _guardar(girada, ruta, formato, **extra)
    dicho = h._relativa(trabajo.resolve(), ruta)
    return h.Resultado(f"Girada {sentido}: {dicho}. Si no quedó bien, dime «deshaz».",
                       datos={"archivo": dicho, "ruta": str(ruta)})


def convertir(trabajo, archivo, formato):
    trabajo = pathlib.Path(trabajo)
    formato = str(formato).lower().lstrip(".")
    formato = "jpg" if formato == "jpeg" else formato
    if formato not in FORMATOS:
        return h.Resultado("Las fotos las paso a JPG, PNG, WEBP o PDF. ¿A cuál?", ok=False, motivo="falta_dato")
    abierto, fallo = _abrir(trabajo, archivo)
    if fallo:
        return fallo
    ruta, imagen, Image = abierto
    if ruta.suffix.lower() in (f".{formato}", ".jpeg" if formato == "jpg" else "-"):
        return h.Resultado(f"«{ruta.name}» ya es .{formato}.", ok=False, motivo="ya_estaba")
    import comprimidos
    destino = comprimidos.libre(ruta.parent, ruta.stem, f".{formato}")
    _guardar(imagen, destino, FORMATOS[formato])
    h.PASOS.append({"tipo": "nuevo", "ruta": str(destino)})
    frenos.archivo_creado(destino)
    dicho = h._relativa(trabajo.resolve(), destino)
    return h.Resultado(f"Listo: {dicho} (la original sigue igual).", datos={"archivo": dicho, "ruta": str(destino)})
