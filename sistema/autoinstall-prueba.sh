#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# autoinstall-prueba.sh · genera la configuración de instalación AUTOMÁTICA, solo para probar la ISO en una
# máquina virtual sin que nadie haga clics. Usuario «prueba», contraseña aleatoria que no se guarda en ningún
# sitio (nadie la conoce), entrada con la llave SSH de las pruebas y entrada automática al escritorio.
# Nunca se usa para la ISO pública.
set -euo pipefail
LLAVE="$(cat "$1")"   # llave pública SSH
HASH="$(python3 -c 'import crypt, secrets; print(crypt.crypt(secrets.token_urlsafe(24), crypt.mksalt(crypt.METHOD_SHA512)))' 2>/dev/null \
  || openssl passwd -6 "$(head -c 24 /dev/urandom | base64)")"
cat <<YAML
version: 1
locale: es_ES.UTF-8
keyboard: {layout: es}
identity: {hostname: markai-prueba, username: prueba, realname: Prueba, password: "$HASH"}
ssh: {install-server: true, allow-pw: false, authorized-keys: ["$LLAVE"]}
storage: {layout: {name: direct}}
late-commands:
  - cp -a /cdrom/markai /target/opt/markai-instalacion
  - curtin in-target --target=/target -- bash /opt/markai-instalacion/sistema/instalar-desde-iso.sh
  - mkdir -p /target/etc/gdm3 && printf '[daemon]\nAutomaticLoginEnable=true\nAutomaticLogin=prueba\n' > /target/etc/gdm3/custom.conf
  - echo "prueba ALL=(ALL) NOPASSWD:ALL" > /target/etc/sudoers.d/prueba
shutdown: poweroff
YAML
