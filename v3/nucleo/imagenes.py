# SPDX-License-Identifier: GPL-3.0-or-later
"""imagenes · «busca y descarga una imagen de Michael Jordan» (JC 19/11: antes traía información, no la imagen).

Busca en dos sitios de imágenes libres, sin cuenta ni llave: Wikimedia Commons (la de Wikipedia) y, si no hay nada,
Openverse (el buscador de imágenes con licencia Creative Commons de WordPress). Elige la mejor, la guarda en Imágenes
y dice de dónde es y con qué licencia (para usarla en un trabajo hay que nombrar al autor).

Lo que llega de fuera se trata como tal:
  - solo por https, con tope de tamaño (15 MB) y de tiempo;
  - la de Commons se comprueba con la huella que da la propia Commons (sha1) cuando se baja la original;
  - se abre con Pillow antes de guardarla: solo JPEG, PNG o WEBP de verdad (no un programa con nombre de foto);
  - el nombre del archivo lo pone Markai con las palabras de la persona, nunca el de la web;
  - el autor y la licencia vienen de fuera: sin marcas, cortos, y el resultado va marcado como «de fuera».
Nada se ejecuta y nada pide permiso: bajar una imagen a su carpeta no cambia nada de lo suyo.
"""
import hashlib
import html
import io
import json
import pathlib
import re
import urllib.error
import urllib.parse
import urllib.request

import frenos
import herramientas as h

AGENTE = "MarkaiOS/1.0 (sistema operativo libre de Markai Studio; imagenes)"   # Wikimedia pide un nombre claro
COMMONS = "https://commons.wikimedia.org/w/api.php"
OPENVERSE = "https://api.openverse.org/v1/images/"
TOPE = 15 * 1024 * 1024
LADO = 1600           # se baja a este lado como mucho (más no hace falta en pantalla y pesa menos)
MINIMO = 300          # más pequeñas no sirven para nada
FORMATOS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
MIMES = {"image/jpeg", "image/png", "image/webp"}


def _pedir(url, espera=12, tope=2_000_000):
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "application/json"})
    with urllib.request.urlopen(pedido, timeout=espera) as r:
        return r.read(tope)


def _limpio(texto, largo=60):
    """Texto de fuera (autor, licencia) → corto, sin etiquetas ni marcas ni saltos."""
    t = html.unescape(re.sub(r"<[^>]+>", " ", str(texto or "")))
    t = re.sub(r"\s+", " ", re.sub(r"[<>«»\[\]{}]", " ", t)).strip()
    return t[:largo].rstrip() + ("…" if len(t) > largo else "")


