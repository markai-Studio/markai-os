#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba del «deshacer» (nivel 2, JC 29/10): papelera, mover y reescribir vuelven atrás sin perder nada."""
import os
import pathlib
import sys
import tempfile

os.environ.setdefault("MARKAI_DATOS", tempfile.mkdtemp())
(pathlib.Path(os.environ["MARKAI_DATOS"]) / "registro").mkdir(exist_ok=True)
import agente  # noqa: E402
import herramientas as h  # noqa: E402

h._encargo_de_sesion = lambda encargo, espera: None  # sin sesión gráfica


class Callada:
    def avisar(self, *a, **k):
        pass


def pedido(*acciones):
    h.DESHACER.clear()
    for funcion, args in acciones:
        funcion(t, *args)
    agente.guardar_deshacer(Callada())


t = pathlib.Path(tempfile.mkdtemp()).resolve()
(t / "a.txt").write_text("uno")
(t / "b.txt").write_text("viejo b")
casos = []

pedido((h.borrar, ("a.txt",)))
h.deshacer(t)
casos.append(("borrar y deshacer: vuelve", (t / "a.txt").read_text() == "uno"))

pedido((h.mover, ("a.txt", "b.txt")))
h.deshacer(t)
casos.append(("mover encima de otro y deshacer: los dos como estaban",
              (t / "a.txt").read_text() == "uno" and (t / "b.txt").read_text() == "viejo b"))

pedido((h.escribir, ("b.txt", "nuevo")), (h.escribir, ("c.txt", "c")))
h.deshacer(t)
casos.append(("reescribir y crear, y deshacer: vuelve lo viejo y lo nuevo no está",
              (t / "b.txt").read_text() == "viejo b" and not (t / "c.txt").exists()))
casos.append(("lo deshecho no se pierde: queda en la papelera",
              {p.read_text() for p in (t / "papelera").iterdir()} >= {"nuevo", "c"}))
casos.append(("sin nada pendiente lo dice", h.deshacer(t) == "No hay nada que deshacer."))

for texto, bien in casos:
    print(f"{'✓' if bien else '✗'} {texto}")
fallos = sum(not b for _, b in casos)
print(f"\n{len(casos) - fallos}/{len(casos)} bien")
sys.exit(1 if fallos else 0)
