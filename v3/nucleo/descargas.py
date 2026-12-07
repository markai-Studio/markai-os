# SPDX-License-Identifier: GPL-3.0-or-later
"""descargas · «descarga esa plantilla» (JC 23/11: buscó plantillas y mandó enlaces diciendo «descárgalas tú»).

Markai baja él mismo el archivo que la persona pide y lo deja en Descargas. Lo que llega de fuera se trata como tal:
  - solo por https (también tras cada redirección) y nunca a una dirección de la red de casa ni del propio equipo;
  - con tope de tamaño (200 MB) y de tiempo, y sin llenar el disco;
  - programas, paquetes y órdenes (.deb, .sh, .AppImage, .exe…) no se bajan por aquí: ni por su nombre, ni por el
    tipo que dice la web, ni por sus primeros bytes (instalar va por las fuentes oficiales, con su «sí»);
  - una página web que no es un archivo no se guarda (con nombre de .docx sería basura);
  - el nombre se sanea (sin rutas, sin puntos delante, corto) y nunca pisa nada: «plantilla (2).docx»;
  - el archivo queda sin permiso de ejecución y nada lo abre ni lo ejecuta; se marca de dónde vino
    (user.xdg.origin.url, como hacen los navegadores) y el resultado va marcado «de fuera».
Mientras baja, va a un archivo oculto de la misma carpeta; si algo falla, se borra.
Los frenos (frenos._bajar_archivo) deciden antes: es cotidiano (sin «sí»), salvo tras leer algo de fuera sin que ella
pidiera bajar nada.
"""
import ipaddress
import mimetypes
import os
import pathlib
import re
import socket
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import frenos
import herramientas as h

AGENTE = "Mozilla/5.0 (X11; Linux x86_64) MarkaiOS/1.0 (descargas)"
TOPE = 200 * 1024 * 1024
RESERVA = 500 * 1024 * 1024    # lo que se deja libre en el disco, siempre
ESPERA = 20                    # segundos sin recibir nada
TIEMPO = 15 * 60               # la descarga entera, como mucho
TROZO = 256 * 1024
MIMES_PROGRAMA = re.compile(
    r"application/(?:x-(?:executable|elf|sharedlib|msdownload|msdos-program|ms-installer|msi|sh|shellscript|csh"
    r"|perl|python(?:-code)?|ruby|php|debian-package|deb|rpm|redhat-package-manager|apple-diskimage|appimage"
    r"|iso9660-appimage|desktop|java-archive|bat|ms-shortcut|xpinstall|chrome-extension)"
    r"|vnd\.(?:debian\.binary-package|microsoft\.portable-executable|android\.package-archive|flatpak(?:\.ref|\.repo)?"
    r"|snap|ms-cab-compressed|apple\.installer\+xml)|java-archive|hta)"
    r"|text/x-(?:shellscript|sh|python|perl|script\.\w+)|application/javascript|text/javascript", re.I)
