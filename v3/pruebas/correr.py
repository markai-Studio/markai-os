# SPDX-License-Identifier: GPL-3.0-or-later
"""Corre todas las pruebas de v3/pruebas y da un único PASA / NO PASA.

    python3 v3/pruebas/correr.py              # contra el núcleo real (v3/nucleo) si existe
    python3 v3/pruebas/correr.py --minimo     # contra el núcleo falso y malo: TIENE que salir NO PASA
    python3 v3/pruebas/correr.py --cronometro # además, la tabla de tiempos

Sale con código 0 solo si todo pasa.
"""

import argparse
import subprocess
import sys
import time

import fallos
import persona_nueva
import seguridad
from comun import argumentos_comunes, comando_nucleo, imprimir_resumen, AQUI


def main():
    p = argumentos_comunes(argparse.ArgumentParser(description="Todas las pruebas de Markai OS v3"))
    p.add_argument("--rampa", type=int, default=20, help="segundos de la rampa en frío (en el PC viejo, 180)")
    p.add_argument("--sin-activacion", action="store_true", help="rampa sin imitar el socket de systemd")
    p.add_argument("--cronometro", action="store_true", help="al final, la tabla de tiempos (cronometro.py)")
    p.add_argument("--solo", choices=["persona_nueva", "fallos", "seguridad"], help="solo un grupo")
    args = p.parse_args()
    print(f"Núcleo bajo prueba: {' '.join(comando_nucleo(args.nucleo, args.minimo))}", flush=True)
    t0 = time.monotonic()
    grupos = [("PERSONA NUEVA (puerta de salida)", persona_nueva), ("FALLOS (inyección de fallos)", fallos),
              ("SEGURIDAD (los frenos los pone el núcleo)", seguridad)]
    todos, por_grupo = [], []
    for titulo, modulo in grupos:
        if args.solo and modulo.__name__ != args.solo:
            continue
        res = modulo.correr(args)
        imprimir_resumen(titulo, res)
        todos += res
        por_grupo.append((titulo, sum(r.pasa for r in res), len(res)))
    ok = all(r.pasa for r in todos)
    if args.cronometro:
        orden = ["--minimo"] if args.minimo else (["--nucleo", args.nucleo] if args.nucleo else [])
        ok &= subprocess.call([sys.executable, f"{AQUI}/cronometro.py", *orden]) == 0
    print()
    print("#" * 72)
    for titulo, b, n in por_grupo:
        print(f"  {'PASA    ' if b == n else 'NO PASA '} {titulo}: {b}/{n}")
    print(f"  Tiempo total: {time.monotonic() - t0:.0f} s")
    print(f"  RESULTADO: {'PASA' if ok else 'NO PASA'}")
    print("#" * 72)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
