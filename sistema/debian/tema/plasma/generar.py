#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""generar.py DESTINO [--claro] · dibuja los fondos del estilo de Plasma «markai» (barra, dock, menús, avisos, globos de ayuda).

JC 24/11 («la barra de arriba es negra con media luz, el dock oscuro y la ventana nueva azul… deben hablar el mismo
idioma», «un tris más de transparencia, como unas gafas»): el vidrio de Markai, el mismo de v3/cara/qml/Vidrio.qml
(panel, modo agente, barra y dock). Tinte azul noche (VIDRIO["tinte"]) y, con el desenfoque de KWin detrás:
  · la barra de arriba (widgets/panel-background.svg), que lleva letras: al nivel de lectura, 66 % (antes 72–84 % gris
    MÁS el efecto «contraste» de KWin, que aplanaba y apagaba el fondo: de ahí la «media luz»). Detrás de ella solo
    está el fondo de pantalla: el blanco y el gris de Plasma (200,200,206) quedan a ≥ 4,5:1 con los nueve fondos.
  · menús, avisos, globos y OSD (volumen, brillo; pueden caer encima de una ventana blanca): también al 66 % (JC 26/11:
    «todo el sistema con el mismo aspecto que el panel derecho»; antes 80 %). El gris de Plasma pasa a #D5DBE3, el
    secundario de Vidrio.qml, que con una ventana blanca detrás queda a 4,6:1 (el blanco, 5,8:1).
  · la barra de arriba lleva además el brillo de Vidrio.qml (blanco al 7 % arriba que se apaga hacia abajo).
Una línea de luz de 1 px arriba (el canto), un borde blanco casi invisible y esquinas redondas. Sombra suave y negra.
Las ventanas de los programas llevan el mismo vidrio con Kvantum (sistema/debian/tema/kvantum/generar.py).
Los números de VIDRIO son los de Vidrio.qml (prueba_cara.py comprueba que sean los mismos).

Con --claro, el cristal claro (JC 30/11: «diseña cristal claro»; tema «markai-claro»): el mismo dibujo con el tinte
blanco frío de VIDRIO_CLARO (250,251,254) al 62 % (JC 30/11: «demasiado opaco, no cristal»; antes niebla (236,240,247)
al 74 %). 62 % es lo mínimo para que el texto oscuro se lea aun con una ventana negra detrás: 7:1 el texto #0A0D17 y
4,8:1 el secundario #1E2330 (oscurecido para no subir el vidrio). Con desenfoque, todas las piezas llevan el brillo de
cristal (blanco al 10 % arriba que se apaga) y el canto de luz blanco; el filo oscuro casi invisible en vez del blanco,
la sombra más suave y los resaltes en gris oscuro muy suave; lo elegido en el lanzador, el azul claro de Markai. Cuesta
lo mismo.

Tres juegos, los elige Plasma solo:
  translucent/  vidrio (con el desenfoque de KWin detrás): efectos completos.
  solid/        casi opaco (93 %, como Vidrio.qml sin desenfoque): cuando KWin no tiene desenfoque.
  opaque/ y la raíz: opaco del todo, sin compositor.
