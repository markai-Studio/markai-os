# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de la secretaria (secretaria.py + lo que entiende rapido sin IA). Sin red ni IA."""
import asyncio
import datetime
import pathlib
import tempfile
import unittest
from unittest import mock

import herramientas
import rapido
import secretaria

AHORA = datetime.datetime(2026, 11, 7, 10, 0)  # sábado


class Plata(unittest.TestCase):
    def test_cifras(self):
        for dicho, valor in (("20 mil", 20000), ("$50.000", 50000), ("1,5 millones", 1500000), ("200 lucas", 200000),
                             ("35000", 35000), ("2 millones", 2000000), ("$ 12.500", 12500)):
            self.assertEqual(secretaria.plata(dicho), valor, dicho)

    def test_lo_dudoso_no_se_adivina(self):
        self.assertIsNone(secretaria.plata("20"))      # ¿20 pesos o 20 mil? Se pregunta
        self.assertIsNone(secretaria.plata("gasolina"))

    def test_formato(self):
        self.assertEqual(secretaria.pesos(1500000), "$1.500.000")


class Entiende(unittest.TestCase):
    def buscar(self, texto):
        with mock.patch.object(secretaria.Libreta, "pendientes", lambda self: [("pagar el colegio", None)]):
            return rapido.buscar(texto, AHORA)

    def test_gastos_e_ingresos(self):
        self.assertEqual(self.buscar("Gasté 20 mil en gasolina de la moto")[1:3], ("secretaria", "gasto"))
        r = self.buscar("anota que gasté $50.000 en el almuerzo")
        self.assertEqual((r[2], r[3]["que"]), ("gasto", "el almuerzo"))
        self.assertEqual(self.buscar("20 mil de gasolina")[2], "gasto")
        self.assertEqual(self.buscar("me pagaron 2 millones de la quincena")[2], "ingreso")
        self.assertEqual(self.buscar("¿cuánto llevo gastado este mes?")[2], "cuentas")
        self.assertEqual(self.buscar("¿cuánto tengo?")[2], "cuentas")

    def test_agenda(self):
        r = self.buscar("el 20 a las 10 médico")
        self.assertEqual(r[2], "cita")
        self.assertEqual(r[3], {"cuando": "2026-11-20 10:00", "que": "médico"})
        r = self.buscar("ponme una cita con el dentista el martes a las 3 de la tarde")
        self.assertEqual(r[3], {"cuando": "2026-11-10 15:00", "que": "dentista"})
        self.assertEqual(self.buscar("¿qué tengo mañana?")[3], {"cuando": "manana"})
        self.assertEqual(self.buscar("mi agenda de esta semana")[3], {"cuando": "esta semana"})

    def test_pendientes(self):
        r = self.buscar("tengo que pagar el colegio antes del 15")
        self.assertEqual(r[2:], ("pendiente", {"que": "pagar el colegio", "plazo": "2026-11-15"}))
        self.assertEqual(self.buscar("¿qué tengo pendiente?")[2], "pendientes")
        self.assertEqual(self.buscar("ya pagué el colegio")[2:], ("hecho", {"que": "el colegio"}))

    def test_listas_y_turnos(self):
        r = self.buscar("agrega huevos, leche y pan a la lista del mercado")
        self.assertEqual(r[2:], ("lista_agregar", {"lista": "mercado", "cosas": "huevos, leche y pan"}))
        self.assertEqual(self.buscar("¿qué hay en la lista del mercado?")[3], {"lista": "mercado"})
        self.assertEqual(self.buscar("quita la leche de la lista del mercado")[2], "lista_quitar")
        self.assertEqual(self.buscar("empecé turno")[2], "turno_entrar")
        self.assertEqual(self.buscar("terminé el turno")[2], "turno_salir")
        self.assertEqual(self.buscar("¿cuántas horas llevo este mes?")[3], {"cuando": "mes"})

    def test_no_se_confunde(self):
        self.assertNotEqual((self.buscar("recuérdame mañana a las 9 llamar a Ana") or [None, None])[1], "secretaria")
        self.assertNotEqual((self.buscar("pon el volumen en 50") or [None, None])[1], "secretaria")
        self.assertEqual(self.buscar("20 de gasolina")[3]["monto"], "20")   # se apunta como gasto… y se pregunta la cifra
        self.assertIsNone(self.buscar("2 de la tarde"))
        self.assertEqual(self.buscar("¿cuánto llevo este mes?")[2], "cuentas")


