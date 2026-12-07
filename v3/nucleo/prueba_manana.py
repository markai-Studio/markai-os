# SPDX-License-Identifier: GPL-3.0-or-later
"""El resumen de cada mañana (fase 6, tarea de JC tras la auditoría 22/11): agenda, recordatorios y alarmas del día,
listas, gastos de ayer, el equipo SOLO si algo va mal y el clima solo si lo pidió. Nunca hace nada: informa y ofrece.
Uso: python3 -m unittest prueba_manana   (desde v3/nucleo)
"""
import collections
import datetime
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401
import manana
import rapido
import secretaria

HOY = datetime.datetime(2026, 11, 25, 8, 0)   # miércoles
Uso = collections.namedtuple("Uso", "total used free")
GB = 1024 ** 3


def correr_con(salidas):
    """Un subprocess.run falso: {primera palabra de la orden: salida}. Apunta lo que se corrió."""
    corridas = []

    def correr(argv, **_):
        corridas.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=salidas.get(argv[0], ""), stderr="")
    correr.corridas = corridas
    return correr


class Resumen(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="markai-manana-"))
        self.lib = secretaria.Libreta(self.dir / "secretaria.json")
        self.timers = self.dir / "timers"
        self.timers.mkdir()

    def timer(self, nombre, texto):
        (self.timers / f"{nombre}.timer").write_text(texto)

    def test_con_todo_y_sin_problemas(self):
        self.lib.cita(datetime.datetime(2026, 11, 25, 10, 0), "médico")
        self.lib.lista_agregar("mercado", ["pan", "leche", "huevos", "arroz", "café"])
        self.lib.movimiento("gasto", 20000, "taxi", ahora=datetime.datetime(2026, 11, 24, 9, 0))
        self.lib.movimiento("gasto", 15000, "almuerzo", ahora=datetime.datetime(2026, 11, 24, 13, 0))
        self.lib.movimiento("gasto", 99000, "mercado", ahora=datetime.datetime(2026, 11, 23, 13, 0))   # anteayer: no
        self.timer("markai-recordatorio-1", "Description=Markai · recordatorio: la pastilla\nOnCalendar=2026-11-25 07:30:00\n")
        self.timer("markai-recordatorio-2", "Description=Markai · recordatorio: otro día\nOnCalendar=2026-11-26 07:30:00\n")
        self.timer("markai-repite-1", "Description=Markai · se repite (cada miércoles a las 6:00 p. m.): sacar la basura\n"
                                      "OnCalendar=Wed *-*-* 18:00:00\n")
        self.timer("markai-repite-2", "Description=Markai · se repite (cada lunes a las 9:00 a. m.): reunión\n"
                                      "OnCalendar=Mon *-*-* 09:00:00\n")
        self.timer("markai-repite-3", "Description=Markai · se repite (todos los días a las 6:00 a. m.): levantarse\n"
                                      "OnCalendar=*-*-* 06:00:00\n")
        texto = manana.componer(HOY, self.lib, self.timers, problemas=[], clima="")
        self.assertTrue(texto.startswith("Buenos días. Hoy tienes: a las 10:00 a. m., médico."), texto)
        self.assertIn("Hoy te recuerdo: a las 6:00 a. m., levantarse; a las 7:30 a. m., la pastilla; "
                      "a las 6:00 p. m., sacar la basura.", texto)
        self.assertNotIn("otro día", texto)
        self.assertNotIn("reunión", texto, "la del lunes no suena hoy")
        self.assertIn("En la lista mercado: pan, leche, huevos y 2 más.", texto)
        self.assertIn("Ayer gastaste $35.000 (taxi y almuerzo).", texto)
        self.assertNotIn("99", texto)
        self.assertNotIn("equipo", texto, "si todo va bien, del equipo no dice nada")
        self.assertLess(len(texto), manana.TOPE)

    def test_vacio(self):
        self.assertEqual(manana.componer(HOY, self.lib, self.timers, problemas=[], clima=""),
                         "Buenos días. No tienes nada pendiente para hoy.")

    def test_con_problemas_solo_informa_y_ofrece(self):
        apt = ("Inst libssl3t64 [3.5.0-1] (3.5.0-2 Ubuntu:26.04/resolute-security [amd64])\n"
               "Inst openssh-client [1] (2 Ubuntu:26.04/resolute-security [amd64])\n"
               "Inst firefox [140.0] (141.0 mozilla:mozilla [amd64])\n")
        lp = ("HP_LaserJet-12  carlos  20480   Mon 24 Nov 2026 05:10:00 PM UTC\n"
              "HP_LaserJet-13  carlos  1024   Wed 25 Nov 2026 07:55:00 AM UTC\n")
        correr = correr_con({"apt-get": apt, "lpstat": lp})
        bat = self.dir / "power" / "BAT0"
        bat.mkdir(parents=True)
        (bat / "energy_full").write_text("21000000\n")
        (bat / "energy_full_design").write_text("42000000\n")
        problemas = manana.problemas_del_equipo(correr, home=self.dir, uso=lambda _: Uso(250 * GB, 247 * GB, 3 * GB),
                                                baterias=self.dir / "power", ahora=HOY)
        self.assertEqual(len(problemas), 4, problemas)
        texto = " ".join(problemas)
        self.assertIn("quedan 3 GB libres", texto)
        self.assertIn("2 actualizaciones de seguridad", texto, "firefox no es de seguridad")
        self.assertIn("50 %", texto)
        self.assertIn("1 trabajo atascado", texto, "el de hace 5 minutos aún no está atascado")
        for orden in correr.corridas:   # solo mira: nada que cambie el equipo
            self.assertIn(orden[0], ("apt-get", "lpstat"))
            if orden[0] == "apt-get":
                self.assertIn("-s", orden)
        resumen = manana.componer(HOY, self.lib, self.timers, problemas=problemas, clima="")
        self.assertIn("Ojo con el equipo:", resumen)
        self.assertIn("«actualiza el sistema»", resumen, "ofrece, no lo hace")

    def test_sin_problemas_del_equipo(self):
        correr = correr_con({"apt-get": "Inst firefox [140.0] (141.0 mozilla:mozilla [amd64])\n", "lpstat": ""})
        bat = self.dir / "power" / "BAT0"
        bat.mkdir(parents=True)
        (bat / "energy_full").write_text("40000000\n")
        (bat / "energy_full_design").write_text("42000000\n")
        (bat / "capacity").write_text("80\n")
        (bat / "status").write_text("Discharging\n")
        self.assertEqual(manana.problemas_del_equipo(correr, home=self.dir, uso=lambda _: Uso(250 * GB, 100 * GB, 150 * GB),
                                                     baterias=self.dir / "power", ahora=HOY), [])

    def test_una_revision_rota_no_tumba_las_demas(self):
        def roto(argv, **_):
            raise OSError("sin apt")
        problemas = manana.problemas_del_equipo(roto, home=self.dir, uso=lambda _: Uso(100 * GB, 99.5 * GB, 0.5 * GB),
                                                baterias=self.dir / "nada", ahora=HOY)
        self.assertEqual(problemas, ["El disco está casi lleno: queda menos de 1 GB libre. Si quieres, dime "
                                     "«vacía la papelera»."])

    def test_clima_solo_si_lo_pidio_y_hay_red(self):
        consultas = []

        def consultar(lugar, cuando):
            consultas.append(lugar)
            return f"En {lugar}: 24 °C, nublado.", True, ""
        self.assertEqual(manana.clima_si_lo_pidio({}, lambda: True, consultar), "", "de fábrica, sin clima")
        self.assertEqual(manana.clima_si_lo_pidio({"clima": True, "lugar": "Cali"}, lambda: False, consultar), "",
                         "sin internet, sin clima (y nada falla)")
        self.assertEqual(consultas, [])
        self.assertEqual(manana.clima_si_lo_pidio({"clima": True, "lugar": "Cali"}, lambda: True, consultar),
                         "En Cali: 24 °C, nublado.")

    def test_frases_y_ajustes(self):
        self.assertEqual(rapido.mirar("dame un resumen cada mañana a las 6"),
                         ("hacer", "sistema", "resumen", {"hora": "06:00"}), "de la mañana, no las 6 p. m.")
        r = rapido.mirar("dame un resumen cada mañana a las 7 con el clima de Cali")
        self.assertEqual(r[3]["hora"], "07:00")
        self.assertEqual(manana.con_clima(r[3]["que"]), (True, "cali"))
        self.assertEqual(manana.con_clima(""), (False, ""))
        self.assertEqual(rapido.mirar("quita el resumen de la mañana")[3], {"hora": "no"})
        with mock.patch.dict("os.environ", {"MARKAI_DATOS": str(self.dir)}):
            manana.guardar_ajustes(clima=True, lugar="cali")
            self.assertEqual(manana.ajustes(), {"clima": True, "lugar": "cali"})
            self.assertEqual(oct((self.dir / "manana.json").stat().st_mode & 0o777), "0o600")



