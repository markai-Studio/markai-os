#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""generar.py DESTINO · dibuja el estilo de las ventanas de Markai (Kvantum): «Markai» y «MarkaiLigero» (el vidrio
oscuro) y «MarkaiClaro» y «MarkaiClaroLigero» (el vidrio claro, JC 30/11).

JC 26/11 («todo el sistema con el mismo aspecto que el panel derecho»): el vidrio de v3/cara/qml/Vidrio.qml también en
las ventanas de los programas (Qt 6 y Qt 5: Dolphin, Kate, Okular, LibreOffice con kf6, los diálogos de KDE, los menús
del clic derecho del escritorio). Kvantum (GPL-3.0+, paquete qt6-style-kvantum de Ubuntu) pinta cada pieza con un SVG;
este programa dibuja ese SVG y su configuración, con los mismos números que Vidrio.qml:

  · El fondo de la ventana (barra de herramientas, menú, la columna de Dolphin, los diálogos, el cuerpo de la
    calculadora): el tinte azul noche al 68 % (el nivel de lectura de Vidrio.qml, 66 %, y un poco más porque encima van
    botones claros) con el desenfoque de KWin detrás. Peor caso, una ventana blanca detrás: texto #F2F4F7 6,2:1 y
    secundario #D5DBE3 4,9:1; en un botón (blanco al 6 % encima), 5,3:1.
  · JC 27/11 («el centro con contenido opaco se ve viejo y feo; todo con el mismo cristal»): donde se lee (la lista de
    archivos, los textos, la pantalla de la calculadora) también es vidrio, un velo más denso encima del de la ventana
    (76 % en total: 8,4:1 en el peor caso) y con un canto de luz arriba, como una lente; los campos donde se escribe,
    88 % (13:1). Como los temas de vidrio buenos de Kvantum (KvMojave, Utterly…): la base translúcida (#RRGGBBAA)
    y no «reduce_window_opacity» (que aclara también las letras). El documento de LibreOffice y la página de Firefox
    los pinta cada programa (blancos).
  · Menús del clic derecho y globos: el mismo vidrio, al 74 % (van encima de cualquier cosa), con el filo de 1 px
    blanco al 12 % y, arriba, el canto más claro en el centro (12 → 40 → 12 %), como Vidrio.qml.
  · Lo elegido: una píldora de vidrio claro (blanco al 16 % con su filo) y el texto blanco (27/11: con la píldora
    sólida #E1E4EA y texto oscuro, la columna de Lugares de Dolphin no se leía: KF6 pinta su texto con el color normal,
    no con el de lo elegido; así se lee en todas partes: 4,8:1 en el peor caso). La selección de texto, gris
    #3E4554 con letra blanca (9,7:1). Nada azul.
  · Botones, pestañas y campos: blanco muy suave encima del vidrio (8-22 %), esquinas redondas, sin degradados.

Dos juegos:
  Markai        con el desenfoque de KWin (efectos completos)
  MarkaiLigero  sin desenfoque (efectos ligeros: KWin sin «blur» o equipo modesto): el mismo vidrio como un velo al
                93 % (Vidrio.qml sin desenfoque) y los menús igual; lo que se lee, sólido (#161A23). Cuesta lo mismo
                que una ventana opaca.
/usr/lib/markai/efectos elige uno u otro al entrar (completos o ligeros).

El claro (JC 30/11: «diseña cristal claro»): el mismo dibujo con el tinte blanco frío (250,251,254). JC 30/11
(«demasiado opaco, no cristal»): menos vidrio que antes (ventana 64 %, lo que se lee 72 %, campos 88 %, menús 62 %; antes
niebla (236,240,247) al 76/84/92/82 %), lo justo para que el texto oscuro (#0A0D17) se lea aun con una ventana negra
detrás (peor caso, los menús: 5,6:1 el texto, 4,6:1 el secundario #1E2330 y 4,6:1 los enlaces #091B47, los dos más
oscuros que antes para no subir el vidrio). Lo que en oscuro es blanco suave encima del vidrio, en claro es gris oscuro
suave (×0,6); los botones, blanco casi sólido con su filo; lo elegido, el azul claro de Markai (#2D6BD6 al 20 %) con el
texto oscuro (≥ 6:1); las casillas marcadas, el azul de Markai con la marca blanca. Sin desenfoque
(«MarkaiClaroLigero»): velo al 93 % y lo que se lee sólido (#FAFBFD).

Solo rellenos planos (sin filtros ni trazos en las piezas que se estiran; el único degradado es el canto de arriba,
horizontal, en la pieza «-top» que solo se estira a lo ancho): pesa unos KB y no deja costuras.
Coste (medido 27/11): la base translúcida no añade pasadas; KWin ya desenfocaba la ventana entera (Kvantum pide el
desenfoque para toda la ventana translúcida), así que el centro de vidrio cuesta lo mismo que el borde de vidrio.
Lo que no se dibuja aquí (flechas del árbol, agarradera de tamaño…) lo pone Kvantum de su tema de serie.
Licencia del arte que sale: CC-BY-SA-4.0 (Markai Studio); el programa, GPL-3.0-or-later.
"""
import pathlib
import re
import sys

# El vidrio de Markai: los mismos números que v3/cara/qml/Vidrio.qml y sistema/debian/tema/plasma/generar.py
VIDRIO = {"tinte": (0.04, 0.05, 0.09), "lectura": 0.66, "lectura_sin_desenfoque": 0.93}
TINTE = tuple(round(c * 255) for c in VIDRIO["tinte"])   # (10, 13, 23)
BLANCO = (255, 255, 255)
CONTENIDO = (22, 26, 35)        # #161A23: donde se lee o se escribe, sólido
PILDORA = (225, 228, 234)       # #E1E4EA: casillas y círculos marcados (con su marca #0A0D17)
ELEGIDO = 0.16                  # lo elegido en las listas: blanco al 16 % (texto blanco ≥ 4,5:1 aun con blanco detrás)
TEXTO, SECUNDARIO, OSCURO = "#F2F4F7", "#D5DBE3", "#0A0D17"
# El claro (JC 30/11): tinte blanco frío, texto oscuro y el azul de Markai en lo elegido
TINTE_CLARO = (250, 251, 254)
AZUL = (45, 107, 214)           # #2D6BD6, el azul de la esfera sobre blanco (kit)

# Lo que cambia entre el vidrio oscuro y el claro. «luz»: lo que se pinta encima del vidrio para resaltar (blanco en
# oscuro, gris oscuro en claro, con sus opacidades ×k); «boton»: relleno propio de los botones (None: la luz).
PALETAS = {
    "oscuro": {"tinte": TINTE, "luz": BLANCO, "k": 1.0, "boton": None, "eleccion": (BLANCO, ELEGIDO),
               "contenido": CONTENIDO, "pildora": f"rgb{PILDORA}", "marca": OSCURO, "casilla": "rgb(255,255,255)",
               "cursor": TEXTO, "flecha": (242, 244, 247), "canto": True, "texto": TEXTO, "secundario": SECUNDARIO},
    "claro": {"tinte": TINTE_CLARO, "luz": (10, 13, 23), "k": 0.6, "boton": (BLANCO, 0.72), "eleccion": (AZUL, 0.20),
              "contenido": (250, 251, 253), "pildora": f"rgb{AZUL}", "marca": "#FFFFFF", "casilla": "rgb(10,13,23)",
              "cursor": "#FFFFFF", "flecha": (10, 13, 23), "canto": False, "texto": "#0A0D17", "secundario": "#1E2330"},
}

# juego: opacidad TOTAL (lo que tapa de lo de detrás) de la ventana, lo que se lee, los campos y los menús; desenfoque
VENTANA = 0.68     # el cuerpo de la ventana: lectura de Vidrio.qml (0,66) + un poco por los botones claros encima
JUEGOS = {
    "Markai": {"ventana": VENTANA, "lectura": 0.76, "campo": 0.88, "menu": 0.74, "desenfoque": True},
    "MarkaiLigero": {"ventana": VIDRIO["lectura_sin_desenfoque"], "lectura": 1.0, "campo": 1.0,
                     "menu": VIDRIO["lectura_sin_desenfoque"], "desenfoque": False},
    # JC 30/11: el cristal claro. «Demasiado opaco, no cristal»: lo mínimo para 7:1 con negro detrás (menús 62 %)
    "MarkaiClaro": {"ventana": 0.56, "lectura": 0.65, "campo": 0.85, "menu": 0.55, "desenfoque": True, "paleta": "claro"},
    "MarkaiClaroLigero": {"ventana": VIDRIO["lectura_sin_desenfoque"], "lectura": 1.0, "campo": 1.0,
                          "menu": VIDRIO["lectura_sin_desenfoque"], "desenfoque": False, "paleta": "claro"},
}


def encima(total, debajo):
    """Lo que hay que pintar encima de un vidrio al `debajo` para que en total tape `total` (como Vidrio.qml)."""
    return max(0.0, 1 - (1 - total) / (1 - debajo)) if debajo < 1 else 1.0


def rgba(rgb, a):
    """#RRGGBBAA (así lee Kvantum la transparencia de sus colores; Qt usaría #AARRGGBB)."""
    return "#" + "".join(f"{c:02X}" for c in rgb) + f"{round(a * 255):02X}"

C = 16          # lado del centro de cada pieza (se estira)
piezas = []     # los <g id="..."> del SVG
_sitio = [0, 0, 0]   # x, y, alto de la fila: cada elemento en su sitio (no se pisan)


def _hueco(ancho, alto):
    """Un sitio libre en el lienzo para un elemento de ancho × alto."""
    if _sitio[0] + ancho > 1200:
        _sitio[0], _sitio[1], _sitio[2] = 0, _sitio[1] + _sitio[2] + 4, 0
    x, y = _sitio[0], _sitio[1]
    _sitio[0] += ancho + 4
    _sitio[2] = max(_sitio[2], alto)
    return x, y


def color(rgb, a):
    return f'fill="rgb{tuple(rgb)}" fill-opacity="{a:.3f}"'


def elemento(ident, ancho, alto, contenido):
    """Un elemento con su caja (un rectángulo sin pintar fija el tamaño que Kvantum escala)."""
    x, y = _hueco(ancho, alto)
    piezas.append(f'<g id="{ident}" transform="translate({x},{y})"><rect width="{ancho}" height="{alto}" '
                  f'fill="none"/>{contenido}</g>')


def marco(prefijo, F, r, relleno, a_relleno, a_borde, borde=BLANCO, canto=0.0):
    """Las nueve piezas de Kvantum (prefijo, prefijo-top, …-bottomright): relleno plano y filo de 1 px, radio r ≤ F.
    canto > 0: el filo de arriba más claro en el centro (a_borde → canto → a_borde), el canto del vidrio."""
    r = min(r, F)
    f = color(relleno, a_relleno) if a_relleno > 0 else 'fill="none"'
    b = color(borde, a_borde) if a_borde > 0 else 'fill="none"'
    q = max(r - 1, 0)
    elemento(prefijo, C, C, f'<rect width="{C}" height="{C}" {f}/>')
    if canto > 0:
        gid = f"c-{prefijo}"
        arriba = (f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="0">'
                  f'<stop offset="0" stop-color="rgb{tuple(borde)}" stop-opacity="{a_borde:.3f}"/>'
                  f'<stop offset="0.5" stop-color="rgb{tuple(borde)}" stop-opacity="{canto:.3f}"/>'
                  f'<stop offset="1" stop-color="rgb{tuple(borde)}" stop-opacity="{a_borde:.3f}"/></linearGradient></defs>'
                  f'<rect width="{C}" height="1" fill="url(#{gid})"/>')
    else:
        arriba = f'<rect width="{C}" height="1" {b}/>'
    elemento(prefijo + "-top", C, F, f'<rect width="{C}" height="{F}" {f}/>' + arriba)
    elemento(prefijo + "-bottom", C, F, f'<rect width="{C}" height="{F}" {f}/><rect y="{F - 1}" width="{C}" height="1" {b}/>')
    elemento(prefijo + "-left", F, C, f'<rect width="{F}" height="{C}" {f}/><rect width="1" height="{C}" {b}/>')
    elemento(prefijo + "-right", F, C, f'<rect width="{F}" height="{C}" {f}/><rect x="{F - 1}" width="1" height="{C}" {b}/>')
    if r == 0:
        for lado, x, y in (("topleft", 0, 0), ("topright", F - 1, 0), ("bottomleft", 0, F - 1), ("bottomright", F - 1, F - 1)):
            elemento(f"{prefijo}-{lado}", F, F, f'<rect width="{F}" height="{F}" {f}/><rect x="{x}" width="1" height="{F}" {b}/>'
                     f'<rect y="{y}" width="{F}" height="1" {b}/>')
        return
    elemento(prefijo + "-topleft", F, F,
             f'<path d="M0,{F} L0,{r} A{r},{r} 0 0 1 {r},0 L{F},0 L{F},{F} Z" {f}/>'
             f'<path d="M0,{F} L0,{r} A{r},{r} 0 0 1 {r},0 L{F},0 L{F},1 L{r},1 A{q},{q} 0 0 0 1,{r} L1,{F} Z" {b}/>')
    elemento(prefijo + "-topright", F, F,
             f'<path d="M0,0 L{F - r},0 A{r},{r} 0 0 1 {F},{r} L{F},{F} L0,{F} Z" {f}/>'
             f'<path d="M0,0 L{F - r},0 A{r},{r} 0 0 1 {F},{r} L{F},{F} L{F - 1},{F} L{F - 1},{r} A{q},{q} 0 0 0 {F - r},1 L0,1 Z" {b}/>')
    elemento(prefijo + "-bottomleft", F, F,
             f'<path d="M0,0 L{F},0 L{F},{F} L{r},{F} A{r},{r} 0 0 1 0,{F - r} Z" {f}/>'
             f'<path d="M0,0 L1,0 L1,{F - r} A{q},{q} 0 0 0 {r},{F - 1} L{F},{F - 1} L{F},{F} L{r},{F} A{r},{r} 0 0 1 0,{F - r} Z" {b}/>')
    elemento(prefijo + "-bottomright", F, F,
             f'<path d="M0,0 L{F},0 L{F},{F - r} A{r},{r} 0 0 1 {F - r},{F} L0,{F} Z" {f}/>'
             f'<path d="M{F - 1},0 L{F},0 L{F},{F - r} A{r},{r} 0 0 1 {F - r},{F} L0,{F} L0,{F - 1} L{F - r},{F - 1} A{q},{q} 0 0 0 {F - 1},{F - r} Z" {b}/>')


def plano(ident, rgb, a):
    """Solo interior (se estira): el fondo de la ventana, la barra de herramientas…"""
    elemento(ident, C, C, f'<rect width="{C}" height="{C}" {color(rgb, a)}/>' if a > 0 else "")


def flecha(ident, puntos, gris, a):
    elemento(ident, 10, 10, f'<polyline points="{puntos}" fill="none" stroke="rgb{gris}" stroke-opacity="{a:.2f}" '
                            'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>')


def dibujar(j):
    piezas.clear()
    _sitio[:] = [0, 0, 0]
    op_ventana, op_menu, con = j["ventana"], j["menu"], j["desenfoque"]
    P = PALETAS[j.get("paleta", "oscuro")]
    TINTE, L, k = P["tinte"], P["luz"], P["k"]
    canto_ = con and P["canto"]
    # La ventana: el vidrio (Kvantum la hace translúcida y pide a KWin el desenfoque detrás)
    plano("window-normal", TINTE, op_ventana)
    plano("window-normal-pattern", TINTE, 0)
    for invisible in ("toolbar-normal", "dock-normal", "splitter-normal", "scrollbargroove-normal", "titlebar-normal",
                      "titlebar-focused", "statusbar-normal", "menubar-normal", "toolbar-handle"):
        plano(invisible, TINTE, 0)
    # Menús y globos: el vidrio con su filo y, con desenfoque, el canto de luz arriba (como Vidrio.qml)
    marco("menu-normal", 8, 8, TINTE, op_menu, 0.12 * k, borde=L, canto=0.40 if canto_ else 0)
    marco("tooltip-normal", 6, 6, TINTE, op_menu, 0.12 * k, borde=L, canto=0.40 if canto_ else 0)
    # Botones (también desplegables, cabeceras con botón y botones de herramientas): vidrio un poco más claro, con el
    # canto de luz arriba (con desenfoque). Blanco al 6 % en reposo: 5,3:1 con una ventana blanca detrás.
    for estado, rel, bor in (("normal", 0.06, 0.12), ("focused", 0.11, 0.20), ("pressed", 0.16, 0.22),
                             ("toggled", 0.22, 0.28), ("disabled", 0.03, 0.07)):
        if P["boton"]:   # claro: el botón blanco casi sólido (más al pulsarlo, un poco de azul si está activado)
            relleno, a_rel = (AZUL, 0.22) if estado == "toggled" else (P["boton"][0], P["boton"][1] * (0.6 if estado == "disabled" else 1))
            marco(f"button-{estado}", 6, 6, relleno, a_rel, bor * k, borde=L)
        else:
            marco(f"button-{estado}", 6, 6, BLANCO, rel, bor, canto=min(0.5, bor + 0.16) if con else 0)
    for estado, rel, bor in (("normal", 0, 0), ("focused", 0.10, 0.14), ("pressed", 0.18, 0.20),
                             ("toggled", 0.16, 0.20), ("disabled", 0, 0)):
        marco(f"tbutton-{estado}", 5, 5, L, rel * k, bor * k, borde=L)
    # Campos de texto (y la pantalla de la calculadora): vidrio denso (88 % en total; sin desenfoque, sólido); el foco,
    # un filo blanco más claro (sin azul)
    campo = encima(j["campo"], op_ventana) if con else 1.0
    for estado, bor in (("normal", 0.14), ("focused", 0.55), ("disabled", 0.08)):
        marco(f"lineedit-{estado}", 6, 6, TINTE if con else P["contenido"], campo, bor * k,
              borde=AZUL if (estado == "focused" and P["boton"]) else L)
    # Pestañas: la elegida, una píldora suave; el marco de las pestañas, solo el filo
    for estado, rel, bor in (("normal", 0, 0), ("focused", 0.08, 0.10), ("toggled", 0.16, 0.20)):
        marco(f"tab-{estado}", 5, 5, L, rel * k, bor * k, borde=L)
    marco("tabframe-normal", 5, 6, L, 0, 0.10 * k, borde=L)
    # El marco de las listas y textos (la lente donde se lee): filo suave y, con desenfoque, el canto claro arriba
    marco("common-normal", 3, 3, L, 0, 0.10 * k, borde=L, canto=0.30 if canto_ else 0)
    marco("common-focused", 3, 3, L, 0, 0.18 * k, borde=L, canto=0.40 if canto_ else 0)
    marco("group-normal", 5, 6, L, 0.03 * k, 0.10 * k, borde=L)
    # Listas (la de Dolphin, los ajustes): pasar por encima, suave; lo elegido, la píldora clara
    eleccion, a_eleccion = P["eleccion"]
    for estado, rel, bor in (("normal", 0, 0), ("focused", 0.07, 0), ("pressed", ELEGIDO, 0.22),
                             ("toggled", ELEGIDO, 0.22)):
        if estado in ("pressed", "toggled"):
            marco(f"itemview-{estado}", 5, 5, eleccion, a_eleccion, bor * k, borde=eleccion)
        else:
            marco(f"itemview-{estado}", 5, 5, L, rel * k, bor * k, borde=L)
    # Menús: la opción bajo el ratón, píldora suave
    for prefijo in ("menuitem", "menubaritem"):
        for estado, rel in (("normal", 0), ("focused", 0.14), ("pressed", 0.18), ("toggled", 0.18)):
            if P["boton"] and estado != "normal":   # claro: la opción del menú, el azul claro de lo elegido
                marco(f"{prefijo}-{estado}", 4, 4, eleccion, a_eleccion, 0)
            else:
                marco(f"{prefijo}-{estado}", 4, 4, L, rel * k, 0)
    # Cabeceras de las columnas (vista en detalle de Dolphin)
    for estado, rel in (("normal", 0.04), ("focused", 0.08), ("pressed", 0.12), ("toggled", 0.06)):
        marco(f"header-{estado}", 2, 0, L, rel * k, 0, borde=L)
    elemento("header-separator", 1, C, f'<rect width="1" height="{C}" {color(L, 0.12 * k)}/>')
    # Barras de desplazamiento finas (aparecen al usarlas), deslizadores y progreso
    for estado, rel in (("normal", 0.30), ("focused", 0.45), ("pressed", 0.55)):
        marco(f"scrollbarslider-{estado}", 4, 4, L, rel * (1 if k == 1 else 0.8), 0, borde=L)
        marco(f"ss-{estado}", 4, 4, L, rel * 0.8 * (1 if k == 1 else 0.8), 0, borde=L)
    marco("slider-normal", 2, 2, L, 0.18 * k, 0, borde=L)
    marco("slider-toggled", 2, 2, BLANCO if k == 1 else AZUL, 0.75 if k == 1 else 1.0, 0)
    marco("slider-disabled", 2, 2, L, 0.08 * k, 0, borde=L)
    for estado, a in (("normal", 1.0), ("focused", 1.0), ("pressed", 1.0), ("disabled", 0.4)):
        elemento(f"slidercursor-{estado}", 16, 16, f'<circle cx="8" cy="8" r="7.5" fill="rgb(0,0,0)" fill-opacity="0.25"/>'
                                                   f'<circle cx="8" cy="8" r="6.5" fill="{P["cursor"]}" fill-opacity="{a}"/>'
                                                   + ('' if k == 1 else '<circle cx="8" cy="8" r="6.5" fill="none" stroke="rgb(10,13,23)" stroke-opacity="0.25"/>'))
    marco("progress-normal", 3, 3, L, 0.12 * k, 0, borde=L)
    marco("progress-pattern-normal", 3, 3, BLANCO if k == 1 else AZUL, 0.80 if k == 1 else 1.0, 0)
    marco("progress-pattern-disabled", 3, 3, L, 0.30 * k, 0, borde=L)
    elemento("splitter-grip-normal", 4, 16, "".join(f'<circle cx="2" cy="{y}" r="1" {color(L, 0.25 * k)}/>' for y in (4, 8, 12)))
    # Casillas y círculos: claros cuando están marcados (como la píldora), con el filo cuando no
    def casilla(ident, marcada, extra, a):
        base = (f'<rect x="1" y="1" width="14" height="14" rx="4" fill="{P["pildora"]}" fill-opacity="{a}"/>' if marcada else
                f'<rect x="1.5" y="1.5" width="13" height="13" rx="3.5" fill="rgb(255,255,255)" fill-opacity="{0.06 if k == 1 else 0.85}" '
                f'stroke="{P["casilla"]}" stroke-opacity="{0.55 * a * (1 if k == 1 else 0.75):.2f}" stroke-width="1.2"/>')
        elemento(ident, 16, 16, base + extra)
    visto = f'<polyline points="4.5,8.3 7,10.8 11.5,5.5" fill="none" stroke="{P["marca"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    raya = f'<rect x="4.5" y="7.2" width="7" height="1.8" rx="0.9" fill="{P["marca"]}"/>'
    for estado, a in (("normal", 1.0), ("focused", 1.0), ("pressed", 1.0), ("disabled", 0.45)):
        casilla(f"checkbox-{estado}", False, "", a)
        casilla(f"checkbox-checked-{estado}", True, visto, a)
        casilla(f"checkbox-tristate-{estado}", True, raya, a)
        elemento(f"radio-{estado}", 16, 16, f'<circle cx="8" cy="8" r="6.5" fill="rgb(255,255,255)" fill-opacity="{0.06 if k == 1 else 0.85}" '
                                            f'stroke="{P["casilla"]}" stroke-opacity="{0.55 * a * (1 if k == 1 else 0.75):.2f}" stroke-width="1.2"/>')
        elemento(f"radio-checked-{estado}", 16, 16, f'<circle cx="8" cy="8" r="7" fill="{P["pildora"]}" fill-opacity="{a}"/>'
                                                    f'<circle cx="8" cy="8" r="3" fill="{P["marca"]}"/>')
    # Flechas: un ángulo fino, como los iconos de Markai
    claro = P["flecha"]
    formas = {"down": "2,3.5 5,6.5 8,3.5", "up": "2,6.5 5,3.5 8,6.5", "left": "6.5,2 3.5,5 6.5,8",
              "right": "3.5,2 6.5,5 3.5,8", "plus": "", "minus": ""}
    for dir_, puntos in formas.items():
        for estado, a in (("normal", 0.85), ("focused", 1.0), ("pressed", 1.0), ("toggled", 1.0), ("disabled", 0.35)):
            if dir_ == "plus":
                elemento(f"arrow-plus-{estado}", 10, 10, f'<path d="M5,2 V8 M2,5 H8" stroke="rgb{claro}" stroke-opacity="{a}" '
                                                         'stroke-width="1.6" stroke-linecap="round"/>')
            elif dir_ == "minus":
                elemento(f"arrow-minus-{estado}", 10, 10, f'<path d="M2,5 H8" stroke="rgb{claro}" stroke-opacity="{a}" '
                                                          'stroke-width="1.6" stroke-linecap="round"/>')
            else:
                flecha(f"arrow-{dir_}-{estado}", puntos, claro, a)
    ancho, alto = 1200, _sitio[1] + _sitio[2] + 4
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}">\n'
            '<!-- Markai OS · el vidrio en las ventanas (generado por sistema/debian/tema/kvantum/generar.py; no editar a '
            'mano) · CC-BY-SA-4.0 Markai Studio -->\n' + "\n".join(piezas) + "\n</svg>\n")


# Programas que no se llevan bien con ventanas translúcidas (vídeo, OpenGL, navegadores con Qt WebEngine) y LibreOffice
# (pinta su propio fondo: con la ventana translúcida saldría negro): con ellos, el mismo tinte pero opaco.
OPACOS = ("kaffeine,kmplayer,subtitlecomposer,kdenlive,vlc,smplayer,smplayer2,mpv,haruna,dragon,avidemux,kamoso,"
          "QtCreator,VirtualBox,VirtualBoxVM,digikam,lyx,falkon,konqueror,kmail,akregator,soffice.bin,soffice,"
          "libreoffice,krita,obs,elisa")


def configuracion(nombre, j):
    P = PALETAS[j.get("paleta", "oscuro")]
    TINTE, TEXTO, SECUNDARIO = P["tinte"], P["texto"], P["secundario"]
    desenfoque = j["desenfoque"]
    si = "true" if desenfoque else "false"
    pct = round(j["ventana"] * 100)
    if desenfoque:   # lo que se lee: un velo encima del de la ventana hasta el total de «lectura» (vidrio, no sólido)
        base = rgba(TINTE, encima(j["lectura"], j["ventana"]))
        alterna = rgba(TINTE, encima(j["lectura"] + 0.03, j["ventana"]))
        leer = f"lo que se lee, vidrio al {round(j['lectura'] * 100)} % en total"
    elif P is PALETAS["claro"]:
        base, alterna, leer = "#FAFBFD", "#F3F5F9", "lo que se lee, sólido"
    else:
        base, alterna, leer = "#161A23", "#1B2029", "lo que se lee, sólido"
    texto = f"""# SPDX-License-Identifier: CC-BY-SA-4.0
# Markai OS · el vidrio de Markai en las ventanas (Kvantum). Generado por sistema/debian/tema/kvantum/generar.py: no
# editar a mano. Ventana al {pct} % del tinte {'con' if desenfoque else 'sin'} desenfoque de KWin; {leer}.
[%General]
author=Markai Studio
comment=El vidrio de Markai{'' if desenfoque else ' sin desenfoque (equipos modestos)'}
composite=true
translucent_windows=true
blurring={si}
popup_blurring={si}
reduce_window_opacity=0
reduce_menu_opacity=0
menu_shadow_depth=0
tooltip_shadow_depth=0
menu_blur_radius=0
tooltip_blur_radius=0
spread_menuitems=true
menu_separator_height=7
submenu_overlap=0
alt_mnemonic=true
left_tabs=false
attach_active_tab=false
embedded_tabs=false
mirror_doc_tabs=false
group_toolbar_buttons=false
merge_menubar_with_toolbar=true
toolbar_interior_spacing=2
toolbar_item_spacing=1
toolbar_separator_thickness=1
splitter_width=5
scroll_width=10
scroll_min_extent=40
scroll_arrows=false
transient_scrollbar=true
transient_groove=true
slider_width=4
slider_handle_width=16
slider_handle_length=16
check_size=16
progressbar_thickness=6
spread_progressbar=true
button_icon_size=16
small_icon_size=16
large_icon_size=32
toolbar_icon_size=22
toolbutton_style=0
combo_as_lineedit=true
combo_menu=true
combo_focus_rect=false
inline_spin_indicators=true
vertical_spin_indicators=false
groupbox_top_label=true
fill_rubberband=false
animate_states=true
tree_branch_line=false
dark_titlebar=true
respect_DE=true
click_behavior=0
layout_spacing=4
layout_margin=6
opaque={OPACOS}

[GeneralColors]
window.color=#141821
base.color={base}
alt.base.color={alterna}
button.color=#222630
light.color=#2C313C
mid.light.color=#262B35
dark.color=#05070C
mid.color=#1A1E27
highlight.color=#3E4554
inactive.highlight.color=#353B48
inactive.highlight.text.color=#FFFFFF
tooltip.base.color=#0A0D17
text.color={TEXTO}
window.text.color={TEXTO}
button.text.color={TEXTO}
disabled.text.color=#8C93A0
tooltip.text.color={TEXTO}
highlight.text.color=#FFFFFF
link.color=#C4DCF5
link.visited.color=#C9C3E6
progress.indicator.text.color={TEXTO}

[Hacks]
respect_darkness=true
blur_translucent={si}
transparent_dolphin_view=false
transparent_pcmanfm_view=false
transparent_pcmanfm_sidepane=true
transparent_ktitle_label=true
transparent_menutitle=true
transparent_arrow_button=true
no_selection_tint=true
kcapacitybar_as_progressbar=true
normal_default_pushbutton=true
iconless_pushbutton=false
iconless_menu=false
tint_on_mouseover=0
force_size_grip=false

[PanelButtonCommand]
frame=true
frame.element=button
frame.top=5
frame.bottom=5
frame.left=5
frame.right=5
interior=true
interior.element=button
indicator.size=10
indicator.element=arrow
text.normal.color={TEXTO}
text.focus.color=#FFFFFF
text.press.color=#FFFFFF
text.toggle.color=#FFFFFF
text.disabled.color=#8C93A0
text.shadow=0
text.margin=1
text.iconspacing=4
text.margin.top=1
text.margin.bottom=1
text.margin.left=4
text.margin.right=4
min_width=+0.3font
min_height=+0.3font

[PanelButtonTool]
inherits=PanelButtonCommand
frame.element=tbutton
interior.element=tbutton

[ToolbarButton]
inherits=PanelButtonTool

[Dock]
inherits=PanelButtonCommand
frame=false
interior=false

[DockTitle]
inherits=PanelButtonCommand
frame=false
interior=false
text.normal.color={SECUNDARIO}
text.focus.color={TEXTO}
text.bold=true

[IndicatorSpinBox]
inherits=PanelButtonCommand
frame=false
interior=false
indicator.element=arrow
indicator.size=10

[RadioButton]
inherits=PanelButtonCommand
frame=false
interior.element=radio
text.margin.left=2
min_height=0

[CheckBox]
inherits=PanelButtonCommand
frame=false
interior.element=checkbox
text.margin.left=2
min_height=0

[GenericFrame]
inherits=PanelButtonCommand
frame=true
interior=false
frame.element=common
interior.element=common
frame.top=3
frame.bottom=3
frame.left=3
frame.right=3

[LineEdit]
inherits=PanelButtonCommand
frame.element=lineedit
interior.element=lineedit
text.margin.left=2
text.margin.right=2

[DropDownButton]
inherits=PanelButtonCommand
indicator.element=arrow-down

[IndicatorArrow]
indicator.element=arrow
indicator.size=10

[ToolboxTab]
inherits=PanelButtonCommand

[Tab]
inherits=PanelButtonCommand
frame.element=tab
interior.element=tab
indicator.element=tab
text.normal.color={SECUNDARIO}
text.focus.color={TEXTO}
text.toggle.color=#FFFFFF
text.margin.left=8
text.margin.right=8
focusFrame=false

[TabFrame]
inherits=PanelButtonCommand
frame.element=tabframe
interior=false
frame.top=5
frame.bottom=5
frame.left=5
frame.right=5

[TabBarFrame]
inherits=GenericFrame
frame=false
interior=false

[TreeExpander]
inherits=PanelButtonCommand
frame=false
interior=false
indicator.size=10

[HeaderSection]
inherits=PanelButtonCommand
frame.element=header
interior.element=header
frame.top=2
frame.bottom=2
frame.left=2
frame.right=2
text.normal.color={SECUNDARIO}
text.focus.color={TEXTO}
text.press.color={TEXTO}
text.toggle.color={TEXTO}

[SizeGrip]
frame=false
interior=false

[Toolbar]
inherits=PanelButtonCommand
frame=false
interior=false
frame.element=toolbar
interior.element=toolbar
indicator.element=toolbar
indicator.size=5

[MenuBar]
inherits=PanelButtonCommand
frame=false
interior=false
frame.element=menubar
interior.element=menubar

[MenuBarItem]
inherits=PanelButtonCommand
frame.element=menubaritem
interior.element=menubaritem
frame.top=4
frame.bottom=4
frame.left=4
frame.right=4
text.margin.top=0
text.margin.bottom=0
min_width=0
min_height=0

[Menu]
inherits=PanelButtonCommand
frame.element=menu
interior.element=menu
frame.top=6
frame.bottom=6
frame.left=6
frame.right=6
text.normal.color={TEXTO}

[MenuItem]
inherits=PanelButtonCommand
frame=true
frame.element=menuitem
interior.element=menuitem
indicator.element=menuitem
frame.top=4
frame.bottom=4
frame.left=4
frame.right=4
text.normal.color={TEXTO}
text.focus.color=#FFFFFF
text.press.color=#FFFFFF
text.toggle.color=#FFFFFF
text.margin.top=0
text.margin.bottom=0
text.margin.left=4
text.margin.right=4
min_width=0
min_height=0

[ItemView]
inherits=PanelButtonCommand
frame.element=itemview
interior.element=itemview
frame.top=4
frame.bottom=4
frame.left=4
frame.right=4
text.normal.color={TEXTO}
text.focus.color={TEXTO}
text.press.color=#FFFFFF
text.toggle.color=#FFFFFF
text.margin.top=0
text.margin.bottom=0
text.margin.left=2
text.margin.right=2
min_width=0
min_height=0

[Splitter]
inherits=PanelButtonCommand
frame=false
interior.element=splitter
indicator.element=splitter-grip
indicator.size=16

[Scrollbar]
inherits=PanelButtonCommand
indicator.size=0

[ScrollbarSlider]
inherits=PanelButtonCommand
frame.element=scrollbarslider
interior.element=scrollbarslider
frame.top=4
frame.bottom=4
frame.left=4
frame.right=4
indicator.size=0

[ScrollbarTransientSlider]
inherits=ScrollbarSlider
frame.element=ss
interior.element=ss

[ScrollbarGroove]
inherits=PanelButtonCommand
frame=false
interior=false

[Slider]
inherits=PanelButtonCommand
frame.element=slider
interior.element=slider
frame.top=2
frame.bottom=2
frame.left=2
frame.right=2

[SliderCursor]
inherits=PanelButtonCommand
frame=false
interior.element=slidercursor

[Progressbar]
inherits=PanelButtonCommand
frame.element=progress
interior.element=progress
frame.top=3
frame.bottom=3
frame.left=3
frame.right=3
text.normal.color={TEXTO}
text.focus.color={TEXTO}
text.bold=false

[ProgressbarContents]
inherits=PanelButtonCommand
frame=true
frame.element=progress-pattern
interior.element=progress-pattern
frame.top=3
frame.bottom=3
frame.left=3
frame.right=3

[GroupBox]
inherits=GenericFrame
frame=true
frame.element=group
interior=false
frame.top=5
frame.bottom=5
frame.left=5
frame.right=5
text.bold=true

[ToolTip]
inherits=GenericFrame
frame=true
interior=true
frame.element=tooltip
interior.element=tooltip
frame.top=5
frame.bottom=5
frame.left=5
frame.right=5
text.normal.color={TEXTO}
text.margin=0

[StatusBar]
inherits=GenericFrame
frame=false
interior=false

[TitleBar]
inherits=PanelButtonCommand
frame=false
interior=false
text.normal.color={SECUNDARIO}
text.focus.color={TEXTO}

[Window]
interior=false

[WindowTranslucent]
interior=true
interior.element=window

[Dialog]
inherits=Window

[DialogTranslucent]
inherits=WindowTranslucent
"""
    if P is PALETAS["oscuro"]:
        return texto
    # El claro: el texto fuerte (elegido, pulsado, con el foco) es el oscuro, no el blanco; sus colores de Qt; barra clara
    texto = texto.replace("=#FFFFFF\n", "=#0A0D17\n").replace("dark_titlebar=true", "dark_titlebar=false")
    texto = texto.replace("comment=El vidrio de Markai", "comment=El vidrio claro de Markai")
    texto = texto.replace(f"# editar a mano. Ventana al {pct} % del tinte", f"# editar a mano. Cristal claro: ventana al {pct} % del tinte blanco frío")
    claros = f"""[GeneralColors]
window.color=#FAFBFE
base.color={base}
alt.base.color={alterna}
button.color=#F8F9FC
light.color=#FFFFFF
mid.light.color=#F3F5F9
dark.color=#9AA3B2
mid.color=#C9D0DB
highlight.color=#CEDEF7
inactive.highlight.color=#DCE6F5
inactive.highlight.text.color=#0A0D17
tooltip.base.color=#F6F8FB
text.color=#0A0D17
window.text.color=#0A0D17
button.text.color=#0A0D17
disabled.text.color=#7D8696
tooltip.text.color=#0A0D17
highlight.text.color=#0A0D17
link.color=#091B47
link.visited.color=#603896
progress.indicator.text.color=#0A0D17
"""
    return re.sub(r"\[GeneralColors\]\n(?:[^\[\n][^\n]*\n)+", claros, texto, count=1)


def main():
    destino = pathlib.Path(sys.argv[1])
    for nombre, j in JUEGOS.items():
        d = destino / nombre
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{nombre}.svg").write_text(dibujar(j))
        (d / f"{nombre}.kvconfig").write_text(configuracion(nombre, j))


if __name__ == "__main__":
    main()
