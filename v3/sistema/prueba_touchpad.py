#!/usr/bin/env python3
"""prueba_touchpad · JC 02/12: el clic derecho del touchpad también en la esquina de abajo a la derecha.

Un touchpad nuevo queda con tocar = clic y la esquina (clickMethodAreas); uno ajustado antes con «clic con dos dedos»
pasa una vez a la esquina; si la persona lo cambió (ya no está en dos dedos), se respeta. Sin KWin: busctl falso."""
import importlib.machinery
import importlib.util
import pathlib
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]


def cargar():
    cargador = importlib.machinery.SourceFileLoader("touchpad_prueba", str(RAIZ / "sistema" / "touchpad"))
    spec = importlib.util.spec_from_loader("touchpad_prueba", cargador)
    m = importlib.util.module_from_spec(spec)
    cargador.exec_module(m)
    return m


class Touchpad(unittest.TestCase):
    def setUp(self):
        self.tp = cargar()
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.tp.HECHOS = self.dir / "markai-touchpad"
        self.tp.ESQUINA = self.dir / "markai-touchpad-esquina"
        self.props = {"touchpad": True, "name": "ELAN1200", "tapFingerCount": 3, "supportsClickMethodAreas": True,
                      "supportsClickMethodClickfinger": True, "supportsNaturalScroll": True,
                      "supportsDisableWhileTyping": True, "clickMethodClickfinger": False, "clickMethodAreas": True}
        self.puestos = []

        def busctl(*args):
            if args[0] == "get-property":
                if args[-1] == "devicesSysNames":
                    return ["event5"]
                return self.props[args[-1]]
            if args[0] == "set-property":
                prop, valor = args[4], args[6] == "true"
                self.puestos.append((prop, valor))
                self.props[prop] = valor
                if prop == "clickMethodAreas" and valor:
                    self.props["clickMethodClickfinger"] = False
            return None
        self.tp.busctl = busctl
        self.tp.sys.argv = ["touchpad", "--aplicar"]

    def test_nuevo_queda_con_la_esquina(self):
        self.tp.main()
        self.assertIn(("clickMethodAreas", True), self.puestos)
        self.assertNotIn(("clickMethodClickfinger", True), self.puestos)
        self.assertIn(("tapToClick", True), self.puestos)
        self.assertEqual(self.tp.ESQUINA.read_text().split(), ["ELAN1200"])

    def test_el_de_dos_dedos_pasa_a_la_esquina_una_vez(self):
        self.tp.HECHOS.write_text("ELAN1200\n")
        self.props.update(clickMethodClickfinger=True, clickMethodAreas=False)
        self.tp.main()
        self.assertEqual(self.puestos, [("clickMethodAreas", True)])
        self.puestos.clear()
        self.props.update(clickMethodClickfinger=True, clickMethodAreas=False)   # la persona lo vuelve a poner
        self.tp.main()
        self.assertEqual(self.puestos, [])

    def test_si_la_persona_lo_cambio_se_respeta(self):
        self.tp.HECHOS.write_text("ELAN1200\n")
        self.props.update(clickMethodClickfinger=False, clickMethodAreas=False)   # «sin método» elegido a mano
        self.tp.main()
        self.assertEqual(self.puestos, [])
        self.assertEqual(self.tp.ESQUINA.read_text().split(), ["ELAN1200"])


if __name__ == "__main__":
    unittest.main()
