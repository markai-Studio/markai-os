#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Instala markai-brazo (como root). Uso: instalar.sh [persona…]  (añade esas personas al grupo markai-brazo)
# Con MARKAI_BRAZO_PRUEBA=1 deja también entrar a la unidad de pruebas (markai-brazo-prueba.service).
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Hace falta root" >&2; exit 1; }
aqui="$(cd "$(dirname "$0")" && pwd)"
origen="$(dirname "$aqui")"
destino=/usr/lib/markai-v3/brazo

install -d -m 0755 "$destino"
install -m 0644 "$origen"/{fichas,reglas,verbos,sistema,canal,formas_root,fuentes_oficiales}.py "$destino"/
install -m 0755 "$origen"/servicio.py "$destino"/servicio.py
install -D -m 0644 "$aqui"/markai-brazo.service /usr/lib/systemd/system/markai-brazo.service
install -D -m 0644 "$aqui"/org.markai.Brazo.service /usr/share/dbus-1/system-services/org.markai.Brazo.service
install -D -m 0644 "$aqui"/org.markai.Brazo.conf /usr/share/dbus-1/system.d/org.markai.Brazo.conf
install -D -m 0644 "$aqui"/org.markai.brazo.policy /usr/share/polkit-1/actions/org.markai.brazo.policy
install -D -m 0644 "$aqui"/50-markai-brazo.rules /etc/polkit-1/rules.d/50-markai-brazo.rules

getent group markai-brazo >/dev/null || groupadd --system markai-brazo
install -d -m 0755 -o root -g root /etc/markai/cuentas   # JC 29/11: el nivel de las cuentas estándar
for persona in "$@"; do usermod -aG markai-brazo "$persona"; done

if [[ "${MARKAI_BRAZO_PRUEBA:-}" == "1" ]]; then
  install -d /etc/systemd/system/markai-brazo.service.d
  printf '[Service]\nEnvironment="MARKAI_BRAZO_UNIDADES=markai-nucleo.service markai-brazo-prueba.service"\n' \
    > /etc/systemd/system/markai-brazo.service.d/prueba.conf
fi
systemctl daemon-reload
systemctl reload dbus
echo "markai-brazo instalado"
