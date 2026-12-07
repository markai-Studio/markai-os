# SPDX-License-Identifier: GPL-3.0-or-later
"""Llamadas de verdad al brazo instalado (corre en la máquina de pruebas dentro de una unidad de usuario).

Uso: python3 prueba_vm_cliente.py nucleo   → como el núcleo (unidad markai-brazo-prueba.service)
     python3 prueba_vm_cliente.py intruso  → desde fuera de esa unidad: todo tiene que ser rechazado
Imprime una línea por caso «✓/✗ …» y al final «N/M bien».
"""
import asyncio
import json
import os
import shutil
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "nucleo"))
os.environ.setdefault("MARKAI_DATOS", "/tmp/markai-brazo-prueba-datos")

import brazo  # noqa: E402  (v3/nucleo/brazo.py)

bien = total = 0
pasos = []


def caso(nombre, cumple, detalle=""):
    global bien, total
    total += 1
    bien += bool(cumple)
    print(f"{'✓' if cumple else '✗'} {nombre}" + (f" → {detalle}" if detalle else ""), flush=True)


def corto(r):
    return json.dumps({k: v for k, v in r.items() if k != "datos"}, ensure_ascii=False)


async def nucleo():
    b = brazo.BrazoDBus(al_paso=lambda t, f: pasos.append(t))

    r = await b._hacer_root("equipo.info", {})
    caso("equipo.info", r.get("ok"), r.get("texto"))
    print("   datos:", json.dumps(r.get("datos"), ensure_ascii=False))

    r = await b._hacer_root("red.diagnosticar", {})
    caso("red.diagnosticar", r.get("ok"), r.get("texto"))
    print("   datos:", json.dumps(r.get("datos"), ensure_ascii=False))

    r = await b._hacer_root("controladores.revisar", {})
    caso("controladores.revisar (sin permiso, solo mirar)", r.get("ok"), r.get("texto"))
    print("   datos:", json.dumps(r.get("datos"), ensure_ascii=False))

    r = await b._hacer_root("paquete.instalar", {"nombre": "cowsay"}, "")
    caso("instalar sin ficha → no", r.get("motivo") == "sin_ficha", corto(r))
    r = await b._hacer_root("paquete.instalar", {"nombre": "cowsay"}, "ficha-inventada-por-el-modelo")
    caso("instalar con ficha inventada → no", r.get("motivo") == "sin_ficha", corto(r))

    ficha = await b._permiso_root("paquete.instalar", {"nombre": "sl"})
    r = await b._hacer_root("paquete.instalar", {"nombre": "cowsay"}, ficha)
    caso("ficha de «sl» usada para «cowsay» → no", r.get("motivo") == "sin_ficha", corto(r))

    caso("cowsay no estaba antes", not os.path.exists("/usr/games/cowsay"))
    ficha = await b.permiso("paquetes.instalar", {"nombre": "cowsay"})
    caso("permiso para instalar cowsay", bool(ficha))
    pasos.clear()
    r = await b.hacer("paquetes.instalar", {"nombre": "cowsay"}, ficha)
    await asyncio.sleep(0.3)
    caso("instalar cowsay de verdad", r.get("ok") and os.path.exists("/usr/games/cowsay"), corto(r))
    caso("progreso por la señal Paso", any("%" in p for p in pasos), " | ".join(pasos[:6]))
    caso("deshacer = quitarlo", r.get("deshacer") == {"herramienta": "paquetes", "accion": "quitar",
                                                       "args": {"nombre": "cowsay"}})
    r = await b.hacer("paquetes.instalar", {"nombre": "cowsay"}, ficha)
    caso("la misma ficha otra vez → no", r.get("motivo") == "sin_ficha", corto(r))

    ficha = await b.permiso("paquetes.quitar", {"nombre": "systemd"})
    r = await b.hacer("paquetes.quitar", {"nombre": "systemd"}, ficha)
    caso("quitar systemd → no", r.get("motivo") == "del_sistema", corto(r))
    ficha = await b.permiso("paquetes.quitar", {"nombre": "kate"})
    r = await b.hacer("paquetes.quitar", {"nombre": "kate"}, ficha)
    caso("quitar kate (vino con el sistema) → no", r.get("motivo") in ("del_sistema", "no_instalado"), corto(r))
    ficha = await b.permiso("paquetes.instalar", {"nombre": "noexiste-markai"})
    r = await b.hacer("paquetes.instalar", {"nombre": "noexiste-markai"}, ficha)
    caso("instalar algo que no está en Debian → no", r.get("motivo") == "no_esta", corto(r))

    ficha = await b.permiso("paquetes.quitar", {"nombre": "cowsay"})
    pasos.clear()
    r = await b.hacer("paquetes.quitar", {"nombre": "cowsay"}, ficha)
    caso("quitar cowsay de verdad", r.get("ok") and not os.path.exists("/usr/games/cowsay"), corto(r))

    for verbo in ("pago.hacer", "cuenta.crear", "archivo.borrar_para_siempre", "arranque_seguro.desactivar"):
        f = await b._permiso_root(verbo, {})
        r = await b._hacer_root(verbo, {}, "x")
        caso(f"{verbo} no existe", f is None and r.get("motivo") == "no_existe", corto(r))

    r = await b.hacer("red.conectar", {"red": "RedQueNoExiste"})
    caso("red.conectar sin wifi en la máquina → frase humana", r.get("motivo") in ("sin_wifi", "no_encontrada"),
         corto(r))
    r = await b.conectar_wifi("RedQueNoExiste", "clave-secreta-de-prueba")
    caso("red.conectar con clave (campo de la persona)", r.get("motivo") in ("sin_wifi", "no_encontrada"), corto(r))

    r = await b._hacer_root("paquete.instalar", {"nombre": "cowsay; rm -rf /"}, "x")
    caso("nombre con orden colada → no", r.get("motivo") == "argumentos", corto(r))


async def intruso():
    b = brazo.BrazoDBus()
    ficha = await b._permiso_root("paquete.instalar", {"nombre": "cowsay"})
    caso("intruso: permiso → no", ficha is None, json.dumps(b._rechazos, ensure_ascii=False))
    r = await b._hacer_root("equipo.info", {})
    caso("intruso: mirar → no", r.get("motivo") == "no_autorizado", corto(r))


if __name__ == "__main__":
    asyncio.run(nucleo() if sys.argv[1:] == ["nucleo"] else intruso())
    print(f"\n{bien}/{total} bien")
    shutil.rmtree(os.environ["MARKAI_DATOS"], ignore_errors=True)
    sys.exit(0 if bien == total else 1)
