#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Hace el archivo de actualización de Markai OS 1 (un solo .sh) con el programa del último commit.
# Uso: bash sistema/actualizacion/hacer-actualizacion.sh VERSION SALIDA.sh
# Firma (auditoría 22/11): la última línea es la firma Ed25519 de todo el archivo, con la llave privada de Markai Studio,
# que vive SOLO en el Mac donde se fabrica: ~/.markai-firma/actualizaciones.key (0600, fuera del repositorio; nunca se
# sube ni se copia). Otra ruta: MARKAI_FIRMA_LLAVE=… Hace falta un openssl con Ed25519 (el de Homebrew en el Mac).
# Antes de dar el archivo por bueno, se comprueba la firma con la llave PÚBLICA que va en el sistema (firma-actualizaciones.pem).
# Llave de reserva (JC 26/11): la carga lleva también firma-reserva.pem (si está en el repositorio) y la firma vale si
# la comprueba cualquiera de las dos. Para firmar con la de reserva: MARKAI_FIRMA_LLAVE=/Volumes/markai-reserva/reserva.key
# Rotación (si se pierde la principal): firma-actualizaciones.pem nueva en el repositorio, commit y este guion firmado con
# la de reserva: los equipos la aceptan por la de reserva y se quedan con la principal nueva (v3/CONTRATO.md).
# La lista de paquetes sale de hacer-iso-ubuntu.sh: TODA la lista de la ISO menos lo que solo vive en el USB (el
# instalador y la sesión en vivo). Revisión 29/11: antes era un trozo (de hplip a unattended-upgrades) y se quedaban
# fuera curl, python3-pip, pipx y software-properties-common.
# Revisión 29/11: los programas compilados de la barra y del dock (C++) también van: la ISO los compila dentro; aquí
# llegan ya compilados para x86-64 desde una carpeta FUERA de git (sistema/actualizacion/binarios-x86, en .gitignore;
# otra: MARKAI_BINARIOS_X86=…), con FUENTE.txt (el commit del que salen y su sha256). Solo valen si son ELF x86-64,
# su sha256 cuadra y su main.cpp es el mismo que el del commit que se empaqueta.
# Revisión 17/11: también lo de fuera de v3 que cambia (la IA local, equipo.py, el brazo, la unidad de la IA y las
# carpetas en español), en los mismos sitios que montar-sistema.sh. JC 19/11: y la entrada con contraseña.
set -euo pipefail
VERSION=$1; SALIDA=$2
R=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
LLAVE_FIRMA=${MARKAI_FIRMA_LLAVE:-$HOME/.markai-firma/actualizaciones.key}
PUBLICA=${MARKAI_FIRMA_PUBLICA:-$R/sistema/actualizacion/firma-actualizaciones.pem}
RESERVA=${MARKAI_FIRMA_RESERVA:-$R/sistema/actualizacion/firma-reserva.pem}
# TODO (JC 26/11): sistema/actualizacion/firma-reserva.pem aún no existe (JC genera la llave en sus USB). Sin ella, la
# actualización sale solo con la principal, como antes.
RESERVA_EN_GIT=()
git -C "$R" cat-file -e HEAD:sistema/actualizacion/firma-reserva.pem 2>/dev/null \
  && RESERVA_EN_GIT=(sistema/actualizacion/firma-reserva.pem)
