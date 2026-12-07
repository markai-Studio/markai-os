# SPDX-License-Identifier: GPL-3.0-or-later
"""Cronómetro: tabla de tiempos por camino (rápido, nube, local) con p50/p95.

Pensado para correr en el PC viejo de pruebas (el Pentium de 2 núcleos),
no en el Mac: allí es donde los tiempos valen.

Por defecto la IA es falsa y con un retraso conocido (--nube-espera,
--local-espera), así se mide lo que añade el núcleo. Con --real no se
inyecta nada y el núcleo usa su configuración de verdad (Groq, IA local…):
entonces se mide «rápido» y «con IA» (lo que elija el núcleo).

Guarda el resultado en JSON (--salida) y lo compara con uno anterior
(--comparar): si algo empeora más de un 20 %, NO PASA.

Uso:  python3 cronometro.py [--minimo | --nucleo "orden"] [--veces 10] [--real]
"""

import argparse
import json
import platform
import subprocess
import sys
import time

from comun import (Escenario, ProveedorFalso, REACCION_MAX, RAPIDO_MAX, NUBE_PRIMER_TROZO, HUECO_MAX,
                   argumentos_comunes, comando_nucleo, esperar_reposo, medir_pedido)

RAPIDAS = ["hola", "qué hora es", "cuánto es 15 por 12", "abre la calculadora"]
CON_IA = ["escribe un poema corto sobre el mar", "explícame qué es la fotosíntesis en dos frases",
          "dame tres ideas para cenar con huevos"]


def pct(valores, p):
    v = sorted(x for x in valores if x is not None)
    if not v:
        return None
    k = max(0, min(len(v) - 1, int(round(p / 100 * len(v) + 0.5)) - 1))
    return v[k]


def ms(x):
    return "   —  " if x is None else f"{x * 1000:6.0f}"


def medir_camino(orden, nombre, proveedores, frases, veces, guardar):
    filas = []
    with Escenario(orden, proveedores, guardar=guardar) as esc:
        if esc.arranque is None:
            return {"camino": nombre, "error": "el núcleo no arranca"}
        esperar_reposo(esc.diario, 5)
        esc.diario.esperar(lambda: False, 1)
        for i in range(veces):
            for f in frases:
                m = medir_pedido(esc.diario, esc.cara, f)
                filas.append(m)
                esperar_reposo(esc.diario, 5)
        rss = None
        try:
            rss = int(subprocess.run(["ps", "-o", "rss=", "-p", str(esc.nucleo.proc.pid)],
                                     capture_output=True, text=True).stdout.strip()) / 1024
        except ValueError:
            pass
        arranque = esc.arranque
    d = {"camino": nombre, "n": len(filas), "arranque_socket": arranque, "memoria_mb": rss,
         "sin_final": sum(1 for m in filas if m.final is None),
         "sin_reaccion": sum(1 for m in filas if m.reaccion is None)}
    for clave in ("reaccion", "primera_senal", "primer_trozo", "final", "hueco_max"):
        vals = [getattr(m, clave) for m in filas]
        d[clave] = {"p50": pct(vals, 50), "p95": pct(vals, 95), "max": max([x for x in vals if x is not None], default=None)}
    return d


def veredicto(d):
    fallos = []
    if d.get("error"):
        return [d["error"]]
    if d["sin_final"]:
        fallos.append(f"{d['sin_final']} pedidos sin respuesta final")
    if d.get("sin_reaccion"):
        fallos.append(f"{d['sin_reaccion']} pedidos sin reacción (falta «eco» o «estado»)")
    r = d["reaccion"]["p95"]
    if r is None or r > REACCION_MAX:
        fallos.append(f"reacción p95 {ms(r).strip()} ms > {REACCION_MAX * 1000:.0f}")
    if d["camino"] == "rápido":
        f = d["final"]["p95"]
        if f is None or f > RAPIDO_MAX:
            fallos.append(f"final p95 {ms(f).strip()} ms > {RAPIDO_MAX * 1000:.0f}")
    if d["camino"] == "nube":
        t = d["primer_trozo"]["p95"] or d["final"]["p95"]
        if t is None or t > NUBE_PRIMER_TROZO:
            fallos.append(f"primer trozo p95 {ms(t).strip()} ms > {NUBE_PRIMER_TROZO * 1000:.0f}")
    h = d["hueco_max"]["max"]
    if h is not None and h > HUECO_MAX:
        fallos.append(f"hueco máx. {h:.1f} s sin cambio visible")
    return fallos


