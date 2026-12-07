# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 02/12 (Asus, 2912f): «instala Obsidian» → el núcleo lo encontró (md.obsidian.Obsidian, Flathub) pero el brazo dijo
«no está»: «flatpak remote-info» no podía escribir la caché del resumen de Flathub («Read-only file system», el
servicio tiene ProtectSystem=strict) y ese fallo se tomaba por «no está». El núcleo lo mandó a la terminal (código y
contraseña).
Ahora: el servicio puede escribir /var/lib/flatpak, y un fallo al mirar no es «no está» (se intenta instalar igual).
Uso: python3 -m unittest prueba_flathub0212   (desde v3/brazo)
"""
import pathlib
import unittest

import reglas
from prueba_brazo import Base

SOLO_LECTURA = ("error: Unable to load summary from remote flathub: Error opening file "
                "“/var/lib/flatpak/repo/tmp/cache/summaries/flathub.idx”: Read-only file system")


class NoEstaNoEsFallo(unittest.TestCase):
    def test_lo_que_es_no_esta(self):
        for s in ("error: Nothing matches com.Inventada.App in remote flathub",
                  "error: No such ref 'app/com.X.Y/x86_64/stable' in remote flathub",
                  "error: No entry for com.X.Y in remote 'flathub' summary flatpak cache"):
            self.assertTrue(reglas.flatpak_no_esta(s), s)

    def test_un_fallo_al_mirar_no_es_no_esta(self):
        for s in (SOLO_LECTURA, "error: Unable to load summary from remote flathub: Could not resolve hostname", ""):
            self.assertFalse(reglas.flatpak_no_esta(s), s)


class FlathubConElDiscoDeSoloLectura(Base):
    def test_se_instala_igual(self):
        self.sis.salidas[("flatpak", "remote-info", "--system", "flathub", "md.obsidian.Obsidian")] = (1, SOLO_LECTURA)
        r = self.con_permiso("paquete.instalar", {"nombre": "md.obsidian.Obsidian"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.tareas[-1], ["flatpak", "install", "--system", "--noninteractive", "-y",
                                               "flathub", "md.obsidian.Obsidian"])

    def test_si_la_instalacion_falla_es_fallo_no_no_esta(self):
        self.sis.salidas[("flatpak", "remote-info", "--system", "flathub", "md.obsidian.Obsidian")] = (1, SOLO_LECTURA)
        self.sis.codigo_tarea = 1
        r = self.con_permiso("paquete.instalar", {"nombre": "md.obsidian.Obsidian"})
        self.assertEqual(r["motivo"], "fallo")

    def test_lo_que_no_esta_sigue_siendo_no_esta(self):
        r = self.con_permiso("paquete.instalar", {"nombre": "com.Inventada.App"})
        self.assertEqual(r["motivo"], "no_esta")
        self.assertEqual(self.sis.tareas, [], "ni se intenta")


class ElServicioPuedeEscribirFlatpak(unittest.TestCase):
    def test_read_write_paths(self):
        unidad = (pathlib.Path(__file__).parent / "instalar" / "markai-brazo.service").read_text()
        self.assertRegex(unidad, r"(?m)^ReadWritePaths=-/var/lib/flatpak/repo/tmp$")
        self.assertRegex(unidad, r"(?m)^ProtectSystem=strict$", "el resto sigue de solo lectura")


if __name__ == "__main__":
    unittest.main()