[[ -f $LLAVE_FIRMA ]] || { echo "falta la llave para firmar ($LLAVE_FIRMA): sin firma no hay actualización" >&2; exit 1; }
BINARIOS=${MARKAI_BINARIOS_X86:-$R/sistema/actualizacion/binarios-x86}
# binario CUAL → la ruta del programa compilado (binarios-x86/cara o binarios-x86/cara/markai-cara)
binario() {
  local b
  for b in "$BINARIOS/$1" "$BINARIOS/$1/markai-$1"; do [[ -f $b ]] && { echo "$b"; return 0; }; done
  return 1
}
# El FUENTE.txt de ese binario (junto a él o en la carpeta de los binarios)
fuente_de() {
  local f
  for f in "$BINARIOS/$1/FUENTE.txt" "$BINARIOS/FUENTE.txt"; do [[ -f $f ]] && { echo "$f"; return 0; }; done
  return 1
}
# ¿ELF de 64 bits, little endian, para x86-64 (e_machine 0x3E)?
es_elf_x86() {
  python3 -I -c 'import sys
c = open(sys.argv[1], "rb").read(20)
sys.exit(0 if len(c) == 20 and c[:4] == b"\x7fELF" and c[4] == 2 and c[5] == 1 and c[18:20] == b"\x3e\x00" else 1)' "$1"
}
for cual in cara dock; do
  B=$(binario "$cual") || { echo "falta el programa compilado de «${cual}» (x86-64) en $BINARIOS: compílalo y deja ahí $cual y FUENTE.txt (o MARKAI_BINARIOS_X86=…)" >&2; exit 1; }
  F=$(fuente_de "$cual") || { echo "falta FUENTE.txt junto a $B (el commit del que sale y su sha256)" >&2; exit 1; }
  es_elf_x86 "$B" || { echo "$B no es un programa ELF para x86-64" >&2; exit 1; }
  # el commit: la primera palabra de 7 a 40 letras hexadecimales en una línea que diga «commit»
  ORIGEN_BIN=$(grep -i 'commit' "$F" | grep -Eo '\b[0-9a-f]{7,40}\b' | head -n 1 || true)
  [[ -n $ORIGEN_BIN ]] || { echo "$F no dice de qué commit sale (una línea «commit <hash>»)" >&2; exit 1; }
  git -C "$R" cat-file -e "$ORIGEN_BIN^{commit}" 2>/dev/null \
    || { echo "el commit $ORIGEN_BIN de $F no está en este repositorio" >&2; exit 1; }
  git -C "$R" diff --quiet "$ORIGEN_BIN" HEAD -- v3/cara/main.cpp v3/dock/main.cpp \
    || { echo "los binarios salen de $ORIGEN_BIN y su main.cpp (v3/cara o v3/dock) no es el de HEAD: vuelve a compilarlos" >&2; exit 1; }
  # el sha256: el de una línea que nombre a este binario (si FUENTE.txt es de los dos) o el único que haya
  SUMA=$(grep -E "(^|[^a-z])(markai-)?$cual([^a-z]|$)" "$F" | grep -Eo '\b[0-9a-f]{64}\b' | head -n 1 || true)
  [[ -n $SUMA ]] || SUMA=$(grep -Eo '\b[0-9a-f]{64}\b' "$F" | sort -u | awk '{n++; s=$0} END {if (n == 1) print s}')
  [[ -n $SUMA ]] || { echo "$F no trae el sha256 de «${cual}»" >&2; exit 1; }
  [[ $(sha256sum "$B" | cut -d' ' -f1) == "$SUMA" ]] || { echo "$B no tiene el sha256 que dice $F" >&2; exit 1; }
done
git -C "$R" archive HEAD v3/nucleo 'v3/voz/*.py' 'v3/voz/*.txt' v3/idiomas v3/CONTRATO.md v3/sistema v3/brazo v3/cara/qml v3/dock/qml/Dock.qml v3/dock/qml/Textos.js v3/dock/markai-papelera.desktop agente/equipo.py \
  sistema/debian/tema/lnf/org.markai.os/contents/splash sistema/debian/tema/grub/markai-arranque.cfg sistema/debian/tema/plasma \
  sistema/debian/tema/kvantum sistema/debian/tema/konsole sistema/debian/tema/colores/Markai.colors sistema/debian/tema/lnf/org.markai.os/contents/defaults \
  sistema/debian/tema/colores/MarkaiClaro.colors sistema/debian/tema/lnf/org.markai.os.claro \
  sistema/debian/tema/crear-tema.sh sistema/efectos sistema/touchpad \
  sistema/debian/tema/iconos/markai sistema/debian/tema/iconos/heredar-breeze.sh \
  sistema/markai-ia.service sistema/carpetas-es.sh sistema/entrada-con-clave.sh sistema/sesion-vacia.sh sistema/formatos-del-idioma.sh \
  sistema/terminal-solo-admin.sh sistema/xdg sistema/debian/tema/sddm/markai/Main.qml \
  sistema/ubuntu/52markai-mozilla sistema/actualizacion/markai-actualizar sistema/actualizacion/firma-actualizaciones.pem \
  sistema/actualizacion/actualizaciones.conf ${RESERVA_EN_GIT[@]+"${RESERVA_EN_GIT[@]}"} \
  | tar -x -C "$T"
