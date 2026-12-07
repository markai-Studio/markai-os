# SPDX-License-Identifier: GPL-3.0-or-later
"""documentos · leer y convertir documentos de oficina (JC 16/11).

  texto_de     el texto de un .docx, .odt, .xlsx u .ods (antes «leer» decía «no es texto»). Primero con Python
               (zipfile + XML: rápido y sin LibreOffice); si no sale, con LibreOffice sin ventana.
  convertir    un documento a PDF, o entre .docx y .odt (y hojas entre .xlsx y .ods), con LibreOffice sin ventana
               (herramientas._convertir, de uno en uno). Las fotos van a fotos.py. Lo nuevo sale al lado, sin pisar
               nada; el original no se toca.
"""
import pathlib
import re
import shutil
import tempfile
import zipfile
import xml.etree.ElementTree as ET

import frenos
from frenos import dentro_de
import herramientas as h

MAX_XML = 40 * 1024 * 1024    # lo que se lee de dentro del documento, como mucho (una bomba zip no se abre entera)
MAX_TEXTO = 200_000
MAX_FILAS = 3000
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
TXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
TAB = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"

DE_TEXTO = {".odt", ".docx", ".doc", ".rtf", ".txt", ".html", ".htm", ".md"}
DE_HOJA = {".ods", ".xlsx", ".xls", ".csv"}
DE_PRESENTACION = {".odp", ".pptx", ".ppt"}
A_DONDE = {"pdf": DE_TEXTO | DE_HOJA | DE_PRESENTACION, "docx": DE_TEXTO, "odt": DE_TEXTO, "xlsx": DE_HOJA,
           "ods": DE_HOJA}
FOTOS = {"jpg", "png", "webp"}


def _xml(z, nombre):
    info = z.getinfo(nombre)
    if info.file_size > MAX_XML:
        raise ValueError("demasiado grande")
    return ET.fromstring(z.read(nombre))


def _docx(z):
    lineas = []
    for p in _xml(z, "word/document.xml").iter(f"{W}p"):
        trozos = []
        for e in p.iter():
            if e.tag == f"{W}t" and e.text:
                trozos.append(e.text)
            elif e.tag == f"{W}tab":
                trozos.append("\t")
            elif e.tag in (f"{W}br", f"{W}cr"):
                trozos.append("\n")
        lineas.append("".join(trozos))
    return "\n".join(lineas)


def _odt_parrafo(e):
    trozos = [e.text or ""]
    for hijo in e:
        if hijo.tag == f"{TXT}s":
            trozos.append(" " * int(hijo.get(f"{TXT}c", "1") or 1))
        elif hijo.tag == f"{TXT}tab":
            trozos.append("\t")
        elif hijo.tag == f"{TXT}line-break":
            trozos.append("\n")
        elif hijo.tag not in (f"{TXT}note", f"{TXT}p", f"{TXT}h"):
            trozos.append(_odt_parrafo(hijo))
        trozos.append(hijo.tail or "")
    return "".join(trozos)


def _odt(z):
    raiz = _xml(z, "content.xml")
    return "\n".join(_odt_parrafo(e) for e in raiz.iter() if e.tag in (f"{TXT}p", f"{TXT}h"))


def _columna(ref):
    letras = re.match(r"[A-Z]+", ref or "")
    n = 0
    for c in (letras.group(0) if letras else ""):
        n = n * 26 + ord(c) - 64
    return max(n - 1, 0)


def _xlsx(z):
    compartidas = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in _xml(z, "xl/sharedStrings.xml").iter(f"{S}si"):
            compartidas.append("".join(t.text or "" for t in si.iter(f"{S}t")))
    hojas = sorted((n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
                   key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)))
    salida, filas = [], 0
    for numero, hoja in enumerate(hojas, 1):
        salida.append(f"Hoja {numero}:")
        for fila in _xml(z, hoja).iter(f"{S}row"):
            celdas = {}
            for c in fila.iter(f"{S}c"):
                tipo, v = c.get("t"), c.find(f"{S}v")
                if tipo == "s" and v is not None and (v.text or "").isdigit() and int(v.text) < len(compartidas):
                    valor = compartidas[int(v.text)]
                elif tipo == "inlineStr":
                    valor = "".join(t.text or "" for t in c.iter(f"{S}t"))
                else:
                    valor = v.text if v is not None and v.text else ""
                if valor != "":
                    celdas[_columna(c.get("r"))] = valor
            if celdas:
                salida.append(" | ".join(celdas.get(i, "") for i in range(min(max(celdas) + 1, 60))))
                filas += 1
                if filas >= MAX_FILAS:
                    return "\n".join(salida + ["(… y más filas)"])
    return "\n".join(salida)


