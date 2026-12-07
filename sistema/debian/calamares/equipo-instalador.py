#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""equipo-instalador.py · mira el equipo en la sesión en vivo y lo deja escrito para el instalador.

Lo lanza 1085-markai-instalador al arrancar del USB (como root). Escribe equipo.js junto a las páginas de Markai del
instalador: procesador, memoria, gráficas, controladores que le harían falta (isenkram) y qué IA y qué efectos le van.
El producto es genérico (JC, 29/10): no hay nada a medida de ningún equipo; esto solo decide qué ofrecer.
"""
import json
import pathlib
import re
import subprocess
import sys

DESTINO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/etc/calamares/branding/markai/equipo.js")


def salida(orden, espera=20):
    try:
        return subprocess.run(orden, capture_output=True, text=True, timeout=espera).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


cpuinfo = pathlib.Path("/proc/cpuinfo").read_text(errors="replace")
procesador = next((l.split(":", 1)[1].strip() for l in cpuinfo.splitlines() if l.startswith("model name")), "")
procesador = re.sub(r"\(R\)|\(TM\)|CPU|@.*$", "", procesador).replace("  ", " ").strip() or "Procesador ARM"
avx2 = " avx2 " in f" {cpuinfo} " or "asimd" in cpuinfo  # en ARM, NEON (asimd) hace el mismo papel
memoria = round(int(next(l.split()[1] for l in open("/proc/meminfo") if l.startswith("MemTotal"))) / 1024**2)

graficas = []
for linea in salida(["lspci", "-mm"]).splitlines():
    campos = re.findall(r'"([^"]*)"', linea)
    if len(campos) >= 3 and re.search(r"VGA|3D|Display", campos[0]):
        fabricante = {"Red": "", "Advanced": "AMD"}.get(campos[1].split()[0], campos[1].split()[0])  # Red Hat: la de la VM
        modelo = re.sub(r"^.*\[(.+)\].*$", r"\1", campos[2])
        graficas.append(f"{fabricante} {modelo}".strip())
# Controladores y firmware que Debian sabe que le faltan a ESTE equipo (sin tocar nada todavía)
controladores = sorted(set(salida(["isenkram-lookup"], 60).split()))
# El controlador de NVIDIA solo si Debian dice que vale para ESTA tarjeta: en una vieja (GT 720M…) dejaría la
# pantalla en negro. Si no vale, se queda el libre, que ya viene.
nvidia = any(p.startswith("nvidia-") for p in controladores)

# La IA: la básica viene dentro; si el equipo da para más, Markai la ofrece al arrancar (la baja si se lo piden).
# La misma cuenta que usa el sistema (equipo.py: memoria, gráfica y procesador).
ia_mejor = None
try:
    sys.path.insert(0, "/usr/lib/markai")
    import equipo  # noqa: E402
    propuesta = equipo.revisar().get("propuesta") or {}
    if propuesta.get("nivel") in ("media", "alta", "muy alta"):
        ia_mejor = {"nivel": propuesta["nivel"], "descarga_gb": propuesta["descarga_gb"]}
except Exception:  # la página se ve igual sin este dato
    pass
# Efectos completos solo con tarjeta gráfica de verdad (el rendimiento manda); si no, los ligeros, igual de bonitos
efectos = salida(["/usr/lib/markai/efectos"]).strip() or "ligeros"

datos = {"procesador": procesador, "memoria_gb": memoria, "graficas": graficas or ["Gráfica integrada"],
         "nvidia": nvidia, "controladores": controladores, "ia_mejor": ia_mejor, "efectos": efectos}
DESTINO.parent.mkdir(parents=True, exist_ok=True)
DESTINO.write_text(".pragma library\nvar datos = " + json.dumps(datos, ensure_ascii=False) + ";\n")
print(json.dumps(datos, ensure_ascii=False))
