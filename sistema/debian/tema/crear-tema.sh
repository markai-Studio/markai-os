#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# crear-tema.sh DESTINO · monta el kit de diseño de Markai OS (tema/kit, aprobado por JC el 29/10) dentro del sistema:
# arranque, entrada, escritorio, fondos, letra e iconos. Regla de oro del kit: Debian y KDE no se ven en ninguna pantalla.
# DESTINO es el tema con la forma de los de Debian (desktop-base), para que sus «alternativas» apunten a lo nuestro.
set -euo pipefail
ORIGEN="$(cd "$(dirname "$0")" && pwd)"
K="$ORIGEN/kit"
T="$1"

# 0 · Lo de Debian y KDE que se ve (fondos, arranques, entradas, temas de escritorio): fuera, y que ninguna
#     actualización lo vuelva a poner (dpkg no instala lo que encaja aquí).
install -D -m 644 /dev/stdin /etc/dpkg/dpkg.cfg.d/markai-sin-marcas <<'REGLAS'
path-exclude=/usr/share/wallpapers/*
path-exclude=/usr/share/desktop-base/*-theme/*
path-exclude=/usr/share/desktop-base/debian-logos/*
path-exclude=/usr/share/plymouth/themes/*
path-include=/usr/share/plymouth/themes/details/*
path-include=/usr/share/plymouth/themes/text/*
path-exclude=/usr/share/sddm/themes/debian-*
path-exclude=/usr/share/plasma/look-and-feel/org.debian.desktop/*
REGLAS
find /usr/share/wallpapers -mindepth 1 -maxdepth 1 -exec rm -rf {} +
find /usr/share/desktop-base -mindepth 1 -maxdepth 1 -name '*-theme' ! -type l ! -path "$T" -exec rm -rf {} +
rm -rf /usr/share/desktop-base/debian-logos /usr/share/sddm/themes/debian-* /usr/share/plasma/look-and-feel/org.debian.desktop
find /usr/share/plymouth/themes -mindepth 1 -maxdepth 1 ! -name details ! -name text ! -name default.plymouth -exec rm -rf {} +

# 1 · Letra del sistema: Schibsted Grotesk para todo y JetBrains Mono para datos (las dos SIL OFL 1.1)
install -d /usr/share/fonts/truetype/markai
install -m 644 "$K"/tipografia/*.ttf "$K/tipografia/OFL.txt" /usr/share/fonts/truetype/markai/
fc-cache -f /usr/share/fonts/truetype/markai >/dev/null

# 2 · Fondos: los nueve aprobados por JC y ninguno más (06/11: fuera los de la v1). El de escritorio, entrada y
# bloqueo es «Contraluz», su favorito. Cada uno en 16:9 y 16:10; Plasma elige el más parecido a la pantalla.
fondo() {  # carpeta · nombre que se ve · archivo del kit · (opcional) archivo del kit para el aspecto claro
  local d="/usr/share/wallpapers/$1" tam f
  # Con el cuarto dato, el paquete cambia solo con el aspecto (Plasma 6): images/ es el claro e images_dark/ el oscuro
  local claro="${4:-}" oscuro="images"
  install -d "$d/contents/images"
  if [[ -n $claro ]]; then oscuro="images_dark"; install -d "$d/contents/images_dark"; fi
  for tam in 1920x1080 1920x1200 2560x1600 3840x2160; do
    f="$K/fondos/markai-os_$3_$tam.jpg"
    [[ -f "$f" ]] && install -m 644 "$f" "$d/contents/$oscuro/$tam.jpg"
    if [[ -n $claro ]]; then
      f="$K/fondos/markai-os_${claro}_$tam.jpg"
      [[ -f "$f" ]] && install -m 644 "$f" "$d/contents/images/$tam.jpg"
    fi
  done
  # Plasma 6 solo lista los paquetes que dicen «KPackageStructure: Wallpaper/Images»; sin eso el fondo no sale en
  # el diálogo de «Fondo de pantalla» (JC 01/12: «Markai» desaparecía de la lista al elegir otro).
  printf '{\n  "KPackageStructure": "Wallpaper/Images",\n  "KPlugin": { "Id": "%s", "Name": "%s", "License": "CC-BY-SA-4.0", "Authors": [ { "Name": "Markai Studio" } ] }\n}\n' \
    "$1" "$2" > "$d/metadata.json"
}
# JC 30/11: «Contraluz» es casi negro y el cristal claro se veía gris encima. En claro, el escritorio cambia solo a
# una imagen clara (Duna fría, elegida por JC; para cambiarla basta FONDO_CLARO); en oscuro sigue Contraluz.
FONDO_CLARO=dunafria
fondo Markai "Markai" contraluz "$FONDO_CLARO"
fondo Markai-Obsidiana "Obsidiana" obsidiana
fondo Markai-Trazo "Trazo" trazo
fondo Markai-Alba "Alba" alba
fondo Markai-Campo "Campo" campo
fondo Markai-Duna "Duna" duna
fondo Markai-Eclipse "Eclipse" eclipse
fondo Markai-Monolito "Monolito" monolito
fondo Markai-Pulso "Pulso" pulso
# Los mismos nueve en movimiento (bucles de 12 s a 1080p): se eligen en «Fondo de pantalla» → «Markai en
# movimiento». No van por defecto: se miden antes (CPU y batería). Se paran solos si una ventana tapa el escritorio.
install -d /usr/share/markai/fondos-vivos
install -m 644 "$K"/fondos/markai-os_*_vivo_1920x1080.mp4 /usr/share/markai/fondos-vivos/
rm -rf /usr/share/plasma/wallpapers/org.markai.vivo
cp -r "$ORIGEN/fondo-vivo/org.markai.vivo" /usr/share/plasma/wallpapers/
chmod -R a+rX /usr/share/plasma/wallpapers/org.markai.vivo

# El tema con forma de Debian: sus alternativas (fondo, bloqueo, entrada, menú de arranque) apuntan aquí
rm -rf "$T" && install -d "$T/login" "$T/grub"
ln -s /usr/share/wallpapers/Markai "$T/wallpaper"
ln -s /usr/share/wallpapers/Markai "$T/lockscreen"
install -m 644 "$K/fondos/pantallas/login_1920x1080.jpg" "$T/login/background.jpg"
# El menú de arranque casi nunca se ve (oculto); si se ve, negro y nada más (kit, sección 0)
python3 - "$T/grub" <<'NEGRO'
import struct, sys, zlib
def png(ruta, w, h):
    fila = b"\x00" + b"\x00\x00\x00" * w
    datos = zlib.compress(fila * h, 9)
    trozo = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    open(ruta, "wb").write(b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                           + trozo(b"IDAT", datos) + trozo(b"IEND", b""))
png(sys.argv[1] + "/grub-16x9.png", 1920, 1080)
png(sys.argv[1] + "/grub-4x3.png", 1600, 1200)
NEGRO
# Logos «del fabricante» (los usan algunas pantallas de sistema): los de Markai
L=/usr/share/desktop-base/markai-logos
install -d "$L"
install -m 644 "$ORIGEN/iconos/png/markai-256.png" "$L/logo.png"
install -m 644 "$K/logo/markai-os-esfera-oscuro.svg" "$L/logo-text.svg"
install -m 644 "$K/logo/markai-os-esfera-oscuro.svg" "$L/logo-text-version.svg"
update-alternatives --quiet --install /usr/share/images/vendor-logos vendor-logos "$L" 100
update-alternatives --quiet --set vendor-logos "$L"

# 3 · Arranque: Plymouth con la esfera pensando (kit, 3.1)
P=/usr/share/plymouth/themes/markai
install -d "$P"
install -m 644 "$ORIGEN"/plymouth/markai.{plymouth,script} "$P/"
install -m 644 "$K"/so/plymouth/esfera-256/*.png "$K"/so/plymouth/esfera-192/*.png "$K"/so/plymouth/logo.png "$K/so/plymouth/logo@2x.png" "$P/"
update-alternatives --quiet --install /usr/share/plymouth/themes/default.plymouth default.plymouth "$P/markai.plymouth" 200
update-alternatives --quiet --set default.plymouth "$P/markai.plymouth"
install -d /etc/plymouth
printf '[Daemon]\nTheme=markai\nShowDelay=0\n' > /etc/plymouth/plymouthd.conf
# Menú de arranque del sistema instalado: oculto (Mayúsculas para verlo). Si hay otro sistema (Windows…), se ve 5 s
# para poder elegir. Este archivo lo lee update-grub como guion: la comprobación se hace cada vez.
install -D -m 644 /dev/stdin /etc/default/grub.d/markai.cfg <<'GRUB'
GRUB_DISTRIBUTOR="Markai OS"
GRUB_TIMEOUT_STYLE=hidden
GRUB_TIMEOUT=0
GRUB_DISABLE_OS_PROBER=false
# JC 01/12 (pantallazos negros al arrancar): arranque callado y sin cambiar de modo de vídeo entre GRUB, Plymouth y SDDM
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash loglevel=3 vt.global_cursor_default=0"
GRUB_GFXPAYLOAD_LINUX=keep
# (también si solo hay otro Linux por su propio shim: 29_markai_otros)
if { command -v os-prober >/dev/null 2>&1 && [ -n "$(os-prober 2>/dev/null)" ]; } \
   || { [ -x /etc/grub.d/29_markai_otros ] && /etc/grub.d/29_markai_otros 2>/dev/null | grep -q '^menuentry'; }; then
  GRUB_TIMEOUT_STYLE=menu
  GRUB_TIMEOUT=5
fi
GRUB
# Doble arranque (28/11): los otros Linux también por su propio shim, que con Secure Boot es lo único que arranca
# (el núcleo de Debian desde el GRUB de Markai daba «bad shim lock signature»)
install -D -m 755 "$ORIGEN/grub/29_markai_otros" /etc/grub.d/29_markai_otros

# 4 · Entrada (SDDM): el horizonte, el reloj y la contraseña (kit, 3.3)
S=/usr/share/sddm/themes/markai
install -d "$S"
install -m 644 "$ORIGEN"/sddm/markai/* "$S/"
install -m 644 "$K"/fondos/pantallas/login_{1920x1080,3840x2160}.jpg "$S/"
# La esfera (la misma del arranque y del dock) y el logo sin el punto de la i (lo pone la esfera, el primer arranque)
install -m 644 "$ORIGEN/iconos/png/markai-512.png" "$S/esfera.png"
sed 's|<circle[^>]*/>||' "$K/logo/markai-os-bianco.svg" > "$S/logo-sin-punto.svg"
# El logo sale solo el primer arranque tras instalar: el instalador deja theme.conf.user y lo activa; al apagar esa
# primera vez, este servicio lo quita
install -D -m 644 /dev/stdin /etc/systemd/system/markai-primer-arranque.service <<'PRIMERO'
[Unit]
Description=Markai OS · primer arranque (la entrada enseña el logo una sola vez)
ConditionPathExists=/usr/share/sddm/themes/markai/theme.conf.user

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/true
ExecStop=/bin/rm -f /usr/share/sddm/themes/markai/theme.conf.user