def _ods(z):
    raiz = _xml(z, "content.xml")
    salida, filas = [], 0
    for tabla in raiz.iter(f"{TAB}table"):
        salida.append(f"Hoja «{tabla.get(f'{TAB}name', '')}»:")
        for fila in tabla.iter(f"{TAB}table-row"):
            celdas = []
            for c in fila:
                if c.tag not in (f"{TAB}table-cell", f"{TAB}covered-table-cell"):
                    continue
                valor = "\n".join(_odt_parrafo(p) for p in c.iter(f"{TXT}p"))
                veces = min(int(c.get(f"{TAB}number-columns-repeated", "1") or 1), 60)
                celdas.extend([valor] * veces)
            while celdas and not celdas[-1]:
                celdas.pop()
            if celdas:
                salida.append(" | ".join(celdas[:60]))
                filas += 1
                if filas >= MAX_FILAS:
                    return "\n".join(salida + ["(… y más filas)"])
    return "\n".join(salida)


LECTORES = {".docx": _docx, ".odt": _odt, ".xlsx": _xlsx, ".ods": _ods}


def texto_de(ruta):
    """El texto de un documento de oficina, o None si no se pudo (nunca basura binaria)."""
    ruta = pathlib.Path(ruta)
    lector = LECTORES.get(ruta.suffix.lower())
    if lector:
        try:
            with zipfile.ZipFile(ruta) as z:
                texto = lector(z)
            if texto.strip():
                return texto[:MAX_TEXTO]
        except (OSError, KeyError, ValueError, ET.ParseError, zipfile.BadZipFile, RuntimeError):
            pass
    formato = "csv" if ruta.suffix.lower() in DE_HOJA else "txt"
    with tempfile.TemporaryDirectory(prefix="markai-leer-") as temporal:
        hecho = h._convertir(ruta, formato, pathlib.Path(temporal))
        if hecho is None:
            return None
        try:
            return hecho.read_text(errors="replace")[:MAX_TEXTO]
        except OSError:
            return None


def convertir(trabajo, archivo, formato):
    trabajo = pathlib.Path(trabajo)
    formato = str(formato or "").strip().lower().lstrip(".")
    formato = {"jpeg": "jpg", "word": "docx", "doc": "docx", "writer": "odt", "excel": "xlsx", "calc": "ods"}.get(
        formato, formato)
    if formato in FOTOS:
        import fotos
        return fotos.convertir(trabajo, archivo, formato)
    ruta = dentro_de(trabajo, archivo)
    if ruta is None:
        return h._fuera(archivo)
    if ruta.is_dir():
        return h._es_carpeta(archivo)
    if not ruta.is_file():
        return h._no_encuentro(trabajo, archivo, consejo="No he convertido nada.")
    if formato not in A_DONDE:
        return h.Resultado("Sé pasar documentos a PDF, a Word (.docx) o a LibreOffice (.odt), y fotos a JPG o PNG. "
                           "¿A cuál lo paso?", ok=False, motivo="falta_dato")
    sufijo = ruta.suffix.lower()
    if sufijo == f".{formato}":
        return h.Resultado(f"«{ruta.name}» ya es un .{formato}.", ok=False, motivo="ya_estaba")
    import fotos
    if sufijo in fotos.FOTOS and formato == "pdf":
        return fotos.convertir(trabajo, archivo, "pdf")
    if sufijo not in A_DONDE[formato]:
        return h.Resultado(f"Un {sufijo or 'archivo sin tipo'} no lo sé pasar a .{formato}.", ok=False)
    import comprimidos
    with tempfile.TemporaryDirectory(prefix="markai-convertir-") as temporal:
        hecho = h._convertir(ruta, formato, pathlib.Path(temporal))
        if hecho is None:
            if h._oficina():
                return h.Resultado(f"No he podido pasar «{ruta.name}» a .{formato}. Ábrelo y usa «Guardar como».",
                                   ok=False, motivo="no_convierte")
            return h.Resultado(f"Para pasarlo a .{formato} hace falta LibreOffice y este equipo no lo tiene.",
                               ok=False, motivo="sin_oficina")
        destino = comprimidos.libre(ruta.parent, ruta.stem, f".{formato}")
        shutil.copyfile(hecho, destino)
    h.PASOS.append({"tipo": "nuevo", "ruta": str(destino)})
    frenos.archivo_creado(destino)
    dicho = h._relativa(trabajo.resolve(), destino)
    return h.Resultado(f"Listo: {dicho} (el original sigue igual).", datos={"archivo": dicho, "ruta": str(destino)})
