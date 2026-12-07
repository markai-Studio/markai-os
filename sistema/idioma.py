# SPDX-License-Identifier: GPL-3.0-or-later
"""idioma · los textos de Markai OS en el idioma de la persona (idiomas/<código>.json; español si no hay otro).

Uso: from idioma import t;  t("permiso_borrar", archivo="nota.txt")
El idioma sale de MARKAI_IDIOMA o de LANG (es_ES.UTF-8 → es).
"""
import json
import os
import pathlib

CARPETAS = [pathlib.Path(__file__).resolve().parent / "idiomas", pathlib.Path("/usr/lib/markai/idiomas")]


def _codigo():
    return (os.environ.get("MARKAI_IDIOMA") or os.environ.get("LANG") or "es")[:2].lower()


def _cargar(codigo):
    for carpeta in CARPETAS:
        try:
            return json.loads((carpeta / f"{codigo}.json").read_text())
        except (OSError, ValueError):
            continue
    return {}


TEXTOS = {**_cargar("es"), **_cargar(_codigo())}  # lo que falte en otro idioma, en español


def t(clave, **datos):
    texto = TEXTOS.get(clave, clave)
    try:
        return texto.format(**datos) if datos else texto
    except (KeyError, IndexError):
        return texto


def paso(herramienta):
    pasos = TEXTOS.get("pasos", {})
    return pasos.get(herramienta, pasos.get("_otro", ""))