# Los primeros bytes de un programa: ELF (Linux), MZ (Windows), «#!» (una orden), un .deb, un .rpm, un lanzador
FIRMAS_PROGRAMA = (b"\x7fELF", b"MZ", b"#!", b"!<arch>\ndebian", b"\xed\xab\xee\xdb", b"[Desktop Entry]",
                   b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe")
# tipos que la biblioteca estándar no siempre conoce
EXTENSIONES = {"application/pdf": ".pdf", "application/msword": ".doc", "application/rtf": ".rtf",
               "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
               "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
               "application/vnd.ms-excel": ".xls", "application/vnd.ms-powerpoint": ".ppt",
               "application/vnd.oasis.opendocument.text": ".odt",
               "application/vnd.oasis.opendocument.spreadsheet": ".ods",
               "application/vnd.oasis.opendocument.presentation": ".odp", "application/zip": ".zip",
               "text/csv": ".csv", "text/plain": ".txt", "image/jpeg": ".jpg", "image/png": ".png",
               "image/webp": ".webp", "audio/mpeg": ".mp3", "video/mp4": ".mp4", "application/epub+zip": ".epub"}


class Rechazo(Exception):
    """Algo que no se baja; `clave` es su frase del catálogo."""
    def __init__(self, clave, **datos):
        super().__init__(clave)
        self.clave, self.datos = clave, datos


def _publica(host):
    """¿El nombre lleva solo a direcciones de internet (ni el propio equipo, ni la red de casa, ni nada reservado)?"""
    try:
        direcciones = {info[4][0] for info in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
    except (OSError, UnicodeError):
        raise Rechazo("bajar_no_encuentro")
    for d in direcciones:
        ip = ipaddress.ip_address(d.split("%", 1)[0])
        if not ip.is_global or ip.is_multicast:
            return False
    return bool(direcciones)


def comprobar_url(url):
    """La dirección si vale (https, sin usuario ni clave dentro, a un sitio de internet); si no, Rechazo."""
    url = str(url or "").strip()
    partes = urllib.parse.urlsplit(url)
    if partes.scheme.lower() != "https" or not partes.hostname:
        raise Rechazo("bajar_solo_https")
    if partes.username or partes.password:
        raise Rechazo("bajar_solo_https")
    if not _publica(partes.hostname):
        raise Rechazo("bajar_red_local")
    return url


class _Redirecciones(urllib.request.HTTPRedirectHandler):
    """Cada salto de una redirección pasa los mismos controles (una web no puede mandarnos a http ni a casa)."""
    max_redirections = 6

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        comprobar_url(urllib.parse.urljoin(req.full_url, newurl))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_ABRIDOR = urllib.request.build_opener(_Redirecciones)


def nombre_sano(nombre, por_defecto="descarga"):
    """Un nombre de archivo que viene de fuera → uno seguro: sin carpetas, sin caracteres raros ni de control, sin
    puntos ni espacios delante, corto (con su extensión) y nunca vacío."""
    t = str(nombre or "").replace("\\", "/").rsplit("/", 1)[-1]
    # sin caracteres invisibles de formato: «factura‮fdp.exe» se vería «factura exe.pdf»
    t = "".join(c for c in t if unicodedata.category(c) not in ("Cf", "Cc", "Cs", "Co"))
    t = re.sub(r"[\x00-\x1f\x7f:*?\"<>|«»]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .-_")
    base, punto, ext = t.rpartition(".")
    if not punto or not re.fullmatch(r"[A-Za-z0-9]{1,8}", ext):
        base, ext = t, ""
    base = base.strip(" .-_")[:100].rstrip(" .-_")
    if not base:
        base = por_defecto
    return f"{base}.{ext.lower()}" if ext else base


def _extension(nombre):
    base, punto, ext = nombre.rpartition(".")
    return f".{ext.lower()}" if punto and base else ""


def _es_programa(nombre, tipo, primeros):
    if frenos.es_programa(nombre) or MIMES_PROGRAMA.search(tipo or ""):
        return True
    return any(primeros.startswith(f) for f in FIRMAS_PROGRAMA)


def _es_pagina(nombre, tipo, primeros):
    if _extension(nombre) in (".html", ".htm", ".xhtml"):
        return False
    if re.match(r"(?:text/html|application/xhtml)", tipo or "", re.I):
        return True
    inicio = primeros.lstrip()[:200].lower()
    return inicio.startswith((b"<!doctype html", b"<html", b"<head"))


def _tamano(n):
    for unidad in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unidad == "GB":
            return f"{n:.0f} {unidad}" if unidad in ("bytes", "KB") else f"{n:.1f} {unidad}".replace(".", ",")
        n /= 1024


def _poner(temporal, carpeta, nombre):
    """Del archivo oculto al nombre de verdad, sin pisar nada: «x.docx», «x (2).docx»…"""
    import comprimidos
    ext = _extension(nombre)
    base = nombre[: -len(ext)] if ext else nombre
    for _ in range(50):
        destino = comprimidos.libre(carpeta, base, ext)
        try:
            os.link(temporal, destino)   # falla si ya existe: nunca pisa (ni sigue un enlace)
            return destino
        except FileExistsError:
            continue
        except OSError:   # un disco sin enlaces duros: crear en exclusiva y copiar
            try:
                with open(temporal, "rb") as origen, open(destino, "xb") as f:
                    while trozo := origen.read(TROZO):
                        f.write(trozo)
                return destino
            except FileExistsError:
                continue
    raise Rechazo("bajar_no_pude")


def bajar(trabajo, url):
    """Baja el archivo de `url` a Descargas. Devuelve un Resultado para la persona (marcado «de fuera»)."""
    trabajo = pathlib.Path(trabajo)
    temporal = None
    try:
        url = comprobar_url(url)
        nombre_url = frenos.nombre_en_url(url)
        if frenos.es_programa(nombre_url):
            raise Rechazo("bajar_programa")
        carpeta = h.carpeta_de("DOWNLOAD", trabajo)
        carpeta.mkdir(parents=True, exist_ok=True)
        pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "*/*"})
        try:
            respuesta = _ABRIDOR.open(pedido, timeout=ESPERA)
        except urllib.error.HTTPError as e:
            h.registrar("bajar_no_deja", url=url[:200], codigo=e.code)
            raise Rechazo("bajar_no_deja")
        except urllib.error.URLError as e:
            if isinstance(e.reason, Rechazo):
                raise e.reason
            if isinstance(e.reason, (socket.gaierror,)):
                raise Rechazo("bajar_no_encuentro")
            raise Rechazo("bajar_sin_respuesta")
        with respuesta as r:
            final = r.geturl()
            comprobar_url(final)
            tipo = (r.headers.get_content_type() or "") if r.headers else ""
            largo = r.headers.get("Content-Length") if r.headers else None
            if largo and largo.isdigit():
                if int(largo) > TOPE:
                    raise Rechazo("bajar_grande", tope=_tamano(TOPE))
                if int(largo) + RESERVA > _libre(carpeta):
                    raise Rechazo("bajar_sin_espacio")
            nombre = (r.headers.get_filename() if r.headers else None) or frenos.nombre_en_url(final) or nombre_url
            nombre = nombre_sano(nombre, por_defecto=nombre_sano(urllib.parse.urlsplit(final).hostname or ""))
            if not _extension(nombre):
                ext = EXTENSIONES.get(tipo.lower()) or mimetypes.guess_extension(tipo or "") or ""
                nombre += ext if re.fullmatch(r"\.[a-z0-9]{1,8}", ext) else ""
            primeros = r.read(4096)
            if _es_programa(nombre, tipo, primeros):
                raise Rechazo("bajar_programa")
            if _es_pagina(nombre, tipo, primeros):
                raise Rechazo("bajar_es_pagina")
            fd, temporal = tempfile.mkstemp(prefix=".markai-bajando-", suffix=".parcial", dir=carpeta)
            total, empezo = 0, time.monotonic()
            with os.fdopen(fd, "wb") as f:
                trozo = primeros
                while trozo:
                    total += len(trozo)
                    if total > TOPE:
                        raise Rechazo("bajar_grande", tope=_tamano(TOPE))
                    if time.monotonic() - empezo > TIEMPO:
                        raise Rechazo("bajar_lento")
                    f.write(trozo)
                    trozo = r.read(TROZO)
            if total == 0:
                raise Rechazo("bajar_vacio")
            if _libre(carpeta) < RESERVA:
                raise Rechazo("bajar_sin_espacio")
        os.chmod(temporal, 0o644)   # nunca ejecutable
        destino = _poner(temporal, carpeta, nombre)
        os.chmod(destino, 0o644)
        try:   # de dónde vino, como hacen los navegadores (Dolphin lo enseña en sus propiedades)
            os.setxattr(destino, "user.xdg.origin.url", final.encode()[:2000])
        except (AttributeError, OSError):
            pass
    except Rechazo as r:
        return h.Resultado(h.t_(r.clave, **r.datos), ok=False, motivo=r.clave)
    except (TimeoutError, socket.timeout):
        return h.Resultado(h.t_("bajar_lento"), ok=False, motivo="bajar_lento")
    except (OSError, ValueError) as e:
        h.registrar("bajar_fallo", url=str(url)[:200], fallo=repr(e)[:200])
        return h.Resultado(h.t_("bajar_no_pude"), ok=False, motivo="bajar_no_pude")
    finally:
        if temporal:
            try:
                os.unlink(temporal)
            except OSError:
                pass
    h.PASOS.append({"tipo": "nuevo", "ruta": str(destino)})
    frenos.archivo_creado(destino)
    frenos.bajada_hecha()
    dicho = h._relativa(trabajo.resolve(), destino.resolve())
    sitio = urllib.parse.urlsplit(final).hostname or ""
    return h.Resultado(h.t_("bajar_listo", archivo=dicho, tamano=_tamano(total), sitio=sitio), de_fuera=True,
                       datos={"archivo": dicho, "ruta": str(destino)})


def _libre(carpeta):
    try:
        import shutil
        return shutil.disk_usage(carpeta).free
    except OSError:
        return 0