[Install]
WantedBy=multi-user.target
PRIMERO
install -D -m 644 /dev/stdin /etc/sddm.conf.d/markai.conf <<'SDDM'
[General]
# Sin teclado en pantalla (salía al pulsar en la contraseña y tapaba media pantalla)
InputMethod=

[Theme]
Current=markai
CursorTheme=breeze_cursors
SDDM

# 5 · Escritorio: aspecto propio (org.markai.os) con su entrada, su barra, su dock y sus valores; la letra del kit
cp -a "$ORIGEN/lnf/org.markai.os" /usr/share/plasma/look-and-feel/
# JC 30/11: el cristal claro de Markai (el botón «Claro» de Preferencias → Apariencia): colores, estilo de Plasma y
# Kvantum claros; sin disposición propia (no toca la barra ni el dock de nadie) y con el inicio del oscuro
rm -rf /usr/share/plasma/look-and-feel/org.markai.os.claro
cp -a "$ORIGEN/lnf/org.markai.os.claro" /usr/share/plasma/look-and-feel/
# JC 01/12: el inicio del escritorio también en el claro (sin él, tras la contraseña salía la pantalla «KDE» de Breeze)
install -D -m 644 "$ORIGEN/lnf/org.markai.os/contents/splash/Splash.qml" /usr/share/plasma/look-and-feel/org.markai.os.claro/contents/splash/Splash.qml
install -D -m 644 "$ORIGEN/lnf/org.markai.os/contents/splash/esfera.png" /usr/share/plasma/look-and-feel/org.markai.os.claro/contents/splash/esfera.png
# La esfera del dock (el agente): respira solo si el equipo da para efectos completos (sistema/efectos)
rm -rf /usr/share/plasma/plasmoids/org.markai.esfera
cp -a "$ORIGEN/esfera-plasma" /usr/share/plasma/plasmoids/org.markai.esfera
# Ventanas (JC, 31/10: «que no se note KDE en ninguna ventana»; JC 26/11: «todo el sistema con el mismo aspecto que el
# panel derecho»): colores Markai (el vidrio azul noche, lo que se lee sólido, selección clara, sin azul) e iconos
# propios de línea fina y un solo color; lo que no tiene icono propio sale del de KDE.
install -D -m 644 "$ORIGEN/colores/Markai.colors" /usr/share/color-schemes/Markai.colors
install -D -m 644 "$ORIGEN/colores/MarkaiClaro.colors" /usr/share/color-schemes/MarkaiClaro.colors   # JC 30/11: el claro
rm -rf /usr/share/icons/markai && cp -a "$ORIGEN/iconos/markai" /usr/share/icons/markai
# JC 30/11 (Asus): en Preferencias del sistema muchas secciones (Bluetooth, discos, wifi, internet…) salían con el mismo
# icono genérico del engranaje: el tema pide «preferences-system-bluetooth», no lo tiene y KDE recorta el nombre hasta
# «preferences-system» (el nuestro). JC 30/11 («iconos estilo Markai»): cada sección de Preferencias, los equipos y
# estados (discos, wifi, bluetooth, volumen, batería), los lugares y las apps comunes tienen ya icono propio
# (iconos/propios/hacer.py: preferences/, devices/, status/, places/, apps/). Red de seguridad: la sección de algún
# programa de fuera que aún no tenga el suyo se hereda de Breeze con su nombre (nunca el engranaje genérico).
bash "$ORIGEN/iconos/heredar-breeze.sh" || true
gtk-update-icon-cache -q /usr/share/icons/markai 2>/dev/null || true
install -D -m 644 /dev/stdin /etc/xdg/kdeglobals <<'KDE'
[General]
font=Schibsted Grotesk,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1
menuFont=Schibsted Grotesk,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1
toolBarFont=Schibsted Grotesk,9,-1,5,400,0,0,0,0,0,0,0,0,0,0,1
smallestReadableFont=Schibsted Grotesk,8,-1,5,400,0,0,0,0,0,0,0,0,0,0,1
fixed=JetBrains Mono,10,-1,5,500,0,0,0,0,0,0,0,0,0,0,1
ColorScheme=Markai
accentColorFromWallpaper=false
BrowserApplication=firefox-esr.desktop