class Tecnico(unittest.TestCase):
    """El técnico del equipo: lo que entiende sin IA y sus frenos."""

    def test_entiende(self):
        casos = {"agrega la impresora": ("impresora", {"que": "agregar"}),
                 "imprime una página de prueba": ("impresora", {"que": "prueba"}),
                 "comparte la carpeta de descargas con el computador de al lado": ("compartir", {"carpeta": "Descargas"}),
                 "deja de compartir descargas": ("compartir", {"carpeta": "Descargas", "que": "dejar"}),
                 "¿qué equipos hay en mi red?": ("red_local", {}),
                 "conecta mis audífonos": ("bluetooth", {}),
                 "conecta el JBL por bluetooth": ("bluetooth", {"nombre": "jbl"}),
                 "prende el bluetooth": ("bluetooth", {"que": "encender"})}
        for texto, (accion, args) in casos.items():
            self.assertEqual(rapido.buscar(texto, AHORA), ("hacer", "equipo", accion, args), texto)
        self.assertEqual(rapido.buscar("instala el controlador de la impresora", AHORA)[2], "controladores")

    def test_frenos_de_compartir(self):
        import frenos
        casa = pathlib.Path.home()
        n, sale, cambia, _, _ = herramientas.TABLA[("equipo", "compartir")]
        decide = lambda args, pedido="comparte descargas", fuera=False: frenos.decidir(n, args, pedido, casa, fuera, sale, cambia)[0]
        self.assertEqual(decide({"carpeta": "~/Descargas"}), frenos.CON_VOZ)          # «¿lo hago?»
        self.assertEqual(decide({"carpeta": "~/Descargas", "que": "dejar"}), frenos.LIBRE)
        self.assertEqual(decide({"carpeta": "~"}), frenos.BLOQUEADO)                   # la casa entera, nunca
        self.assertEqual(decide({"carpeta": "~/.ssh"}), frenos.BLOQUEADO)
        self.assertEqual(decide({"carpeta": "/etc"}), frenos.BLOQUEADO)
        self.assertEqual(decide({"carpeta": "~/.local/share/markai"}), frenos.BLOQUEADO)  # las claves de las IAs
        self.assertEqual(decide({"carpeta": "~/.mozilla"}), frenos.BLOQUEADO)
        self.assertEqual(decide({"carpeta": "Documentos/banco"}), frenos.BLOQUEADO)       # solo las de primer nivel
        self.assertEqual(decide({"carpeta": "Público"}), frenos.CON_VOZ)
        self.assertEqual(decide({"carpeta": "~/Documentos"}, "lee mi correo", True), frenos.BLOQUEADO)


class Libreta(unittest.TestCase):
    def setUp(self):
        self.lib = secretaria.Libreta(pathlib.Path(tempfile.mkdtemp()) / "s.json")

    def test_cuentas_del_mes(self):
        self.lib.movimiento("ingreso", 2000000, "quincena", AHORA)
        texto = self.lib.movimiento("gasto", 20000, "gasolina moto", AHORA)
        self.assertIn("$20.000 en transporte", texto)
        self.assertNotIn("$-", texto)
        self.assertIn("te quedan $1.980.000", texto)
        self.lib.movimiento("gasto", 50000, "almuerzo", AHORA)
        r = self.lib.cuentas(AHORA)
        self.assertIn("salieron $70.000", r)
        self.assertIn("comida $50.000", r)
        self.assertEqual(self.lib.ruta.stat().st_mode & 0o777, 0o600)

    def test_pendientes_y_resumen(self):
        hoy = datetime.date.today()
        self.lib.pendiente("pagar el colegio", hoy + datetime.timedelta(1))
        self.lib.pendiente("renovar el pase")
        self.lib.cita(datetime.datetime.combine(hoy + datetime.timedelta(1), datetime.time(10)), "médico")
        r = secretaria.para_el_resumen(hoy, self.lib)
        self.assertIn("Mañana tienes: a las 10:00 a. m., médico.", r)
        self.assertIn("pagar el colegio (vence mañana)", r)
        self.assertIn("Listo", self.lib.hecho("ya pagué el colegio"))
        self.assertNotIn("colegio", secretaria.para_el_resumen(hoy, self.lib))
        self.assertIsNone(self.lib.hecho("algo que no existe"))

    def test_turnos(self):
        self.lib.turno("entrar", AHORA)
        self.assertIn("8 h 30 min", self.lib.turno("salir", AHORA + datetime.timedelta(hours=8, minutes=30)))
        self.assertIn("8 h 30 min", self.lib.horas("semana", AHORA + datetime.timedelta(hours=9)))


class Herramienta(unittest.TestCase):
    """La cita deja además su alarma (el brazo); una cifra dudosa se pregunta."""

    def test_cita_con_alarma_y_cifra_dudosa(self):
        lib = secretaria.Libreta(pathlib.Path(tempfile.mkdtemp()) / "s.json")
        llamadas = []

        class Brazo:
            async def hacer(self, verbo, args, ficha=None):
                llamadas.append((verbo, args))
                return {"ok": True}
        manana = datetime.datetime.now().replace(second=0, microsecond=0) + datetime.timedelta(days=1)
        r = asyncio.run(herramientas.de_la_secretaria("cita", {"cuando": f"{manana:%Y-%m-%d %H:%M}", "que": "médico"},
                                                      Brazo(), lib))
        self.assertIn("Apuntado: mañana", r.texto)
        self.assertEqual([v for v, _ in llamadas], ["sistema.recordatorio"] * len(llamadas))
        self.assertEqual(llamadas[-1][1]["que"], "médico")
        self.assertEqual(len(llamadas), 2)
        if "víspera" in r.texto:  # la víspera a las 7 de la noche (si aún no pasó); si no, una hora antes (lupa 30/11)
            self.assertTrue(llamadas[0][1]["que"].startswith("Mañana a las "))
            self.assertTrue(llamadas[0][1]["cuando"].endswith("19:00"))
        else:
            self.assertIn("una hora antes", r.texto)
            self.assertTrue(llamadas[0][1]["que"].startswith("En una hora"))
        r = asyncio.run(herramientas.de_la_secretaria("gasto", {"monto": "20", "que": "gasolina"}, Brazo(), lib))
        self.assertIn("¿20 mil pesos, 20 pesos o 20 euros?", r.texto)
        self.assertIn("NO ANOTADO", r.texto)
        self.assertEqual(lib.leer().get("cuentas"), None)


if __name__ == "__main__":
    unittest.main()