# equipo.py va dos veces (en el núcleo y junto a la IA del sistema): tienen que ser el mismo
cmp -s "$T/agente/equipo.py" "$T/v3/nucleo/equipo.py" || { echo "agente/equipo.py y v3/nucleo/equipo.py no son iguales" >&2; exit 1; }
C="$T/carga"; mkdir -p "$C"/{nucleo,voz,idiomas,sistema,lib,brazo,unidades,modelos,cara,dock,usuario,apt,firma,inicio,tema,bin,xdg,fondo/images,fondo/images_dark}
# JC 30/11: el fondo «Markai» cambia solo con el aspecto: Contraluz (oscuro) en images_dark/ y la clara que diga
# FONDO_CLARO de crear-tema.sh en images/ (las mismas cuatro medidas que pone la ISO). Solo esos dos juegos de imágenes.
FONDO_CLARO=$(sed -n 's/^FONDO_CLARO=\([a-z]*\)$/\1/p' "$T/sistema/debian/tema/crear-tema.sh")
[[ $FONDO_CLARO =~ ^[a-z]+$ ]] || { echo "no encontré FONDO_CLARO en crear-tema.sh" >&2; exit 1; }
git -C "$R" archive HEAD "sistema/debian/tema/kit/fondos/markai-os_contraluz_1920x1080.jpg" \
  "sistema/debian/tema/kit/fondos/markai-os_contraluz_1920x1200.jpg" "sistema/debian/tema/kit/fondos/markai-os_contraluz_2560x1600.jpg" \
  "sistema/debian/tema/kit/fondos/markai-os_contraluz_3840x2160.jpg" \
  "sistema/debian/tema/kit/fondos/markai-os_${FONDO_CLARO}_1920x1080.jpg" "sistema/debian/tema/kit/fondos/markai-os_${FONDO_CLARO}_1920x1200.jpg" \
  "sistema/debian/tema/kit/fondos/markai-os_${FONDO_CLARO}_2560x1600.jpg" "sistema/debian/tema/kit/fondos/markai-os_${FONDO_CLARO}_3840x2160.jpg" \
  | tar -x -C "$T"
for tam in 1920x1080 1920x1200 2560x1600 3840x2160; do
  cp "$T/sistema/debian/tema/kit/fondos/markai-os_contraluz_$tam.jpg" "$C/fondo/images_dark/$tam.jpg"
  cp "$T/sistema/debian/tema/kit/fondos/markai-os_${FONDO_CLARO}_$tam.jpg" "$C/fondo/images/$tam.jpg"
done
cp "$T"/sistema/xdg/{klipperrc,mimeapps.list,firefox-policies.json,libreoffice-markai.xcd,kinfocenter.desktop,plasmanotifyrc,kwalletrc} "$C/xdg/"
cp "$T/sistema/debian/tema/sddm/markai/Main.qml" "$C/tema/sddm-Main.qml"
find "$T/v3/nucleo" -maxdepth 1 -type f -name '*.py' ! -name 'prueba_*' ! -name 'test_*' ! -name 'dobles.py' \
  ! -name 'medir*.py' ! -name 'nucleo_falso.py' -exec cp {} "$C/nucleo/" \;
# JC 24/11: la voz (el pitido del «sí o no» se quita al contestar). Solo sus programas y textos, como montar-sistema.sh
# (copiar_py); en el equipo se ponen solo si ya tiene la voz (Markai OS 1 puede ir sin ella)
find "$T/v3/voz" -maxdepth 1 -type f -name '*.py' ! -name 'prueba_*' ! -name 'test_*' ! -name 'dobles.py' \
  ! -name 'medir*.py' ! -name 'nucleo_falso.py' -exec cp {} "$C/voz/" \;
