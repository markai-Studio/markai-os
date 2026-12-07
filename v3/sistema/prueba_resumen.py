# SPDX-License-Identifier: GPL-3.0-or-later
"""resumen · el de cada mañana, sin red ni correo (python3 v3/sistema/prueba_resumen.py)."""
import datetime
import importlib.machinery
import os
import importlib.util
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("MARKAI_DATOS", tempfile.mkdtemp(prefix="markai-datos-"))   # nunca los datos de verdad
os.environ.setdefault("XDG_DATA_HOME", tempfile.mkdtemp(prefix="markai-compartido-"))
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "nucleo"))
_c = importlib.machinery.SourceFileLoader("resumen", str(pathlib.Path(__file__).with_name("resumen")))
resumen = importlib.util.module_from_spec(importlib.util.spec_from_loader("resumen", _c))
_c.exec_module(resumen)


class Resumen(unittest.TestCase):
    def test_recordatorios_de_hoy_y_nada_mas(self):
        carpeta = pathlib.Path(tempfile.mkdtemp())
        for nombre, cuando, que in (("1", "2026-11-07 10:30", "médico"), ("2", "2026-11-08 09:00", "otro día"),
                                    ("3", "2026-11-07 17:00", "llamar a Ana al 100%%")):
            (carpeta / f"markai-recordatorio-{nombre}.timer").write_text(
                f"[Unit]\nDescription=Markai · recordatorio: {que}\n\n[Timer]\nOnCalendar={cuando}:00\n")
        texto = resumen.parte_recordatorios(datetime.date(2026, 11, 7), carpeta)
        self.assertEqual(texto, "Hoy te recuerdo: a las 10:30 a. m., médico; a las 5:00 p. m., llamar a Ana al 100%.")

    def test_sin_nada(self):
        # sin la libreta de otra prueba (una vacía y propia): el resumen de la mañana lee listas y gastos
        with mock.patch.object(resumen, "parte_correo", lambda: ""), \
                mock.patch.object(resumen, "RECORDATORIOS", pathlib.Path(tempfile.mkdtemp())), \
                mock.patch.object(resumen.manana.secretaria, "RUTA",
                                  pathlib.Path(tempfile.mkdtemp()) / "libreta.json"):
            self.assertEqual(resumen.componer(datetime.datetime(2026, 11, 7, 8, 0), problemas=[], clima=""),
                             "Buenos días. No tienes nada pendiente para hoy.")

    def test_espera_a_que_se_desbloquee(self):
        estados, dormido = iter([True, True, False]), []
        self.assertTrue(resumen.esperar_desbloqueo(lambda: next(estados), dormido.append, tope=600, paso=60))
        self.assertEqual(dormido, [60, 60], "con la pantalla bloqueada no dice su agenda: espera")
        self.assertFalse(resumen.esperar_desbloqueo(lambda: True, dormido.append, tope=120, paso=60),
                         "bloqueada todo el rato: ese día no hay resumen")



_a = importlib.machinery.SourceFileLoader("actualizaciones", str(pathlib.Path(__file__).with_name("actualizaciones")))
actualizaciones = importlib.util.module_from_spec(importlib.util.spec_from_loader("actualizaciones", _a))
_a.exec_module(actualizaciones)


class AvisoDeActualizaciones(unittest.TestCase):
    """Auditoría 22/11: sin Discover ni update-notifier, nada avisaba de las actualizaciones. Una tarjeta por semana."""

    SIMULACION = ("NOTE: This is only a simulation!\nInst firefox [140.0] (141.0 mozilla:mozilla [amd64])\n"
                  "Inst libssl3t64 [3.5.0-1] (3.5.0-2 Ubuntu:26.04/resolute-updates [amd64])\n"
                  "Conf firefox (141.0 mozilla:mozilla [amd64])\nInst firefox [140.0] (141.0 mozilla [amd64])\n")

    def test_cuenta_lo_que_cambiaria(self):
        ordenes = []

        def correr(orden, **k):
            ordenes.append(orden)
            return mock.Mock(returncode=0, stdout=self.SIMULACION)
        self.assertEqual(actualizaciones.pendientes(correr), 2)
        self.assertEqual(ordenes[0][:2], ["apt-get", "-s"], "solo simula: sin permisos y sin bajar nada")
        self.assertIn("--with-new-pkgs", ordenes[0], "lo mismo que haría «actualiza el sistema»")
        self.assertIsNone(actualizaciones.pendientes(lambda o, **k: mock.Mock(returncode=100, stdout="")))

    def test_el_texto(self):
        self.assertIn("2 actualizaciones", actualizaciones.texto(2, False))
        self.assertIn("«actualiza el sistema»", actualizaciones.texto(1, False))
        self.assertIn("reinicia", actualizaciones.texto(3, True).lower())
        self.assertIn("reinicia", actualizaciones.texto(0, True).lower())
        self.assertEqual(actualizaciones.texto(0, False), "", "nada que decir: ninguna tarjeta")

    def test_una_vez_por_semana(self):
        estado = pathlib.Path(tempfile.mkdtemp()) / "markai" / "actualizaciones.json"
        self.assertTrue(actualizaciones.toca(1_000_000, estado))
        actualizaciones.apuntar(1_000_000, estado)
        self.assertFalse(actualizaciones.toca(1_000_000 + 3 * 86400, estado))
        self.assertTrue(actualizaciones.toca(1_000_000 + 7 * 86400, estado))

    def test_el_temporizador(self):
        aqui = pathlib.Path(__file__).parent
        timer = (aqui / "markai-actualizaciones.timer").read_text()
        self.assertIn("Persistent=true", timer, "si estaba apagado, al entrar")
        self.assertRegex(timer, r"OnCalendar=Mon ")
        servicio = (aqui / "markai-actualizaciones.service").read_text()
        self.assertIn("ExecStart=/usr/bin/python3 /usr/lib/markai/v3/sistema/actualizaciones", servicio)
        self.assertIn("ConditionKernelCommandLine=!boot=live", servicio)


if __name__ == "__main__":
    unittest.main()
