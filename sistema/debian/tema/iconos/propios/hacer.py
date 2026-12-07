#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Iconos propios de Markai (JC 30/11: «iconos estilo Markai»). Sustituyen a los de Breeze que se heredaban para
Preferencias del sistema (heredar-breeze.sh queda solo como red de seguridad para secciones de programas de fuera).

El estilo es el del tema (iconos/markai), sin inventar otro:
  · rejilla de 64 × 64, dibujo dentro de 8–56, línea de 3 (a 22 px, un píxel), puntas y esquinas redondas, curvas de
    radio 4–6, rellenos solo para puntos pequeños;
  · lo que se abre (apps y secciones de Preferencias): el cuadrado redondeado de color de las apps del dock (58 de lado,
    radio 15, degradado de arriba abajo, brillo blanco arriba y filo blanco al 18 %) con el dibujo en blanco a 0,575
    (línea de 4,6): cada sección con su forma y su color, como el resto de apps (iconos/color/hacer.py);
  · lo que es un estado o un sitio (equipos, red, volumen, batería, lugares): solo la línea, de un color, que KDE
    recolorea con el esquema (claro u oscuro; FollowsColorScheme). Fuera de KDE salen en gris medio (#6B7585: ≥ 3:1
    sobre blanco y sobre el vidrio oscuro). Lo que avisa (batería baja) va en el rojo del esquema (NegativeText).