cp "$T"/v3/voz/*.txt "$C/voz/"
cp "$T"/v3/idiomas/*.json "$C/idiomas/"; cp "$T/v3/CONTRATO.md" "$C/"
cp "$T"/v3/sistema/{saludo,llavero,oido,resumen,alarma,actualizaciones,copias,foco,novedades,rutina,vad.py} "$C/sistema/"
# JC 25/11: el ecosistema: los botones de Markai en el celular y Syncthing de cada persona (mis equipos; no se activa)
cp "$T/v3/sistema/celular-boton" "$C/sistema/"
# JC 26/11: la guía de Markai: lo que la abre desde un menú, su lanzador y su icono
cp "$T/v3/sistema/guia" "$T/v3/sistema/markai-guia.desktop" "$C/sistema/"
# JC 02/12: «Protector de pantalla» en Preferencias (junto a «Fondo de escritorio»)
cp "$T/v3/sistema/protector" "$T/v3/sistema/markai-protector.desktop" "$C/sistema/"
# JC 03/12: «Aplicaciones» en Preferencias (desinstalar con el ratón) y el «Desinstalar…» del dock
cp "$T/v3/sistema/aplicaciones" "$T/v3/sistema/markai-aplicaciones.desktop" "$T/v3/sistema/markai-aplicaciones-abrir.desktop" "$C/sistema/"
# JC 30/11: clic derecho en una imagen -> «Poner como fondo de escritorio»
cp "$T/v3/sistema/markai-fondo.desktop" "$T/v3/sistema/markai-fondo-abrir.desktop" "$C/sistema/"
cp "$T/sistema/debian/tema/iconos/markai/apps/guia.svg" "$C/sistema/markai-guia.svg"
# JC 27/11: la papelera del dock con el mismo estilo que los demás iconos (vacía y llena)
cp "$T/sistema/debian/tema/iconos/markai/apps/papelera.svg" "$C/sistema/markai-papelera.svg"
cp "$T/sistema/debian/tema/iconos/markai/apps/papelera-llena.svg" "$C/sistema/markai-papelera-llena.svg"
cp "$T/v3/sistema/markai-equipos.service" "$C/usuario/"
cp "$T/v3/sistema/ia" "$T/agente/equipo.py" "$C/lib/"                          # → /usr/lib/markai/
cp "$T"/v3/brazo/{fichas,reglas,verbos,sistema,servicio,canal,formas_root,fuentes_oficiales}.py "$C/brazo/"  # → /usr/lib/markai-v3/brazo/
cp "$T/sistema/markai-ia.service" "$C/unidades/"                                # → /etc/systemd/system/
# Auditoría 22/11: el brazo con CAP_SYS_PTRACE, el núcleo con -s -E, el llavero que recoge las llaves en claro y el
# aviso semanal (→ /usr/lib/systemd/user/); Firefox con parches solos; la llave pública y markai-actualizar
cp "$T/v3/brazo/instalar/markai-brazo.service" "$C/brazo/"                     # → /usr/lib/systemd/system/
# Revisión 29/11: la acción de polkit org.markai.brazo.terminal (la contraseña de una orden de administrador; sin ella,
# con verbos.TERMINAL_ROOT_CON_CONTRASENA, toda orden de administrador se rechaza) → /usr/share/polkit-1/actions/
cp "$T/v3/brazo/instalar/org.markai.brazo.policy" "$C/brazo/"
# Revisión 29/11: el dictado arranca con -s -E (confianza.py lo exige al oído) y con Restart=always → /usr/lib/systemd/user/
cp "$T/v3/sistema/markai-dictado.service" "$C/usuario/"
# Revisión 29/11: los lanzadores de la barra y del modo agente (StartupNotify=false: sin el icono «abriéndose»)
cp "$T/v3/sistema/markai-cara.desktop" "$T/v3/sistema/markai-agente.desktop" "$C/sistema/"
# Revisión 29/11: en las cuentas que no son de administrador, ni terminal ni órdenes con Alt+F2 (dpkg-statoverride)
cp "$T/sistema/terminal-solo-admin.sh" "$C/"
cp "$T"/v3/sistema/markai-{nucleo,llavero,actualizaciones}.service "$T/v3/sistema/markai-actualizaciones.timer" "$C/usuario/"
# JC 24/11: el aviso suave de la copia de seguridad (al conectar la memoria y una vez por semana)
cp "$T"/v3/sistema/markai-copias.{service,timer,path} "$C/usuario/"
# JC 24/11: un clic fuera cierra la barra. El arreglo vive en el programa compilado de la barra, que no va aquí: en su
# lugar, v3/sistema/foco carga el mismo guion de KWin y le pide a la barra que se recoja (con la barra nueva, ni arranca)
cp "$T/v3/sistema/markai-foco.service" "$C/usuario/"
# Beta pública (25/11): las actualizaciones de Markai por internet (mirar de vez en cuando y contar cómo fue) y dónde
# se buscan (de fábrica «[por decidir]»: el canal apagado)
cp "$T"/v3/sistema/markai-novedades.{service,timer,path} "$C/usuario/"
# JC 30/11: el vidrio al cambiar el aspecto claro/oscuro (efectos --reponer-vidrio)
cp "$T"/v3/sistema/markai-vidrio.{service,path} "$C/usuario/"
cp "$T/sistema/actualizacion/actualizaciones.conf" "$C/firma/"
cp "$T/sistema/ubuntu/52markai-mozilla" "$C/apt/"
cp "$T/sistema/actualizacion/firma-actualizaciones.pem" "$C/firma/actualizaciones.pem"
[[ ${#RESERVA_EN_GIT[@]} == 0 ]] || cp "$T/sistema/actualizacion/firma-reserva.pem" "$C/firma/reserva.pem"
cp "$T/sistema/actualizacion/markai-actualizar" "$C/firma/"
cp "$T/sistema/carpetas-es.sh" "$T/sistema/entrada-con-clave.sh" "$T/sistema/sesion-vacia.sh" "$T/sistema/formatos-del-idioma.sh" "$C/"
# El dictado sin internet (25/11): el programa, su puerta en cada sesión, la bajada (usuario de usar y tirar, una vez, en
# silencio) y las licencias. El modelo (Canary + sherpa-onnx, ~180 MB) NO va en el archivo: lo baja el equipo.
cp "$T/v3/sistema/dictado_local.py" "$C/sistema/"
cp "$T"/v3/sistema/markai-dictado-local.{socket,service} "$C/usuario/"
cp "$T"/v3/sistema/markai-{dictado-bajar,voz-natural-bajar}.{service,timer} "$C/unidades/"
cp "$T"/v3/sistema/modelos/{LICENCIA-canary.txt,LICENCIA-sherpa-onnx.txt} "$C/modelos/"
# La voz sin internet (JC 26/11): el programa, su puerta en cada sesión y sus licencias. Los modelos NO van en el
# archivo: la rápida (Piper davefx, ~64 MB) la baja la misma unidad del dictado y la natural (Kokoro, 132 MB) la suya,
# solo en equipos modernos; una vez y con su huella (voz_local.py).
cp "$T/v3/sistema/voz_local.py" "$C/sistema/"
cp "$T"/v3/sistema/markai-voz-local.{socket,service} "$C/usuario/"
cp "$T"/v3/sistema/modelos/{LICENCIA-piper-es_ES-davefx.txt,LICENCIA-piper-en_US-kristin.txt,LICENCIA-piper-it_IT-serena.txt,LICENCIA-espeak-ng.txt,LICENCIA-kokoro.txt} "$C/modelos/"
# Quitar fondos sin internet (JC 19/11): el modelo u2netp (Apache-2.0, 4,4 MB), con su huella fija
cp "$T"/v3/sistema/modelos/{u2netp.onnx,LICENCIA-u2netp.txt} "$C/modelos/"
[[ $(sha256sum "$C/modelos/u2netp.onnx" | cut -d' ' -f1) == 309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8 ]] \
  || { echo "u2netp.onnx no tiene la huella fijada" >&2; exit 1; }
# Los programas compilados de la barra y del dock (revisión 29/11: su C++ cambió desde la beta), ya comprobados arriba
cp "$(binario cara)" "$C/bin/markai-cara"
cp "$(binario dock)" "$C/bin/markai-dock"
# La interfaz de la barra (QML, se lee al arrancar): «Seguir en el panel» (JC 19/11),
# las más usadas del inicio y los protectores de pantalla (Reposo*.qml, Protector*.qml; JC 20/11)
cp "$T"/v3/cara/qml/*.qml "$T"/v3/cara/qml/*.js "$C/cara/"
# los protectores de diseño (JC 22/11): sus vídeos H.264 e imágenes (~28 MB); y el .qsb de Onde si alguien lo subió
# ya compilado (el equipo no trae qsb: sin él, Onde sale con su vídeo hasta la próxima ISO)
mkdir -p "$C/cara/protectores" && cp "$T"/v3/cara/qml/protectores/* "$C/cara/protectores/"
find "$T/v3/cara/qml" -maxdepth 1 -name '*.qsb' -exec cp {} "$C/cara/" \;
# La papelera en el dock (JC 19/11): su QML (se lee al arrancar) y el lanzador que abre trash:/
cp "$T/v3/dock/qml/Dock.qml" "$T/v3/dock/qml/Textos.js" "$T/v3/dock/markai-papelera.desktop" "$C/dock/"
# JC 24/11: un solo vidrio. El dock usa el de la barra (Vidrio.qml; sin él, Dock.qml no carga) y la barra de arriba es
# el tema de Plasma «markai» (plasmarc sin el efecto contraste, colores y los fondos que dibuja generar.py)
cp "$T/v3/cara/qml/Vidrio.qml" "$C/dock/"
# lupa 30/11: los colores de Markai en claro y en oscuro (sin Tema.qml, ni Vidrio.qml ni Dock.qml cargan)
cp "$T/v3/cara/qml/Tema.qml" "$C/dock/"
# JC 24/11: la esfera del dock es la que usa el inicio de Plasma (su líquido más vivo mientras carga, «viveza»)
cp "$T/v3/cara/qml/MarkaiEsfera.qml" "$C/dock/"
cp -a "$T/sistema/debian/tema/plasma/markai" "$C/tema/markai"
python3 "$T/sistema/debian/tema/plasma/generar.py" "$C/tema/markai"
# JC 30/11: el cristal claro (estilo de Plasma «markai-claro», sus colores, Kvantum claro y el aspecto org.markai.os.claro
# para el botón «Claro» de Apariencia) y los iconos propios de Markai (Preferencias, equipos, estados, lugares y apps)
cp -a "$T/sistema/debian/tema/plasma/markai-claro" "$C/tema/markai-claro"
python3 "$T/sistema/debian/tema/plasma/generar.py" "$C/tema/markai-claro" --claro
cp "$T/sistema/debian/tema/colores/MarkaiClaro.colors" "$C/tema/MarkaiClaro.colors"
cp -a "$T/sistema/debian/tema/lnf/org.markai.os.claro" "$C/tema/lnf-claro"
# JC 01/12: el claro lleva el mismo inicio del escritorio que el oscuro (sin él salía la pantalla «KDE»)
mkdir -p "$C/tema/lnf-claro/contents/splash"
install -m 644 "$T/sistema/debian/tema/lnf/org.markai.os/contents/splash/Splash.qml" "$C/tema/lnf-claro/contents/splash/Splash.qml"
install -m 644 "$T/sistema/debian/tema/lnf/org.markai.os/contents/splash/esfera.png" "$C/tema/lnf-claro/contents/splash/esfera.png"
cp -a "$T/sistema/debian/tema/iconos/markai" "$C/tema/iconos-markai"
# JC 26/11: el vidrio en todo el sistema: las ventanas (Kvantum, los dos temas que dibuja kvantum/generar.py), los
# colores, el aspecto (estilo kvantum), efectos (elige el tema al entrar) y lo de cada persona nueva y GTK, sacado de
# crear-tema.sh para que sea lo mismo que en la ISO
python3 "$T/sistema/debian/tema/kvantum/generar.py" "$C/tema/kvantum"
python3 "$T/sistema/debian/tema/konsole/generar.py" "$C/tema/konsole"   # JC 02/12: el terminal de vidrio (4 perfiles y 4 esquemas)
cp "$T/sistema/debian/tema/colores/Markai.colors" "$C/tema/Markai.colors"
cp "$T/sistema/debian/tema/iconos/heredar-breeze.sh" "$C/tema/heredar-breeze.sh"   # red de seguridad de Preferencias (JC 30/11)
cp "$T/sistema/debian/tema/lnf/org.markai.os/contents/defaults" "$C/tema/lnf-defaults"
cp "$T/sistema/efectos" "$C/lib/efectos"
cp "$T/sistema/touchpad" "$C/lib/touchpad"   # JC 02/12: clic derecho también en la esquina del touchpad
sed -n "/^install -D -m 644 \/dev\/stdin \/etc\/skel\/.config\/Kvantum\/kvantum.kvconfig <<'KVANTUM'$/,/^KVANTUM$/p" \
  "$T/sistema/debian/tema/crear-tema.sh" | sed '1d;$d' > "$C/tema/kvantum.kvconfig"
sed -n "/^  install -D -m 644 \/dev\/stdin \"\/etc\/xdg\/\$g\/settings.ini\" <<'GTK'$/,/^GTK$/p" \
  "$T/sistema/debian/tema/crear-tema.sh" | sed '1d;$d' > "$C/tema/gtk-settings.ini"
grep -qx 'theme=Markai' "$C/tema/kvantum.kvconfig" && grep -qx 'gtk-theme-name=Breeze' "$C/tema/gtk-settings.ini" \
  || { echo "no encontré en crear-tema.sh lo de cada persona nueva (Kvantum) o lo de GTK" >&2; exit 1; }
cp "$T/sistema/debian/tema/grub/markai-arranque.cfg" "$C/sistema/"   # JC 01/12: arranque sin pantallazos negros
# JC 23/11: el inicio de Plasma (la esfera que baja al dock) aterriza en el sitio de la esfera del dock (QML; se lee al entrar)
cp "$T/sistema/debian/tema/lnf/org.markai.os/contents/splash/Splash.qml" "$C/inicio/"
(cd "$C" && find . -type f | sort | xargs sha256sum) > "$T/MANIFIESTO"
# La lista entera de la ISO (el bloque <<'PAQ'), menos el instalador y la sesión en vivo (calamares*, live-*), que el
# instalador quita al terminar. Lo que ya está puesto no se descarga (plantilla.sh, faltan_de).
PAQ=$(sed -n "/<<'PAQ'\$/,/^PAQ\$/p" "$R/sistema/ubuntu/hacer-iso-ubuntu.sh" | sed '1d;$d' \
  | grep -Ev '^(calamares.*|live-.*)$' | tr '\n' ' ' | sed 's/ $//')
for p in $PAQ; do
  [[ $p =~ ^[a-z0-9][a-z0-9.+-]+$ ]] || { echo "la lista de paquetes de la ISO trae algo raro: «${p}»" >&2; exit 1; }
done
for p in kde-plasma-desktop hplip unattended-upgrades xdg-user-dirs python3-onnxruntime curl python3-pip pipx \
         software-properties-common flatpak; do
  [[ " $PAQ " == *" $p "* ]] || { echo "no encontré la lista de paquetes de la ISO (falta $p)" >&2; exit 1; }
done
COMMIT=$(git -C "$R" rev-parse --short HEAD)
sed -e "s/@VERSION@/$VERSION/" -e "s/@PAQUETES@/$PAQ/" -e "s/@COMMIT@/$COMMIT/" "$R/sistema/actualizacion/plantilla.sh" > "$SALIDA"
tar -czf - -C "$T" carga MANIFIESTO | base64 >> "$SALIDA"
# La firma: «markai-actualizacion / fecha / sha256 de todo lo de arriba», firmado con Ed25519 (markai-actualizar)
FECHA=$(date +%s)
printf 'markai-actualizacion\nfecha=%s\nsha256=%s\n' "$FECHA" "$(sha256sum < "$SALIDA" | cut -d' ' -f1)" > "$T/mensaje"
MARKAI_FIRMA_LLAVE="$LLAVE_FIRMA" bash "$R/sistema/actualizacion/firmar.sh" "$T/mensaje" "$T/firma" \
  || { rm -f "$SALIDA"; echo "no pude firmar (¿openssl con Ed25519?)" >&2; exit 1; }
printf '#FIRMA fecha=%s sig=%s\n' "$FECHA" "$(base64 < "$T/firma" | tr -d '\n')" >> "$SALIDA"
MARKAI_FIRMA_PUBLICA="$PUBLICA" MARKAI_FIRMA_RESERVA="$RESERVA" bash "$R/sistema/actualizacion/markai-actualizar" \
  --comprobar "$SALIDA" \
  || { rm -f "$SALIDA"; echo "la firma no se comprueba con la llave pública del sistema: ¿llave equivocada?" >&2; exit 1; }
chmod 755 "$SALIDA"
echo "$SALIDA ($VERSION, $COMMIT, $(du -h "$SALIDA" | cut -f1))"
