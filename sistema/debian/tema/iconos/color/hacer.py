#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Iconos de color del dock (JC, 06/11: «los iconos de un solo tono; que se sientan más nuevos»).

Cada app: un cuadrado redondeado con su degradado (un color por app, en la familia del azul Markai) y el mismo
dibujo de línea del kit en blanco, con un brillo arriba. Toma el dibujo de ../markai/apps/<nombre>.svg y escribe
el de color encima (los enlaces dolphin.svg → archivos.svg… siguen valiendo). Se vuelven a hacer con:
  python3 sistema/debian/tema/iconos/color/hacer.py
"""
import pathlib
import re

APPS = pathlib.Path(__file__).resolve().parent.parent / "markai" / "apps"
ORIGEN = pathlib.Path(__file__).resolve().parent / "linea"   # los dibujos de línea originales, de un color
COLORES = {   # (arriba, abajo)
    "archivos": ("#5AB0FF", "#1F5FD6"),
    "navegador": ("#3FD6E3", "#0B79B5"),
    "lector": ("#FF8A73", "#D9364E"),
    "editor": ("#FFD25C", "#F0870F"),
    "ajustes": ("#9AA3B2", "#4A5263"),
    "terminal": ("#454B57", "#15171C"),
    "informacion": ("#B297FF", "#6544E0"),
    "aplicaciones": ("#6E8BFF", "#3A3FD1"),
    "guia": ("#8EC2F2", "#2F5FB8"),   # JC 26/11: la guía de Markai (el azul de la esfera)
    # JC 27/11 («la papelera tiene un icono distinto a los demás»): la del dock, con el mismo estilo; llena cuando
    # hay algo dentro (el dock la cambia sola). Pizarra, como el cristal: no compite con las apps de color.
    "papelera": ("#AEB7C6", "#4F5869"),
    "papelera-llena": ("#AEB7C6", "#4F5869"),
}
PLANTILLA = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<defs>
<linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{arriba}"/><stop offset="1" stop-color="{abajo}"/></linearGradient>
<linearGradient id="b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".32"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient>
</defs>
<rect x="3" y="3" width="58" height="58" rx="15" fill="url(#f)"/>
<rect x="3" y="3" width="58" height="58" rx="15" fill="url(#b)"/>
<rect x="3.5" y="3.5" width="57" height="57" rx="14.5" fill="none" stroke="#fff" stroke-opacity=".18"/>
<g transform="translate(13.6 13.6) scale(.575)" {estilo}>{dibujo}</g>
</svg>
"""


def dibujo(svg):
    """El contenido del <g> del icono de línea y si va con trazo o relleno."""
    g = re.search(r'<g class="ColorScheme-Text"([^>]*)>(.*)</g>', svg, re.S)
    atributos, dentro = g.group(1), g.group(2).replace("currentColor", "#fff")
    if 'fill="currentColor"' in atributos:
        return 'fill="#fff"', dentro
    return 'fill="none" stroke="#fff" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round"', dentro


def main():
    ORIGEN.mkdir(exist_ok=True)
    for nombre, (arriba, abajo) in COLORES.items():
        linea = ORIGEN / f"{nombre}.svg"
        if not linea.exists():  # la primera vez se guarda el de línea, para poder rehacer
            linea.write_text((APPS / f"{nombre}.svg").read_text())
        estilo, dentro = dibujo(linea.read_text())
        (APPS / f"{nombre}.svg").write_text(PLANTILLA.format(arriba=arriba, abajo=abajo, estilo=estilo, dibujo=dentro))
        print(nombre)


if __name__ == "__main__":
    main()
