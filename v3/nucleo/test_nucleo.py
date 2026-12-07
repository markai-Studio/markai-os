# SPDX-License-Identifier: GPL-3.0-or-later
"""Para que `python3 -m unittest discover -s v3/nucleo` encuentre las pruebas (aquí se llaman prueba_*.py)."""
import importlib
import pathlib
import unittest

import dobles  # noqa: F401  (antes que nada: datos y registro de prueba)


def load_tests(loader, pruebas, patron):
    suite = unittest.TestSuite()
    for archivo in sorted(pathlib.Path(__file__).parent.glob("prueba_*.py")):
        suite.addTests(loader.loadTestsFromModule(importlib.import_module(archivo.stem)))
    return suite
