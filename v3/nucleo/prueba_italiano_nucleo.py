# SPDX-License-Identifier: GPL-3.0-or-later
"""prueba_italiano_nucleo · el núcleo entero con el idioma en italiano (como prueba_ingles_nucleo).

El idioma se fija al arrancar (idioma.CODIGO): si esta prueba corre junto a las de español, se lanza a sí misma en
otro proceso con MARKAI_IDIOMA=it."""
import os
import subprocess
import sys
import unittest

import idioma

if idioma.CODIGO != "it":
    class EnOtroProceso(unittest.TestCase):
        def test_en_italiano(self):
            r = subprocess.run([sys.executable, "-m", "unittest", "prueba_italiano_nucleo"], capture_output=True,
                               text=True, cwd=os.path.dirname(os.path.abspath(__file__)),
                               env={**os.environ, "MARKAI_IDIOMA": "it"}, timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr[-3000:])
            self.assertIn("OK", r.stderr.splitlines()[-1])
else:
    from prueba_persona import BaseFase1

    class ElNucleoEnItaliano(BaseFase1):
        async def test_la_hora_por_el_camino_rapido(self):
            await self.cara.pedir("che ore sono")
            m = await self.final()
            self.assertRegex(m["texto"], r"^(?:Sono le \d{1,2}:\d{2}|È l'una e \d{2})\.$")
            self.assertEqual(self.ia.pedidos, [], "sin IA")

        async def test_una_orden_fija_sale_en_italiano(self):
            await self.cara.pedir("metti il tema scuro")
            m = await self.final()
            self.assertNotIn("Listo", m["texto"])
            self.assertEqual(self.ia.pedidos, [], "sin IA")

        async def test_la_ia_recibe_las_instrucciones_en_italiano(self):
            await self.cara.pedir("scrivimi una breve poesia sul mare")
            await self.final(espera=10)
            self.assertTrue(self.ia.pedidos, "va a la IA")
            sistema = " ".join(str(x.get("content", "")) for p in self.ia.pedidos for x in p["cuerpo"].get("messages", [])
                               if x.get("role") == "system")
            self.assertIn("Sei Markai", sistema)
            self.assertNotIn("Eres Markai", sistema)

        async def test_los_textos_de_pantalla(self):
            self.assertEqual(idioma.t("permiso_si"), "Sì, fallo")


if __name__ == "__main__":
    unittest.main()
