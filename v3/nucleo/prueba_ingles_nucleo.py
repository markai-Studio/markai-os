# SPDX-License-Identifier: GPL-3.0-or-later
"""prueba_ingles_nucleo · el núcleo entero con el idioma en inglés (rama idioma-en, 14/12).

El idioma se fija al arrancar (idioma.CODIGO): si esta prueba corre junto a las de español, se lanza a sí misma en
otro proceso con MARKAI_IDIOMA=en."""
import os
import subprocess
import sys
import unittest

import idioma

if idioma.CODIGO != "en":
    class EnOtroProceso(unittest.TestCase):
        def test_en_ingles(self):
            r = subprocess.run([sys.executable, "-m", "unittest", "prueba_ingles_nucleo"], capture_output=True,
                               text=True, cwd=os.path.dirname(os.path.abspath(__file__)),
                               env={**os.environ, "MARKAI_IDIOMA": "en"}, timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr[-3000:])
            self.assertIn("OK", r.stderr.splitlines()[-1])
else:
    from prueba_persona import BaseFase1

    class ElNucleoEnIngles(BaseFase1):
        async def test_la_hora_por_el_camino_rapido(self):
            await self.cara.pedir("what time is it")
            m = await self.final()
            self.assertRegex(m["texto"], r"^It's \d{1,2}:\d{2}\.$")
            self.assertEqual(self.ia.pedidos, [], "sin IA")

        async def test_la_ia_recibe_las_instrucciones_en_ingles(self):
            await self.cara.pedir("write me a short poem about the sea")
            await self.final(espera=10)
            self.assertTrue(self.ia.pedidos, "va a la IA")
            sistema = " ".join(str(x.get("content", "")) for p in self.ia.pedidos for x in p["cuerpo"].get("messages", [])
                               if x.get("role") == "system")
            self.assertIn("You are Markai", sistema)
            self.assertNotIn("Eres Markai", sistema)

        async def test_los_textos_de_pantalla(self):
            self.assertEqual(idioma.t("permiso_si"), "Yes, do it")


if __name__ == "__main__":
    unittest.main()
