#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Prueba markai-brazo de verdad en la máquina de pruebas (Debian 13): instala, llama, mira el registro y lo quita.
# Uso (desde el Mac): ./prueba_vm.sh "ssh -F …/ssh_config disco"
# La contraseña de sudo está en ~/.k de la máquina y nunca se imprime. Deja la máquina como estaba.
set -uo pipefail
SSH=${1:?Uso: prueba_vm.sh "orden ssh"}
aqui="$(cd "$(dirname "$0")" && pwd)"
dir=/tmp/markai-v3-brazo-prueba

tar -C "$aqui/.." --exclude __pycache__ -czf - brazo nucleo idiomas | $SSH "rm -rf $dir && mkdir -p $dir && tar -C $dir -xzf -"
$SSH "sudo -S -p '' env MARKAI_BRAZO_PRUEBA=1 bash $dir/brazo/instalar/instalar.sh \$USER < ~/.k" || exit 1

fallos=0
echo "== como el núcleo (unidad de usuario markai-brazo-prueba.service) =="
$SSH "systemd-run --user --quiet --wait --pipe --collect --unit=markai-brazo-prueba python3 $dir/brazo/prueba_vm_cliente.py nucleo" || fallos=$((fallos+1))
echo "== desde fuera de esa unidad (tiene que ser rechazado) =="
$SSH "python3 $dir/brazo/prueba_vm_cliente.py intruso" || fallos=$((fallos+1))

echo "== registro de auditoría (root, 0600) =="
$SSH "sudo -S -p '' sh -c 'stat -c \"%U %a %n\" /var/log/markai-v3/brazo.jsonl; wc -l < /var/log/markai-v3/brazo.jsonl; grep -c clave-secreta-de-prueba /var/log/markai-v3/brazo.jsonl; tail -n 4 /var/log/markai-v3/brazo.jsonl' < ~/.k"
echo "== encierro del servicio =="
$SSH "systemd-analyze security markai-brazo.service --no-pager 2>/dev/null | tail -n 1; systemctl show markai-brazo.service -p MainPID -p ActiveState -p MemoryCurrent"
echo "== diario del servicio (sin claves) =="
$SSH "sudo -S -p '' sh -c 'journalctl -u markai-brazo.service -b --no-pager -o cat | tail -n 15; journalctl -u markai-brazo.service -b --no-pager | grep -c clave-secreta-de-prueba' < ~/.k"

if [[ "${MARKAI_BRAZO_DEJAR:-}" != "1" ]]; then
  $SSH "sudo -S -p '' bash $dir/brazo/instalar/quitar.sh < ~/.k; rm -rf $dir; dpkg -l cowsay 2>/dev/null | grep -c ^ii; id"
fi
echo; [[ $fallos -eq 0 ]] && echo "PRUEBA VM: BIEN" || echo "PRUEBA VM: $fallos parte(s) con fallos"
exit $fallos