[WM]
activeFont=Schibsted Grotesk,10,-1,5,500,0,0,0,0,0,0,0,0,0,0,1

[Icons]
Theme=markai

[KDE]
LookAndFeelPackage=org.markai.os
# JC 26/11: el vidrio de Markai en las ventanas (Kvantum, tema «Markai»; sin Kvantum, Qt vuelve solo a Breeze)
widgetStyle=kvantum
# JC 30/11: «Claro» y «Oscuro» de Preferencias → Apariencia aplican estos dos: los dos son Markai (el vidrio claro y el
# oscuro). Sin esto ponían BreezeLight/BreezeDark y la barra de arriba y las barras de título quedaban opacas. Si aun
# así algo lo pisa, markai-vidrio.path (efectos --reponer-vidrio) vuelve al vidrio (Breeze claro → el claro de Markai).
DefaultLightLookAndFeel=org.markai.os.claro
DefaultDarkLookAndFeel=org.markai.os
# Animaciones un 20 % más rápidas que las de serie (en ligeros, ×0,6: lo pone /usr/lib/markai/efectos al entrar)
AnimationDurationFactor=0.8

# «Acerca de este sistema» enseña versiones de KDE y no se puede cambiar: escondida (31/10). Lo del equipo (versión,
# procesador, memoria, IA en uso) está en la ventana de Markai, «Este equipo».
[KDE Control Module Restrictions]
kcm_about-distro=false
KDE
# Los colores, también dentro de kdeglobals: así los ve cualquier programa desde la primera vez, sin aplicar nada
sed -n '/^\[Colors:/,/^\[General\]/p' "$ORIGEN/colores/Markai.colors" | sed '$d' >> /etc/xdg/kdeglobals
sed -n '/^\[WM\]/,$p' "$ORIGEN/colores/Markai.colors" | sed '1d' > /tmp/wm-colores
sed -i '/^\[WM\]/r /tmp/wm-colores' /etc/xdg/kdeglobals && rm -f /tmp/wm-colores
# 5b · Cristal (JC, 01/11: «peor que XP: sin degradados, transparencias ni transiciones»). Barra, dock, lanzador,
#      menús, avisos y globos de ayuda: cristal oscuro con desenfoque de KWin detrás, degradado suave y esquinas
#      redondas (estilo de Plasma «markai», dibujado por plasma/generar.py). Barra de título de las ventanas: el
#      mismo vidrio (Markai.colors, [Colors:Header] al 66 %). Ventanas y menús de las apps: Kvantum (5c).
rm -rf /usr/share/plasma/desktoptheme/markai
cp -a "$ORIGEN/plasma/markai" /usr/share/plasma/desktoptheme/markai
python3 "$ORIGEN/plasma/generar.py" /usr/share/plasma/desktoptheme/markai
# JC 30/11: el mismo vidrio en claro (estilo de Plasma «markai-claro»: tinte blanco frío al 55 %, brillo de cristal, filo oscuro, resaltes suaves)
rm -rf /usr/share/plasma/desktoptheme/markai-claro
cp -a "$ORIGEN/plasma/markai-claro" /usr/share/plasma/desktoptheme/markai-claro
python3 "$ORIGEN/plasma/generar.py" /usr/share/plasma/desktoptheme/markai-claro --claro
install -D -m 644 /dev/stdin /etc/xdg/plasmarc <<'PLASMA'
[Theme]
name=markai
PLASMA
# 5c · El vidrio en las ventanas de los programas (JC 26/11). Qt 6 y Qt 5 (Dolphin, Kate, LibreOffice con kf6, los
#      diálogos, el clic derecho del escritorio): Kvantum con el tema «Markai» (68 % con desenfoque de KWin y, JC 27/11,
#      también lo de dentro de vidrio: 76 %) o «MarkaiLigero» (velo al 93 %, lo de dentro sólido, sin desenfoque),
#      los dibuja kvantum/generar.py; lo elige /usr/lib/markai/efectos
#      al entrar. Cada persona nueva empieza con «Markai» (/etc/skel). GTK (Firefox): Breeze con los mismos colores (la
#      sincronización de colores de KDE, kde-config-gtk-style, los pasa a GTK) y en oscuro.
#      JC 30/11: y en claro, «MarkaiClaro» y «MarkaiClaroLigero» (los elige efectos si la persona tiene el claro).
rm -rf /usr/share/Kvantum/Markai /usr/share/Kvantum/MarkaiLigero /usr/share/Kvantum/MarkaiClaro /usr/share/Kvantum/MarkaiClaroLigero
python3 "$ORIGEN/kvantum/generar.py" /usr/share/Kvantum
chmod -R a+rX /usr/share/Kvantum/Markai /usr/share/Kvantum/MarkaiLigero /usr/share/Kvantum/MarkaiClaro /usr/share/Kvantum/MarkaiClaroLigero
# 5d · El terminal (Konsole) también de vidrio (JC 02/12: la barra de título era de vidrio y el centro, donde se escribe,
#      opaco). Cuatro perfiles con su esquema (konsole/generar.py: oscuro y claro, completos y ligeros; la opacidad y el
#      desenfoque van en el esquema de Konsole) y «Markai» de perfil por defecto de todo el equipo (/etc/xdg/konsolerc);
#      lo que cada persona elija en Konsole se respeta, y efectos pone en su configuración el que va con el aspecto.
KONSOLE_TMP=$(mktemp -d)
python3 "$ORIGEN/konsole/generar.py" "$KONSOLE_TMP"
install -d -m 755 /usr/share/konsole
install -m 644 "$KONSOLE_TMP"/perfiles/*.profile "$KONSOLE_TMP"/esquemas/*.colorscheme /usr/share/konsole/
rm -rf "$KONSOLE_TMP"
install -D -m 644 /dev/stdin /etc/xdg/konsolerc <<'KONSOLERC'
[Desktop Entry]
DefaultProfile=Markai.profile
KONSOLERC
install -D -m 644 /dev/stdin /etc/skel/.config/Kvantum/kvantum.kvconfig <<'KVANTUM'
[General]
theme=Markai
KVANTUM
for g in gtk-3.0 gtk-4.0; do
  install -D -m 644 /dev/stdin "/etc/xdg/$g/settings.ini" <<'GTK'
[Settings]
gtk-theme-name=Breeze
gtk-application-prefer-dark-theme=true
gtk-icon-theme-name=markai
gtk-cursor-theme-name=breeze_cursors
gtk-font-name=Schibsted Grotesk 10
GTK
done
install -D -m 644 /dev/stdin /etc/xdg/breezerc <<'BREEZE'
# Si falta Kvantum (Breeze): menús de las apps al 85 %; con desenfoque se ve el cristal; sin él, casi opacos y legibles
[Style]
MenuOpacity=85

# Barra de título con un degradado muy suave; sombra grande y blanda; contorno de ventana fino
[Windeco]
DrawBackgroundGradient=true

[Common]
ShadowSize=ShadowLarge
ShadowStrength=200
OutlineIntensity=OutlineLow
BREEZE
# Efectos de KWin para todos. El desenfoque y el contraste NO se fuerzan aquí: KWin ya los enciende solo con gráfica de
# verdad y los deja apagados si dibuja por software (forzarlos así costaría el 100-400 % de un núcleo). Lo de cada
# equipo (completos o ligeros) lo escribe /usr/lib/markai/efectos --aplicar al entrar, en ~/.config.
install -D -m 644 /dev/stdin /etc/xdg/kwinrc <<'KWIN'
[Plugins]
scaleEnabled=true
fadeEnabled=false
squashEnabled=true
magiclampEnabled=false
slideEnabled=true
fadedesktopEnabled=false
slidingpopupsEnabled=true
fadingpopupsEnabled=true
maximizeEnabled=true
wobblywindowsEnabled=false
translucencyEnabled=false
showfpsEnabled=false

# Desenfoque moderado y sin ruido (una pasada menos); más fuerte no se lee mejor y gasta más en gráficas viejas
[Effect-blur]
BlurStrength=7
NoiseStrength=0

# Ventanas que se abren y cierran con escala 0,96 → 1 (kit 3.5)
[Effect-scale]
InScale=0.96
OutScale=0.96
KWIN
# Al entrar: completos o ligeros según el equipo de verdad (con qué dibuja KWin, núcleos físicos, memoria). Tarda
# unos 50 ms y, si nada cambió desde la última vez, no toca nada.
install -D -m 644 /dev/stdin /etc/xdg/autostart/markai-efectos.desktop <<'EFECTOS'
[Desktop Entry]
Type=Application
Name=Markai · efectos
Comment=Elige los efectos del escritorio según el equipo
Exec=/usr/lib/markai/efectos --aplicar
X-KDE-autostart-phase=1
NoDisplay=true
OnlyShowIn=KDE;
EFECTOS
# Touchpad: tocar = clic, dos dedos o la esquina de abajo a la derecha = clic derecho (JC 02/12), desplazamiento natural; una vez por touchpad
install -D -m 644 /dev/stdin /etc/xdg/autostart/markai-touchpad.desktop <<'TOUCHPAD'
[Desktop Entry]
Type=Application
Name=Markai · touchpad
Comment=Deja el touchpad como en un Mac la primera vez
Exec=/usr/lib/markai/touchpad --aplicar
X-KDE-autostart-phase=2
NoDisplay=true
OnlyShowIn=KDE;
TOUCHPAD
# Para medir en el equipo de verdad (con qué dibuja, efectos cargados, CPU en reposo, imágenes por segundo)
install -D -m 755 "$ORIGEN/verificar-escritorio.sh" /usr/lib/markai/verificar-escritorio
install -D -m 644 /dev/stdin /etc/xdg/ksplashrc <<'SPLASH'
[KSplash]
Engine=KSplashQML
Theme=org.markai.os
SPLASH
install -D -m 644 /dev/stdin /etc/xdg/kscreenlockerrc <<'BLOQUEO'
[Greeter]
WallpaperPlugin=org.kde.image

[Greeter][Wallpaper][org.kde.image][General]
Image=file:///usr/share/wallpapers/Markai/
BLOQUEO
# «Acerca de este sistema»: nuestro logo y nuestra web
install -D -m 644 "$ORIGEN/iconos/png/markai-256.png" /usr/share/markai/marca/icono-256.png
install -D -m 644 /dev/stdin /etc/xdg/kcm-about-distrorc <<'ACERCA'
[General]
LogoPath=/usr/share/markai/marca/icono-256.png
Website=https://markaistudio.com
ACERCA

# 6 · Iconos: el del sistema es la esfera sola (JC, 31/10: la i completa, solo dentro del logotipo «markaios»).
#     Botón de inicio, «Acerca de», el lanzador de Markai y el del instalador. Del líquido del kit, en cada tamaño.
for tam in 16 22 24 32 48 64 128 256 512; do
  D="/usr/share/icons/hicolor/${tam}x${tam}/apps"
  install -D -m 644 "$ORIGEN/iconos/png/markai-$tam.png" "$D/markai.png"
  for nombre in start-here-kde start-here-kde-plasma start-here-debian distributor-logo debian-logo; do
    ln -sf markai.png "$D/$nombre.png"
  done
done
rm -f /usr/share/icons/hicolor/scalable/apps/{markai,start-here-kde,start-here-kde-plasma,start-here-debian,distributor-logo,debian-logo}.svg
gtk-update-icon-cache -q /usr/share/icons/hicolor 2>/dev/null || true
# La foto de cada persona nueva, hasta que ponga la suya: la esfera
install -m 644 "$ORIGEN/iconos/png/markai-256.png" /etc/skel/.face
