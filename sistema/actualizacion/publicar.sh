#!/bin/bash
# publicar.sh · prepara en el Mac lo que se sube a la web de las actualizaciones de Markai (beta pública, 25/11).
# Uso:  bash sistema/actualizacion/publicar.sh ARCHIVO.sh URL_BASE "notas cortas" [VERSION_MINIMA] [CARPETA]
#   ARCHIVO.sh      el .sh ya hecho y firmado por hacer-actualizacion.sh (con una versión del canal: «1.2», «1.2.3»)
#   URL_BASE        la carpeta web https (la misma que la URL_BASE de /etc/markai/actualizaciones.conf)
#   notas           qué trae, en español y corto (salen en «Hay una actualización de Markai (…). ¿La pongo?»)
#   VERSION_MINIMA  desde qué versión se puede saltar a esta («0»: desde cualquiera; es lo de fábrica)
#   CARPETA         dónde deja ultima.json (de fábrica, junto al .sh)
# MARKAI_URL_SH=https://…  (Mia 07/12): la carpeta https donde va el .sh si no es URL_BASE (SourceForge:
#   https://downloads.sourceforge.net/project/markai-os/actualizaciones); ultima.json sigue en URL_BASE (markaistudio.com)
# Comprueba la firma del .sh con la llave pública del sistema, saca su versión, su sha256 y su tamaño, escribe el
# manifiesto (canal.py: lo que un equipo no aceptaría no sale), lo firma con firmar.sh, lo mismo que firma los .sh
# (este guion no lee la llave), y mete los dos en ultima.json. Al final vuelve a comprobarlo todo como cada equipo.
# Revisión 25/11:
#  - un solo archivo (el manifiesto y su firma juntos): al subirlo, los equipos ven el de antes o el nuevo entero, nunca
#    una firma que no cuadra. Sube a URL_BASE primero el .sh y después ultima.json.
#  - el manifiesto caduca a los MARKAI_CADUCA_DIAS días (de fábrica 30; como mucho 90). Antes de que caduque hay que
#    volver a correr este guion (con el mismo .sh si no hay versión nueva) y subir el ultima.json nuevo: un equipo que
#    lleva días viendo solo manifiestos caducados avisa de que no puede comprobar si hay novedades.
set -euo pipefail
[[ $# -ge 3 && $# -le 5 && -f $1 ]] || { sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
ARCHIVO=$1; BASE=${2%/}; NOTAS=$3; URL_SH=${MARKAI_URL_SH:-$BASE}; URL_SH=${URL_SH%/}; MINIMA=${4:-0}; CARPETA=${5:-$(dirname "$1")}
DIAS=${MARKAI_CADUCA_DIAS:-30}
A=$(cd "$(dirname "$0")" && pwd)
R=$(cd "$A/../.." && pwd)
CANAL="$R/v3/brazo/canal.py"
PUBLICA=${MARKAI_FIRMA_PUBLICA:-$A/firma-actualizaciones.pem}
RESERVA=${MARKAI_FIRMA_RESERVA:-$A/firma-reserva.pem}   # llave de reserva (JC 26/11): vale cualquiera de las dos
[[ -d $CARPETA ]] || { echo "no existe la carpeta $CARPETA" >&2; exit 1; }
[[ $DIAS =~ ^[0-9]{1,2}$ && $DIAS -ge 1 && $DIAS -le 90 ]] || { echo "MARKAI_CADUCA_DIAS: de 1 a 90 días" >&2; exit 1; }
MARKAI_FIRMA_PUBLICA="$PUBLICA" MARKAI_FIRMA_RESERVA="$RESERVA" bash "$A/markai-actualizar" --comprobar "$ARCHIVO" \
  || { echo "$ARCHIVO no lleva una firma buena de Markai Studio: no se publica" >&2; exit 1; }
VERSION=$(sed -n 's/^VERSION=\([^[:space:]]*\)$/\1/p' "$ARCHIVO" | head -n 1)
python3 -I "$CANAL" manifiesto "$VERSION" "https://x/y" "$(printf '%064d' 0)" 1 "$MINIMA" "$NOTAS" 1800000000 1800086400 \
  >/dev/null || { echo "versión «${VERSION}», mínima «${MINIMA}» o notas que un equipo no aceptaría" >&2; exit 1; }
if command -v sha256sum >/dev/null; then SHA=$(sha256sum < "$ARCHIVO" | cut -d' ' -f1)
else SHA=$(shasum -a 256 < "$ARCHIVO" | cut -d' ' -f1); fi
TAMANO=$(wc -c < "$ARCHIVO" | tr -d ' ')
NOMBRE=$(basename "$ARCHIVO")
AHORA=$(date +%s)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
python3 -I "$CANAL" manifiesto "$VERSION" "$URL_SH/$NOMBRE" "$SHA" "$TAMANO" "$MINIMA" "$NOTAS" "$AHORA" \
  "$((AHORA + DIAS * 86400))" > "$T/manifiesto.json" || { echo "no pude hacer el manifiesto (¿URL_BASE https?)" >&2; exit 1; }
python3 -I "$CANAL" mensaje "$T/manifiesto.json" > "$T/mensaje"
bash "$A/firmar.sh" "$T/mensaje" "$T/firma" || { echo "no pude firmar el manifiesto" >&2; exit 1; }
base64 < "$T/firma" | tr -d '\n' > "$T/firma.b64"
python3 -I "$CANAL" sobre "$T/manifiesto.json" "$T/firma.b64" > "$T/ultima.json"
python3 -I "$CANAL" comprobar "$T/ultima.json" "$PUBLICA" "$RESERVA" \
  || { echo "la firma del manifiesto no se comprueba con la llave pública del sistema: ¿llave equivocada?" >&2; exit 1; }
cp "$T/ultima.json" "$CARPETA/"
echo "Listo: $CARPETA/ultima.json (versión $VERSION, $TAMANO bytes; caduca en $DIAS días)."
echo "Sube primero $NOMBRE a $URL_SH/ y después ultima.json a $BASE/. Vuelve a publicarlo antes de $DIAS días."
