# SPDX-License-Identifier: GPL-3.0-or-later
"""comprimidos · .zip de la persona (JC 16/11): «comprime esta carpeta», «descomprime el zip».

Solo con lo de Python (zipfile) y siempre dentro de su carpeta personal:
  comprimir     un archivo o una carpeta → un .zip nuevo al lado (nunca pisa nada; sin lo oculto ni los enlaces).
  descomprimir  un .zip → una carpeta NUEVA al lado. Lo de dentro se mira entero antes de sacar nada: ninguna ruta
                absoluta, ningún «..», ningún enlace, nada que salga de esa carpeta; con tope de tamaño (una bomba zip
                no llena el disco). Nada de lo que sale se ejecuta nunca: todo queda sin permiso de ejecución y los
                lanzadores de programas (.desktop…) se dejan fuera (ver frenos.LANZADORES).
Los dos se pueden deshacer: lo nuevo va a la papelera.
"""
import os
import pathlib
import shutil
import stat
import zipfile

import frenos
from frenos import dentro_de
import herramientas as h

MAX_TOTAL = 4 * 1024 ** 3   # 4 GB sin comprimir, como mucho
MAX_ARCHIVOS = 20000
BASURA = {"__MACOSX", ".DS_Store", "Thumbs.db", "desktop.ini"}
OTROS = {".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".zst"}


def libre(carpeta, base, sufijo=""):
    """Un nombre que no pisa nada: «fotos.zip», «fotos (2).zip»…"""
    candidato, i = carpeta / f"{base}{sufijo}", 2
    while candidato.exists() or candidato.is_symlink():
        candidato, i = carpeta / f"{base} ({i}){sufijo}", i + 1
    return candidato


def _tamano(n):
    for unidad in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unidad == "GB":
            return f"{n:.0f} {unidad}" if unidad in ("bytes", "KB") else f"{n:.1f} {unidad}".replace(".", ",")
        n /= 1024


def _libre_en_disco(carpeta):
    try:
        return shutil.disk_usage(carpeta).free
    except OSError:
        return MAX_TOTAL


def comprimir(trabajo, origen, destino=""):
    trabajo = pathlib.Path(trabajo)
    casa = trabajo.resolve()
    o = dentro_de(trabajo, origen)
    if o is None:
        return h._fuera(origen)
    if not o.exists():
        return h._no_encuentro(trabajo, origen, consejo="No he comprimido nada.")
    if o == casa:
        return h.Resultado("Tu carpeta personal entera no la comprimo: dime una carpeta concreta.", ok=False)
    if destino:
        d = dentro_de(trabajo, destino)
        if d is None:
            return h._fuera(destino)
        if d.is_dir():
            d = d / f"{o.stem if o.is_file() else o.name}.zip"
        if d.suffix.lower() != ".zip":
            d = d.with_name(d.name + ".zip")
        d = libre(d.parent, d.stem, ".zip")
    else:
        d = libre(o.parent, o.stem if o.is_file() else o.name, ".zip")
    # lo que entra: lo visible, sin enlaces (un enlace podría llevar a lo de fuera) y sin el propio .zip
    if o.is_file():
        entran = [(o, o.name)]
    else:
        entran = []
        for p in sorted(o.rglob("*")):
            partes = p.relative_to(o).parts
            if any(x.startswith(".") for x in partes) or p.is_symlink() or not p.is_file() or p == d:
                continue
            if any(q.is_symlink() for q in p.parents if q != o and o in q.parents):
                continue
            entran.append((p, str(pathlib.PurePosixPath(o.name, *partes))))
            if len(entran) > MAX_ARCHIVOS:
                return h.Resultado(f"«{origen}» tiene demasiados archivos (más de {MAX_ARCHIVOS}) para un .zip.",
                                   ok=False)
    if not entran:
        return h.Resultado(f"«{origen}» está vacía: no hay nada que comprimir.", ok=False)
    total = sum(p.stat().st_size for p, _ in entran)
    if total > MAX_TOTAL or total > _libre_en_disco(d.parent):
        return h.Resultado("Es demasiado grande para comprimirlo aquí (o no queda sitio en el disco).", ok=False)
    parcial = d.with_name(d.name + ".parcial")
    try:
        with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for p, nombre in entran:
                z.write(p, nombre)
        os.replace(parcial, d)
    except OSError:
        parcial.unlink(missing_ok=True)
        return h.Resultado("No he podido hacer el .zip (¿queda sitio en el disco?).", ok=False)
    h.PASOS.append({"tipo": "nuevo", "ruta": str(d)})
    frenos.archivo_creado(d)
    dicho = h._relativa(casa, d)
    cuantos = f"{len(entran)} archivo{'s' if len(entran) != 1 else ''}"
    return h.Resultado(f"Comprimido: {dicho} ({cuantos}, {_tamano(d.stat().st_size)}).",
                       datos={"archivo": dicho, "ruta": str(d)})


def _es_enlace(info):
    return stat.S_ISLNK(info.external_attr >> 16)


def nombre_de(info):
    """El nombre de verdad: sin la marca UTF-8, Python lo lee como cp437 (DOS de EE. UU.), pero los .zip de Windows en
    español vienen en cp850 («Año.pdf» salía «A¤o.pdf») o, de 7-Zip, en UTF-8 sin marca (revisión 16/11)."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        crudo = info.filename.encode("cp437")
    except UnicodeEncodeError:
        return info.filename
    for codigo in ("utf-8", "cp850"):
        try:
            return crudo.decode(codigo)
        except UnicodeDecodeError:
            continue
    return info.filename


def plan(z, carpeta):
    """Lo que se sacaría de verdad: [(info, ruta destino)], cuántos se dejan fuera por seguridad y cuántos lanzadores.
    Nada sale de `carpeta`."""
    base = carpeta.resolve()
    salen, fuera, lanzadores = [], 0, 0
    for info in z.infolist():
        nombre = nombre_de(info).replace("\\", "/")
        partes = [p for p in pathlib.PurePosixPath(nombre).parts if p not in ("", ".")]
        if not partes or any(p in BASURA for p in partes):
            continue
        if nombre.startswith("/") or ".." in partes or ":" in partes[0] or _es_enlace(info) or \
                any("\x00" in p for p in partes):
            fuera += 1
            continue
        if info.is_dir():
            continue
        if pathlib.PurePosixPath(partes[-1]).suffix.lower() in frenos.LANZADORES:
            lanzadores += 1
            continue
        destino = base.joinpath(*partes)
        if base not in destino.parents:
            fuera += 1
            continue
        salen.append((info, destino))
    return salen, fuera, lanzadores


def descomprimir(trabajo, archivo, destino=""):
    trabajo = pathlib.Path(trabajo)
    casa = trabajo.resolve()
    z = dentro_de(trabajo, archivo)
    if z is None:
        return h._fuera(archivo)
    if z.is_dir():
        return h.Resultado(f"«{archivo}» es una carpeta, no un .zip.", ok=False, motivo="es_carpeta")
    if not z.is_file():
        return h._no_encuentro(trabajo, archivo, consejo="No he sacado nada.")
    if not zipfile.is_zipfile(z):
        if z.suffix.lower() in OTROS:
            return h.Resultado(f"Solo sé abrir .zip. «{z.name}» es {z.suffix}: ábrelo con el programa de comprimidos "
                               "(doble clic).", ok=False, motivo="no_es_zip")
        return h.Resultado(f"«{archivo}» no es un .zip.", ok=False, motivo="no_es_zip")
    if destino:
        d = dentro_de(trabajo, destino)
        if d is None:
            return h._fuera(destino)
        carpeta = libre(d, z.stem) if d.is_dir() else libre(d.parent, d.name)
    else:
        carpeta = libre(z.parent, z.stem)
    if dentro_de(trabajo, carpeta) is None or any(p.startswith(".") for p in carpeta.relative_to(casa).parts):
        return h.Resultado("Esa carpeta es del sistema; dime otra (por ejemplo «Descargas»).", ok=False)
    try:
        with zipfile.ZipFile(z) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ARCHIVOS:
                return h.Resultado(f"Ese .zip trae demasiados archivos (más de {MAX_ARCHIVOS}).", ok=False)
            if any(i.flag_bits & 0x1 for i in infos):
                return h.Resultado("Ese .zip tiene contraseña: ábrelo tú con el programa de comprimidos (doble clic) "
                                   "y escríbela allí. Yo no manejo contraseñas.", ok=False, motivo="con_clave")
            salen, fuera, lanzadores = plan(zf, carpeta)
            total = sum(i.file_size for i, _ in salen)
            if total > MAX_TOTAL or total > _libre_en_disco(carpeta.parent) * 0.9:
                return h.Resultado(f"Ese .zip, abierto, ocupa {_tamano(total)}: es demasiado (o no cabe en el disco).",
                                   ok=False)
            carpeta.parent.mkdir(parents=True, exist_ok=True)
            carpeta.mkdir()
            h.PASOS.append({"tipo": "nuevo", "ruta": str(carpeta)})   # «deshaz»: la carpeta nueva a la papelera
            escrito = 0
            for info, ruta in salen:
                ruta.parent.mkdir(parents=True, exist_ok=True)
                # nuevo siempre (O_EXCL), sin seguir enlaces y sin permiso de ejecución
                fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
                with zf.open(info) as origen, os.fdopen(fd, "wb") as salida:
                    while True:
                        trozo = origen.read(1 << 20)
                        if not trozo:
                            break
                        escrito += len(trozo)
                        if escrito > total + (1 << 20):   # dice un tamaño y trae más: se corta ahí
                            raise ValueError("más de lo anunciado")
                        salida.write(trozo)
    except FileExistsError:
        return h.Resultado("Ese .zip trae dos archivos con el mismo nombre; lo dejé a medias. Dime «deshaz» para "
                           "quitar lo sacado.", ok=False)
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        return h.Resultado("Ese .zip está dañado o no lo sé abrir. Prueba con el programa de comprimidos (doble clic).",
                           ok=False)
    dicho = h._relativa(casa, carpeta)
    texto = f"Descomprimido en «{dicho}»: {len(salen)} archivo{'s' if len(salen) != 1 else ''}."
    if lanzadores:
        texto += f" Dejé fuera {lanzadores} lanzador{'es' if lanzadores != 1 else ''} de programas, por seguridad."
    if fuera:
        texto += f" No saqué {fuera} cosa{'s' if fuera != 1 else ''} con rutas raras (por seguridad)."
    return h.Resultado(texto, datos={"archivo": dicho, "ruta": str(carpeta)})
