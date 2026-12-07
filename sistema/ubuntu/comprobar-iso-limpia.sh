#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# comprobar-iso-limpia.sh · antes de cada subida pública de la ISO de la beta: que no lleve nada del Mac donde se
# fabrica, ni secretos, ni restos, ni cosas de prueba, ni la voz por decidir; y que sí lleve las licencias.
#
# Uso: sistema/ubuntu/comprobar-iso-limpia.sh markai-os-1-pc-AAAA.iso      (Mac o Linux, sin root)
#      (también una CARPETA con el contenido de la ISO: es lo que usa v3/sistema/prueba_iso_limpia.py; dentro, un
#       «live/x.squashfs» puede ser un archivo squashfs o una carpeta con su contenido ya sacado)
#
# SOLO LEE la ISO: saca lo de fuera de los squashfs con bsdtar, 7z o xorriso (lo que haya) y lee los squashfs DENTRO
# de la ISO con leer_iso.py (Python puro: en el Mac no hay unsquashfs ni 7z, y hdiutil no entiende squashfs); si ese
# Python no sabe descomprimirlos, con unsquashfs. Los archivos de hasta 2 MiB salen a una carpeta temporal (TMPDIR:
# el scratchpad) que se borra al acabar; de los grandes solo se guarda la huella. Sale con 0 si está limpia, 1 si
# encontró algo (con la lista) y 2 si no pudo leerla.
set -uo pipefail
export LC_ALL=C