Además, los resaltes (widgets/tasks.svg: la app activa en el dock; widgets/viewitem.svg: lo elegido en el lanzador):
blanco suave al 8-18 %, en vez de los bloques grises de Breeze.
Solo SVG con rellenos (sin trazos: un trazo agranda la pieza medio píxel y deja costuras): pesa unos KB, nítido a
cualquier escala. Probado en la VM (01/11): sin costuras, esquinas limpias, sombra suave.
"""
import pathlib
import sys

# El vidrio de Markai: los mismos números que v3/cara/qml/Vidrio.qml (tinte = Qt.rgba(0.04, 0.05, 0.09); lectura con
# y sin desenfoque)
VIDRIO = {"tinte": (0.04, 0.05, 0.09), "lectura": 0.66, "lectura_sin_desenfoque": 0.93}
ARRIBA = ABAJO = tuple(round(c * 255) for c in VIDRIO["tinte"])
# El cristal claro (--claro): tinte blanco frío, filo oscuro y sombra más suave. JC 30/11 («demasiado opaco, no
# cristal»): 62 % y no 74 %; con el tinte casi blanco, el mínimo para 7:1 con negro detrás. Sin desenfoque, 93 %.
VIDRIO_CLARO = {"tinte": (250, 251, 254), "lectura": 0.55, "lectura_sin_desenfoque": 0.93}
OSCURO = {"tinte": ARRIBA, "filo": "#fff", "sombra": 1.0}
CLARO = {"tinte": VIDRIO_CLARO["tinte"], "filo": "rgb(10, 13, 23)", "sombra": 0.7}

# pieza: (carpeta/archivo, radio, sombra, margen del contenido, fuerza de la sombra)
PIEZAS = {
    "panel": ("widgets/panel-background.svg", 22, 22, 4, 0.40),
    "dialogo": ("dialogs/background.svg", 16, 26, 8, 0.45),
    "globo": ("widgets/tooltip.svg", 10, 16, 6, 0.40),
    "fondo": ("widgets/background.svg", 16, 20, 8, 0.35),
}
# juego: (opacidad de la barra de arriba, opacidad de menús/avisos/globos, luz del canto, borde)
JUEGOS = {
    "translucent": (VIDRIO["lectura"], VIDRIO["lectura"], 0.16, 0.12),
    "solid": (VIDRIO["lectura_sin_desenfoque"], VIDRIO["lectura_sin_desenfoque"], 0.12, 0.12),
    "opaque": (1.0, 1.0, 0.12, 0.12),
}


def rgba(c, a):
    return f"stop-color:rgb{c};stop-opacity:{a:.3f}"


# El brillo de Vidrio.qml (blanco al 7 % arriba que se apaga): solo en la barra de arriba, que se estira a lo alto.
# En claro (JC 30/11, «que se vea cristal»), blanco al 10 % en todas las piezas con desenfoque: solo aclara, el texto
# oscuro se lee igual o mejor.
BRILLO = 0.07
BRILLO_CLARO = 0.10


def marco(radio, sombra, margen, fuerza, op_arriba, op_abajo, luz, borde, brillo=0.0, paleta=OSCURO):
    R, S, C = radio, sombra, 32
    fuerza *= paleta["sombra"]  # C: tamaño del centro (se estira)
    T = S + R                   # grosor de cada pieza de sombra (S fuera, R debajo del cristal, transparente)
    piezas = []
    defs = [
        f'<linearGradient id="v" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="{rgba(paleta["tinte"], op_arriba)}"/>'
        f'<stop offset="1" style="{rgba(paleta["tinte"], op_abajo)}"/></linearGradient>',
        f'<linearGradient id="b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="{brillo}"/>'
        '<stop offset="0.7" stop-color="#fff" stop-opacity="0"/></linearGradient>',
    ]
    b_ = '<rect width="{}" height="{}" fill="url(#b)"/>' if brillo else ""
    arriba = abajo = f"rgb{tuple(paleta['tinte'])}"

    def g(ident, x, y, contenido):
        piezas.append(f'<g id="{ident}" transform="translate({x},{y})">{contenido}</g>')

    # Solo rellenos, nada de trazos: un trazo hace la pieza medio píxel más grande y deja costuras entre piezas
    luz_ = f'fill="#fff" fill-opacity="{luz}"'
    borde_ = f'fill="{paleta["filo"]}" fill-opacity="{borde}"'
    vidrio_a = f'fill="{arriba}" fill-opacity="{op_arriba}"'
    vidrio_b = f'fill="{abajo}" fill-opacity="{op_abajo}"'
    r1 = R - 1
    # El cristal: las 9 piezas, en (0,0). Arriba el canto con luz; a los lados y abajo, el borde casi invisible.
    g("topleft", 0, 0,
      f'<path d="M0,{R} A{R},{R} 0 0 1 {R},0 L{R},{R} Z" {vidrio_a}/>'
      f'<path d="M0,{R} A{R},{R} 0 0 1 {R},0 L{R},1 A{r1},{r1} 0 0 0 1,{R} Z" {luz_}/>')
    g("top", R, 0, f'<rect width="{C}" height="{R}" {vidrio_a}/><rect width="{C}" height="1" {luz_}/>')
    g("topright", R + C, 0,
      f'<path d="M0,0 A{R},{R} 0 0 1 {R},{R} L0,{R} Z" {vidrio_a}/>'
      f'<path d="M0,0 A{R},{R} 0 0 1 {R},{R} L{r1},{R} A{r1},{r1} 0 0 0 0,1 Z" {luz_}/>')
    g("left", 0, R, f'<rect width="{R}" height="{C}" fill="url(#v)"/>{b_.format(R, C)}<rect width="1" height="{C}" {borde_}/>')
    g("center", R, R, f'<rect width="{C}" height="{C}" fill="url(#v)"/>{b_.format(C, C)}')
    g("right", R + C, R, f'<rect width="{R}" height="{C}" fill="url(#v)"/>{b_.format(R, C)}<rect x="{r1}" width="1" height="{C}" {borde_}/>')
    g("bottomleft", 0, R + C,
      f'<path d="M0,0 L{R},0 L{R},{R} A{R},{R} 0 0 1 0,0 Z" {vidrio_b}/>'
      f'<path d="M0,0 A{R},{R} 0 0 0 {R},{R} L{R},{r1} A{r1},{r1} 0 0 1 1,0 Z" {borde_}/>')
    g("bottom", R, R + C, f'<rect width="{C}" height="{R}" {vidrio_b}/><rect y="{r1}" width="{C}" height="1" {borde_}/>')
    g("bottomright", R + C, R + C,
      f'<path d="M0,0 L{R},0 A{R},{R} 0 0 1 0,{R} Z" {vidrio_b}/>'
      f'<path d="M{R},0 A{R},{R} 0 0 1 0,{R} L0,{r1} A{r1},{r1} 0 0 0 {r1},0 Z" {borde_}/>')
    # Bordes estirados, no repetidos: repetir piezas semitransparentes deja costuras más claras cada 32 px (visto en la VM)
    piezas.append(f'<rect id="hint-stretch-borders" x="8" y="{2 * R + C + 4}" width="2" height="2" fill="#f0f" opacity="0.001"/>')
    # Márgenes del contenido (lo que Plasma deja libre dentro del cristal)
    for lado in ("top", "bottom", "left", "right"):
        piezas.append(f'<rect id="hint-{lado}-margin" x="0" y="{2 * R + C + 4}" width="{margen}" height="{margen}" '
                      f'fill="#f0f" opacity="0.001"/>')

    # La sombra: 8 piezas en (X, 0); por dentro transparente (el cristal deja ver lo que tiene detrás)
    X = 2 * R + C + 40
    k = R / T
    caida = [(0, 1), (0.25, 0.56), (0.5, 0.25), (0.75, 0.06), (1, 0)]  # suave, casi gaussiana

    def radial(ident, cx, cy):
        stops = f'<stop offset="0" stop-opacity="0"/><stop offset="{k - 0.001:.4f}" stop-opacity="0"/>'
        stops += "".join(f'<stop offset="{k + (1 - k) * t:.4f}" stop-opacity="{fuerza * f:.3f}"/>' for t, f in caida)
        defs.append(f'<radialGradient id="{ident}" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="{T}">{stops}'
                    '</radialGradient>')

    def lineal(ident, x1, y1, x2, y2):  # de fuera (x1,y1) al canto del cristal (x2,y2)
        stops = "".join(f'<stop offset="{t:.4f}" stop-opacity="{fuerza * f:.3f}"/>' for t, f in caida)
        defs.append(f'<linearGradient id="{ident}" gradientUnits="userSpaceOnUse" x1="{x2}" y1="{y2}" x2="{x1}" '
                    f'y2="{y1}">{stops}</linearGradient>')

    vacio = 'fill="#000" fill-opacity="0.004" opacity="0.001"'
    radial("s-tl", T, T); radial("s-tr", 0, T); radial("s-bl", T, 0); radial("s-br", 0, 0)
    lineal("s-t", 0, 0, 0, S); lineal("s-b", 0, T, 0, R); lineal("s-l", 0, 0, S, 0); lineal("s-r", T, 0, R, 0)
    g("shadow-topleft", X, 0, f'<rect width="{T}" height="{T}" fill="url(#s-tl)"/>')
    g("shadow-top", X + T, 0, f'<rect width="{C}" height="{S}" fill="url(#s-t)"/><rect y="{S}" width="{C}" height="{R}" {vacio}/>')
    g("shadow-topright", X + T + C, 0, f'<rect width="{T}" height="{T}" fill="url(#s-tr)"/>')
    g("shadow-left", X, T, f'<rect width="{S}" height="{C}" fill="url(#s-l)"/><rect x="{S}" width="{R}" height="{C}" {vacio}/>')
    g("shadow-center", X + T, T, f'<rect width="{C}" height="{C}" {vacio}/>')
    g("shadow-right", X + T + C, T, f'<rect width="{R}" height="{C}" {vacio}/><rect x="{R}" width="{S}" height="{C}" fill="url(#s-r)"/>')
    g("shadow-bottomleft", X, T + C, f'<rect width="{T}" height="{T}" fill="url(#s-bl)"/>')
    g("shadow-bottom", X + T, T + C, f'<rect width="{C}" height="{R}" {vacio}/><rect y="{R}" width="{C}" height="{S}" fill="url(#s-b)"/>')
    g("shadow-bottomright", X + T + C, T + C, f'<rect width="{T}" height="{T}" fill="url(#s-br)"/>')
    # Cuánto sale la sombra por cada lado (lo demás queda debajo del cristal)
    Y = 2 * T + C + 8
    piezas.append(f'<rect id="shadow-hint-top-margin" x="{X}" y="{Y}" width="2" height="{S}" fill="#f0f" opacity="0.001"/>')
    piezas.append(f'<rect id="shadow-hint-bottom-margin" x="{X + 4}" y="{Y}" width="2" height="{S}" fill="#f0f" opacity="0.001"/>')
    piezas.append(f'<rect id="shadow-hint-left-margin" x="{X + 8}" y="{Y}" width="{S}" height="2" fill="#f0f" opacity="0.001"/>')
    piezas.append(f'<rect id="shadow-hint-right-margin" x="{X + 8}" y="{Y + 4}" width="{S}" height="2" fill="#f0f" opacity="0.001"/>')

    ancho = X + 2 * T + C + 8
    alto = Y + S + 8
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}">\n'
            f'<!-- Markai OS · cristal {"claro" if paleta is CLARO else "oscuro"} (generado por sistema/debian/tema/plasma/generar.py; no editar a mano) -->\n'
            f'<defs>{"".join(defs)}</defs>\n' + "\n".join(piezas) + "\n</svg>\n")


# Resaltes: la app activa en el dock y lo elegido en el lanzador y los menús. Blanco suave sobre el cristal, nada de
# bloques grises; «atención» en Sabbia (el color de aviso del kit). (prefijo: (color RGB, opacidad, luz del canto))
TAREAS = {"normal": ((255, 255, 255), 0.0, 0.0), "hover": ((255, 255, 255), 0.08, 0.10),
          "focus": ((255, 255, 255), 0.14, 0.22), "minimized": ((255, 255, 255), 0.04, 0.0),
          "attention": ((216, 195, 160), 0.30, 0.30), "progress": ((255, 255, 255), 0.12, 0.0)}
VISTA = {"normal": ((255, 255, 255), 0.0, 0.0), "hover": ((255, 255, 255), 0.08, 0.0),
         "selected": ((255, 255, 255), 0.14, 0.0), "selected+hover": ((255, 255, 255), 0.18, 0.0)}
# En claro: gris oscuro muy suave (el blanco no se vería) y lo elegido en el lanzador, el azul claro de Markai (#2D6BD6
# al 18 %, con el texto oscuro encima: 11:1)
TAREAS_CLARO = {"normal": ((10, 13, 23), 0.0, 0.0), "hover": ((10, 13, 23), 0.06, 0.0),
                "focus": ((10, 13, 23), 0.11, 0.0), "minimized": ((10, 13, 23), 0.03, 0.0),
                "attention": ((216, 195, 160), 0.45, 0.0), "progress": ((45, 107, 214), 0.18, 0.0)}
VISTA_CLARO = {"normal": ((10, 13, 23), 0.0, 0.0), "hover": ((10, 13, 23), 0.06, 0.0),
               "selected": ((45, 107, 214), 0.18, 0.0), "selected+hover": ((45, 107, 214), 0.24, 0.0)}


def resaltes(estados, radio, margen):
    """Un marco plano y redondo por estado («focus-topleft», «focus-top»…), solo con rellenos."""
    R, C = radio, 16
    piezas = []
    for n, (prefijo, (color, op, luz)) in enumerate(estados.items()):
        y0 = n * (2 * R + C + 8)
        f = f'fill="rgb{color}" fill-opacity="{op}"'
        l = f'fill="#fff" fill-opacity="{luz}"'
        def g(ident, x, y, contenido):
            piezas.append(f'<g id="{prefijo}-{ident}" transform="translate({x},{y0 + y})">{contenido}</g>')
        g("topleft", 0, 0, f'<path d="M0,{R} A{R},{R} 0 0 1 {R},0 L{R},{R} Z" {f}/>')
        g("top", R, 0, f'<rect width="{C}" height="{R}" {f}/><rect width="{C}" height="1" {l}/>')
        g("topright", R + C, 0, f'<path d="M0,0 A{R},{R} 0 0 1 {R},{R} L0,{R} Z" {f}/>')
        g("left", 0, R, f'<rect width="{R}" height="{C}" {f}/>')
        g("center", R, R, f'<rect width="{C}" height="{C}" {f}/>')
        g("right", R + C, R, f'<rect width="{R}" height="{C}" {f}/>')
        g("bottomleft", 0, R + C, f'<path d="M0,0 L{R},0 L{R},{R} A{R},{R} 0 0 1 0,0 Z" {f}/>')
        g("bottom", R, R + C, f'<rect width="{C}" height="{R}" {f}/>')
        g("bottomright", R + C, R + C, f'<path d="M0,0 L{R},0 A{R},{R} 0 0 1 0,{R} Z" {f}/>')
        for lado in ("top", "bottom", "left", "right"):
            piezas.append(f'<rect id="{prefijo}-hint-{lado}-margin" x="{2 * R + C + 8}" y="{y0}" width="{margen}" '
                          f'height="{margen}" fill="#f0f" opacity="0.001"/>')
    piezas.append(f'<rect id="hint-stretch-borders" x="{2 * R + C + 20}" y="0" width="2" height="2" opacity="0.001"/>')
    ancho, alto = 2 * R + C + 30, len(estados) * (2 * R + C + 8)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}">\n'
            '<!-- Markai OS · resaltes (generado por generar.py; no editar a mano) -->\n' + "\n".join(piezas) + "\n</svg>\n")


def cabecera(paleta):
    """widgets/plasmoidheading.svg (lupa 4, punto 5): la cabecera y el pie de las ventanitas de la bandeja (volumen,
    red, historial de avisos). La de Breeze pinta una franja maciza con el color Header encima del vidrio; aquí es
    transparente, con solo la raya de 1 px del filo (tinta al 12 % en claro, blanco al 12 % en oscuro): debajo de la
    cabecera y encima del pie."""
    R, C = 4, 16
    raya = f'fill="{paleta["filo"]}" fill-opacity="0.12"'
    nada = 'fill="#000" fill-opacity="0.004" opacity="0.001"'
    piezas = []
    for n, prefijo in enumerate(("header", "footer")):
        y0 = n * (2 * R + C + 8)
        def g(ident, x, y, contenido):
            piezas.append(f'<g id="{prefijo}-{ident}" transform="translate({x},{y0 + y})">{contenido}</g>')
        arriba = f'<rect y="0" width="{{}}" height="1" {raya}/>' if prefijo == "footer" else ""
        abajo = f'<rect y="{R - 1}" width="{{}}" height="1" {raya}/>' if prefijo == "header" else ""
        g("topleft", 0, 0, f'<rect width="{R}" height="{R}" {nada}/>' + arriba.format(R))
        g("top", R, 0, f'<rect width="{C}" height="{R}" {nada}/>' + arriba.format(C))
        g("topright", R + C, 0, f'<rect width="{R}" height="{R}" {nada}/>' + arriba.format(R))
        g("left", 0, R, f'<rect width="{R}" height="{C}" {nada}/>')
        g("center", R, R, f'<rect width="{C}" height="{C}" {nada}/>')
        g("right", R + C, R, f'<rect width="{R}" height="{C}" {nada}/>')
        g("bottomleft", 0, R + C, f'<rect width="{R}" height="{R}" {nada}/>' + abajo.format(R))
        g("bottom", R, R + C, f'<rect width="{C}" height="{R}" {nada}/>' + abajo.format(C))
        g("bottomright", R + C, R + C, f'<rect width="{R}" height="{R}" {nada}/>' + abajo.format(R))
        for lado in ("top", "bottom", "left", "right"):
            piezas.append(f'<rect id="{prefijo}-hint-{lado}-margin" x="{2 * R + C + 8}" y="{y0}" width="{R}" '
                          f'height="{R}" fill="#f0f" opacity="0.001"/>')
    piezas.append(f'<rect id="hint-stretch-borders" x="{2 * R + C + 20}" y="0" width="2" height="2" opacity="0.001"/>')
    ancho, alto = 2 * R + C + 30, 2 * (2 * R + C + 8)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}">\n'
            '<!-- Markai OS · cabecera de las ventanitas, transparente (generado por generar.py; no editar a mano) -->\n'
            + "\n".join(piezas) + "\n</svg>\n")


def main():
    destino = pathlib.Path(sys.argv[1])
    claro = "--claro" in sys.argv[2:]
    paleta = CLARO if claro else OSCURO
    juegos = JUEGOS
    if claro:   # el mismo reparto, con los niveles del claro; el canto de luz blanco, más fuerte (sobre blanco casi no se ve)
        juegos = {"translucent": (VIDRIO_CLARO["lectura"], VIDRIO_CLARO["lectura"], 0.70, 0.10),
                  "solid": (VIDRIO_CLARO["lectura_sin_desenfoque"], VIDRIO_CLARO["lectura_sin_desenfoque"], 0.40, 0.10),
                  "opaque": (1.0, 1.0, 0.40, 0.10)}
    for juego, (op_barra, op_resto, luz, borde) in juegos.items():
        for nombre, (ruta, radio, sombra, margen, fuerza) in PIEZAS.items():
            op = op_barra if nombre == "panel" else op_resto   # el vidrio es plano: la misma opacidad arriba y abajo
            if claro:
                brillo = BRILLO_CLARO if juego == "translucent" else 0.0
            else:
                brillo = BRILLO if nombre == "panel" and juego == "translucent" else 0.0
            svg = marco(radio, sombra, margen, fuerza, op, op, luz, borde, brillo, paleta)
            for base in ([juego] + ([""] if juego == "opaque" else [])):
                archivo = destino / base / ruta
                archivo.parent.mkdir(parents=True, exist_ok=True)
                archivo.write_text(svg)
        # la cabecera de las ventanitas: transparente en todos los juegos (nunca la franja de Breeze)
        for base in ([juego] + ([""] if juego == "opaque" else [])):
            (destino / base / "widgets").mkdir(parents=True, exist_ok=True)
            (destino / base / "widgets/plasmoidheading.svg").write_text(cabecera(paleta))
    (destino / "widgets/tasks.svg").write_text(resaltes(TAREAS_CLARO if claro else TAREAS, 12, 4))
    (destino / "widgets/viewitem.svg").write_text(resaltes(VISTA_CLARO if claro else VISTA, 8, 6))


if __name__ == "__main__":
    main()
