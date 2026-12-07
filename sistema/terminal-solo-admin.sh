#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# terminal-solo-admin.sh · las cuentas que no son de administrador no abren una terminal (revisión 29/11, cuentas
# «solo trabajo»: un empleado abría Konsole desde el menú, o escribía órdenes con Alt+F2, y desde ahí instalaba con
# flatpak --user o pip --user; Markai ya no se lo hacía, pero el escritorio sí).
#
# Cómo: con dpkg-statoverride (lo guarda dpkg y lo vuelve a poner en cada actualización del paquete), solo root y el
# grupo «sudo» (el de los administradores en Ubuntu: la cuenta del instalador y las que se crean como «Administrador»
# en Preferencias del sistema) pueden:
#   - ejecutar las terminales (Konsole y las que se instalen después: xterm, kitty…);
#   - cargar konsolepart (la terminal que llevan dentro Dolphin con F4 y Kate);
#   - cargar el ejecutor de órdenes de KRunner (Alt+F2 y la búsqueda del menú: «krunner_shell»).
# Para el administrador no cambia nada. Para una cuenta estándar, el menú sigue enseñando Konsole, pero no abre.
#
# Lo que esto NO cierra (dicho tal cual en el nivel de la cuenta, cuenta.texto_nivel): un programa o un guion que la
# persona marque como ejecutable en sus carpetas (un AppImage, un .sh, un lanzador .desktop propio), y con eso
# pip --user o flatpak --user. Cerrarlo pide montar /home sin ejecución o AppArmor por cuenta: queda para después.
#
# Lo usan montar-sistema.sh (la ISO y la máquina de pruebas) y la actualización (plantilla.sh). Se puede repetir.
set -uo pipefail
GRUPO=sudo
[[ $EUID == 0 ]] || { echo "Hay que lanzarlo con sudo." >&2; exit 1; }
command -v dpkg-statoverride >/dev/null || { echo "falta dpkg-statoverride" >&2; exit 1; }
getent group "$GRUPO" >/dev/null || { echo "no existe el grupo $GRUPO" >&2; exit 1; }

# Las terminales: la de la ISO (Konsole) y las que podría instalar después el administrador. Si no está, se apunta
# igual: dpkg la deja así al instalarla.
TERMINALES="/usr/bin/konsole /usr/bin/xterm /usr/bin/yakuake /usr/bin/gnome-terminal /usr/bin/gnome-terminal.real
/usr/bin/kgx /usr/bin/ptyxis /usr/bin/kitty /usr/bin/alacritty /usr/bin/terminator /usr/bin/tilix
/usr/bin/xfce4-terminal /usr/bin/qterminal /usr/bin/lxterminal /usr/bin/foot /usr/bin/wezterm /usr/bin/cool-retro-term
/usr/bin/guake /usr/bin/sakura /usr/bin/urxvt /usr/bin/rxvt-unicode"
# Las bibliotecas que llevan una terminal dentro o ejecutan órdenes (Plasma 6: Qt 6, KF6). Solo las que están.
shopt -s nullglob
BIBLIOTECAS=(/usr/lib/*/qt6/plugins/kf6/parts/konsolepart.so /usr/lib/*/qt6/plugins/kf6/krunner/krunner_shell.so)
shopt -u nullglob

# apuntar RUTA MODO · root:sudo con ese modo (si ya había otro, se cambia por este)
apuntar() {
  local f=$1 modo=$2
  if dpkg-statoverride --list "$f" >/dev/null 2>&1; then
    dpkg-statoverride --quiet --remove "$f" >/dev/null 2>&1 || return 1
  fi
  if [[ -e $f ]]; then
    dpkg-statoverride --quiet --update --add root "$GRUPO" "$modo" "$f"
  else
    dpkg-statoverride --quiet --add root "$GRUPO" "$modo" "$f"
  fi
}

fallos=0
for f in $TERMINALES; do apuntar "$f" 0750 || { echo "no pude cerrar $f" >&2; fallos=1; }; done
for f in "${BIBLIOTECAS[@]}"; do apuntar "$f" 0640 || { echo "no pude cerrar $f" >&2; fallos=1; }; done
[[ ${#BIBLIOTECAS[@]} -gt 0 ]] || echo "aviso: no encontré konsolepart ni el ejecutor de órdenes de KRunner" >&2
exit $fallos