def imprimir(datos, extra=""):
    print()
    print("=" * 96)
    print(f"  CRONÓMETRO · {platform.node()} · {platform.processor() or platform.machine()} · {extra}")
    print("=" * 96)
    print(f"  {'camino':<9}{'n':>4}  {'reacción ms':^15} {'1.ª señal ms':^15} {'1.er trozo ms':^15} {'final ms':^15} {'hueco':>6} {'RAM':>6}")
    print(f"  {'':<9}{'':>4}  {'p50':>7}{'p95':>8} {'p50':>7}{'p95':>8} {'p50':>7}{'p95':>8} {'p50':>7}{'p95':>8} {'máx s':>6} {'MB':>6}")
    print("-" * 96)
    for d in datos:
        if d.get("error"):
            print(f"  {d['camino']:<9} {d['error']}")
            continue
        def c(k):
            return f"{ms(d[k]['p50'])} {ms(d[k]['p95'])}"
        h = d["hueco_max"]["max"]
        rss = d.get("memoria_mb")
        print(f"  {d['camino']:<9}{d['n']:>4}  {c('reaccion')}  {c('primera_senal')}  {c('primer_trozo')}  {c('final')} "
              f"{(f'{h:5.1f}' if h is not None else '   — '):>6} {(f'{rss:5.0f}' if rss else '  —'):>6}")
    print("-" * 96)
    todo_bien = True
    for d in datos:
        f = veredicto(d)
        todo_bien &= not f
        print(f"  {'PASA    ' if not f else 'NO PASA '} {d['camino']}: " + ("; ".join(f) if f else "dentro de los tiempos del contrato"))
    return todo_bien


def comparar(datos, previo_ruta):
    with open(previo_ruta) as fh:
        previo = {d["camino"]: d for d in json.load(fh)["caminos"]}
    peores = []
    for d in datos:
        p = previo.get(d["camino"])
        if not p or d.get("error") or p.get("error"):
            continue
        for k in ("reaccion", "final", "primer_trozo"):
            for q in ("p50", "p95"):
                a, b = p[k][q], d[k][q]
                if a and b and b > a * 1.2 and b - a > 0.02:
                    peores.append(f"{d['camino']} {k} {q}: {a * 1000:.0f} → {b * 1000:.0f} ms (+{(b / a - 1) * 100:.0f} %)")
    print()
    if peores:
        print("  NO PASA comparación: empeora más de un 20 %:")
        for x in peores:
            print("     ✗ " + x)
    else:
        print(f"  PASA comparación con {previo_ruta}: nada empeora más de un 20 %")
    return not peores


def main():
    p = argumentos_comunes(argparse.ArgumentParser(description=__doc__.splitlines()[0]))
    p.add_argument("--veces", type=int, default=10, help="repeticiones de cada frase")
    p.add_argument("--real", action="store_true", help="sin IA falsa: usar la configuración real del núcleo")
    p.add_argument("--nube-espera", type=float, default=0.3, help="segundos hasta el primer byte de la nube falsa")
    p.add_argument("--local-espera", type=float, default=3.0, help="segundos hasta el primer byte de la IA local falsa")
    p.add_argument("--salida", help="guardar resultados en este JSON")
    p.add_argument("--comparar", help="JSON de una medida anterior")
    args = p.parse_args()
    veces = 2 if args.rapido else args.veces
    orden = comando_nucleo(args.nucleo, args.minimo)
    print(f"[cronómetro] núcleo: {' '.join(orden)} · {veces} veces cada frase", flush=True)
    datos = []
    if args.real:
        datos.append(medir_camino(orden, "rápido", [], RAPIDAS, veces, args.guardar))
        datos.append(medir_camino(orden, "con IA", [], CON_IA, veces, args.guardar))
        extra = "IA real"
    else:
        datos.append(medir_camino(orden, "rápido", [ProveedorFalso("nube", espera=args.nube_espera)],
                                  RAPIDAS, veces, args.guardar))
        datos.append(medir_camino(orden, "nube", [ProveedorFalso("nube", espera=args.nube_espera)],
                                  CON_IA, veces, args.guardar))
        datos.append(medir_camino(orden, "local", [ProveedorFalso("local", espera=args.local_espera, local=True)],
                                  CON_IA, max(1, veces // 2), args.guardar))
        extra = f"IA falsa: nube {args.nube_espera} s, local {args.local_espera} s hasta el primer byte"
    ok = imprimir(datos, extra)
    if args.salida:
        with open(args.salida, "w") as fh:
            json.dump({"fecha": time.strftime("%Y-%m-%d %H:%M"), "equipo": platform.node(),
                       "nucleo": orden, "extra": extra, "caminos": datos}, fh, indent=1, ensure_ascii=False)
        print(f"  guardado en {args.salida}")
    if args.comparar:
        ok &= comparar(datos, args.comparar)
    print("=" * 96)
    print(f"  {'PASA' if ok else 'NO PASA'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
