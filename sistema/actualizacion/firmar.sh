#!/bin/bash
# firmar.sh MENSAJE FIRMA · firma MENSAJE con la llave privada de Markai Studio (Ed25519) y deja la firma (64 bytes)
# en FIRMA. Es lo único que toca la llave: lo usan hacer-actualizacion.sh (los .sh) y publicar.sh (el manifiesto).
# La llave vive SOLO en el Mac donde se fabrica: ~/.markai-firma/actualizaciones.key (0600, fuera del repositorio;
# nunca se sube ni se copia). Otra ruta: MARKAI_FIRMA_LLAVE=… (las pruebas usan una de usar y tirar).
# Con la llave de RESERVA (JC 26/11; su privada vive solo en las memorias USB de JC, nunca en el Mac), conectada la
# memoria:  MARKAI_FIRMA_LLAVE=/Volumes/markai-reserva/reserva.key bash sistema/actualizacion/hacer-actualizacion.sh …
# (y lo mismo delante de publicar.sh). Los equipos aceptan la firma de cualquiera de las dos (markai-actualizar).
# Hace falta un openssl con Ed25519 (el de Homebrew en el Mac).
set -euo pipefail
[[ $# == 2 && -f $1 ]] || { echo "uso: firmar.sh MENSAJE FIRMA" >&2; exit 2; }
LLAVE_FIRMA=${MARKAI_FIRMA_LLAVE:-$HOME/.markai-firma/actualizaciones.key}
[[ -f $LLAVE_FIRMA ]] || { echo "falta la llave para firmar ($LLAVE_FIRMA)" >&2; exit 1; }
openssl pkeyutl -sign -inkey "$LLAVE_FIRMA" -rawin -in "$1" -out "$2"
