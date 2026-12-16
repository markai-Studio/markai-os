#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Actualización de Markai OS 1 sobre un equipo ya instalado (JC 16/11: probar los arreglos sin reinstalar ni perder
# la cuenta de correo ni la llave). Uso: sudo markai-actualizar este-archivo     Volver atrás: … este-archivo --deshacer
# (la primera vez, en un equipo que aún no tiene markai-actualizar: sudo bash este-archivo; con markai-actualizar en el
# equipo, siempre «sudo markai-actualizar»: comprueba la firma antes de correr nada)
# Lo hace hacer-actualizacion.sh: debajo de __CARGA__ va el programa nuevo (tar.gz en base64) con su lista de sumas, y
# en la última línea la firma Ed25519 de Markai Studio de todo lo de antes (auditoría 22/11).
#
# FIRMA Y CONFIANZA EN EL PRIMER USO (auditoría 22/11). Un equipo con /usr/share/markai/firma/actualizaciones.pem solo
# acepta archivos firmados con la llave de Markai Studio (este mismo archivo lo comprueba, y markai-actualizar, que es
# del sistema, lo comprueba ANTES de correrlo: esa es la protección de verdad, porque un archivo cambiado podría
# quitarse su propia comprobación). Los equipos instalados antes del 22/11 (el Asus) aún no tienen la llave: la
# PRIMERA actualización que la trae solo se puede comprobar con su suma, como antes (confianza en el primer uso). Esa
# vez hay que usar un archivo recibido directamente de quien lo fabrica. Desde ahí, todas van firmadas.
# LLAVE DE RESERVA (JC 26/11): vale la firma de la principal o la de la de reserva (reserva.pem, si está), y la carga
# trae las dos (poner_las_llaves). Así se rota si se pierde la principal (v3/CONTRATO.md, «Llave de reserva»).
set -euo pipefail
VERSION=@VERSION@
PAQUETES="@PAQUETES@"
FIRMA_PUBLICA=/usr/share/markai/firma/actualizaciones.pem
FIRMA_RESERVA=/usr/share/markai/firma/reserva.pem
ARCHIVO=${MARKAI_ARCHIVO:-$0}   # markai-actualizar corre una copia de root; a la persona se le nombra el suyo
# Revisión 22/11 (B3): con markai-actualizar en el equipo, se enseña a usarlo (comprueba la firma antes de correr
# nada; «sudo bash ARCHIVO» deja que un archivo cambiado se salte su propia comprobación)
ACTUALIZAR=/usr/sbin/markai-actualizar
if [[ -x $ACTUALIZAR ]]; then ORDEN="sudo markai-actualizar"; else ORDEN="sudo bash"; fi
V3=/usr/lib/markai/v3
COPIA=/var/backups/markai/v3-antes-$VERSION.tar.gz
# Lo de fuera de v3 que también cambia (revisión 17/11): la IA local y su elección, el brazo y la unidad de la IA
COPIA_SISTEMA=/var/backups/markai/sistema-antes-$VERSION.tar.gz
RUTAS_SISTEMA="usr/share/plasma/look-and-feel/org.markai.os/contents/splash/Splash.qml usr/share/plasma/desktoptheme/markai usr/lib/markai/ia usr/lib/markai/equipo.py usr/lib/markai-v3/brazo etc/systemd/system/markai-ia.service usr/lib/systemd/system/markai-brazo.service usr/lib/systemd/user/markai-nucleo.service usr/lib/systemd/user/markai-llavero.service usr/lib/systemd/user/markai-actualizaciones.service usr/lib/systemd/user/markai-actualizaciones.timer usr/lib/systemd/user/markai-copias.service usr/lib/systemd/user/markai-copias.timer usr/lib/systemd/user/markai-copias.path usr/lib/systemd/user/markai-foco.service usr/lib/systemd/user/markai-novedades.service usr/lib/systemd/user/markai-novedades.timer usr/lib/systemd/user/markai-novedades.path usr/lib/systemd/user/markai-vidrio.service usr/lib/systemd/user/markai-vidrio.path usr/share/applications/markai-papelera.desktop usr/share/kio/servicemenus/markai-fondo.desktop usr/lib/systemd/user/markai-dictado-local.socket usr/lib/systemd/user/markai-dictado-local.service usr/lib/systemd/user/markai-voz-local.socket usr/lib/systemd/user/markai-voz-local.service usr/lib/systemd/user/markai-equipos.service etc/systemd/system/markai-dictado-bajar.service etc/systemd/system/markai-dictado-bajar.timer etc/systemd/system/markai-voz-natural-bajar.service etc/systemd/system/markai-voz-natural-bajar.timer usr/share/Kvantum/Markai usr/share/Kvantum/MarkaiLigero usr/share/Kvantum/MarkaiClaro usr/share/Kvantum/MarkaiClaroLigero usr/share/color-schemes/Markai.colors usr/share/color-schemes/MarkaiClaro.colors usr/share/konsole/Markai.profile usr/share/konsole/Markai.colorscheme usr/share/konsole/MarkaiLigero.profile usr/share/konsole/MarkaiLigero.colorscheme usr/share/konsole/MarkaiClaro.profile usr/share/konsole/MarkaiClaro.colorscheme usr/share/konsole/MarkaiClaroLigero.profile usr/share/konsole/MarkaiClaroLigero.colorscheme etc/xdg/konsolerc usr/share/plasma/desktoptheme/markai-claro usr/share/plasma/look-and-feel/org.markai.os.claro usr/share/icons/markai usr/lib/markai/efectos usr/lib/markai/touchpad etc/xdg/autostart/markai-touchpad.desktop usr/share/plasma/look-and-feel/org.markai.os/contents/defaults etc/xdg/kdeglobals etc/skel/.config/Kvantum/kvantum.kvconfig etc/xdg/gtk-3.0/settings.ini etc/xdg/gtk-4.0/settings.ini usr/share/applications/markai-guia.desktop usr/share/plasma/systemsettings/externalmodules/markai-protector.desktop usr/share/plasma/systemsettings/externalmodules/markai-aplicaciones.desktop usr/share/applications/markai-aplicaciones-abrir.desktop usr/share/icons/markai/apps/markai-guia.svg usr/share/icons/markai/apps/markai-papelera.svg usr/share/icons/markai/apps/markai-papelera-llena.svg usr/share/polkit-1/actions/org.markai.brazo.policy usr/lib/systemd/user/markai-dictado.service usr/share/python-apt/templates/markai.info usr/share/python-apt/templates/markai.mirrors usr/share/distro-info/markai.csv usr/share/applications/markai.desktop usr/share/applications/markai-agente.desktop usr/lib/markai/v3/cara/markai-cara usr/lib/markai/v3/dock/markai-dock etc/xdg/klipperrc etc/xdg/mimeapps.list etc/xdg/plasmanotifyrc etc/xdg/kwalletrc etc/firefox/policies/policies.json etc/firefox-esr/policies/policies.json etc/libreoffice/registry/markai.xcd usr/share/applications/markai-fondo.desktop usr/local/share/applications/org.kde.kinfocenter.desktop usr/share/wallpapers/Markai usr/share/wallpapers/Markai-Obsidiana usr/share/wallpapers/Markai-Trazo usr/share/wallpapers/Markai-Alba usr/share/wallpapers/Markai-Campo usr/share/wallpapers/Markai-Duna usr/share/wallpapers/Markai-Eclipse usr/share/wallpapers/Markai-Monolito usr/share/wallpapers/Markai-Pulso usr/share/sddm/themes/markai/Main.qml etc/default/grub.d/markai-arranque.cfg"
# Revisión 24/11: de esas, las que NO estaban antes de esta actualización (las puso ella): --deshacer las quita
NUEVAS_SISTEMA=/var/backups/markai/sistema-nuevas-$VERSION
# Dónde busca Markai sus actualizaciones por internet. Revisión 25/11: si la puso esta actualización se apunta (.puesta:
# lo que puso; .antes: lo que había, si había) para que --deshacer la quite, solo si nadie la cambió después
CONF_CANAL=/etc/markai/actualizaciones.conf
CONF_APUNTE=/var/backups/markai/actualizaciones-conf-$VERSION
# Lo que esta actualización arranca en la sesión de cada persona: --deshacer lo para también ahí (revisión 25/11)
# Revisión 26/11: también Syncthing de cada persona (markai-equipos.service), si lo arrancó su Markai nuevo
UNIDADES_DE_SESION="markai-vidrio.path markai-vidrio.service markai-novedades.timer markai-novedades.path markai-novedades.service markai-dictado-local.socket markai-dictado-local.service markai-voz-local.socket markai-voz-local.service markai-foco.service markai-equipos.service"
dice() { printf '\n» %s\n' "$*"; }
comprobar_firma() {
  local f=$1 llave=$2 ultima fecha sig d r
  ultima=$(tail -n 1 "$f")
  [[ $ultima =~ ^\#FIRMA\ fecha=([0-9]+)\ sig=([A-Za-z0-9+/=]+)$ ]] || return 1
  fecha=${BASH_REMATCH[1]}; sig=${BASH_REMATCH[2]}
  d=$(mktemp -d) || return 1
  printf 'markai-actualizacion\nfecha=%s\nsha256=%s\n' "$fecha" "$(sed '$d' "$f" | sha256sum | cut -d' ' -f1)" > "$d/mensaje"
  r=1
  if printf '%s' "$sig" | base64 -d > "$d/firma" 2>/dev/null; then
    openssl pkeyutl -verify -pubin -inkey "$llave" -rawin -in "$d/mensaje" -sigfile "$d/firma" >/dev/null 2>&1 && r=0
  fi
  rm -rf "$d"
  [[ $r == 0 ]] && FECHA_FIRMA=$fecha
  return $r
}
# firma_de_markai ARCHIVO PRINCIPAL RESERVA → 0 si lo firmó la principal o la de reserva (si está).
firma_de_markai() {
  local f=$1 principal=$2 reserva=$3
  comprobar_firma "$f" "$principal" && return 0
  [[ -n $reserva && -f $reserva ]] && comprobar_firma "$f" "$reserva"
}
# poner_las_llaves CARGA · las dos llaves públicas que trae la carga. Solo se llega aquí con la firma ya comprobada con
# las que había (la principal o la de reserva), así que una actualización firmada con la de reserva puede traer una
# principal NUEVA y una reserva nueva, y quedan puestas (la rotación). Una firmada por otra llave no pasa de la
# comprobación. Si la carga no trae reserva.pem, la que hay se queda. --deshacer no las toca (una rotación no se deshace).
poner_las_llaves() {
  local c=$1
  install -D -m 644 "$c/firma/actualizaciones.pem" "$FIRMA_PUBLICA" || return 1
  if [[ -f $c/firma/reserva.pem ]]; then install -D -m 644 "$c/firma/reserva.pem" "$FIRMA_RESERVA" || return 1; fi
}
# Vuelve a la copia sin quedarse nunca sin núcleo (revisión 17/11: antes se borraba el núcleo y luego se sacaba la
# copia; si la copia fallaba, Markai se quedaba sin núcleo). Primero se saca entera a una carpeta aparte, en el mismo
# disco; solo si salió bien se cambia una por otra. Lo de fuera de v3 (COPIA_SISTEMA; las copias de antes del 17/11
# no la tienen) también se saca entero antes de tocar nada, y vuelve cada pieza tal como estaba.
volver_a_la_copia() {
  local R p D
  R=$(mktemp -d "$(dirname "$V3")/.markai-copia.XXXXXX") || return 1
  if ! tar -xzf "$COPIA" -C "$R" || [[ ! -d $R/v3/nucleo ]]; then
    rm -rf "$R"; return 1
  fi
  if [[ -n ${COPIA_SISTEMA:-} && -f $COPIA_SISTEMA ]]; then
    if ! mkdir "$R/sistema-copia" || ! tar -xzf "$COPIA_SISTEMA" -C "$R/sistema-copia"; then
      rm -rf "$R"; return 1
    fi
  fi
  # Revisión 24/11: el árbol v3 entero vuelve a ser el de la copia, sin mezclar (antes la copia iba encima y quedaba lo
  # que trajo la actualización: v3/sistema/copias, dock/qml/Vidrio.qml…). Dos cambios de nombre en el mismo disco: sin
  # núcleo solo un instante; si el segundo falla, vuelve el que había.
  mv "$V3" "$R/v3-nuevo" || { rm -rf "$R"; return 1; }
  if ! mv "$R/v3" "$V3"; then
    mv "$R/v3-nuevo" "$V3"; rm -rf "$R"; return 1
  fi
  for p in ${RUTAS_SISTEMA:-}; do
    [[ -e $R/sistema-copia/$p ]] || continue
    D="${RAIZ:-}/$p"
    if [[ -d $R/sistema-copia/$p ]]; then
      rm -rf "$D" && cp -a "$R/sistema-copia/$p" "$D" || echo "Aviso: no pude volver a poner /$p."
    else
      cp -a "$R/sistema-copia/$p" "$D" || echo "Aviso: no pude volver a poner /$p."
    fi
  done
  # lo que puso esta actualización y antes no estaba (las unidades nuevas, el lanzador de la papelera…), fuera; solo
  # rutas de la lista de siempre (RUTAS_SISTEMA), nunca otra cosa que diga el archivo
  if [[ -n ${NUEVAS_SISTEMA:-} && -f $NUEVAS_SISTEMA ]]; then
    while IFS= read -r p; do
      [[ " ${RUTAS_SISTEMA:-} " == *" $p "* ]] || continue
      rm -rf "${RAIZ:-}/$p" || echo "Aviso: no pude quitar /$p."
    done < "$NUEVAS_SISTEMA"
  fi
  rm -rf "$R"
}
# La de fábrica («[por decidir]», el canal apagado) o ninguna: pasa a la que trae esta actualización y se apunta. La que
# puso otro (una empresa con la suya) no se toca.
poner_conf_canal() {
  local nueva=$1
  [[ ! -f $CONF_CANAL ]] || grep -qxF 'URL_BASE=[por decidir]' "$CONF_CANAL" || return 0
  if [[ ! -f $CONF_APUNTE.puesta ]]; then   # la primera vez: cómo estaba (si estaba)
    rm -f "$CONF_APUNTE.antes"
    if [[ -f $CONF_CANAL ]]; then cp -p "$CONF_CANAL" "$CONF_APUNTE.antes" || return 1; fi
  fi
  mkdir -p "$(dirname "$CONF_CANAL")" && install -m 644 "$nueva" "$CONF_CANAL" || return 1
  cp "$nueva" "$CONF_APUNTE.puesta"
}
# --deshacer: si sigue siendo la que puso esta actualización, vuelve la de antes (o ninguna). Si alguien la cambió, se
# queda la suya.
quitar_conf_canal() {
  [[ -f $CONF_APUNTE.puesta ]] || return 0
  if [[ -f $CONF_CANAL ]] && cmp -s "$CONF_CANAL" "$CONF_APUNTE.puesta"; then
    if [[ -f $CONF_APUNTE.antes ]]; then cp -p "$CONF_APUNTE.antes" "$CONF_CANAL"; else rm -f "$CONF_CANAL"; fi
  fi
  rm -f "$CONF_APUNTE.puesta" "$CONF_APUNTE.antes"
}
# --deshacer: en la sesión de cada persona siguen vivos los que arrancó esta actualización (el temporizador de
# novedades, la puerta del dictado sin internet, el clic fuera de la barra). Se paran ya, no al reiniciar.
parar_en_las_sesiones() {
  local u
  for u in $(loginctl list-users --no-legend 2>/dev/null | awk '$2 != "" {print $2}'); do
    timeout 20 systemctl --user -M "$u@" stop $UNIDADES_DE_SESION 2>/dev/null \
      || echo "Aviso: no pude parar lo nuevo en la sesión de $u (se hará al reiniciar)."
    timeout 20 systemctl --user -M "$u@" daemon-reload 2>/dev/null || true
  done
}
# Asus 30/11: la puerta de la voz y la del dictado sin internet quedaban «activas» para systemd pero sin su archivo (el
# servicio lo borraba al dormirse) y «start» no la devuelve. reabrir_puerta PERSONA NOMBRE: si falta, se abre otra vez
# (con su servicio parado; si no, systemd no la abre). MARKAI_RUN_USER: otra carpeta, para probar.
reabrir_puerta() {
  local u=$1 n=$2 uid
  uid=$(id -u "$u" 2>/dev/null) || return 0
  [[ -S ${MARKAI_RUN_USER:-/run/user}/$uid/markai/$n.sock ]] && return 0
  timeout 20 systemctl --user -M "$u@" stop "markai-$n.service" 2>/dev/null || true
  timeout 20 systemctl --user -M "$u@" restart "markai-$n.socket" 2>/dev/null || true
}
[[ $EUID == 0 ]] || { echo "Escríbelo con sudo delante:  $ORDEN $ARCHIVO"; exit 1; }
if [[ -x $ACTUALIZAR && -z ${MARKAI_FIRMA_OK:-} ]]; then
  echo "Aviso: la próxima vez escríbelo así:  sudo markai-actualizar $ARCHIVO   (comprueba la firma antes de correr nada)"
fi
[[ -d $V3/nucleo ]] || { echo "Este equipo no tiene Markai OS 1 instalado. No toqué nada."; exit 1; }
grep -q 'boot=live' /proc/cmdline && { echo "Esto es la sesión de prueba del USB, no el equipo instalado. No toqué nada."; exit 1; }
# La firma (auditoría 22/11): con la llave ya en el equipo, sin firma buena no se toca nada
FECHA_FIRMA=$(tail -n 1 "$0" | sed -n 's/^#FIRMA fecha=\([0-9]*\) .*/\1/p')
if [[ -f $FIRMA_PUBLICA || -f $FIRMA_RESERVA ]]; then
  command -v openssl >/dev/null && firma_de_markai "$0" "$FIRMA_PUBLICA" "$FIRMA_RESERVA" \
    || { echo "Este archivo no viene firmado por Markai Studio, o lo cambiaron por el camino. No toqué nada."; exit 1; }
  if [[ ${1:-} != --deshacer && ${FECHA_FIRMA:-0} -lt $(cat /etc/markai/actualizacion-fecha 2>/dev/null || echo 0) ]]; then
    echo "Este archivo es más viejo que la actualización que ya tienes. No toqué nada."; exit 1
  fi
else
  echo "Aviso: este equipo aún no tiene la llave de Markai Studio. Esta actualización la trae; esta vez solo se comprueba"
  echo "que el archivo llegó entero (confianza en el primer uso). Desde ahora solo se pondrán actualizaciones firmadas."
fi

if [[ ${1:-} == --deshacer ]]; then
  [[ -f $COPIA ]] || { echo "No hay copia de la versión anterior ($COPIA). No toqué nada."; exit 1; }
  # JC 26/11: el vidrio, en la configuración de cada persona: vuelve lo que tenía antes (lo guardó efectos la primera
  # vez en ~/.config/markai-vidrio-antes). Antes de volver a la copia: el efectos de antes no sabe hacerlo. Vale al entrar.
  # Sin la marca de «no quiere vidrio» (--sin-marca): lo quita la actualización, no la persona; si vuelve a actualizar,
  # el vidrio vuelve. Revisión 26/11: cada persona de verdad (getent passwd: uid ≥ 1000 con su casa), no solo /home/*.
  # Y sus rutinas programadas (Markai aprende: markai-rutina-*.timer en ~/.config/systemd/user) se desactivan: la
  # versión de antes no las conoce (la rutina sigue apuntada; se vuelve a programar al pedirlo).
  while IFS=: read -r u _ uid _ _ h _; do
    [[ $uid =~ ^[0-9]+$ ]] && (( uid >= 1000 && uid < 65534 )) || continue
    [[ $h == /* && -d $h ]] || continue
    # JC 02/12: también la regla de ventana del vidrio QtQuick (~/.config/kwinrulesrc), aunque no haya copia de antes
    if [[ ( -d $h/.config/markai-vidrio-antes || -f $h/.config/kwinrulesrc ) && -x /usr/lib/markai/efectos ]]; then
      runuser -u "$u" -- env HOME="$h" XDG_CONFIG_HOME="$h/.config" /usr/lib/markai/efectos --deshacer-vidrio --sin-marca \
        >/dev/null 2>&1 || echo "Aviso: no pude devolver los colores de antes a $u."
    fi
    for t in "$h"/.config/systemd/user/markai-rutina-*.timer; do
      [[ -f $t && ! -L $t ]] || continue
      n=${t##*/}
      timeout 20 systemctl --user -M "$u@" disable --now "$n" >/dev/null 2>&1 || true   # con su sesión abierta, ya
      w=$h/.config/systemd/user/timers.target.wants/$n
      if [[ -L $w ]]; then rm -f "$w" || echo "Aviso: no pude quitar una rutina programada de $u."; fi
    done
  done < <(getent passwd)
  # Revisión 22/11 (B4): lo que puso la actualización y no es de seguridad, fuera: el aviso semanal (su programa vuelve
  # a la versión de antes, que no lo conoce) y lo de apt-daily para la sesión del USB. Se quedan, a propósito: las llaves
  # de Markai Studio (la principal y la de reserva: una rotación no se deshace) y markai-actualizar (solo actualizaciones
  # firmadas), los parches automáticos (20auto-upgrades y
  # 52markai-mozilla), la entrada con contraseña y el grupo markai-llave-ia con /etc/markai/ia.llave (la IA de antes no los usa)
  # Revisión 24/11: se desactivan ANTES de volver a la copia, que quita las unidades que puso esta actualización
  NUEVAS_UNIDADES="markai-actualizaciones.timer markai-copias.timer markai-copias.path markai-foco.service markai-vidrio.path markai-novedades.timer markai-novedades.path markai-dictado-local.socket markai-voz-local.socket"
  systemctl --global disable $NUEVAS_UNIDADES 2>/dev/null || true
  # el dictado sin internet (25/11): deja de bajarse (lo ya bajado en /var/lib/markai-dictado se queda: no estorba)
  systemctl disable --now markai-dictado-bajar.timer markai-voz-natural-bajar.timer 2>/dev/null || true
  systemctl stop markai-dictado-bajar.service markai-voz-natural-bajar.service 2>/dev/null || true
  if ! volver_a_la_copia; then
    systemctl --global enable $NUEVAS_UNIDADES 2>/dev/null || true
    systemctl enable markai-dictado-bajar.timer markai-voz-natural-bajar.timer 2>/dev/null || true
    echo "No pude sacar la copia de la versión anterior. Markai sigue como estaba."; exit 1
  fi
  systemctl daemon-reload 2>/dev/null || true
  parar_en_las_sesiones
  quitar_conf_canal
  rm -f /etc/markai/actualizacion
  # el tema de la barra de arriba vuelve al de antes: fuera los dibujos del nuevo de la caché de cada persona (se
  # rehacen solos al entrar)
  rm -f /home/*/.cache/plasma_theme_markai* /home/*/.cache/plasma-svgelements-markai* 2>/dev/null || true
  for s in apt-daily apt-daily-upgrade; do
    [[ -f /var/backups/markai/$s-vivo-$VERSION.nueva ]] || continue
    rm -f "/etc/systemd/system/$s.service.d/markai.conf" "/var/backups/markai/$s-vivo-$VERSION.nueva"
    rmdir "/etc/systemd/system/$s.service.d" 2>/dev/null || true
  done
  systemctl daemon-reload 2>/dev/null || true
  # KDE Connect vuelve a arrancar solo (la versión de antes de Markai no sabe arrancarlo), si lo apagó esta actualización
  # (--remove --rename lo devuelve desde /usr/share/markai/desviados; lo que ya estaba apartado de antes y esta
  # actualización solo movió ahí, se queda ahí: al lado del original, systemd lo arrancaba igual)
  if [[ -f /var/backups/markai/kdeconnect-apagado-$VERSION.nueva ]]; then
    grep -q '^# Markai OS: KDE Connect' /etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop 2>/dev/null \
      && rm -f /etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop
    for f in /etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop /usr/share/dbus-1/services/org.kde.kdeconnect.service; do
      dpkg-divert --local --rename --remove "$f" >/dev/null 2>&1 || echo "Aviso: no pude devolver $f."
    done
    rm -f "/var/backups/markai/kdeconnect-apagado-$VERSION.nueva"
  fi
  # la ventana de ajustes de KDE Connect vuelve, si la apartó esta actualización (revisión 26/11)
  if [[ -f /var/backups/markai/kdeconnect-app-$VERSION.nueva ]]; then
    for f in /usr/bin/kdeconnect-app /usr/share/applications/org.kde.kdeconnect.app.desktop; do
      dpkg-divert --local --rename --remove "$f" >/dev/null 2>&1 || echo "Aviso: no pude devolver $f."
    done
    rm -f "/var/backups/markai/kdeconnect-app-$VERSION.nueva"
  fi
  # los lanzadores de Syncthing vuelven a la lista de aplicaciones, si los escondió esta actualización
  if [[ -f /var/backups/markai/syncthing-escondido-$VERSION.nueva ]]; then
    for f in /usr/share/applications/syncthing-start.desktop /usr/share/applications/syncthing-ui.desktop; do
      dpkg-divert --local --rename --remove "$f" >/dev/null 2>&1 || echo "Aviso: no pude devolver $f."
    done
    rm -f "/var/backups/markai/syncthing-escondido-$VERSION.nueva"
  fi
  # la sesión del escritorio como estaba (JC 20/11: se empezó a abrir vacía); sin copia, se deja como está
  S=/var/backups/markai/sesion-antes-$VERSION
  if [[ -f $S.nueva ]]; then   # antes no había /etc/xdg/ksmserverrc: la puso esta actualización
    rm -f /etc/xdg/ksmserverrc "$S.nueva"
  fi
  if [[ -f $S.tar.gz ]]; then
    tar -xzf "$S.tar.gz" -C / 2>/dev/null || echo "Aviso: no pude devolver la sesión del escritorio como estaba."
  fi
  dice "Listo: volvió la versión anterior de Markai. Reinicia el equipo."
  echo "  Los programas nuevos (impresoras, escáner, LibreOffice…) y los parches de seguridad automáticos siguen puestos."
  echo "  También la firma de Markai Studio: solo se ponen actualizaciones firmadas (sudo markai-actualizar ARCHIVO.sh)."
  exit 0
fi

dice "Revisando el archivo de la actualización… (tarda un momento)"   # JC 20/11: tras la contraseña no salía nada
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
sed -n '/^__CARGA__$/,$p' "$0" | tail -n +2 | grep -v '^#FIRMA ' | base64 -d | tar -xz -C "$T" \
  || { echo "El archivo de actualización está incompleto o dañado. Cópialo otra vez. No toqué nada."; exit 1; }
(cd "$T/carga" && sha256sum --quiet --strict -c ../MANIFIESTO) \
  || { echo "El archivo de actualización está dañado. Cópialo otra vez. No toqué nada."; exit 1; }

# Revisión 19/11: sin internet se paraba aquí aunque todos los programas ya estuvieran puestos. Si ya están todos
# (instalados de verdad, «ii»), no se descarga nada; si falta alguno y no hay red, se para y lo dice claro.
# Revisión 26/11: el celular (kdeconnect) y Mis equipos (syncthing) son opcionales: sin internet, la actualización por USB
# sigue sin ellos y lo dice (antes se caía entera). Markai ya sabe vivir sin ellos (SIN_KDECONNECT, SIN_SYNCTHING).
# JC 26/11: el vidrio en las ventanas (Kvantum) también: sin él, las ventanas siguen con Breeze (lo demás del vidrio sí va)
OPCIONALES="kdeconnect syncthing qt6-style-kvantum qt5-style-kvantum haruna libreoffice-impress"
# los paquetes de la lista que no están puestos de verdad («ii»)
faltan_de() {
  local p
  for p in "$@"; do
    [[ $(dpkg-query -W -f='${db:Status-Abbrev}' "$p" 2>/dev/null) == ii* ]] || echo "$p"
  done
}
NECESARIOS=$(for p in $PAQUETES; do [[ " $OPCIONALES " == *" $p "* ]] || echo "$p"; done | tr '\n' ' ')
FALTAN_OPCIONALES=""
poner_los_paquetes() {
  local faltan faltan_op hay_lista=""
  faltan=$(faltan_de $NECESARIOS | tr '\n' ' ' | sed 's/ $//')
  faltan_op=$(faltan_de $(for p in $OPCIONALES; do [[ " $PAQUETES " == *" $p "* ]] && echo "$p"; done) | tr '\n' ' ' | sed 's/ $//')
  if [[ -z $faltan && -z $faltan_op ]]; then
    dice "1/3 · Los programas que necesita esta versión ya estaban puestos: no hace falta descargar nada."
    return 0
  fi
  export DEBIAN_FRONTEND=noninteractive
  if [[ -n $faltan ]]; then
    dice "1/3 · Descargando los programas que le faltan a este equipo ($faltan). Puede tardar unos minutos."
    if ! apt-get -o DPkg::Lock::Timeout=600 -q update || \
       ! apt-get -o DPkg::Lock::Timeout=600 -q -y install $faltan; then
      echo; echo "No pude descargar los programas que le faltan a este equipo ($faltan). ¿Hay internet? El programa de Markai no lo cambié."
      return 1
    fi
    hay_lista=1
  fi
  if [[ -n $faltan_op ]]; then
    dice "1/3 · Descargando lo que une este equipo con tu celular y con tus otros equipos ($faltan_op)."
    if { [[ -n $hay_lista ]] || apt-get -o DPkg::Lock::Timeout=600 -q update; } && \
       apt-get -o DPkg::Lock::Timeout=600 -q -y install $faltan_op; then
      return 0
    fi
    FALTAN_OPCIONALES=$faltan_op
    echo "Aviso: sin internet no pude ponerlo; sigo con lo demás."
    [[ " $faltan_op " == *" syncthing "* ]] && echo "  Mis equipos se activará cuando haya internet (con la próxima actualización)."
    [[ " $faltan_op " == *" kdeconnect "* ]] && echo "  Lo del celular se activará cuando haya internet (con la próxima actualización)."
    [[ " $faltan_op " == *" haruna "* ]] && echo "  El reproductor de vídeo y música llegará cuando haya internet (con la próxima actualización)."
    [[ " $faltan_op " == *"kvantum"* ]] && echo "  El vidrio en las ventanas de los programas llegará cuando haya internet (con la próxima actualización)."
  fi
  return 0
}
# JC 24/11: antes de tocar nada, la foto del sistema (los programas con sus versiones y /etc), para poder decir luego
# «vuelve como estaba antes de la actualización». La toma el brazo nuevo (el de esta carga); si no sale, se avisa y
# se sigue: esta actualización ya guarda su propia copia para --deshacer.
python3 -I "$T/carga/brazo/sistema.py" foto markai "antes de la actualización $VERSION" >/dev/null 2>&1 \
  || echo "Aviso: no pude guardar la foto del sistema de antes (sigo igual)."
poner_los_paquetes || exit 1

dice "2/3 · Guardando la versión de ahora y poniendo la nueva."
install -d -m 700 /var/backups/markai
if [[ ! -f $COPIA ]]; then
  tar -czf "$COPIA.parcial" -C /usr/lib/markai v3 && mv "$COPIA.parcial" "$COPIA" \
    || { rm -f "$COPIA.parcial"; echo "No pude guardar la versión de ahora. No toqué nada."; exit 1; }
fi
if [[ ! -f $COPIA_SISTEMA ]]; then
  for p in $RUTAS_SISTEMA; do if [[ -e /$p ]]; then echo "$p"; fi; done > "$T/rutas"
  for p in $RUTAS_SISTEMA; do if [[ ! -e /$p ]]; then echo "$p"; fi; done > "$NUEVAS_SISTEMA"
  tar -czf "$COPIA_SISTEMA.parcial" -C / -T "$T/rutas" && mv "$COPIA_SISTEMA.parcial" "$COPIA_SISTEMA" \
    || { rm -f "$COPIA_SISTEMA.parcial" "$NUEVAS_SISTEMA"; echo "No pude guardar la versión de ahora. No toqué nada."; exit 1; }
fi
C="$T/carga"
# Todo o nada: si algo no se pone o no se lee, vuelve entero lo de antes (v3, la IA, equipo.py, el brazo y la unidad)
poner_lo_nuevo() {
  install -m 644 "$C"/nucleo/*.py "$V3/nucleo/" || return 1
  install -m 644 "$C"/idiomas/*.json "$V3/idiomas/" || return 1
  install -m 644 "$C/CONTRATO.md" "$V3/" || return 1
  install -m 755 "$C"/sistema/{saludo,llavero,oido,resumen,alarma,actualizaciones,copias,novedades,rutina} "$V3/sistema/" || return 1   # 26/11: rutina (Markai aprende)
  install -m 755 "$C/sistema/celular-boton" "$V3/sistema/" || return 1   # JC 25/11: los botones de Markai en el celular
  # JC 26/11: la guía de Markai: lo que la abre, su lanzador en el inicio y su icono (si el tema de iconos está)
  install -m 755 "$C/sistema/guia" "$V3/sistema/" || return 1
  # JC 02/12: «Protector de pantalla» en Preferencias (-D: la carpeta externalmodules puede no existir)
  install -m 755 "$C/sistema/protector" "$V3/sistema/" || return 1
  install -D -m 644 "$C/sistema/markai-protector.desktop" /usr/share/plasma/systemsettings/externalmodules/markai-protector.desktop || return 1
  # JC 03/12: «Aplicaciones» en Preferencias (desinstalar con el ratón) y el «Desinstalar…» del dock
  install -m 755 "$C/sistema/aplicaciones" "$V3/sistema/" || return 1
  install -D -m 644 "$C/sistema/markai-aplicaciones.desktop" /usr/share/plasma/systemsettings/externalmodules/markai-aplicaciones.desktop || return 1
  install -D -m 644 "$C/sistema/markai-aplicaciones-abrir.desktop" /usr/share/applications/markai-aplicaciones-abrir.desktop || return 1
  install -m 644 "$C/sistema/markai-guia.desktop" /usr/share/applications/markai-guia.desktop || return 1
  # JC 30/11: clic derecho en una imagen -> «Poner como fondo de escritorio»
  install -D -m 755 "$C/sistema/markai-fondo.desktop" /usr/share/kio/servicemenus/markai-fondo.desktop || return 1
  if [[ -d /usr/share/icons/markai/apps ]]; then
    # JC 30/11: los iconos propios de Markai (Preferencias, equipos, estados, lugares y apps comunes) en vez de los de
    # Breeze heredados: el tema entero, nuevo (lo heredado de antes se va con él; deshacer lo devuelve)
    rm -rf /usr/share/icons/markai && cp -a "$C/tema/iconos-markai" /usr/share/icons/markai || return 1
    chmod -R a+rX /usr/share/icons/markai || return 1
    install -m 644 "$C/sistema/markai-guia.svg" /usr/share/icons/markai/apps/markai-guia.svg || return 1
    # JC 27/11: la papelera del dock con el estilo de los demás (el dock enseña la llena si hay algo dentro)
    install -m 644 "$C/sistema/markai-papelera.svg" "$C/sistema/markai-papelera-llena.svg" /usr/share/icons/markai/apps/ || return 1
    # revisión 29/11: que los programas vean ya los iconos nuevos (como crear-tema.sh)
    # JC 30/11: red de seguridad: la sección de Preferencias de un programa de fuera sin icono propio, la de Breeze
    bash "$C/tema/heredar-breeze.sh" 2>/dev/null || true
    gtk-update-icon-cache -q /usr/share/icons/markai 2>/dev/null || true
  fi
  install -m 644 "$C/sistema/vad.py" "$V3/sistema/" || return 1
  # el dictado sin internet (25/11): el oído lo importa; el modelo lo baja el equipo (markai-dictado-bajar)
  install -m 644 "$C/sistema/dictado_local.py" "$V3/sistema/" || return 1
  install -d -m 755 "$V3/sistema/modelos" || return 1
  install -m 644 "$C"/modelos/{LICENCIA-canary.txt,LICENCIA-sherpa-onnx.txt} "$V3/sistema/modelos/" || return 1
  # la voz sin internet (JC 26/11): su programa y licencias. La rápida (davefx) la baja la misma unidad que el dictado;
  # la natural (Kokoro), la suya, solo en equipos modernos
  install -m 644 "$C/sistema/voz_local.py" "$V3/sistema/" || return 1
  install -m 644 "$C"/modelos/{LICENCIA-piper-es_ES-davefx.txt,LICENCIA-piper-en_US-kristin.txt,LICENCIA-piper-it_IT-serena.txt,LICENCIA-espeak-ng.txt,LICENCIA-kokoro.txt} "$V3/sistema/modelos/" || return 1
  rm -f "$V3/sistema/modelos/LICENCIA-piper-es_MX-ald.txt"   # la ald ya no va (26/11)
  install -m 644 "$C"/unidades/markai-{dictado-bajar,voz-natural-bajar}.{service,timer} /etc/systemd/system/ || return 1
  # JC 24/11: un clic fuera cierra la barra. Ese arreglo vive en el programa compilado de la barra, que no va aquí: lo
  # hace este ayudante con la barra de antes (con la nueva ni arranca; markai-foco.service)
  install -m 755 "$C/sistema/foco" "$V3/sistema/" || return 1
  # JC 24/11: la voz (el pitido del «sí o no» se quita al contestar). Solo si el equipo ya la tiene: Markai OS 1 puede
  # ir sin voz y entonces no se pone. Sus programas y textos, como montar-sistema.sh; ni modelos ni servicios.
  if [[ -f $V3/voz/voz.py ]]; then
    install -m 644 "$C"/voz/*.py "$V3/voz/" || return 1
    for f in "$C"/voz/*.txt; do [[ -e $f ]] || continue; install -m 644 "$f" "$V3/voz/" || return 1; done
  fi
  install -d -m 755 "$V3/sistema/modelos" || return 1                      # quitar fondos (JC 19/11)
  install -m 644 "$C"/modelos/{u2netp.onnx,LICENCIA-u2netp.txt} "$V3/sistema/modelos/" || return 1
  # Revisión 29/11: los programas compilados de la barra y del dock (x86-64; su C++ cambió desde la beta), donde los pone
  # la ISO (montar-sistema.sh). Solo si el equipo ya los tiene y es x86-64 (la carga no trae otros). La barra y el dock
  # que corren se vuelven a arrancar al final (si no, el núcleo deja de fiarse de la barra: su programa ya no es el
  # instalado).
  if [[ $(uname -m) == x86_64 ]]; then
    if [[ -e $V3/cara/markai-cara ]]; then install -m 755 "$C/bin/markai-cara" "$V3/cara/markai-cara" || return 1; fi
    if [[ -e $V3/dock/markai-dock ]]; then install -m 755 "$C/bin/markai-dock" "$V3/dock/markai-dock" || return 1; fi
  fi
  if [[ -d $V3/cara/qml ]]; then   # la interfaz de la barra (QML, se lee al arrancar)
    install -m 644 "$C"/cara/*.qml "$V3/cara/qml/" || return 1
    install -m 644 "$C"/cara/*.js "$V3/cara/qml/" || return 1                 # los textos por idioma (idioma-en 14/12)
    install -d -m 755 "$V3/cara/qml/protectores" || return 1                  # los protectores de diseño (JC 22/11)
    install -m 644 "$C"/cara/protectores/* "$V3/cara/qml/protectores/" || return 1
    for q in "$C"/cara/*.qsb; do [[ -e $q ]] || continue; install -m 644 "$q" "$V3/cara/qml/" || return 1; done
  fi
  if [[ -d $V3/dock/qml ]]; then   # la papelera en el dock (JC 19/11)
    install -m 644 "$C/dock/Dock.qml" "$V3/dock/qml/" || return 1
    install -m 644 "$C/dock/Textos.js" "$V3/dock/qml/" || return 1         # sus textos por idioma (idioma-en 14/12)
    install -m 644 "$C/dock/Vidrio.qml" "$V3/dock/qml/" || return 1         # el vidrio de Markai (JC 24/11)
    install -m 644 "$C/dock/Tema.qml" "$V3/dock/qml/" || return 1           # sus colores, claro y oscuro (lupa 30/11)
    install -m 644 "$C/dock/MarkaiEsfera.qml" "$V3/dock/qml/" || return 1   # la del inicio de Plasma (JC 24/11)
    install -m 644 "$C/dock/markai-papelera.desktop" /usr/share/applications/markai-papelera.desktop || return 1
  fi
  # JC 23/11: la esfera del inicio de Plasma aterriza donde está la del dock (solo si el tema de Markai está puesto)
  if [[ -d /usr/share/plasma/look-and-feel/org.markai.os/contents/splash ]]; then
    install -m 644 "$C/inicio/Splash.qml" /usr/share/plasma/look-and-feel/org.markai.os/contents/splash/Splash.qml || return 1
  fi
  # JC 24/11: el vidrio de Markai también en la barra de arriba (el tema de Plasma; solo si está puesto). Vale al entrar.
  if [[ -d /usr/share/plasma/desktoptheme/markai ]]; then
    cp -r "$C/tema/markai/." /usr/share/plasma/desktoptheme/markai/ || return 1
    chmod -R a+rX /usr/share/plasma/desktoptheme/markai || return 1
    # JC 30/11: el mismo vidrio en claro (lo pone el botón «Claro» de Apariencia)
    rm -rf /usr/share/plasma/desktoptheme/markai-claro && cp -r "$C/tema/markai-claro" /usr/share/plasma/desktoptheme/markai-claro || return 1
    chmod -R a+rX /usr/share/plasma/desktoptheme/markai-claro || return 1
  fi
  # JC 26/11: el vidrio en todo el sistema. Las ventanas (Kvantum, los dos temas de Markai), los colores, efectos (al
  # entrar elige el tema con o sin desenfoque y, la primera vez, quita de cada persona los colores claros de antes, solo
  # si siguen como los dejó Markai; --deshacer los devuelve), y lo de todo el equipo: /etc/xdg/kdeglobals (solo los
  # grupos que siguen siendo los de Markai), cada persona nueva con «Markai» y GTK en oscuro (si no había nada puesto)
  install -d -m 755 /usr/share/Kvantum || return 1
  rm -rf /usr/share/Kvantum/Markai /usr/share/Kvantum/MarkaiLigero /usr/share/Kvantum/MarkaiClaro /usr/share/Kvantum/MarkaiClaroLigero || return 1
  cp -r "$C/tema/kvantum/Markai" "$C/tema/kvantum/MarkaiLigero" "$C/tema/kvantum/MarkaiClaro" "$C/tema/kvantum/MarkaiClaroLigero" /usr/share/Kvantum/ || return 1
  chmod -R a+rX /usr/share/Kvantum/Markai /usr/share/Kvantum/MarkaiLigero /usr/share/Kvantum/MarkaiClaro /usr/share/Kvantum/MarkaiClaroLigero || return 1
  install -D -m 644 "$C/tema/Markai.colors" /usr/share/color-schemes/Markai.colors || return 1
  # JC 02/12: el terminal (Konsole) de vidrio: cuatro perfiles y cuatro esquemas (-D: /usr/share/konsole puede no existir) y
  # «Markai» de perfil por defecto del equipo, solo si nadie puso uno (un konsolerc de otra mano se queda). Todo en
  # RUTAS_SISTEMA: --deshacer lo quita o lo devuelve. Lo de cada persona lo pone efectos al entrar.
  for f in "$C"/tema/konsole/perfiles/*.profile "$C"/tema/konsole/esquemas/*.colorscheme; do
    install -D -m 644 "$f" "/usr/share/konsole/${f##*/}" || return 1
  done
  [[ -e /etc/xdg/konsolerc ]] || install -D -m 644 /dev/stdin /etc/xdg/konsolerc <<'KONSOLERC' || return 1
[Desktop Entry]
DefaultProfile=Markai.profile
KONSOLERC
  install -D -m 644 "$C/tema/MarkaiClaro.colors" /usr/share/color-schemes/MarkaiClaro.colors || return 1   # JC 30/11: el claro
  install -m 755 "$C/lib/efectos" /usr/lib/markai/efectos || return 1
  # JC 02/12: el clic derecho del touchpad también en la esquina de abajo a la derecha (se aplica al entrar)
  install -m 755 "$C/lib/touchpad" /usr/lib/markai/touchpad || return 1
  [[ -e /etc/xdg/autostart/markai-touchpad.desktop ]] || install -D -m 644 /dev/stdin /etc/xdg/autostart/markai-touchpad.desktop <<'TOUCHPAD' || return 1
[Desktop Entry]
Type=Application
Name=Markai · touchpad
Comment=Deja el touchpad como en un Mac la primera vez
Exec=/usr/lib/markai/touchpad --aplicar
NoDisplay=true
TOUCHPAD
  if [[ -f /usr/share/plasma/look-and-feel/org.markai.os/contents/defaults ]]; then
    install -m 644 "$C/tema/lnf-defaults" /usr/share/plasma/look-and-feel/org.markai.os/contents/defaults || return 1
    # JC 30/11: el aspecto claro de Markai (antes de --vidrio-sistema: si está, «Claro» de Apariencia apunta a él)
    rm -rf /usr/share/plasma/look-and-feel/org.markai.os.claro || return 1
    cp -r "$C/tema/lnf-claro" /usr/share/plasma/look-and-feel/org.markai.os.claro || return 1
    chmod -R a+rX /usr/share/plasma/look-and-feel/org.markai.os.claro || return 1
  fi
  # JC 01/12: el claro lleva el inicio del escritorio de Markai (lo trae lnf-claro; aquí el último Splash.qml, igual al oscuro)
  if [[ -d /usr/share/plasma/look-and-feel/org.markai.os.claro/contents/splash && -f $C/inicio/Splash.qml ]]; then
    install -m 644 "$C/inicio/Splash.qml" /usr/share/plasma/look-and-feel/org.markai.os.claro/contents/splash/Splash.qml || return 1
  fi
  # JC 01/12 (pantallazos negros): arranque callado y sin cambio de modo de vídeo. Archivo propio (RUTAS_SISTEMA: --deshacer
  # lo quita). update-grub solo si el archivo cambió, y si falla se avisa y se sigue (el sistema arranca igual con lo de antes).
  if ! cmp -s "$C/sistema/markai-arranque.cfg" /etc/default/grub.d/markai-arranque.cfg 2>/dev/null; then
    install -D -m 644 "$C/sistema/markai-arranque.cfg" /etc/default/grub.d/markai-arranque.cfg || return 1
    if command -v update-grub >/dev/null 2>&1; then
      update-grub >/dev/null 2>&1 || echo "Aviso: no pude regenerar el menú de arranque (update-grub); el arranque sigue como estaba."
    fi
  fi
  /usr/lib/markai/efectos --vidrio-sistema /etc/xdg/kdeglobals /usr/share/color-schemes/Markai.colors || return 1
  install -D -m 644 "$C/tema/kvantum.kvconfig" /etc/skel/.config/Kvantum/kvantum.kvconfig || return 1
  for g in gtk-3.0 gtk-4.0; do
    [[ -e /etc/xdg/$g/settings.ini ]] || install -D -m 644 "$C/tema/gtk-settings.ini" "/etc/xdg/$g/settings.ini" || return 1
  done
  # JC 30/11: el portapapeles sin historial en el disco (Klipper) y el reproductor de vídeo y música por defecto
  # (Haruna), como montar-sistema.sh. Los dos van en RUTAS_SISTEMA: --deshacer los quita o los devuelve como estaban.
  install -D -m 644 "$C/xdg/klipperrc" /etc/xdg/klipperrc || return 1
  install -D -m 644 "$C/xdg/mimeapps.list" /etc/xdg/mimeapps.list || return 1
  # 2912e: Firefox sin Pocket ni patrocinados (policies.json: solo si no hay uno de otra mano, p. ej. de una empresa; el de
  # Markai lleva la clave datareporting.policy.firstRunURL), LibreOffice sin el consejo del día, «Poner como fondo» en
  # «Abrir con» (Gwenview), los avisos y la cartera como en la ISO (solo si faltan), Preferencias sin lo técnico de KDE
  # y sin el Centro de información. Todo en RUTAS_SISTEMA: --deshacer lo devuelve.
  for d in /etc/firefox /etc/firefox-esr; do
    [[ $d == /etc/firefox || -d $d ]] || continue
    if [[ ! -f $d/policies/policies.json ]] || grep -q 'datareporting.policy.firstRunURL' "$d/policies/policies.json"; then
      install -D -m 644 "$C/xdg/firefox-policies.json" "$d/policies/policies.json" || return 1
    fi
  done
  install -D -m 644 "$C/xdg/libreoffice-markai.xcd" /etc/libreoffice/registry/markai.xcd || return 1
  install -D -m 644 "$C/sistema/markai-fondo-abrir.desktop" /usr/share/applications/markai-fondo.desktop || return 1
  # VM 2912e: sin esto «Poner como fondo» no sale en «Abrir con» hasta que algo regenere la caché de tipos
  command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications 2>/dev/null || true
  install -D -m 644 "$C/xdg/kinfocenter.desktop" /usr/local/share/applications/org.kde.kinfocenter.desktop || return 1
  [[ -e /etc/xdg/plasmanotifyrc ]] || install -D -m 644 "$C/xdg/plasmanotifyrc" /etc/xdg/plasmanotifyrc || return 1
  [[ -e /etc/xdg/kwalletrc ]] || install -D -m 644 "$C/xdg/kwalletrc" /etc/xdg/kwalletrc || return 1
  /usr/lib/markai/efectos --ocultar-sistema /etc/xdg/kdeglobals >/dev/null || return 1
  # JC 30/11: el reloj de la entrada en 12 horas (solo si el tema de entrada de Markai está puesto)
  if [[ -d /usr/share/sddm/themes/markai ]]; then
    install -m 644 "$C/tema/sddm-Main.qml" /usr/share/sddm/themes/markai/Main.qml || return 1
  fi
  # JC 30/11: el fondo «Markai» cambia solo con el aspecto: la imagen clara en images/ y Contraluz (oscuro) en images_dark/
  if [[ -d /usr/share/wallpapers/Markai/contents ]]; then
    rm -rf /usr/share/wallpapers/Markai/contents/images /usr/share/wallpapers/Markai/contents/images_dark || return 1
    cp -r "$C/fondo/images" "$C/fondo/images_dark" /usr/share/wallpapers/Markai/contents/ || return 1
    chmod -R a+rX /usr/share/wallpapers/Markai || return 1
  fi
  # JC 01/12: el fondo «Markai» (y sus hermanos) tienen que salir siempre en la lista de Plasma 6: paquete de
  # fondo con KPackageStructure Wallpaper/Images y nombre que se ve. Si falta la carpeta, se crea con las imágenes.
  if [[ ! -d /usr/share/wallpapers/Markai/contents ]]; then
    install -d -m 755 /usr/share/wallpapers/Markai/contents || return 1
    cp -r "$C/fondo/images" "$C/fondo/images_dark" /usr/share/wallpapers/Markai/contents/ || return 1
    chmod -R a+rX /usr/share/wallpapers/Markai || return 1
  fi
  local w id nom
  for w in Markai:Markai Markai-Obsidiana:Obsidiana Markai-Trazo:Trazo Markai-Alba:Alba Markai-Campo:Campo Markai-Duna:Duna Markai-Eclipse:Eclipse Markai-Monolito:Monolito Markai-Pulso:Pulso; do
    id=${w%%:*}; nom=${w#*:}
    [[ -d /usr/share/wallpapers/$id/contents ]] || continue
    printf '{\n  "KPackageStructure": "Wallpaper/Images",\n  "KPlugin": { "Id": "%s", "Name": "%s", "License": "CC-BY-SA-4.0", "Authors": [ { "Name": "Markai Studio" } ] }\n}\n' \
      "$id" "$nom" > /usr/share/wallpapers/$id/metadata.json || return 1
    chmod 644 /usr/share/wallpapers/$id/metadata.json || return 1
  done
  install -m 644 "$C/lib/equipo.py" /usr/lib/markai/equipo.py || return 1   # qué IA y qué efectos da el equipo
  install -m 755 "$C/lib/ia" /usr/lib/markai/ia || return 1                 # la IA local: elegir, servir, mejorar
  install -d -m 755 /usr/lib/markai-v3/brazo || return 1
  install -m 644 "$C"/brazo/{fichas,reglas,verbos,sistema,canal,formas_root,fuentes_oficiales}.py /usr/lib/markai-v3/brazo/ || return 1
  install -d -m 755 -o root -g root /etc/markai/cuentas || return 1   # JC 29/11: el nivel de las cuentas estándar
  install -m 755 "$C/brazo/servicio.py" /usr/lib/markai-v3/brazo/servicio.py || return 1
  # auditoría 22/11: el brazo mira en /proc que quien llama sea el núcleo de verdad (necesita CAP_SYS_PTRACE) y el
  # núcleo arranca con -s -E (la orden exacta que mira el brazo); el llavero pasa al llavero las llaves en claro; el
  # aviso semanal de actualizaciones
  install -m 644 "$C/brazo/markai-brazo.service" /usr/lib/systemd/system/markai-brazo.service || return 1
  # Revisión 29/11: la acción org.markai.brazo.terminal (la contraseña de una orden de administrador). Sin ella, con
  # verbos.TERMINAL_ROOT_CON_CONTRASENA, polkit no la conoce y el brazo rechaza toda orden de administrador
  install -D -m 644 "$C/brazo/org.markai.brazo.policy" /usr/share/polkit-1/actions/org.markai.brazo.policy || return 1
  # Revisión 29/11: los lanzadores de la barra y del modo agente, como montar-sistema.sh (StartupNotify=false)
  install -m 644 "$C/sistema/markai-cara.desktop" /usr/share/applications/markai.desktop || return 1
  install -m 644 "$C/sistema/markai-agente.desktop" /usr/share/applications/markai-agente.desktop || return 1
  # Revisión 29/11: add-apt-repository (python-apt) busca la plantilla de la distribución por el ID (markai): la de la
  # base vale tal cual, como en la ISO (marca-sistema.sh). Si algo falla, se avisa y se sigue (no es del agente).
  BASE_ID=$(sed -n 's/^ID_LIKE="\{0,1\}\([a-z]*\).*/\1/p' /usr/lib/os-release 2>/dev/null)
  if [[ -n $BASE_ID && -e /usr/share/python-apt/templates/$BASE_ID.info ]]; then
    { mkdir -p /usr/share/python-apt/templates /usr/share/distro-info \
        && ln -sfn "$BASE_ID.info" /usr/share/python-apt/templates/markai.info \
        && ln -sfn "$BASE_ID.mirrors" /usr/share/python-apt/templates/markai.mirrors \
        && ln -sfn "$BASE_ID.csv" /usr/share/distro-info/markai.csv; } \
      || echo "Aviso: no pude poner la plantilla para añadir repositorios (add-apt-repository)."
  else
    echo "Aviso: no encontré la plantilla de la base ($BASE_ID) para añadir repositorios (add-apt-repository)."
  fi
  install -m 644 "$C"/usuario/markai-* /usr/lib/systemd/user/ || return 1
  if [[ -x /usr/lib/markai/llama/llama-server ]]; then   # como montar-sistema.sh: solo si está la IA local
    # auditoría 22/11: la IA con llave (grupo markai-llave-ia: la leen ella y las personas) y que duerme sin pedidos
    # Asus 23/11: el grupo se llamaba «markai-ia», igual que el usuario dinámico del servicio (DynamicUser toma el
    # nombre de la unidad). Con la IA encendida, getent veía ese grupo dinámico, no se creaba el de verdad y, al
    # reiniciar, la IA no arrancaba (216/GROUP). Y si el grupo de verdad existiera, DynamicUser fallaría (217/USER).
    # Ahora tiene otro nombre, lo vuelve a crear systemd-sysusers en cada arranque y fuera el viejo si quedó.
    if grep -q '^markai-ia:' /etc/group; then groupdel markai-ia || return 1; fi
    install -D -m 644 /dev/stdin /usr/lib/sysusers.d/markai.conf <<<'g markai-llave-ia -' || return 1
    getent group markai-llave-ia >/dev/null || groupadd --system markai-llave-ia || return 1
    install -m 644 "$C/unidades/markai-ia.service" /etc/systemd/system/markai-ia.service || return 1
  fi
}
comprobar_lo_nuevo() {
  python3 -m compileall -q "$V3/nucleo" "$V3/sistema/vad.py" "$V3/sistema/dictado_local.py" "$V3/sistema/voz_local.py" /usr/lib/markai/equipo.py /usr/lib/markai-v3/brazo \
    >/dev/null || return 1
  if [[ -f $V3/voz/voz.py ]]; then python3 -m compileall -q "$V3/voz" >/dev/null || return 1; fi
  python3 -c 'import py_compile, sys; py_compile.compile(sys.argv[1], cfile=sys.argv[2], doraise=True)' \
    "$V3/sistema/foco" "$T/foco.pyc" >/dev/null || return 1
  python3 -c 'import py_compile, sys; py_compile.compile(sys.argv[1], cfile=sys.argv[2], doraise=True)' \
    /usr/lib/markai/ia "$T/ia.pyc" >/dev/null || return 1
  python3 -c 'import py_compile, sys; py_compile.compile(sys.argv[1], cfile=sys.argv[2], doraise=True)' \
    /usr/lib/markai/efectos "$T/efectos.pyc" >/dev/null || return 1
  /usr/lib/markai/ia hilos >/dev/null || return 1   # arranca de verdad (lee equipo.py)
  cmp -s /usr/lib/markai/equipo.py "$V3/nucleo/equipo.py" || return 1
}
if ! poner_lo_nuevo || ! comprobar_lo_nuevo; then
  volver_a_la_copia || { echo "Algo salió mal al poner la versión nueva y no pude volver a la de antes. Escribe:  $ORDEN $ARCHIVO --deshacer"; exit 1; }
  systemctl daemon-reload 2>/dev/null || true
  echo "Algo salió mal al poner la versión nueva: dejé la de antes, como estaba."; exit 1
fi

dice "3/3 · Las carpetas en español, la contraseña al entrar, los parches de seguridad automáticos y la firma."
# Las carpetas de cada persona NUEVA en español (Asus 17/11): /etc/skel y user-dirs.defaults. A quien ya tiene su
# carpeta personal no se le cambia ni se le renombra nada.
IDIOMA=$(sed -n 's/^LANG=//p' /etc/default/locale 2>/dev/null | tr -d '"' | tail -n 1)
bash "$C/carpetas-es.sh" "${IDIOMA:-es_CO.UTF-8}" >/dev/null || echo "Aviso: no pude poner las carpetas en español."
# JC 22/11 (Asus con teclado italiano): la fecha del bloqueo salía en italiano con el sistema en español. Si el idioma
# es español y los formatos (fecha, hora, números) son de otro idioma, pasan a ser los del idioma (se guarda antes cómo
# estaba). Vale al reiniciar.
[[ -f /var/backups/markai/locale-antes-$VERSION ]] || cp -a /etc/default/locale "/var/backups/markai/locale-antes-$VERSION" 2>/dev/null || true
bash "$C/formatos-del-idioma.sh" >/dev/null || echo "Aviso: no pude poner la fecha y la hora en español."
# JC 19/11: al reiniciar entraba sin pedir la contraseña. Desde ahora la pide (se guarda cómo estaba, por si acaso; el
# --deshacer no la vuelve a quitar: entrar sin contraseña es un error de seguridad)
tar -czf "/var/backups/markai/entrada-antes-$VERSION.tar.gz" -C / $(cd / && ls -d etc/sddm.conf etc/sddm.conf.d 2>/dev/null) \
  2>/dev/null || true
bash "$C/entrada-con-clave.sh" >/dev/null || echo "Aviso: no pude quitar la entrada sin contraseña."
# JC 20/11: al reiniciar volvían a abrirse las ventanas ya cerradas. El escritorio empieza limpio (se guarda antes
# cómo estaba: --deshacer lo devuelve)
S=/var/backups/markai/sesion-antes-$VERSION
if [[ ! -f $S.tar.gz && ! -f $S.nueva ]]; then
  [[ -e /etc/xdg/ksmserverrc ]] || touch "$S.nueva"
  tar -czf "$S.tar.gz" -C / \
    $(cd / && ls -d etc/xdg/ksmserverrc home/*/.config/ksmserverrc 2>/dev/null) 2>/dev/null || true
fi
bash "$C/sesion-vacia.sh" >/dev/null || echo "Aviso: no pude dejar que el escritorio empiece limpio."
# JC 24/11: el vidrio nuevo de la barra de arriba. Plasma guarda los dibujos del tema en la caché de cada persona: se
# quitan esas copias (se rehacen solas al entrar; solo son caché, nada de la persona)
rm -f /home/*/.cache/plasma_theme_markai* /home/*/.cache/plasma-svgelements-markai* 2>/dev/null || true
install -D -m 644 /dev/stdin /etc/apt/apt.conf.d/20auto-upgrades <<'AUTO'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
AUTO
# auditoría 22/11: Firefox (del repositorio de Mozilla) también se parchea solo
install -m 644 "$C/apt/52markai-mozilla" /etc/apt/apt.conf.d/52markai-mozilla
# Revisión 29/11 (cuentas «solo trabajo»): en las cuentas que no son de administrador, ni Konsole, ni la terminal de
# Dolphin y Kate, ni órdenes con Alt+F2 (dpkg-statoverride: solo root y el grupo sudo; sobrevive a las actualizaciones
# de los paquetes). Es de seguridad: --deshacer no lo quita.
bash "$C/terminal-solo-admin.sh" >/dev/null || echo "Aviso: no pude dejar la terminal solo para el administrador."
# las llaves públicas de Markai Studio (principal y reserva) y el que comprueba las firmas: desde aquí, solo firmadas
poner_las_llaves "$C"
install -m 755 "$C/firma/markai-actualizar" /usr/sbin/markai-actualizar
# Beta pública (25/11): dónde busca Markai sus actualizaciones por internet (un solo sitio). Si ya pusieron otra (una
# empresa con la suya), no se toca; si sigue la de fábrica («[por decidir]», el canal apagado), pasa a la que trae esta
poner_conf_canal "$C/firma/actualizaciones.conf" || echo "Aviso: no pude poner dónde se buscan las actualizaciones de Markai."
# la llave de la IA local ya (y las personas, en su grupo: vale desde la próxima entrada, tras reiniciar)
if [[ -x /usr/lib/markai/llama/llama-server ]]; then
  /usr/lib/markai/ia llave >/dev/null || echo "Aviso: no pude preparar la llave de la IA local (se hará al reiniciar)."
fi
# KDE Connect (el celular) no arranca solo al entrar (revisión 24/11): llega con esta actualización y anunciaba el
# equipo y escuchaba en 1714-1764 en cualquier red. Lo arranca Markai cuando la persona pide algo del celular. Con
# dpkg-divert (sobrevive a las actualizaciones del paquete): el arranque automático y la activación por D-Bus apartados
# y, en su sitio, un aviso con Hidden=true. Si lo puso esta actualización, --deshacer lo devuelve.
# Asus 26/11: apartar con dpkg-divert AL LADO del original no bastaba: systemd-xdg-autostart-generator también leía
# «org.kde.kdeconnect.daemon.desktop.markai-apagado» en /etc/xdg/autostart y KDE Connect arrancaba igual al entrar. Lo
# apartado va FUERA de las carpetas que se leen solas (autostart, applications, servicios de D-Bus): a DESVIADOS. Si ya
# estaba apartado al lado (las versiones de antes), se mueve ahí y el desvío se apunta otra vez (sin volver a su sitio).
DESVIADOS=/usr/share/markai/desviados
apartar() {   # apartar RUTA SUFIJO
  local f=$1 nuevo="$DESVIADOS/${1##*/}.$2" ahora
  ahora=$(dpkg-divert --truename "$f") || return 1
  [[ $ahora == "$nuevo" ]] && return 0
  mkdir -p "$DESVIADOS" || return 1
  if [[ $ahora == "$f" ]]; then
    dpkg-divert --local --rename --divert "$nuevo" --add "$f" >/dev/null
  else   # el desvío de antes, al lado del original: el apartado se mueve a DESVIADOS (el original nunca vuelve)
    if [[ -e $ahora || -L $ahora ]]; then mv -f "$ahora" "$nuevo" || return 1; fi
    dpkg-divert --local --no-rename --remove "$f" >/dev/null \
      && dpkg-divert --local --no-rename --divert "$nuevo" --add "$f" >/dev/null
  fi
}
apagar_kdeconnect() {
  local f
  for f in /etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop /usr/share/dbus-1/services/org.kde.kdeconnect.service; do
    apartar "$f" markai-apagado || return 1
  done
  install -D -m 644 /dev/stdin /etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop <<'KDEC'
# Markai OS: KDE Connect solo arranca cuando la persona lo pide a Markai (el original: /usr/share/markai/desviados)
[Desktop Entry]
Type=Application
Name=KDE Connect
Exec=/usr/bin/kdeconnectd
Hidden=true
X-GNOME-Autostart-enabled=false
KDEC
}
if ! dpkg-divert --list /etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop 2>/dev/null | grep -q markai-apagado; then
  touch "/var/backups/markai/kdeconnect-apagado-$VERSION.nueva"
fi
apagar_kdeconnect || echo "Aviso: no pude quitar el arranque automático de KDE Connect."
# Revisión 26/11: el celular podía abrir aquí la ventana de KDE Connect para editar los comandos (el plugin «Ejecutar
# orden» lanza kdeconnect-app al pedir «setup»). Markai no usa esa app: apartada, con su lanzador (--deshacer la devuelve)
KDEC_APP="/usr/bin/kdeconnect-app /usr/share/applications/org.kde.kdeconnect.app.desktop"
apartar_kdeconnect_app() {
  local f
  for f in $KDEC_APP; do
    apartar "$f" markai-apagado || return 1
  done
}
if ! dpkg-divert --list /usr/bin/kdeconnect-app 2>/dev/null | grep -q markai-apagado; then
  touch "/var/backups/markai/kdeconnect-app-$VERSION.nueva"
fi
apartar_kdeconnect_app || echo "Aviso: no pude apartar la ventana de ajustes de KDE Connect."
# Syncthing («mis cosas en todos mis equipos», JC 25/11) lo maneja Markai hablando: sus lanzadores («Start Syncthing»,
# su panel web) no salen en la lista de aplicaciones. Con dpkg-divert, aunque el paquete se actualice.
esconder_syncthing() {
  local f
  for f in /usr/share/applications/syncthing-start.desktop /usr/share/applications/syncthing-ui.desktop; do
    apartar "$f" markai-escondido || return 1
  done
}
if ! dpkg-divert --list /usr/share/applications/syncthing-ui.desktop 2>/dev/null | grep -q markai-escondido; then
  touch "/var/backups/markai/syncthing-escondido-$VERSION.nueva"
fi
esconder_syncthing || echo "Aviso: no pude esconder los lanzadores de Syncthing."
# el aviso semanal de actualizaciones, para todas las personas
systemctl --global enable markai-actualizaciones.timer 2>/dev/null || echo "Aviso: no pude activar el aviso de actualizaciones."
# el aviso suave de la copia de seguridad (JC 24/11)
systemctl --global enable markai-copias.timer markai-copias.path 2>/dev/null || echo "Aviso: no pude activar el aviso de la copia."
# las actualizaciones de Markai por internet (beta pública, 25/11): mirar de vez en cuando y contar cómo fue
systemctl --global enable markai-novedades.timer markai-novedades.path 2>/dev/null || echo "Aviso: no pude activar el aviso de las actualizaciones de Markai."
# el vidrio al cambiar el aspecto claro/oscuro (JC 30/11)
systemctl --global enable markai-vidrio.path 2>/dev/null || echo "Aviso: no pude activar la vigilancia del vidrio."
# un clic fuera cierra la barra (JC 24/11), para todas las personas; con sesión abierta, ya (abajo)
systemctl --global enable markai-foco.service 2>/dev/null || echo "Aviso: no pude activar el clic fuera de la barra."
for s in apt-daily apt-daily-upgrade; do
  # B4: si no estaba, se apunta que la puso esta actualización (--deshacer la quita)
  [[ -e /etc/systemd/system/$s.service.d/markai.conf ]] || touch "/var/backups/markai/$s-vivo-$VERSION.nueva"
  install -D -m 644 /dev/stdin /etc/systemd/system/$s.service.d/markai.conf <<'VIVO'
[Unit]
ConditionKernelCommandLine=!boot=live
VIVO
done
systemctl daemon-reload 2>/dev/null || true
# El dictado sin internet (25/11): la puerta en la sesión de cada persona y, si el equipo no lo trae, bajarlo una vez,
# en silencio y sin privilegios (un usuario de usar y tirar), cuando haya internet; luego un paso de root solo lo copia,
# comprobado, a /usr/lib/markai/dictado (revisión 25/11). Mientras no esté, el dictado sigue con la nube. Si ya se bajó
# antes (a /var/lib/markai-dictado, que ya no se carga), se pasa ahora mismo, sin esperar al temporizador.
systemctl --global enable markai-dictado-local.socket 2>/dev/null || echo "Aviso: no pude activar el dictado sin internet."
# JC 26/11: la voz sin internet, igual: su puerta en cada sesión. Si el equipo tiene la voz de antes (la ald, con licencia
# de investigación: el Asus de pruebas), fuera; la misma unidad del dictado baja davefx, una vez y con su huella. En
# equipos modernos, además, la natural (Kokoro), con la suya.
python3 -I "$V3/sistema/voz_local.py" quitar-vieja || echo "Aviso: no pude quitar la voz de antes."
systemctl --global enable markai-voz-local.socket 2>/dev/null || echo "Aviso: no pude activar la voz sin internet."
systemctl enable --now markai-dictado-bajar.timer 2>/dev/null || echo "Aviso: no pude programar la bajada del dictado sin internet."
systemctl enable --now markai-voz-natural-bajar.timer 2>/dev/null || echo "Aviso: no pude programar la bajada de la voz natural."
systemctl start --no-block markai-dictado-bajar.service 2>/dev/null || true
# Revisión 22/11 (B1): el brazo nuevo solo atiende al núcleo que arranca con «-s -E» (su unidad nueva). Hasta reiniciar,
# el núcleo que corre es el de antes y el brazo lo rechazaba: Markai no podía instalar, ni el wifi, ni la impresora.
# El brazo de antes se para (D-Bus arranca el nuevo al primer uso) y el núcleo de cada persona con sesión abierta
# vuelve a arrancar con su unidad nueva. Si algo de esto no sale, vale igual al reiniciar.
# Si esta actualización la lanzó el propio núcleo o el brazo (su cgroup), no se les para: se cortaría ella misma.
grep -q 'markai-brazo\.service' /proc/self/cgroup 2>/dev/null || systemctl try-restart markai-brazo.service 2>/dev/null || true
grep -q 'markai-nucleo\.service' /proc/self/cgroup 2>/dev/null && ME_LANZO_EL_NUCLEO=1 || ME_LANZO_EL_NUCLEO=
for u in $([[ -z $ME_LANZO_EL_NUCLEO ]] && loginctl list-users --no-legend 2>/dev/null | awk '$2 != "" {print $2}'); do
  timeout 20 systemctl --user -M "$u@" daemon-reload 2>/dev/null || continue
  timeout 30 systemctl --user -M "$u@" try-restart markai-nucleo.service 2>/dev/null \
    || echo "Aviso: no pude volver a arrancar Markai de $u (se hará al reiniciar)."
  timeout 20 systemctl --user -M "$u@" start markai-foco.service 2>/dev/null || true   # si no, al reiniciar
  timeout 20 systemctl --user -M "$u@" start markai-novedades.timer markai-novedades.path 2>/dev/null || true
  timeout 20 systemctl --user -M "$u@" start markai-vidrio.path 2>/dev/null || true
  timeout 20 systemctl --user -M "$u@" start markai-dictado-local.socket 2>/dev/null || true
  # Asus 26/11: el dictado (v3/sistema/oido) seguía con el programa de antes hasta reiniciar: sin Canary sin internet
  timeout 20 systemctl --user -M "$u@" try-restart markai-dictado.service 2>/dev/null || true
  reabrir_puerta "$u" dictado-local
  # JC 26/11: la voz sin internet: su puerta ya, y si su servicio corría con el programa de antes, otra vez
  timeout 20 systemctl --user -M "$u@" start markai-voz-local.socket 2>/dev/null || true
  timeout 20 systemctl --user -M "$u@" try-restart markai-voz-local.service 2>/dev/null || true
  reabrir_puerta "$u" voz-local
done
# Revisión 29/11: la barra y el dock con su programa nuevo (también si esta actualización la lanzó el núcleo: no se
# para a sí misma). La barra la vuelve a abrir D-Bus al primer uso; si no sale aquí, vale al reiniciar.
for u in $(loginctl list-users --no-legend 2>/dev/null | awk '$2 != "" {print $2}'); do
  timeout 20 systemctl --user -M "$u@" try-restart markai-cara.service markai-dock.service 2>/dev/null \
    || echo "Aviso: la barra y el dock de $u estrenan su programa nuevo al reiniciar."
done
install -D -m 644 /dev/stdin /etc/markai/actualizacion <<<"$VERSION @COMMIT@"
[[ -n $FECHA_FIRMA ]] && install -D -m 644 /dev/stdin /etc/markai/actualizacion-fecha <<<"$FECHA_FIRMA"

echo "Las próximas actualizaciones se ponen así:  sudo markai-actualizar ARCHIVO.sh  (solo acepta las firmadas)"
# Revisión 26/11: que se sepa que entra un programa que se conecta con otros equipos de la red de casa
echo "Nuevo: Mis equipos (Syncthing), que pasa tus Documentos e Imágenes a tus otros equipos de casa, sin nube. Viene"
echo "  apagado: solo se enciende si le dices a Markai «conecta este computador con mi otro computador»."
if [[ -n $FALTAN_OPCIONALES ]]; then
  echo "Faltó por falta de internet: $FALTAN_OPCIONALES. Se pondrá con la próxima actualización."
fi
# revisión 26/11: lo que no se ve hasta volver a entrar, dicho, para que nadie piense que no se puso
echo "La bienvenida, el vidrio de las ventanas y el nuevo arranque del celular se ven al volver a entrar o al reiniciar."
echo "En las cuentas que no son de administrador ya no se abre la terminal ni se ejecutan órdenes con Alt+F2."
dice "Listo: Markai quedó actualizado ($VERSION). Reinicia el equipo para estrenarlo entero (la IA nueva arranca al reiniciar)."
echo "  Si algo no te gusta:  sudo markai-actualizar $ARCHIVO --deshacer"
exit 0
__CARGA__
