#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# instalar-buscador.sh · SearXNG dentro del propio equipo: buscar en internet sin cuenta ni API.
# Solo escucha en 127.0.0.1:8888. Lo usa la herramienta buscar_web del agente (Wikipedia de respaldo).
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Hay que lanzarlo con sudo." >&2; exit 1; }
ORIGEN="$(cd "$(dirname "$0")" && pwd)"
export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive
id searxng >/dev/null 2>&1 || useradd --system --home-dir /usr/local/searxng --shell /usr/sbin/nologin searxng
if [[ "${1:-}" == --desde ]]; then
  # Desde la ISO: el buscador ya viene preparado (sin internet). Uso: instalar-buscador.sh --desde CARPETA
  rm -rf /usr/local/searxng && { cp -al "$2" /usr/local/searxng 2>/dev/null || cp -a "$2" /usr/local/searxng; }
  chown -R searxng:searxng /usr/local/searxng
else
  apt-get install -y -q git python3-venv python3-dev build-essential libxslt-dev zlib1g-dev libffi-dev libssl-dev >/dev/null
  install -d -o searxng -g searxng /usr/local/searxng
  [[ -d /usr/local/searxng/src ]] || sudo -u searxng git clone -q --depth 1 https://github.com/searxng/searxng /usr/local/searxng/src
  [[ -d /usr/local/searxng/venv ]] || sudo -u searxng python3 -m venv /usr/local/searxng/venv
  sudo -u searxng /usr/local/searxng/venv/bin/pip install -q -U pip setuptools wheel pyyaml msgspec typing_extensions
  (cd /usr/local/searxng/src && sudo -u searxng /usr/local/searxng/venv/bin/pip install -q --use-pep517 --no-build-isolation -e .)
  # Sin esto SearXNG busca «git» al arrancar para saber su versión, y en Markai OS no hay git.
  (cd /usr/local/searxng/src && sudo -u searxng /usr/local/searxng/venv/bin/python -m searx.version freeze >/dev/null)
fi
install -d /etc/searxng
if [[ ! -f /etc/searxng/settings.yml ]]; then
  CLAVE="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"  # una propia en cada equipo
  sed "s/@CLAVE@/$CLAVE/" "$ORIGEN/searxng-settings.yml" > /etc/searxng/settings.yml
  chown root:searxng /etc/searxng/settings.yml && chmod 640 /etc/searxng/settings.yml
fi
install -m 644 "$ORIGEN/searxng.service" /etc/systemd/system/
if systemd-detect-virt --chroot; then
  systemctl enable searxng  # instalando desde la ISO: arrancará en el primer encendido
else
  systemctl daemon-reload && systemctl enable --now searxng
fi
echo "Buscador local en marcha (127.0.0.1:8888)."