class Programarlo(unittest.IsolatedAsyncioTestCase):
    """«Dame un resumen cada mañana a las 7 con el clima»: el temporizador y el ajuste del clima (de fábrica, nada)."""

    async def test_programar_y_quitar(self):
        import brazo as brazo_mod
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-resumen-"))

        async def orden(*argv, **_):
            return 0, ""
        b = brazo_mod.BrazoSesion()
        with mock.patch.object(brazo_mod, "_orden", orden), mock.patch.object(b, "RECORDATORIOS", d / "user"), \
                mock.patch.dict("os.environ", {"MARKAI_DATOS": str(d)}):
            r = await b.hacer("sistema.resumen", {"hora": "07:00", "que": "con el clima"})
            self.assertTrue(r["ok"])
            self.assertIn("el clima", r["texto"])
            self.assertIn("OnCalendar=*-*-* 07:00:00", (d / "user" / "markai-resumen.timer").read_text())
            self.assertEqual(manana.ajustes()["clima"], True)
            r = await b.hacer("sistema.resumen", {"hora": "08:00"})
            self.assertNotIn("clima", r["texto"])
            self.assertEqual(manana.ajustes()["clima"], False, "sin decirlo, sin clima")
            r = await b.hacer("sistema.resumen", {"hora": "no"})
            self.assertFalse((d / "user" / "markai-resumen.timer").exists())


if __name__ == "__main__":
    unittest.main()
