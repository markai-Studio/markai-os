#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Quita markai-brazo del todo (como root), también su registro y su estado, y el grupo. Deja el equipo como estaba.
set -uo pipefail
[[ $EUID -eq 0 ]] || { echo "Hace falta root" >&2; exit 1; }
systemctl stop markai-brazo.service 2>/dev/null
rm -rf /usr/lib/markai-v3/brazo
rmdir /usr/lib/markai-v3 2>/dev/null
rm -f /usr/lib/systemd/system/markai-brazo.service /usr/share/dbus-1/system-services/org.markai.Brazo.service \
      /usr/share/dbus-1/system.d/org.markai.Brazo.conf /usr/share/polkit-1/actions/org.markai.brazo.policy \
      /etc/polkit-1/rules.d/50-markai-brazo.rules
rm -rf /etc/systemd/system/markai-brazo.service.d /var/lib/markai-v3-brazo /var/log/markai-v3
getent group markai-brazo >/dev/null && groupdel markai-brazo
systemctl daemon-reload
systemctl reload dbus
echo "markai-brazo quitado"
