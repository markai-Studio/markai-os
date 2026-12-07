#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""generar.py DESTINO · el terminal (Konsole) con el vidrio de Markai (JC 02/12: la barra de título era de vidrio y el
centro, donde se escribe, opaco). Konsole guarda la transparencia y el desenfoque en el esquema de colores del perfil
([General] Opacity y Blur) y el perfil dice qué esquema usa, así que se generan cuatro de cada:

  Markai             oscuro, efectos completos: velo al 80 % con el desenfoque de KWin detrás
  MarkaiLigero       oscuro, efectos ligeros:   velo al 93 %, sin desenfoque (el desenfoque se come la CPU)
  MarkaiClaro        claro,  efectos completos
  MarkaiClaroLigero  claro,  efectos ligeros

DESTINO/perfiles/*.profile (→ /usr/share/konsole) y DESTINO/esquemas/*.colorscheme (→ /usr/share/konsole). Solo «Markai»
se ve en el menú de perfiles de Konsole; los otros tres van escondidos (Hidden=true): los elige /usr/lib/markai/efectos
(konsole_segun_aspecto) según el aspecto claro u oscuro y los efectos del equipo.

Legibilidad (la comprueba prueba_konsole.py con las mismas cifras): el texto se lee con contraste ≥ 7:1 sobre el fondo
más malo que puede dejar pasar el vidrio, que es una ventana BLANCA detrás del oscuro y una NEGRA detrás del claro."""
import pathlib
import sys

VELO = {"completos": 0.80, "ligeros": 0.93}

# colores del vidrio: el tinte azul noche de Markai.colors y el blanco frío de MarkaiClaro.colors
OSCURO = {
    "fondo": (10, 13, 23), "fondo_intenso": (10, 13, 23), "texto": (242, 244, 247), "texto_intenso": (255, 255, 255),
    "normal": [(206, 213, 227), (255, 197, 189), (150, 230, 150), (240, 215, 130), (184, 212, 255), (247, 190, 255),
               (130, 225, 225), (225, 230, 238)],
    "intenso": [(222, 228, 238), (255, 212, 205), (175, 245, 175), (255, 230, 150), (200, 224, 255), (252, 210, 255),
                (160, 240, 240), (255, 255, 255)],
}
CLARO = {
    "fondo": (250, 251, 254), "fondo_intenso": (250, 251, 254), "texto": (14, 18, 28), "texto_intenso": (0, 0, 0),
    "normal": [(40, 46, 60), (105, 10, 10), (0, 60, 18), (70, 42, 0), (10, 38, 125), (92, 18, 112), (0, 62, 76),
               (45, 50, 64)],
    "intenso": [(30, 36, 50), (105, 10, 10), (0, 64, 20), (74, 45, 0), (12, 40, 128), (92, 18, 112), (0, 60, 72),
                (14, 18, 28)],
}
VARIANTES = {   # nombre → (paleta, efectos, descripción)
    "Markai": (OSCURO, "completos", "Markai oscuro"),
    "MarkaiLigero": (OSCURO, "ligeros", "Markai oscuro, ligero"),
    "MarkaiClaro": (CLARO, "completos", "Markai claro"),
    "MarkaiClaroLigero": (CLARO, "ligeros", "Markai claro, ligero"),
}


def rgb(c):
    return "%d,%d,%d" % c


def esquema(paleta, efectos, descripcion):
    t = ["[General]", f"Description={descripcion}", f"Opacity={VELO[efectos]:.2f}",
         "Blur=" + ("true" if efectos == "completos" else "false"), ""]
    for grupo, valor in (("Background", "fondo"), ("BackgroundIntense", "fondo_intenso"), ("Foreground", "texto"),
                         ("ForegroundIntense", "texto_intenso")):
        t += [f"[{grupo}]", f"Color={rgb(paleta[valor])}", ""]
    for i, c in enumerate(paleta["normal"]):
        t += [f"[Color{i}]", f"Color={rgb(c)}", ""]
    for i, c in enumerate(paleta["intenso"]):
        t += [f"[Color{i}Intense]", f"Color={rgb(c)}", ""]
    return "\n".join(t)


def perfil(nombre, descripcion, oculto):
    t = ["[Appearance]", f"ColorScheme={nombre}", "Font=JetBrains Mono,10,-1,5,500,0,0,0,0,0,0,0,0,0,0,1", "",
         "[General]", f"Name={nombre}", "Parent=FALLBACK/"]
    if oculto:
        t.append("Hidden=true")
    t.append("")
    return "\n".join(t)


def generar(destino):
    destino = pathlib.Path(destino)
    (destino / "perfiles").mkdir(parents=True, exist_ok=True)
    (destino / "esquemas").mkdir(parents=True, exist_ok=True)
    for nombre, (paleta, efectos, descripcion) in VARIANTES.items():
        (destino / "esquemas" / f"{nombre}.colorscheme").write_text(esquema(paleta, efectos, descripcion))
        (destino / "perfiles" / f"{nombre}.profile").write_text(perfil(nombre, descripcion, nombre != "Markai"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    generar(sys.argv[1])
