# SPDX-License-Identifier: GPL-3.0-or-later
"""Las más usadas del inicio (JC 20/11: «solo uso la Consola y siempre tengo que ir a "todas"»).

Uso: python3 -m unittest prueba_apps_uso     (desde v3/nucleo)
"""
import json
import os
import pathlib
import stat
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401
import apps_uso
import frenos
from prueba_nucleo import Base

DIA = 24 * 3600


class Cuentas(unittest.TestCase):
    def setUp(self):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-uso-"))
        self.archivo = d / "estado" / "apps-uso.json"
        self.env = mock.patch.dict(os.environ, {"MARKAI_APPS_USO": str(self.archivo)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_nombre_del_lanzador(self):
        self.assertEqual(apps_uso.id_de("/usr/share/applications/org.kde.konsole.desktop"), "org.kde.konsole")
        self.assertEqual(apps_uso.id_de("firefox.desktop"), "firefox")
        self.assertEqual(apps_uso.id_de("org.kde.dolphin"), "org.kde.dolphin")
        for malo in ("", None, "../../etc/passwd", ".oculto", "a b", "x" * 200, "<script>"):
            self.assertIsNone(apps_uso.id_de(malo), malo)

    def test_la_consola_sube_primera(self):
        t = 1_000_000_000
        for _ in range(3):
            apps_uso.sumar("firefox.desktop", t)
        for i in range(5):
            apps_uso.sumar("/usr/share/applications/org.kde.konsole.desktop", t + i)
        self.assertEqual(apps_uso.mas_usadas(ahora=t + 10), ["org.kde.konsole", "firefox"])

    def test_lo_de_hace_meses_baja(self):
        t = 1_000_000_000
        for _ in range(10):
            apps_uso.sumar("libreoffice-calc", t)
        for _ in range(3):
            apps_uso.sumar("org.kde.konsole", t + 90 * DIA)
        # 10 usos de hace 90 días valen ~0,12; 3 de hoy, 3
        self.assertEqual(apps_uso.mas_usadas(ahora=t + 90 * DIA)[0], "org.kde.konsole")
        self.assertAlmostEqual(apps_uso.puntos({"n": 10, "t": t}, t + 14 * DIA), 5, places=6)

    def test_seis_y_el_doble_para_saltar_las_quitadas(self):
        for i in range(20):
            apps_uso.sumar(f"app{i:02d}", 1000 + i)
        self.assertEqual(len(apps_uso.mas_usadas(ahora=1020)), 2 * apps_uso.CUANTAS)
        self.assertEqual(len(apps_uso.mas_usadas(cuantas=6, ahora=1020)), 6)

    def test_archivo_privado_y_acotado(self):
        for i in range(apps_uso.MAXIMO + 15):
            apps_uso.sumar(f"app{i:03d}", 1000 + i)
        datos = json.loads(self.archivo.read_text())
        self.assertEqual(datos["version"], 1)
        self.assertEqual(len(datos["apps"]), apps_uso.MAXIMO)
        self.assertNotIn("app000", datos["apps"])            # se olvidan las de menos puntos
        self.assertEqual(stat.S_IMODE(self.archivo.stat().st_mode), 0o600)

    def test_archivo_roto_no_rompe(self):
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        for basura in ("no es json", "[]", '{"apps": 3}', '{"apps": {"../x": {"n": 1, "t": 1}, "ok": {"n": "x"}}}',
                       '{"apps": {"bien": {"n": 2, "t": 5}, "nan": {"n": NaN, "t": 1}}}'):
            self.archivo.write_text(basura)
            self.assertIn(apps_uso.mas_usadas(), ([], ["bien"]))
        self.assertEqual(apps_uso.sumar("org.kde.konsole")[0], "org.kde.konsole")

    def test_nombre_malo_no_se_guarda(self):
        self.assertIsNone(apps_uso.sumar("../../etc/passwd"))
        self.assertFalse(self.archivo.exists())


class DesdeElNucleo(Base):
    async def asyncSetUp(self):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-uso-"))
        self.env = mock.patch.dict(os.environ, {"MARKAI_APPS_USO": str(d / "apps-uso.json")})
        self.env.start()
        self.addCleanup(self.env.stop)
        await super().asyncSetUp()

    async def test_el_inicio_suma_y_pide(self):
        await self.cara.mandar({"tipo": "apps.usada", "app": "/usr/share/applications/org.kde.konsole.desktop"})
        m = await self.cara.esperar(lambda m: m["tipo"] == "apps.uso")
        self.assertEqual(m["apps"], ["org.kde.konsole"])
        self.cara.recibido.clear()
        await self.cara.mandar({"tipo": "apps.uso.pide"})
        m = await self.cara.esperar(lambda m: m["tipo"] == "apps.uso")
        self.assertEqual(m["apps"], ["org.kde.konsole"])

    async def test_lo_que_abre_el_agente_cuenta(self):
        with mock.patch.object(frenos, "programa_instalado", return_value="org.kde.konsole.desktop"):
            await self.nucleo._app_usada("la consola")
        self.assertEqual(apps_uso.mas_usadas(), ["org.kde.konsole"])
        # en el Mac (o sin lanzador) no se apunta nada raro
        with mock.patch.object(frenos, "programa_instalado", return_value="Calculator"):
            await self.nucleo._app_usada("calculadora")
        self.assertEqual(apps_uso.mas_usadas(), ["org.kde.konsole"])


if __name__ == "__main__":
    unittest.main()