[[ $# -eq 1 && -e $1 ]] || { echo "Uso: $0 ISO (o carpeta con su contenido)" >&2; exit 2; }
ISO=$1
AQUI=$(cd "$(dirname "$0")" && pwd)
ORIGEN=$(cd "$AQUI/../.." && pwd)
LEER=(python3 -I "$AQUI/leer_iso.py")
TOPE=$((2 << 20))   # 2 MiB: lo más grande que se mira como texto (configuraciones, scripts, código, .pyc)

T=$(mktemp -d "${TMPDIR:-/tmp}/markai-iso-limpia.XXXXXX") || exit 2
trap 'chmod -R u+w "$T" 2>/dev/null; rm -rf "$T"' EXIT
mkdir -p "$T/a" "$T/l" "$T/h"

# ─────────────────────────── 1. Leer la ISO ───────────────────────────
# Cada «raíz» es un trozo de la ISO: «iso» (lo de fuera: arranque, .disk, grub) y una por squashfs («filesystem»,
# «modelos»). De cada una: su carpeta con los archivos pequeños, su LISTA de todo y las HUELLAS de los grandes.
RAICES=()
dir_de() { if [[ $1 == iso && -d $ISO ]]; then echo "$ISO"; else echo "$T/a/$1"; fi; }

if [[ -d $ISO ]]; then
  "${LEER[@]}" indexar "$ISO" "$T/l/iso" "$T/h/iso" "$TOPE" --sin-squashfs || exit 2
  RAICES+=(iso)
  while IFS= read -r -d '' sq; do
    r=$(basename "$sq" .squashfs)
    if [[ -d $sq ]]; then   # ya sacado (la prueba sin mksquashfs): se usa tal cual
      ln -s "$sq" "$T/a/$r"
      "${LEER[@]}" indexar "$sq" "$T/l/$r" "$T/h/$r" "$TOPE" || exit 2
    else
      "${LEER[@]}" sacar "$sq" 0 "$T/a/$r" "$T/l/$r" "$T/h/$r" "$TOPE" || exit 2
    fi
    RAICES+=("$r")
  done < <(find "$ISO" -name '*.squashfs' -prune -print0 | sort -z)
else
  mkdir -p "$T/a/iso"
  if command -v bsdtar >/dev/null; then
    bsdtar -x -f "$ISO" -C "$T/a/iso" --exclude '*.squashfs' || exit 2
  elif command -v 7z >/dev/null; then
    7z x -y -bd -o"$T/a/iso" '-xr!*.squashfs' "$ISO" >/dev/null || exit 2
  elif command -v xorriso >/dev/null; then   # sin filtro: saca todo y luego quita los squashfs
    xorriso -osirrox on -indev "$ISO" -extract / "$T/a/iso" >/dev/null 2>&1 || exit 2
    find "$T/a/iso" -name '*.squashfs' -exec rm -f {} +
  else
    echo "ERROR: hace falta bsdtar, 7z o xorriso para leer la ISO" >&2; exit 2
  fi
  chmod -R u+rwX "$T/a/iso"
  "${LEER[@]}" indexar "$T/a/iso" "$T/l/iso" "$T/h/iso" "$TOPE" || exit 2
  RAICES+=(iso)
  SQ=$("${LEER[@]}" squashfs "$ISO") || exit 2
  while IFS=$'\t' read -r despl _ ruta; do
    [[ -n $ruta ]] || continue
    r=$(basename "$ruta" .squashfs)
    "${LEER[@]}" sacar "$ISO" "$despl" "$T/a/$r" "$T/l/$r" "$T/h/$r" "$TOPE"; e=$?
    if [[ $e -eq 3 ]] && command -v unsquashfs >/dev/null; then
      rm -rf "$T/a/$r"
      unsquashfs -q -n -no-xattrs -o "$despl" -d "$T/a/$r" "$ISO" >/dev/null || exit 2
      chmod -R u+rwX "$T/a/$r"
      "${LEER[@]}" indexar "$T/a/$r" "$T/l/$r" "$T/h/$r" "$TOPE" || exit 2
    elif [[ $e -ne 0 ]]; then
      echo "ERROR: no pude leer $ruta" >&2; exit 2
    fi
    RAICES+=("$r")
  done <<< "$SQ"
fi
[[ " ${RAICES[*]} " == *" filesystem "* ]] || { echo "ERROR: la ISO no tiene live/filesystem.squashfs (el sistema)" >&2; exit 2; }
F=$(dir_de filesystem)

# ─────────────────────────── 2. Lo que se busca ───────────────────────────
HALLAZGOS=()   # «categoría<TAB>detalle»
mal() { HALLAZGOS+=("$1"$'\t'"$2"); }
CATEGORIAS=("Rutas y nombres del Mac" "Llaves y secretos" "Historiales y restos" "Marcas de prueba" \
  "Voz por decidir (Piper ald)" "Licencias" "Llave de firma de las actualizaciones" "«Ubuntu» en la marca")

# Lo del Mac, sacado al vuelo (nada de esto va escrito aquí). PERSONAL no se perdona nunca; GENERICO («/Users/» y
# «usuario@») sale en documentación de terceros que habla de macOS o cita a otra persona con ese nombre: tiene lista
# blanca. Un nombre de equipo que es una IP o muy corto (hostname da a veces «192.168.1.5») encontraría números
# cualquiera: no se usa.
usuario=$(id -un)
# con sudo, «root» encontraría «root@» en medio Ubuntu: se busca a quien lo lanzó
[[ $usuario == root && -n ${SUDO_USER:-} && $SUDO_USER != root ]] && usuario=$SUDO_USER
GENERICO=(/Users/ "$usuario@")
PERSONAL=("/Users/$usuario" "/home/$usuario/")
correo=$(git -C "$ORIGEN" config user.email 2>/dev/null || true)
[[ -n $correo ]] && PERSONAL+=("$correo" "${correo%@*}")
nombre_git=$(git -C "$ORIGEN" config user.name 2>/dev/null || true)
[[ -n $nombre_git ]] && PERSONAL+=("$nombre_git")
# Lo personal de JC que se coló en el código con sus pruebas del Asus (su correo dictado): fijo, aunque la ISO se
# fabrique en otro equipo o con otro git. Va por trozos para que este archivo no lo lleve escrito entero.
PERSONAL+=("juan""kor""227")
raiz_git=${nombre_git%%[-_0-9 ]*}   # el nombre de git sin sus números («ana-12» → «ana»), si es largo
[[ ${#raiz_git} -ge 5 ]] && PERSONAL+=("$raiz_git")
for h in "$(hostname 2>/dev/null)" "$(hostname -s 2>/dev/null)" "$(scutil --get LocalHostName 2>/dev/null)" \
         "$(scutil --get ComputerName 2>/dev/null)"; do
  [[ ${#h} -ge 5 && ! $h =~ ^[0-9.:]+$ && $h != localhost* ]] && PERSONAL+=("$h")
done
IDENT=("${GENERICO[@]}" "${PERSONAL[@]}")
# el nombre de usuario solo (p. ej. «ana») es demasiado común para todo Ubuntu (créditos, traducciones): se busca
# solo en lo nuestro, donde no debería salir nunca
NUESTRO='^(/usr/lib/markai|/usr/share/markai|/usr/share/doc/markai|/etc/markai|/etc/skel|/root|/home|/opt/markai)'

# Llaves de API (formato de cada servicio) y llaves privadas en PEM. «MC4CAQAwBQYDK2VwBCIEI» es el comienzo de toda
# llave privada Ed25519 en PKCS#8 (la de firma de las actualizaciones lo es), aunque le hayan quitado el «BEGIN».
SECRETOS='-{5}BEGIN ([A-Z0-9]+ )*PRIVATE KEY-{5}|MC4CAQAwBQYDK2VwBCIEI|sk-ant-[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9]{40,}'
SECRETOS+='|AIza[0-9A-Za-z_-]{35}|sk-(proj-|or-v1-)?[A-Za-z0-9]{32,}|sk_[0-9a-f]{48}|ghp_[A-Za-z0-9]{36}|gho_[A-Za-z0-9]{36}'
SECRETOS+='|github_pat_[A-Za-z0-9_]{60,}|xox[abprs]-[A-Za-z0-9-]{20,}|xi-api-key["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"']?[0-9a-f]{32}'
SECRETOS+='|AKIA[0-9A-Z]{16}'

# Lista blanca (ruta dentro de la imagen, ERE) de lo que da positivo sin serlo. Mínima y con su porqué.
BLANCA_SECRETOS=(
  # documentación y ejemplos de paquetes que enseñan el formato con llaves de ejemplo
  '^/usr/share/doc/'
  '^/usr/share/(man|info|help|gtk-doc|devhelp)/'
  # pruebas de bibliotecas de Python (cryptography, OpenSSL de Python, paramiko...): vectores de prueba públicos
  '^/usr/lib/python3[^/]*/(dist|site)-packages/[^/]+/(tests?|testing|_tests?)/'
  '^/usr/lib/python3\.[0-9]+/test/'
)
# código que lee llaves (no las lleva): el lector SSH de python-cryptography tiene la cabecera «BEGIN OPENSSH
# PRIVATE KEY» como constante, y PIL lleva una fuente en base64 donde aparece «AKIA…» por casualidad (ISO del 20/11)
BLANCA_SECRETOS+=('^/usr/lib/python3/dist-packages/cryptography/hazmat/primitives/serialization/ssh\.py$'
                  '^/usr/lib/python3/dist-packages/PIL/ImageFont\.py$')
# las pruebas de PyCryptodome (vectores públicos) y las llaves públicas de las webs que yt-dlp lee (ISO del 03/12)
BLANCA_SECRETOS+=('^/usr/lib/python3/dist-packages/Cryptodome/SelfTest/'
                  '^/usr/lib/python3/dist-packages/yt_dlp/extractor/')
# también para los NOMBRES *.key: la ancla de DNSSEC (/usr/share/dns/root.key, de dns-root-data) es pública
BLANCA_SECRETOS+=('^/usr/share/dns/root\.key$')
BLANCA_IDENT=(   # solo para GENERICO
  # código de Python y de Perl que reconoce las carpetas de macOS («/Users/Shared», os.path.expanduser…)
  '^/usr/lib/python3[^/]*/'
  '^/usr/share/perl'
  '^/usr/lib/[^/]+/perl'
  # documentación y ayuda con ejemplos de macOS, y el copyright de terceros (otra persona con el mismo nombre)
  '^/usr/share/doc/'
  '^/usr/share/cups/doc-root/'
  # CMake y GNUstep: sus módulos para macOS
  '^/usr/share/cmake[^/]*/'
  '^/usr/share/GNUstep/Makefiles/'
)

en_blanca() {   # $1 ruta, resto: ERE
  local ruta=$1 b; shift
  for b in "$@"; do [[ $ruta =~ $b ]] && return 0; done
  return 1
}

# find en una raíz (en la «iso» de carpeta, sin entrar en sus *.squashfs: son otras raíces)
buscar() {
  local r=$1; shift
  if [[ $r == iso ]]; then find -H "$(dir_de iso)" -name '*.squashfs' -prune -o "$@"; else find -H "$(dir_de "$r")" "$@"; fi
}
# archivos pequeños de una raíz, separados por NUL (ruta absoluta en el disco); se buscan una vez por raíz
pequenos() {
  [[ -f $T/p.$1 ]] || buscar "$1" -type f -size -$((TOPE / 1024 + 1))k -print0 > "$T/p.$1" 2>/dev/null
  cat "$T/p.$1"
}
# ruta dentro de la imagen («/etc/x») de una ruta del disco
dentro() { local d; d=$(dir_de "$1"); echo "${2#"$d"}"; }
# la ruta del disco de un archivo de la imagen, siguiendo los enlaces de la imagen
archivo() { local r; r=$("${LEER[@]}" real "$T/l/$1" "$2") && echo "$(dir_de "$1")$r"; }

# ── 2a. Texto: rutas del Mac y secretos (un solo paso de grep por raíz y por grupo) ──
grep_args_ident=(); for s in "${IDENT[@]}"; do grep_args_ident+=(-e "$s"); done
grep_args_personal=(); for s in "${PERSONAL[@]}"; do grep_args_personal+=(-e "$s"); done
# $1 raíz, $2 archivo del disco, $3 «-I» (texto) o «-a» (binario): lo apunta si no es un falso positivo conocido
ident() {
  local ruta que
  ruta=$(dentro "$1" "$2")
  que=$(grep "$3" -oF -m1 "${grep_args_personal[@]}" "$2" | head -1)
  if [[ -z $que ]]; then
    en_blanca "$ruta" "${BLANCA_IDENT[@]}" && return
    que=$(grep "$3" -oF -m1 "${grep_args_ident[@]}" "$2" | head -1)
  fi
  mal "Rutas y nombres del Mac" "[$1] $ruta$([[ $3 == -a ]] && echo " (binario)"): «$que»"
}
for r in "${RAICES[@]}"; do
  while IFS= read -r f; do ident "$r" "$f" -I
  done < <(pequenos "$r" | xargs -0 grep -IlF "${grep_args_ident[@]}" 2>/dev/null)
  while IFS= read -r f; do
    ruta=$(dentro "$r" "$f")
    [[ $ruta =~ $NUESTRO ]] || continue
    mal "Rutas y nombres del Mac" "[$r] $ruta: el nombre «$usuario»"
  done < <(pequenos "$r" | xargs -0 grep -IlwF -e "$usuario" 2>/dev/null)
  while IFS= read -r f; do
    ruta=$(dentro "$r" "$f")
    en_blanca "$ruta" "${BLANCA_SECRETOS[@]}" && continue
    que=$(grep -IoE -m1 -e "$SECRETOS" "$f" | head -1 | cut -c1-24)
    mal "Llaves y secretos" "[$r] $ruta: «$que…»"
    # ¿es la de firma de las actualizaciones? Se saca su pública y se compara (la privada nunca se imprime)
    if [[ $que == *PRIVATE* ]] && command -v openssl >/dev/null \
       && openssl pkey -in "$f" -pubout 2>/dev/null | cmp -s - "$ORIGEN/sistema/actualizacion/firma-actualizaciones.pem"; then
      mal "Llave de firma de las actualizaciones" "[$r] $ruta: ¡ES LA LLAVE PRIVADA DE FIRMA DE LAS ACTUALIZACIONES!"
    fi
  done < <(pequenos "$r" | xargs -0 grep -IlE -e "$SECRETOS" 2>/dev/null)
done

# ── 2b. Binario: rutas del Mac en los .pyc (Python guarda la ruta de donde se compiló) y en los programas nuestros ──
for r in "${RAICES[@]}"; do
  while IFS= read -r f; do
    ruta=$(dentro "$r" "$f")
    [[ $ruta == *.pyc || $ruta =~ $NUESTRO ]] || continue
    grep -qI . "$f" 2>/dev/null && continue   # los de texto ya se miraron arriba
    ident "$r" "$f" -a
  done < <(pequenos "$r" | grep -zE "\.pyc\$|^$(dir_de "$r")${NUESTRO#^}" | xargs -0 grep -alF "${grep_args_ident[@]}" 2>/dev/null)
done

# ── 2c. Nombres: llaves, historiales y restos (en la LISTA: también lo que no se sacó por grande) ──
for r in "${RAICES[@]}"; do
  while IFS=$'\t' read -r tipo _ ruta _; do
    base=${ruta##*/}
    case "$base" in
      id_rsa|id_dsa|id_ecdsa|id_ed25519|*.key)
        [[ $tipo == f ]] && ! en_blanca "$ruta" "${BLANCA_SECRETOS[@]}" && mal "Llaves y secretos" "[$r] $ruta" ;;
      .bash_history|.zsh_history|.python_history|.lesshst|.viminfo|.sh_history|.mysql_history|.psql_history|.wget-hsts)
        mal "Historiales y restos" "[$r] $ruta" ;;
      .DS_Store|._*|.git|.claude|research_notes|.markai-firma|authorized_keys)
        mal "Historiales y restos" "[$r] $ruta" ;;
    esac
  done < "$T/l/$r"
done

# ── 2d. Marcas de prueba (las mismas de hacer-iso-ubuntu.sh: su MARCA_PRUEBA, la llave SSH y el sudo sin contraseña) ──
MARCA_PRUEBA=$(sed -n 's/^MARCA_PRUEBA=\([A-Za-z0-9_-]*\).*/\1/p' "$AQUI/hacer-iso-ubuntu.sh" | head -1)
[[ -n $MARCA_PRUEBA ]] || { echo "ERROR: no encuentro MARCA_PRUEBA en hacer-iso-ubuntu.sh" >&2; exit 2; }
[[ $(basename "$ISO") == *"$MARCA_PRUEBA"* ]] && mal "Marcas de prueba" "el nombre de la ISO lleva $MARCA_PRUEBA"
for r in "${RAICES[@]}"; do
  while IFS=$'\t' read -r _ _ ruta _; do
    case "$ruta" in
      */"$MARCA_PRUEBA"|/etc/sudoers.d/prueba|/etc/skel/.ssh/*|/etc/markai/pruebas) mal "Marcas de prueba" "[$r] $ruta" ;;
    esac
  done < "$T/l/$r"
  while IFS= read -r f; do
    mal "Marcas de prueba" "[$r] $(dentro "$r" "$f") dice «$MARCA_PRUEBA»"
  done < <(pequenos "$r" | xargs -0 grep -IlF -e "$MARCA_PRUEBA" 2>/dev/null | grep -v '/usr/lib/markai[^/]*/sistema/ubuntu/hacer-iso-ubuntu.sh$')
done
for s in /etc/sudoers $(awk -F'\t' '$1=="f" && $3 ~ /^\/etc\/sudoers\.d\// {print $3}' "$T/l/filesystem"); do
  f=$(archivo filesystem "$s") && [[ -f $f ]] || continue
  if grep -v '^[[:space:]]*#' "$f" | grep -q NOPASSWD; then
    mal "Marcas de prueba" "[filesystem] $s: sudo sin contraseña (NOPASSWD)"
  fi
done

# ── 2e. La voz Piper ald (licencia de investigación de «lessac»): ni su archivo ni su huella ──
# 26/11: la voz del equipo es davefx (limpia, en /usr/lib/markai/voz/piper); las huellas vetadas, de voz_local.VETADAS
VOZ_LOCAL="$ORIGEN/v3/sistema/voz_local.py"
HUELLAS_ALD=$(awk '/^VETADAS = \{/{p=1} p{print} p&&/^\}/{exit}' "$VOZ_LOCAL" | grep -oE '[0-9a-f]{64}' | sort -u)
[[ $(wc -l <<< "$HUELLAS_ALD") -ge 2 ]] || { echo "ERROR: no encuentro las huellas vetadas (VETADAS) en $VOZ_LOCAL" >&2; exit 2; }
for r in "${RAICES[@]}"; do
  while IFS=$'\t' read -r tipo _ ruta _; do
    case "$ruta" in
      *es_MX-ald*.onnx|*es_MX-ald*.onnx.json|*es_MX-ald*.tar.*)
        mal "Voz por decidir (Piper ald)" "[$r] $ruta" ;;
    esac
  done < "$T/l/$r"
  while IFS=$'\t' read -r h _ ruta; do
    grep -qx "$h" <<< "$HUELLAS_ALD" && mal "Voz por decidir (Piper ald)" "[$r] $ruta (su huella es la de la ald)"
  done < "$T/h/$r"
  while IFS= read -r -d '' f; do   # los pequeños no tienen huella guardada
    h=$( (sha256sum "$f" 2>/dev/null || shasum -a 256 "$f") | cut -d' ' -f1)
    grep -qx "$h" <<< "$HUELLAS_ALD" && mal "Voz por decidir (Piper ald)" "[$r] $(dentro "$r" "$f") (su huella es la de la ald)"
  done < <(buscar "$r" -type f \( -name '*.onnx' -o -name '*.tar.bz2' \) -print0)
done

# ── 2f. Las licencias y la lista de paquetes (como al final de hacer-iso-ubuntu.sh) ──
for l in LICENSE LICENSE-ARTE CREDITOS.md MARCA.md; do
  f=$(archivo filesystem "/usr/share/doc/markai/$l")
  if [[ ! -f $f ]]; then mal "Licencias" "falta /usr/share/doc/markai/$l"
  elif ! cmp -s "$f" "$ORIGEN/$l"; then mal "Licencias" "/usr/share/doc/markai/$l no es la del proyecto ($l)"; fi
done
f=$(archivo filesystem /usr/share/doc/markai/paquetes.txt)
grep -q '^plasma-workspace ' "$f" 2>/dev/null || mal "Licencias" "falta /usr/share/doc/markai/paquetes.txt (la oferta de las fuentes)"

# ── 2g. La llave de firma: la PÚBLICA sí está (y es la nuestra); la privada no (arriba, en los secretos) ──
f=$(archivo filesystem /usr/share/markai/firma/actualizaciones.pem)
if [[ ! -f $f ]]; then mal "Llave de firma de las actualizaciones" "falta la pública (/usr/share/markai/firma/actualizaciones.pem)"
elif ! cmp -s "$f" "$ORIGEN/sistema/actualizacion/firma-actualizaciones.pem"; then
  mal "Llave de firma de las actualizaciones" "/usr/share/markai/firma/actualizaciones.pem no es la del proyecto"
fi

# ── 2h. «Ubuntu» en lo que se ve: lo mismo que mira hacer-iso-ubuntu.sh al terminar ──
for s in /etc/os-release /etc/lsb-release /etc/issue; do
  f=$(archivo filesystem "$s") && [[ -f $f ]] || continue
  grep -v '^ID_LIKE=' "$f" | grep -qi ubuntu && mal "«Ubuntu» en la marca" "[filesystem] $s dice Ubuntu"
done
f=$(archivo iso /.disk/info)
grep -qiE 'debian|ubuntu' "$f" 2>/dev/null && mal "«Ubuntu» en la marca" "[iso] /.disk/info dice Debian o Ubuntu"
f=$(archivo filesystem /etc/calamares/settings.conf)
grep -q 'branding: markai' "$f" 2>/dev/null || mal "«Ubuntu» en la marca" "el instalador no lleva nuestra marca (/etc/calamares/settings.conf)"

# ─────────────────────────── 3. Informe ───────────────────────────
echo "Comprobación de ISO limpia: $ISO"
echo "  leído: ${RAICES[*]} ($(cat "$T"/l/* | wc -l | tr -d ' ') entradas; del Mac se buscan ${#IDENT[@]} nombres y rutas)"
for c in "${CATEGORIAS[@]}"; do
  n=0
  for h in ${HALLAZGOS[@]+"${HALLAZGOS[@]}"}; do [[ ${h%%$'\t'*} == "$c" ]] && n=$((n + 1)); done
  if [[ $n -eq 0 ]]; then
    echo "  bien  $c"
  else
    echo "  MAL   $c ($n)"
    k=0
    for h in "${HALLAZGOS[@]}"; do
      [[ ${h%%$'\t'*} == "$c" ]] || continue
      k=$((k + 1)); [[ $k -le 25 ]] && echo "          - ${h#*$'\t'}"
    done
    [[ $k -gt 25 ]] && echo "          … y $((k - 25)) más"
  fi
done
if [[ -f $ISO ]]; then
  suma=$( (sha256sum "$ISO" 2>/dev/null || shasum -a 256 "$ISO") | cut -d' ' -f1)
  echo "sha256: $suma  $(basename "$ISO")"
  if [[ -f $ISO.sha256 ]]; then
    grep -q "$suma" "$ISO.sha256" && echo "        (coincide con $(basename "$ISO").sha256)" || echo "        OJO: NO coincide con $(basename "$ISO").sha256"
  fi
fi
if [[ ${#HALLAZGOS[@]} -eq 0 ]]; then
  echo "LIMPIA: se puede publicar (por esta comprobación)."
  exit 0
fi
echo "NO PUBLICAR: ${#HALLAZGOS[@]} cosas que arreglar."
exit 1