Los nombres salen de los Icon= reales de Preferencias del sistema de Plasma 6 (systemsettings/categories y el
KPlugin/Icon de cada página) y de las apps comunes. Los alias son enlaces (como dolphin.svg → archivos.svg).
Se vuelven a hacer con:  python3 sistema/debian/tema/iconos/propios/hacer.py
Licencia del arte: CC-BY-SA-4.0 (Markai Studio).
"""
import os
import pathlib

TEMA = pathlib.Path(__file__).resolve().parent.parent / "markai"
GRIS = "#6B7585"     # el color de la línea fuera de KDE (KDE lo cambia por el del esquema)
ROJO = "#D62D3A"

# Colores (arriba, abajo): la familia de iconos/color/hacer.py y unos pocos más para que no se repitan al lado
COLOR = {
    "azul": ("#5AB0FF", "#1F5FD6"), "cian": ("#3FD6E3", "#0B79B5"), "coral": ("#FF8A73", "#D9364E"),
    "ambar": ("#FFD25C", "#F0870F"), "gris": ("#9AA3B2", "#4A5263"), "grafito": ("#454B57", "#15171C"),
    "violeta": ("#B297FF", "#6544E0"), "indigo": ("#6E8BFF", "#3A3FD1"), "cielo": ("#8EC2F2", "#2F5FB8"),
    "pizarra": ("#AEB7C6", "#4F5869"), "verde": ("#5FD88A", "#1E9E55"), "rosa": ("#FF8AC2", "#D63A86"),
    "turquesa": ("#4FE0C0", "#0E9C86"), "naranja": ("#FFAE5C", "#E8590F"), "rojo": ("#FF7A7A", "#D62D3A"),
}

# Dibujos de línea (64 × 64). «currentColor» en un relleno = punto macizo.
P = 'fill="currentColor" stroke="none"'
D = {
    "apariencia": f'<circle cx="32" cy="32" r="22"/><path d="M32 10a22 22 0 0 0 0 44z" {P}/>',
    "colores": f'<path d="M32 9C19 9 9 19 9 31c0 12 9 22 21 22 4 0 5-3 3-6-2-3 0-7 4-7h6c7 0 12-5 12-11C55 18 45 9 32 9z"/>'
               f'<circle cx="20" cy="29" r="3.2" {P}/><circle cx="28" cy="19" r="3.2" {P}/>'
               f'<circle cx="40" cy="19" r="3.2" {P}/><circle cx="46" cy="29" r="3.2" {P}/>',
    "estilo-apps": '<rect x="8" y="12" width="48" height="40" rx="6"/><path d="M8 23h48"/><circle cx="22" cy="37.5" r="6"/>'
                   '<rect x="34" y="32" width="13" height="11" rx="2"/>',
    "estilo-plasma": '<rect x="7" y="11" width="50" height="42" rx="6"/><path d="M7 20h50"/>'
                     '<rect x="20" y="40" width="24" height="6" rx="3"/>',
    "letra": '<path d="M8 50L22 14l14 36M13 38h18"/><circle cx="46" cy="42" r="7"/><path d="M53 33v17"/>',
    "iconos": '<rect x="10" y="10" width="19" height="19" rx="5"/><rect x="35" y="10" width="19" height="19" rx="5"/>'
              '<rect x="10" y="35" width="19" height="19" rx="5"/><rect x="35" y="35" width="19" height="19" rx="9.5"/>',
    "cursores": '<path d="M19 9v40l10-9 7 15 6-3-7-14h13z"/>',
    "inicio": f'<path d="M32 10a22 22 0 1 1-22 22"/><circle cx="32" cy="32" r="7" {P}/>',
    "decoraciones": f'<rect x="8" y="12" width="48" height="40" rx="6"/><path d="M8 25h48"/>'
                    f'<circle cx="16" cy="18.5" r="2.2" {P}/><circle cx="23" cy="18.5" r="2.2" {P}/>'
                    f'<circle cx="30" cy="18.5" r="2.2" {P}/>',
    "fondo": '<rect x="8" y="12" width="48" height="40" rx="6"/><path d="M8 44l14-13 10 9 8-6 16 13"/>'
             '<circle cx="42" cy="24" r="4"/>',
    "campana": '<path d="M19 42V29a13 13 0 0 1 26 0v13l4 5H15z"/><path d="M27 51a5 5 0 0 0 10 0"/><path d="M32 11v5"/>',
    "persona": '<circle cx="32" cy="22" r="10"/><path d="M13 53a19 19 0 0 1 38 0"/>',
    # Personalización (la categoría): la persona con un brillo (VM 2912: no el mismo que Usuarios)
    "personalizar": '<circle cx="26" cy="21" r="9"/><path d="M9 53a17 17 0 0 1 29-12"/>'
                    '<path d="M47 32c1 6 3 8 9 9-6 1-8 3-9 9-1-6-3-8-9-9 6-1 8-3 9-9z"/>',
    "personas": '<circle cx="24" cy="23" r="8"/><path d="M8 51a16 16 0 0 1 32 0"/><path d="M38 15.5a8 8 0 1 1 3 15"/>'
                '<path d="M44 36a16 16 0 0 1 12 15"/>',
    "idioma": '<path d="M9 15a5 5 0 0 1 5-5h24a5 5 0 0 1 5 5v14a5 5 0 0 1-5 5H23l-8 7v-7h-1a5 5 0 0 1-5-5z"/>'
              '<path d="M19 28l7-13 7 13M21.5 24h9"/><path d="M47 22h3a5 5 0 0 1 5 5v13a5 5 0 0 1-5 5h-1v7l-8-7H31a5 5 0 0 1-5-4"/>',
    "reloj": '<circle cx="32" cy="32" r="22"/><path d="M32 18v14l9 6"/>',
    "teclado": f'<rect x="6" y="16" width="52" height="32" rx="6"/>'
               + "".join(f'<circle cx="{x}" cy="{y}" r="2" {P}/>' for y in (25, 32) for x in (15, 23, 31, 39, 47))
               + '<path d="M22 40h20"/>',
    "comando": '<path d="M24 24h16v16H24z"/><path d="M24 24v-5a5 5 0 1 0-5 5z"/><path d="M40 24v-5a5 5 0 1 1 5 5z"/>'
               '<path d="M24 40v5a5 5 0 1 1-5-5z"/><path d="M40 40v5a5 5 0 1 0 5-5z"/>',
    "raton": '<rect x="18" y="8" width="28" height="48" rx="14"/><path d="M32 15v9"/>',
    "touchpad": '<rect x="8" y="12" width="48" height="40" rx="6"/><path d="M8 40h48M32 40v12"/>',
    "pantalla": '<rect x="7" y="10" width="50" height="35" rx="5"/><path d="M23 54h18M32 45v9"/>',
    "luna": '<path d="M45 41A19 19 0 0 1 24 12a21 21 0 1 0 21 29z"/><path d="M45 12v8M41 16h8"/>',
    "dia-noche": f'<circle cx="32" cy="32" r="13"/><path d="M32 19a13 13 0 0 0 0 26z" {P}/>'
                 '<path d="M32 8v4M32 52v4M8 32h4M52 32h4M15 15l3 3M46 46l3 3M15 49l3-3M46 18l3-3"/>',
    "altavoz": '<path d="M10 25h9l13-11v36L19 39h-9z"/><path d="M41 24a11 11 0 0 1 0 16"/><path d="M47 17a20 20 0 0 1 0 30"/>',
    "energia": '<rect x="7" y="19" width="43" height="26" rx="6"/><path d="M55 28v8"/><path d="M31 23l-7 10h9l-7 10"/>',
    "accesibilidad": f'<circle cx="32" cy="32" r="23"/><circle cx="32" cy="19" r="3.5" {P}/>'
                     '<path d="M19 27l13 3 13-3M32 30v8l-6 11M32 38l6 11"/>',
    "bluetooth": '<path d="M21 21l22 21-11 10V12l11 10-22 21"/>',
    "wifi": f'<path d="M9 26a33 33 0 0 1 46 0"/><path d="M17 34a22 22 0 0 1 30 0"/><path d="M25 42a11 11 0 0 1 14 0"/>'
            f'<circle cx="32" cy="50" r="3.5" {P}/>',
    "nodos": '<circle cx="32" cy="13" r="6"/><circle cx="13" cy="49" r="6"/><circle cx="51" cy="49" r="6"/>'
             '<path d="M29 18.5l-13 25M35 18.5l13 25M19 49h26"/>',
    "intermediario": '<circle cx="11" cy="32" r="5"/><rect x="23" y="21" width="18" height="22" rx="5"/>'
                     '<circle cx="53" cy="32" r="5"/><path d="M16 32h7M41 32h7"/>',
    "impresora": f'<path d="M18 22V9h28v13"/><rect x="7" y="22" width="50" height="22" rx="5"/>'
                 f'<path d="M18 36h28v19H18z"/><circle cx="47" cy="30" r="2.2" {P}/>',
    "disco": f'<rect x="7" y="16" width="50" height="32" rx="6"/><path d="M7 36h50"/>'
             f'<circle cx="47" cy="42" r="2.2" {P}/><circle cx="39" cy="42" r="2.2" {P}/>',
    "disco-salud": '<rect x="7" y="9" width="50" height="24" rx="5"/><path d="M7 25h50"/>'
                   '<path d="M7 47h12l5-8 7 14 5-10h21"/>',
    "escudo": '<path d="M32 8l21 7v15c0 13-9 22-21 26-12-4-21-13-21-26V15z"/><path d="M23 32l6 6 12-12"/>',
    "muro": '<rect x="7" y="13" width="50" height="38" rx="4"/><path d="M7 26h50M7 38h50M24 13v13M40 13v13M16 26v12'
            'M32 26v12M48 26v12M24 38v13M40 38v13"/>',
    "candado": '<rect x="13" y="28" width="38" height="27" rx="6"/><path d="M21 28v-7a11 11 0 0 1 22 0v7"/><path d="M32 38v7"/>',
    "actualizar": '<path d="M50 28A19 19 0 0 0 16 20"/><path d="M14 36a19 19 0 0 0 34 8"/><path d="M15 10v10h10"/>'
                  '<path d="M49 54V44H39"/>',
    "apps-defecto": '<rect x="9" y="9" width="19" height="19" rx="5"/><rect x="36" y="9" width="19" height="19" rx="5"/>'
                    '<rect x="9" y="36" width="19" height="19" rx="5"/>'
                    '<path d="M45.5 34l3.2 6.5 7.2 1-5.2 5 1.2 7.2-6.4-3.4-6.4 3.4 1.2-7.2-5.2-5 7.2-1z"/>',
    "asociar": '<path d="M38 8H17a4 4 0 0 0-4 4v40a4 4 0 0 0 4 4h30a4 4 0 0 0 4-4V21z"/><path d="M38 8v13h13"/>'
               '<path d="M22 40h18M34 34l6 6-6 6"/>',
    "nube": '<path d="M19 47a11 11 0 0 1-1-22 15 15 0 0 1 29-3 12 12 0 0 1 0 25z"/>',
    "nube-persona": '<path d="M19 47a11 11 0 0 1-1-22 15 15 0 0 1 29-3 12 12 0 0 1 0 25z"/><circle cx="32" cy="31" r="5"/>'
                    '<path d="M24 47a8 8 0 0 1 16 0"/>',
    "conectar": '<rect x="5" y="12" width="34" height="25" rx="4"/><path d="M14 46h16M22 37v9"/>'
                '<rect x="42" y="22" width="17" height="31" rx="4"/><path d="M48 47h5"/>',
    "lupa": '<circle cx="27" cy="27" r="16"/><path d="M39 39l14 14"/>',
    "lupa-documento": '<path d="M30 56H17a4 4 0 0 1-4-4V12a4 4 0 0 1 4-4h20l11 11v9"/><path d="M37 8v11h11"/>'
                      '<circle cx="42" cy="42" r="8"/><path d="M48 48l7 7"/>',
    "salir": '<path d="M30 10H15a4 4 0 0 0-4 4v36a4 4 0 0 0 4 4h15"/><path d="M26 32h28M46 24l8 8-8 8"/>',
    "servicios": '<circle cx="32" cy="32" r="13"/><circle cx="32" cy="32" r="5"/>'
                 '<path d="M32 8v6M32 50v6M8 32h6M50 32h6M15 15l4 4M45 45l4 4M15 49l4-4M45 19l4-4"/>',
    "arrancar": '<circle cx="32" cy="32" r="23"/><path d="M27 21l15 11-15 11z"/>',
    "ventanas": '<path d="M15 38h-3a4 4 0 0 1-4-4V13a4 4 0 0 1 4-4h26a4 4 0 0 1 4 4v3"/>'
                '<rect x="22" y="22" width="34" height="32" rx="4"/><path d="M22 31h34"/>',
    "ventana-ajustes": f'<rect x="8" y="12" width="48" height="40" rx="6"/><path d="M8 22h48"/>'
                       f'<path d="M16 33h32M16 43h32"/><circle cx="25" cy="33" r="3.5" {P}/><circle cx="39" cy="43" r="3.5" {P}/>',
    "tarjetas": '<rect x="5" y="20" width="15" height="24" rx="3"/><rect x="24" y="14" width="16" height="36" rx="3"/>'
                '<rect x="44" y="20" width="15" height="24" rx="3"/>',
    "escritorios": '<rect x="8" y="11" width="21" height="18" rx="3"/><rect x="35" y="11" width="21" height="18" rx="3"/>'
                   '<rect x="8" y="35" width="21" height="18" rx="3"/><rect x="35" y="35" width="21" height="18" rx="3"/>',
    "brillos": '<path d="M27 9c2 10 6 14 16 16-10 2-14 6-16 16-2-10-6-14-16-16 10-2 14-6 16-16z"/>'
               '<path d="M47 37c1 5 3 7 8 8-5 1-7 3-8 8-1-5-3-7-8-8 5-1 7-3 8-8z"/>',
    "movimiento": '<circle cx="40" cy="32" r="15"/><path d="M8 24h14M4 32h14M8 40h14"/>',
    "bordes": '<rect x="8" y="12" width="48" height="40" rx="6"/><path d="M38 22h10v10M48 22L36 34"/>',
    "tocar": '<path d="M28 55V25a4 4 0 0 1 8 0v14h7a6 6 0 0 1 6 6v10"/><path d="M21 22a11 11 0 0 1 22 0"/>',
    "capas": '<path d="M32 9l23 11-23 11L9 20z"/><path d="M9 32l23 11 23-11"/><path d="M9 43l23 11 23-11"/>',
    "interruptores": f'<rect x="8" y="13" width="48" height="17" rx="8.5"/><circle cx="47.5" cy="21.5" r="4.5" {P}/>'
                     '<rect x="8" y="35" width="48" height="17" rx="8.5"/><circle cx="16.5" cy="43.5" r="4.5"/>',
    "tableta": '<rect x="7" y="17" width="38" height="32" rx="5"/><path d="M38 44L54 13"/><path d="M36 50l2-6"/>',
    "mando": f'<path d="M20 20h24a12 12 0 0 1 12 12v5a8 8 0 0 1-14 5l-4-5H26l-4 5a8 8 0 0 1-14-5v-5a12 12 0 0 1 12-12z"/>'
             f'<path d="M20 26v8M16 30h8"/><circle cx="42" cy="27.5" r="2.3" {P}/><circle cx="47" cy="32.5" r="2.3" {P}/>',
    "rayo": '<path d="M36 7L15 36h15l-4 21 23-31H34z"/>',
    "opinion": '<path d="M11 14a5 5 0 0 1 5-5h32a5 5 0 0 1 5 5v22a5 5 0 0 1-5 5H28l-10 9v-9h-2a5 5 0 0 1-5-5z"/>'
               '<path d="M32 34l-7-7a4.2 4.2 0 0 1 7-5 4.2 4.2 0 0 1 7 5z"/>',
    "nota": '<path d="M26 46V14l24-6v32"/><circle cx="20" cy="46" r="6"/><circle cx="44" cy="40" r="6"/>',
    "enchufe": '<path d="M24 8v12M40 8v12"/><path d="M17 20h30v9a15 15 0 0 1-30 0z"/><path d="M32 44v12"/>',
    "chip": '<rect x="17" y="17" width="30" height="30" rx="4"/><rect x="26" y="26" width="12" height="12" rx="2"/>'
            '<path d="M24 8v9M32 8v9M40 8v9M24 47v9M32 47v9M40 47v9M8 24h9M8 32h9M8 40h9M47 24h9M47 32h9M47 40h9"/>',
    "web-lupa": '<circle cx="27" cy="27" r="18"/><ellipse cx="27" cy="27" rx="7" ry="18"/><path d="M9 27h36"/>'
                '<path d="M41 41l13 13"/>',
    # apps
    "bolsa": '<path d="M13 22h38l-3 32H16z"/><path d="M24 28v-9a8 8 0 0 1 16 0v9"/>',
    "captura": '<path d="M9 21v-7a5 5 0 0 1 5-5h7M43 9h7a5 5 0 0 1 5 5v7M55 43v7a5 5 0 0 1-5 5h-7M21 55h-7a5 5 0 0 1-5-5v-7"/>'
               '<circle cx="32" cy="32" r="9"/>',
    "calculadora": f'<rect x="13" y="7" width="38" height="50" rx="7"/><rect x="20" y="14" width="24" height="10" rx="2"/>'
                   + "".join(f'<circle cx="{x}" cy="{y}" r="2.4" {P}/>' for y in (33, 41, 49) for x in (22, 32, 42)),
    "fotos": '<path d="M16 14V12a4 4 0 0 1 4-4h32a4 4 0 0 1 4 4v28a4 4 0 0 1-4 4h-2"/>'
             '<rect x="8" y="20" width="42" height="36" rx="4"/><path d="M8 48l12-11 9 8 7-5 14 12"/>',
    "caja": '<path d="M10 22l6-12h32l6 12v28a4 4 0 0 1-4 4H14a4 4 0 0 1-4-4z"/><path d="M10 22h44"/>'
            '<path d="M30 22v5h4v5h-4v5h4v5"/>',
    "anillos": '<circle cx="32" cy="32" r="23"/><circle cx="32" cy="32" r="10"/><path d="M32 9v13M41 38l11 8M23 38l-11 8"/>',
    "grafica": '<rect x="7" y="10" width="50" height="44" rx="6"/><path d="M14 42l9-11 8 7 9-15 10 9"/>',
    "menu-lapiz": '<path d="M11 17h28M11 29h28M11 41h14"/><path d="M33 53l2-8 14-14 6 6-14 14z"/>',
    "particiones": '<circle cx="32" cy="32" r="23"/><path d="M32 32V9M32 32l20 11"/>',
    "texto": '<path d="M38 8H17a4 4 0 0 0-4 4v40a4 4 0 0 0 4 4h30a4 4 0 0 0 4-4V21z"/><path d="M38 8v13h13"/>'
             '<path d="M21 31h22M21 39h22M21 47h13"/>',
    "hoja": '<path d="M38 8H17a4 4 0 0 0-4 4v40a4 4 0 0 0 4 4h30a4 4 0 0 0 4-4V21z"/><path d="M38 8v13h13"/>'
            '<path d="M21 29h22v19H21zM21 38.5h22M32 29v19"/>',
    "presentacion": '<path d="M38 8H17a4 4 0 0 0-4 4v40a4 4 0 0 0 4 4h30a4 4 0 0 0 4-4V21z"/><path d="M38 8v13h13"/>'
                    '<path d="M23 48v-8M32 48V31M41 48V36"/>',
    "documento": '<path d="M38 8H17a4 4 0 0 0-4 4v40a4 4 0 0 0 4 4h30a4 4 0 0 0 4-4V21z"/><path d="M38 8v13h13"/>',
    "sobre": '<rect x="7" y="13" width="50" height="38" rx="6"/><path d="M8 17l24 18 24-18"/>',
    "cono": '<path d="M26 11h12l11 38H15z"/><path d="M22 26h20M19 37h26"/><path d="M8 50h48"/>',
    "cartera": '<path d="M48 19V15a4 4 0 0 0-4-4H13a6 6 0 0 0-6 6"/><rect x="7" y="17" width="48" height="36" rx="6"/>'
               '<path d="M57 29H45a6 6 0 0 0 0 12h12z"/>',
    # equipos, estados y lugares (línea)
    "ssd": '<rect x="7" y="16" width="50" height="32" rx="6"/><path d="M16 25h11v14H16zM33 25h11v14H33z"/>',
    "usb": '<rect x="19" y="22" width="26" height="34" rx="5"/><path d="M24 22V8h16v14"/><path d="M29 13h1M34 13h1"/>',
    "optico": f'<circle cx="32" cy="32" r="23"/><circle cx="32" cy="32" r="7"/><path d="M42 18a17 17 0 0 1 6 8"/>',
    "discos": f'<rect x="7" y="9" width="50" height="20" rx="5"/><rect x="7" y="35" width="50" height="20" rx="5"/>'
              f'<circle cx="47" cy="19" r="2.2" {P}/><circle cx="47" cy="45" r="2.2" {P}/>',
    "cable": '<path d="M14 16h36v22h-8v8H22v-8h-8z"/><path d="M23 24v6M29 24v6M35 24v6M41 24v6"/><path d="M32 46v10"/>',
    "avion": '<path d="M32 7c2 0 3.5 2 3.5 5v12l18 10v6l-18-5v11l6 4v5l-9.5-2-9.5 2v-5l6-4V35l-18 5v-6l18-10V12c0-3 1.5-5 3.5-5z"/>',
    "auriculares": '<path d="M11 42v-8a21 21 0 0 1 42 0v8"/><rect x="8" y="36" width="11" height="18" rx="4"/>'
                   '<rect x="45" y="36" width="11" height="18" rx="4"/>',
    "microfono": '<rect x="23" y="7" width="18" height="30" rx="9"/><path d="M14 30a18 18 0 0 0 36 0"/><path d="M32 48v9"/>',
    "tarjeta-sonido": f'<rect x="6" y="16" width="52" height="30" rx="5"/><path d="M14 46v6M22 46v6M30 46v6"/>'
                      f'<circle cx="44" cy="31" r="7"/><circle cx="44" cy="31" r="2" {P}/><path d="M14 26h12M14 34h8"/>',
    "caja-altavoz": f'<rect x="15" y="7" width="34" height="50" rx="7"/><circle cx="32" cy="38" r="10"/>'
                    f'<circle cx="32" cy="19" r="4"/><circle cx="32" cy="38" r="2.5" {P}/>',
    "reciente": '<path d="M12 32a20 20 0 1 0 6-14"/><path d="M10 10v9h9"/><path d="M32 21v11l8 5"/>',
    "servidor": f'<rect x="9" y="9" width="46" height="19" rx="4"/><rect x="9" y="36" width="46" height="19" rx="4"/>'
                f'<circle cx="18" cy="18.5" r="2.4" {P}/><circle cx="18" cy="45.5" r="2.4" {P}/>'
                '<path d="M38 18.5h9M38 45.5h9"/>',
    "globo": '<circle cx="32" cy="32" r="22"/><ellipse cx="32" cy="32" rx="9" ry="22"/><path d="M10 32h44"/>',
    "flecha-abajo": '<path d="M32 10v32M20 30l12 12 12-12M14 53h36"/>',
    "imagen": '<rect x="8" y="12" width="48" height="40" rx="6"/><path d="M8 44l14-13 10 9 8-6 16 13"/>'
              '<circle cx="42" cy="24" r="4"/>',
    "play": '<path d="M22 13l26 19-26 19z"/>',
    "plantilla": '<rect x="10" y="10" width="44" height="44" rx="5" stroke-dasharray="6 6"/><path d="M22 28h20M22 38h12"/>',
    "escaner": '<path d="M9 36h46v12a4 4 0 0 1-4 4H13a4 4 0 0 1-4-4z"/><path d="M14 36l5-20h26l5 20"/><path d="M44 44h4"/>',
    "compartir": f'<circle cx="46" cy="14" r="7"/><circle cx="18" cy="32" r="7"/><circle cx="46" cy="50" r="7"/>'
                 '<path d="M24 28l16-10M24 36l16 10"/>',
}
# Los de la papelera, los mismos del dock (iconos/color/linea)
LINEA = pathlib.Path(__file__).resolve().parent.parent / "color" / "linea"


def de_linea(nombre):
    import re
    t = (LINEA / f"{nombre}.svg").read_text()
    return re.search(r'<g class="ColorScheme-Text"[^>]*>(.*)</g>', t, re.S).group(1)


D["papelera"] = de_linea("papelera")
D["papelera-llena"] = de_linea("papelera-llena")

CARPETA = '<path d="M8 18a4 4 0 0 1 4-4h12l5 5h23a4 4 0 0 1 4 4v23a4 4 0 0 1-4 4H12a4 4 0 0 1-4-4z"/><path d="M8 26h48"/>'

# Secciones de Preferencias (color): dibujo, color, nombres (el primero es el archivo; los demás, enlaces)
PREFERENCIAS = [
    ("apariencia", "violeta", ["preferences-desktop-theme-global", "preferences-desktop-theme"]),
    ("colores", "coral", ["preferences-desktop-color"]),
    ("estilo-apps", "indigo", ["preferences-desktop-theme-applications"]),
    ("estilo-plasma", "azul", ["preferences-desktop-plasma-theme"]),
    ("letra", "pizarra", ["preferences-desktop-font"]),
    ("iconos", "ambar", ["preferences-desktop-icons"]),
    ("cursores", "grafito", ["preferences-desktop-cursors", "preferences-cursors"]),
    ("inicio", "indigo", ["preferences-system-splash"]),
    ("decoraciones", "pizarra", ["preferences-desktop-theme-windowdecorations"]),
    ("fondo", "turquesa", ["preferences-desktop-wallpaper"]),
    ("campana", "rojo", ["preferences-desktop-notification-bell", "preferences-desktop-notification"]),
    ("persona", "azul", ["preferences-system-users", "user-identity"]),
    ("personalizar", "rosa", ["preferences-desktop-user"]),
    ("personas", "azul", ["system-users"]),
    ("idioma", "cian", ["preferences-desktop-locale"]),
    ("reloj", "naranja", ["preferences-system-time"]),
    ("teclado", "gris", ["preferences-desktop-keyboard"]),
    ("comando", "grafito", ["preferences-desktop-keyboard-shortcut"]),
    ("raton", "gris", ["preferences-desktop-mouse"]),
    ("touchpad", "pizarra", ["preferences-desktop-touchpad"]),
    ("pantalla", "azul", ["preferences-desktop-display", "preferences-desktop-display-randr"]),
    ("luna", "indigo", ["redshift-status-on", "preferences-desktop-display-nightcolor"]),
    ("dia-noche", "naranja", ["lighttable"]),
    ("altavoz", "rosa", ["preferences-desktop-sound"]),
    ("energia", "verde", ["preferences-system-power-management", "preferences-system-power"]),
    ("accesibilidad", "azul", ["preferences-desktop-accessibility"]),
    ("bluetooth", "azul", ["preferences-system-bluetooth"]),
    ("wifi", "cielo", ["preferences-system-network", "preferences-system-network-wireless"]),
    ("nodos", "cian", ["preferences-system-network-connection"]),
    ("intermediario", "turquesa", ["preferences-system-network-proxy"]),
    ("impresora", "gris", ["preferences-devices-printer"]),
    ("disco", "pizarra", ["preferences-system-disks"]),
    ("disco-salud", "verde", ["preferences-smart-status"]),
    ("escudo", "indigo", ["preferences-security", "preferences-system-privacy"]),
    ("muro", "coral", ["preferences-security-firewall"]),
    ("candado", "ambar", ["preferences-desktop-user-password", "system-lock-screen"]),
    ("actualizar", "azul", ["system-software-update"]),
    ("apps-defecto", "ambar", ["preferences-desktop-default-applications"]),
    ("asociar", "pizarra", ["preferences-desktop-filetype-association"]),
    ("nube-persona", "cian", ["preferences-online-accounts"]),
    ("lupa", "gris", ["preferences-desktop-search", "plasma-search", "krunner"]),
    ("lupa-documento", "pizarra", ["preferences-desktop-baloo"]),
    ("salir", "grafito", ["preferences-system-login", "system-log-out"]),
    ("servicios", "gris", ["preferences-system-session-services"]),
    ("arrancar", "verde", ["system-run"]),
    ("ventanas", "indigo", ["preferences-system-windows"]),
    ("ventana-ajustes", "violeta", ["preferences-system-windows-actions"]),
    ("tarjetas", "cielo", ["preferences-system-tabbox"]),
    ("escritorios", "indigo", ["preferences-desktop-virtual"]),
    ("brillos", "violeta", ["preferences-desktop-effects"]),
    ("movimiento", "rosa", ["preferences-desktop-animations"]),
    ("bordes", "pizarra", ["preferences-desktop-gestures-screenedges"]),
    ("tocar", "gris", ["preferences-desktop-gestures-touch", "preferences-desktop-touchscreen"]),
    ("capas", "turquesa", ["preferences-desktop-activities", "preferences-activities"]),
    ("interruptores", "cielo", ["preferences-desktop"]),
    ("tableta", "pizarra", ["preferences-desktop-tablet"]),
    ("mando", "violeta", ["preferences-desktop-gaming"]),
    ("rayo", "ambar", ["preferences-desktop-thunderbolt"]),
    ("opinion", "rosa", ["preferences-desktop-feedback"]),
    ("nota", "rosa", ["preferences-desktop-multimedia"]),
    ("enchufe", "gris", ["preferences-desktop-peripherals"]),
    ("chip", "grafito", ["preferences-devices-cpu"]),
    ("web-lupa", "cian", ["preferences-web-browser-shortcuts"]),
]
# Apps comunes (color)
APPS = [
    ("bolsa", "cian", ["org.kde.discover", "plasmadiscover", "system-software-install"]),
    ("captura", "coral", ["org.kde.spectacle", "spectacle", "accessories-screenshot"]),
    ("calculadora", "naranja", ["org.kde.kcalc", "kcalc", "accessories-calculator"]),
    ("fotos", "turquesa", ["org.kde.gwenview", "gwenview", "image-viewer"]),
    ("caja", "ambar", ["org.kde.ark", "ark", "utilities-file-archiver"]),
    ("anillos", "violeta", ["org.kde.filelight", "filelight"]),
    ("grafica", "verde", ["org.kde.plasma-systemmonitor", "plasma-systemmonitor", "utilities-system-monitor", "ksysguard"]),
    ("menu-lapiz", "indigo", ["org.kde.kmenuedit", "kmenuedit"]),
    ("particiones", "pizarra", ["org.kde.partitionmanager", "partitionmanager"]),
    ("conectar", "turquesa", ["org.kde.kdeconnect.app", "org.kde.kdeconnect", "kdeconnect", "kdeconnect-app"]),
    ("pantalla", "azul", ["kscreen", "org.kde.kscreen"]),
    ("texto", "azul", ["libreoffice-writer"]),
    ("hoja", "verde", ["libreoffice-calc"]),
    ("presentacion", "naranja", ["libreoffice-impress"]),
    ("documento", "pizarra", ["libreoffice-startcenter", "libreoffice-main"]),
    ("sobre", "cielo", ["thunderbird", "org.mozilla.Thunderbird", "internet-mail"]),
    ("cono", "naranja", ["vlc", "org.videolan.VLC"]),
    ("play", "indigo", ["org.kde.haruna", "haruna"]),
    ("escaner", "verde", ["org.kde.skanpage", "skanpage"]),
    ("impresora", "gris", ["org.kde.print-manager", "print-manager", "kde-print-queue"]),
    ("cartera", "ambar", ["kwalletmanager", "org.kde.kwalletmanager", "org.kde.kwalletmanager5"]),
]

# Equipos (línea)
EQUIPOS = [
    ("disco", ["drive-harddisk", "drive-harddisk-root", "drive-harddisk-system"]),
    ("ssd", ["drive-harddisk-solidstate"]),
    ("usb", ["drive-removable-media", "drive-removable-media-usb", "drive-removable-media-usb-pendrive", "media-flash"]),
    ("optico", ["drive-optical", "media-optical"]),
    ("discos", ["drive-multidisk"]),
    ("impresora", ["printer"]),
    ("pantalla", ["video-display", "computer"]),
    ("teclado", ["input-keyboard", "input-keyboard-virtual"]),
    ("raton", ["input-mouse"]),
    ("touchpad", ["input-touchpad"]),
    ("mando", ["input-gaming", "input-gamepad"]),
    ("tableta", ["input-tablet"]),
    ("auriculares", ["audio-headphones", "audio-headset"]),
    ("caja-altavoz", ["audio-speakers"]),
    ("tarjeta-sonido", ["audio-card"]),
    ("microfono", ["audio-input-microphone"]),
    ("chip", ["cpu"]),
    ("cable", ["network-card"]),
    ("conectar", ["smartphone", "phone"]),
]
# Lugares (línea): los que faltaban y las carpetas con su seña dentro
LUGARES = [
    ("papelera", ["user-trash"]),
    ("papelera-llena", ["user-trash-full"]),
    ("pantalla", ["user-desktop"]),
    ("reciente", ["folder-recent", "document-open-recent"]),
    ("servidor", ["network-server"]),
    ("nodos", ["network-workgroup"]),
]
SENAS = [   # carpeta con la seña dentro
    ("documento", ["folder-documents"]),
    ("flecha-abajo", ["folder-download", "folder-downloads"]),
    ("nota", ["folder-music"]),
    ("imagen", ["folder-pictures", "folder-images"]),
    ("play", ["folder-videos", "folder-video"]),
    ("plantilla", ["folder-templates"]),
    ("compartir", ["folder-publicshare"]),
    ("pantalla", ["folder-desktop"]),
    ("globo", ["folder-remote", "folder-network"]),
    ("nube", ["folder-cloud"]),
]

APP = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<!-- Markai OS · {nombre} (iconos/propios/hacer.py) · CC-BY-SA-4.0 Markai Studio -->
<defs>
<linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{arriba}"/><stop offset="1" stop-color="{abajo}"/></linearGradient>
<linearGradient id="b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".32"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient>
</defs>
<rect x="3" y="3" width="58" height="58" rx="15" fill="url(#f)"/>
<rect x="3" y="3" width="58" height="58" rx="15" fill="url(#b)"/>
<rect x="3.5" y="3.5" width="57" height="57" rx="14.5" fill="none" stroke="#fff" stroke-opacity=".18"/>
<g transform="translate(13.6 13.6) scale(.575)" fill="none" stroke="#fff" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round">{dibujo}</g>
</svg>
"""
LIN = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><!-- Markai OS · {nombre} (iconos/propios/hacer.py) · CC-BY-SA-4.0 Markai Studio --><style id="current-color-scheme">.ColorScheme-Text{{color:{gris}}}.ColorScheme-NegativeText{{color:{rojo}}}</style><g class="ColorScheme-Text" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">{dibujo}</g></svg>
"""


def escribir(carpeta, nombres, texto):
    """El primero de `nombres` es el archivo; los demás, enlaces a él (en la misma carpeta)."""
    d = TEMA / carpeta
    d.mkdir(parents=True, exist_ok=True)
    principal = d / f"{nombres[0]}.svg"
    if principal.is_symlink():   # antes era un enlace (folder-music.svg → carpeta.svg): no escribir a través de él
        principal.unlink()
    principal.write_text(texto)
    for alias in nombres[1:]:
        a = d / f"{alias}.svg"
        if a.is_symlink() or a.exists():
            a.unlink()
        os.symlink(principal.name, a)
    return len(nombres)


def app(nombre, color):
    arriba, abajo = COLOR[color]
    return APP.format(nombre=nombre, arriba=arriba, abajo=abajo, dibujo=D[nombre].replace("currentColor", "#fff"))


def linea(nombre, dibujo=None):
    return LIN.format(nombre=nombre, gris=GRIS, rojo=ROJO, dibujo=dibujo if dibujo is not None else D[nombre])


def sena(nombre):
    """La carpeta con la seña dentro, a un tercio y con la línea un poco más fina (se lee a 22 px)."""
    return CARPETA + (f'<g transform="translate(32 38.5) scale(.34) translate(-32 -32)" stroke-width="7">{D[nombre]}</g>')


# Estados (línea): wifi por niveles, bluetooth, volumen y batería
TENUE = 'stroke-opacity=".3"'
ARCOS = ['<path d="M25 42a11 11 0 0 1 14 0"', '<path d="M17 34a22 22 0 0 1 30 0"', '<path d="M9 26a33 33 0 0 1 46 0"']
PUNTO = f'<circle cx="32" cy="50" r="3.5" {P}/>'
TACHADO = '<path d="M12 10l40 44"/>'


def wifi(n, tachado=False):
    """n arcos encendidos de 3 (los demás, tenues)."""
    return PUNTO + "".join(a + ("/>" if i < n else f" {TENUE}/>") for i, a in enumerate(ARCOS)) + (TACHADO if tachado else "")


ALTAVOZ = '<path d="M8 25h9l13-11v36L17 39H8z"/>'
ONDAS = ['<path d="M38 26a8 8 0 0 1 0 12"', '<path d="M44 20a16 16 0 0 1 0 24"', '<path d="M50 14a24 24 0 0 1 0 36"']


def volumen(n):
    if n < 0:
        return ALTAVOZ + '<path d="M40 25l14 14M54 25L40 39"/>'
    return ALTAVOZ + "".join(o + ("/>" if i < n else f" {TENUE}/>") for i, o in enumerate(ONDAS))


def bateria(nivel, cargando=False):
    """Pila tumbada con el relleno según el nivel (0–100); baja (≤ 10), en el rojo del esquema; cargando, con el rayo al lado."""
    ancho = 40 if not cargando else 32
    dentro = ancho - 8
    w = round(dentro * nivel / 100, 1)
    rel = ""
    if nivel > 0:
        clase = ' class="ColorScheme-NegativeText"' if nivel <= 10 and not cargando else ""
        rel = f'<rect x="10" y="26" width="{max(w, 2)}" height="12" rx="1.5" fill="currentColor" stroke="none"{clase}/>'
    t = f'<rect x="6" y="22" width="{ancho}" height="20" rx="5"/><path d="M{6 + ancho + 4} 28v8"/>' + rel
    if cargando:
        t += '<path d="M56 21l-6 11h7l-6 11"/>'
    return t


def estados():
    n = 0
    niveles = {0: 0, 20: 1, 25: 1, 40: 2, 50: 2, 60: 3, 75: 3, 80: 3, 100: 3}
    n += escribir("status", ["network-wireless", "network-wireless-signal-excellent", "network-wireless-connected",
                             "network-wireless-activated"], linea("wifi", wifi(3)))
    for nombre, k in (("good", 3), ("ok", 2), ("low", 1), ("weak", 1), ("none", 0)):
        n += escribir("status", [f"network-wireless-signal-{nombre}"], linea("wifi", wifi(k)))
    for pct, k in niveles.items():
        nombres = [f"network-wireless-{pct}", f"network-wireless-{pct}-locked"]
        nombres += [f"network-wireless-connected-{pct:02d}"] if pct in (0, 25, 50, 75, 100) else []
        n += escribir("status", nombres, linea("wifi", wifi(k)))
    n += escribir("status", ["network-wireless-disconnected", "network-wireless-offline", "network-wireless-acquiring",
                             "network-wireless-off"], linea("wifi", wifi(0, True)))
    n += escribir("status", ["network-wired", "network-wired-activated", "network-connect"], linea("cable"))
    n += escribir("status", ["network-wired-disconnected", "network-disconnect", "network-offline"],
                  linea("cable", D["cable"] + TACHADO))
    n += escribir("status", ["network-flightmode-on", "airplane-mode"], linea("avion"))
    n += escribir("status", ["bluetooth", "bluetooth-active", "network-bluetooth", "network-bluetooth-activated"],
                  linea("bluetooth"))
    n += escribir("status", ["bluetooth-disabled", "network-bluetooth-inactive", "bluetooth-inactive"],
                  linea("bluetooth", f'<g {TENUE}>{D["bluetooth"]}</g>' + TACHADO))
    n += escribir("status", ["audio-volume-high", "audio-volume-high-danger", "audio-volume-overamplified"],
                  linea("altavoz", volumen(3)))
    n += escribir("status", ["audio-volume-medium"], linea("altavoz", volumen(2)))
    n += escribir("status", ["audio-volume-low"], linea("altavoz", volumen(1)))
    n += escribir("status", ["audio-volume-muted", "audio-volume-off"], linea("altavoz", volumen(-1)))
    n += escribir("status", ["audio-input-microphone-muted", "microphone-sensitivity-muted"],
                  linea("microfono", D["microfono"] + TACHADO))
    for nivel in range(0, 101, 10):
        n += escribir("status", [f"battery-{nivel:03d}"], linea("bateria", bateria(nivel)))
        n += escribir("status", [f"battery-{nivel:03d}-charging"], linea("bateria", bateria(nivel, True)))
    for nombre, nivel in (("full", 100), ("good", 70), ("low", 30), ("caution", 10), ("empty", 0)):
        n += escribir("status", [f"battery-{nombre}"], linea("bateria", bateria(nivel)))
        n += escribir("status", [f"battery-{nombre}-charging"], linea("bateria", bateria(nivel, True)))
    n += escribir("status", ["battery", "battery-missing"], linea("bateria", bateria(0)))
    n += escribir("status", ["battery-ac-adapter", "ac-adapter"], linea("enchufe"))
    return n


def main():
    total = 0
    for dibujo, color, nombres in PREFERENCIAS:
        total += escribir("preferences", nombres, app(dibujo, color))
    # «Apps y ventanas» de Preferencias: la rejilla de las apps (la del dock)
    a = TEMA / "preferences" / "applications-all.svg"
    if a.is_symlink() or a.exists():
        a.unlink()
    os.symlink("../apps/aplicaciones.svg", a)
    total += 1
    for dibujo, color, nombres in APPS:
        total += escribir("apps", nombres, app(dibujo, color))
    for dibujo, nombres in EQUIPOS:
        total += escribir("devices", nombres, linea(dibujo))
    for dibujo, nombres in LUGARES:
        total += escribir("places", nombres, linea(dibujo))
    for dibujo, nombres in SENAS:
        total += escribir("places", nombres, linea(dibujo, sena(dibujo)))
    total += estados()
    print(f"{total} nombres")


if __name__ == "__main__":
    main()
