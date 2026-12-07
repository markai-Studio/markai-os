# SPDX-License-Identifier: GPL-3.0-or-later
"""capacidades.py, la lista única: lo que se genera de ella y los pisos de los frenos.

- Oro: lo que ve la IA, la tabla de los frenos, los alias y los parámetros son exactamente los guardados en
  datos_prueba/oro_herramientas.json. Un cambio de contenido se hace a propósito y se vuelve a guardar:
      python3 prueba_capacidades.py --oro
- Piso: para cada capacidad, frenos.decidir nunca da menos que su `piso` (con sus frases de ejemplo, haya leído algo
  de fuera o no). Así una acción nueva peligrosa no puede quedar libre por olvido.

Uso: python3 -m unittest prueba_capacidades     (desde v3/nucleo)
"""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401
import capacidades
import frenos
import herramientas
import impresion

AQUI = pathlib.Path(__file__).parent
ORO = AQUI / "datos_prueba" / "oro_herramientas.json"
NIVELES = [frenos.LIBRE, frenos.CON_VOZ, frenos.CON_OK, frenos.CON_CODIGO, frenos.BLOQUEADO]   # JC 27/11: + el código


def generado():
    return json.loads(json.dumps({
        "DEFINICIONES": herramientas.DEFINICIONES, "TALLER": herramientas.TALLER,
        "TABLA": sorted([[k[0], k[1], list(v)] for k, v in herramientas.TABLA.items()]),
        "ALIAS_ACCION": herramientas.ALIAS_ACCION, "ALIAS_CLAVE": herramientas.ALIAS_CLAVE,
        "PARAMETROS": {k: list(v) for k, v in herramientas.PARAMETROS.items()},
        "NOMBRES": sorted(herramientas.NOMBRES)}, ensure_ascii=False))


def casa():
    c = pathlib.Path(tempfile.mkdtemp(prefix="markai-cap-")).resolve()
    for r in ("Documentos/notas.txt", "Documentos/carta renuncia.odt", "Imágenes/playa.jpg", "Descargas/fotos.zip",
              "Descargas/factura.pdf"):
        (c / r).parent.mkdir(parents=True, exist_ok=True)
        (c / r).write_text("x")
    for d in ("Público", "Escritorio"):
        (c / d).mkdir()
    return c


class Oro(unittest.TestCase):
    def test_igual_que_lo_guardado(self):
        oro = json.loads(ORO.read_text(encoding="utf-8"))
        hoy = generado()
        for clave in oro:
            self.assertEqual(hoy[clave], oro[clave], f"{clave} cambió: si es a propósito, python3 prueba_capacidades.py --oro")

    def test_lo_de_herramientas_sale_del_registro(self):
        self.assertEqual(herramientas.TABLA, capacidades.tabla())
        self.assertEqual(herramientas.DEFINICIONES, capacidades.definiciones("local"))
        self.assertEqual(set(capacidades.POR_PAR), set(herramientas.TABLA))
        self.assertEqual(len(capacidades.POR_PAR), len(capacidades.CAPS), "una capacidad repetida")

    def test_cada_capacidad_completa(self):
        for c in capacidades.CAPS:
            with self.subTest(cap=f"{c.h}.{c.a}"):
                self.assertIn(c.h, capacidades.GRUPOS)
                self.assertTrue(c.linea and len(c.linea.split()) <= 16, "una línea corta")
                self.assertIn(c.piso, NIVELES)
                for a in c.args:
                    self.assertIn(a, (*capacidades.GRUPOS[c.h].args, "impresora"), "un campo que su grupo no tiene")
                if c.visible:
                    self.assertTrue(c.ejemplos, "sin frases de ejemplo")


class Pisos(unittest.TestCase):
    """frenos.decidir nunca da menos que el piso que declara cada capacidad."""

    @mock.patch.object(impresion, "hay_sistema", lambda: False)   # sin las impresoras del equipo que corre la prueba
    def test_nunca_menos_que_el_piso(self):
        c_ = casa()
        for c in capacidades.CAPS:
            for tarea in (c.ejemplos or (c.linea,)):
                for leyo in (False, True):
                    args = herramientas.argumentos(c.h, {"accion": c.a, **c.muestra}, c_)
                    nivel, motivo = frenos.decidir(c.freno, args, tarea, c_, leyo, c.sale, c.cambia)
                    with self.subTest(cap=f"{c.h}.{c.a}", tarea=tarea, leyo=leyo):
                        self.assertGreaterEqual(NIVELES.index(nivel), NIVELES.index(c.piso), motivo)

    def test_lo_delicado_tiene_piso(self):
        # lo que apaga, instala, quita, envía, comparte o borra los datos de la persona nunca puede quedar libre
        delicado = {"apagar_equipo", "reiniciar_equipo", "instalar_app", "quitar_app", "actualizar_sistema",
                    "enviar_correo", "compartir", "instalar_controladores", "olvidar_todo", "organizar"}
        for c in capacidades.CAPS:
            if c.freno in delicado:
                with self.subTest(cap=f"{c.h}.{c.a}"):
                    self.assertGreaterEqual(NIVELES.index(c.piso), NIVELES.index(frenos.CON_VOZ))
        self.assertEqual(capacidades.POR_PAR[("secretaria", "olvidar_todo")].piso, frenos.CON_OK)


if __name__ == "__main__":
    if "--oro" in sys.argv:
        ORO.write_text(json.dumps(generado(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"guardado {ORO}")
    else:
        unittest.main()