def de_commons(que, cuantas=10):
    """[{url, sha1, ancho, alto, licencia, autor, fuente}] en el orden de Commons (la mejor primero)."""
    q = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": "6",
         "gsrsearch": f"{que} filetype:bitmap", "gsrlimit": str(cuantas), "prop": "imageinfo",
         "iiprop": "url|mime|size|sha1|extmetadata", "iiurlwidth": str(LADO),
         "iiextmetadatafilter": "LicenseShortName|Artist"}
    datos = json.loads(_pedir(COMMONS + "?" + urllib.parse.urlencode(q)))
    paginas = sorted((datos.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    salida = []
    for p in paginas:
        info = (p.get("imageinfo") or [{}])[0]
        if info.get("mime") not in MIMES or min(info.get("width", 0), info.get("height", 0)) < MINIMO:
            continue
        meta = info.get("extmetadata") or {}
        original = info.get("width", 0) <= LADO and info.get("size", TOPE) <= 4 * 1024 * 1024
        salida.append({"url": info.get("url") if original else info.get("thumburl") or info.get("url"),
                       "sha1": info.get("sha1") if original else None,
                       "licencia": _limpio((meta.get("LicenseShortName") or {}).get("value")) or "libre",
                       "autor": _limpio((meta.get("Artist") or {}).get("value")), "fuente": "Wikimedia Commons"})
    return salida


def de_openverse(que, cuantas=10):
    q = {"q": que, "page_size": str(cuantas), "mature": "false"}
    datos = json.loads(_pedir(OPENVERSE + "?" + urllib.parse.urlencode(q)))
    salida = []
    for r in datos.get("results") or []:
        if (r.get("filetype") or "jpg") not in ("jpg", "jpeg", "png", "webp"):
            continue
        if r.get("width") and r.get("height") and min(r["width"], r["height"]) < MINIMO:
            continue
        licencia = f"CC {str(r.get('license', '')).upper()} {r.get('license_version') or ''}".strip()
        if str(r.get("license", "")).lower() in ("cc0", "pdm"):
            licencia = "dominio público" if r["license"].lower() == "pdm" else "CC0 (libre)"
        salida.append({"url": r.get("url"), "sha1": None, "licencia": _limpio(licencia), "autor": _limpio(r.get("creator")),
                       "fuente": "Openverse"})
    return salida


def bajar(url, sha1=None, espera=20):
    """Los bytes de la imagen, o None. Solo https, con tope, y con su huella si la hay."""
    if not str(url or "").startswith("https://"):
        return None
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(pedido, timeout=espera) as r:
        if not str(r.headers.get("Content-Type", "image/")).lower().startswith("image/"):
            return None
        if not r.geturl().startswith("https://"):   # una redirección a http no vale
            return None
        datos = r.read(TOPE + 1)
    if len(datos) > TOPE:
        return None
    if sha1 and hashlib.sha1(datos).hexdigest() != sha1:
        return None
    return datos


def formato(datos):
    """El formato de verdad (JPEG, PNG o WEBP) mirando dentro con Pillow; sin Pillow, por los primeros bytes."""
    try:
        from PIL import Image
    except ImportError:
        Image = None
    if Image is not None:
        try:
            with Image.open(io.BytesIO(datos)) as im:
                im.verify()   # entera y bien formada (Pillow corta las «bombas» de píxeles)
                return im.format if im.format in FORMATOS else None
        except Exception:
            return None
    if datos[:3] == b"\xff\xd8\xff":
        return "JPEG"
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "WEBP"
    return None


def nombre_para(que):
    """Las palabras de la persona como nombre de archivo («Michael Jordan»); nada de rutas ni puntos delante."""
    t = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", " ", str(que)).strip(" .-")
    t = re.sub(r"\s+", " ", t)[:60].strip(" .-")
    return t[:1].upper() + t[1:] if t else "Imagen"


def licencia_es(texto):
    """«Public domain» → «dominio público»; las CC se quedan como son («CC BY-SA 4.0»)."""
    t = str(texto or "")
    return {"public domain": "dominio público", "cc0": "CC0 (libre)", "pd": "dominio público"}.get(t.lower(), t)


def descargar(trabajo, que):
    que = re.sub(r"\s+", " ", str(que or "")).strip(" .,;:¿?¡!\"'«»")[:120]
    que = re.sub(r"^(?:(?:una?|el|la|los|las|unos|unas)\s+)", "", que, flags=re.I)   # «un gato» → «gato»
    if not que:
        return h.Resultado(h.t_("imagen_falta"), ok=False, motivo="falta_dato")
    contesto, ocupado, elegida, datos, tipo = False, False, None, None, None
    for buscar in (de_commons, de_openverse):
        try:
            candidatas = buscar(que)
            contesto = True
        except urllib.error.HTTPError:   # el sitio contestó, pero ocupado (429, 503…): hay internet
            ocupado = True
            continue
        except ValueError:               # contestó algo raro: también hay internet
            ocupado = True
            continue
        except OSError:                  # sin conexión con ese sitio: el siguiente
            continue
        for c in candidatas[:4]:        # si una no baja o no es una imagen de verdad, la siguiente
            try:
                datos = bajar(c["url"], c.get("sha1"))
            except (OSError, ValueError):
                datos = None
            tipo = formato(datos) if datos else None
            if tipo:
                elegida = c
                break
        if elegida:
            break
    if not elegida:
        if not contesto and ocupado:   # revisión 19/11: un 429 o un 503 no es «sin internet» para todo el sistema
            return h.Resultado(h.t_("imagen_ocupado"), ok=False, motivo="ocupado")
        if not contesto:   # ninguno de los dos sitios contestó: no hay internet de verdad (se dice una vez y se para)
            import puente
            puente.sin_red()
            return h.Resultado(h.t_("sin_red_accion"), ok=False, motivo="sin_red")
        return h.Resultado(h.t_("imagen_sin_resultados", que=que), ok=False, motivo="sin_resultados")
    carpeta = h.carpeta_de("PICTURES", trabajo)
    carpeta.mkdir(parents=True, exist_ok=True)
    import comprimidos
    destino = comprimidos.libre(carpeta, nombre_para(que), FORMATOS[tipo])
    with open(destino, "xb") as f:   # «x»: nunca pisa nada (ni sigue un enlace que alguien dejara con ese nombre)
        f.write(datos)
    h.PASOS.append({"tipo": "nuevo", "ruta": str(destino)})
    frenos.archivo_creado(destino)
    dicho = h._relativa(pathlib.Path(trabajo).resolve(), destino)
    autor = f", autor: {elegida['autor']}" if elegida.get("autor") else ""
    texto = h.t_("imagen_lista", archivo=dicho, fuente=elegida["fuente"], licencia=licencia_es(elegida["licencia"]),
                 autor=autor)
    return h.Resultado(texto, de_fuera=True, datos={"archivo": dicho, "ruta": str(destino), "abrir": True})
