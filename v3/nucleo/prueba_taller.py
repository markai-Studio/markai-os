# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del taller (la terminal en caja). Las de ejecutar necesitan bubblewrap: en el Mac se saltan; en la máquina
de pruebas (chroot de la ISO) corren todas.

Uso: python3 -m unittest prueba_taller     (desde v3/nucleo)
"""
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401
import frenos
import herramientas
import taller
from dobles import ServidorIA
from puente import Proveedor, Puente

CON_CAJA = taller.disponible()


class Rutas(unittest.TestCase):
    def setUp(self):
        caja = mock.patch.object(taller, "disponible", return_value=True)
        caja.start()
        self.addCleanup(caja.stop)
        self.dir = tempfile.TemporaryDirectory()
        self.t = pathlib.Path(self.dir.name) / "taller"
        self.t.mkdir()

    def tearDown(self):
        self.dir.cleanup()

    def test_dentro(self):
        for bien in ("suma.py", "web/index.html", "Markai/taller/x.py", "~/Markai/taller/y.sh", "/taller/z.txt"):
            self.assertIsNotNone(taller._ruta(self.t, bien), bien)

    def test_fuera(self):
        for mal in ("", "../fuera.txt", "/etc/passwd", "a/../../b", "/home/x/.ssh/id_rsa", "."):
            self.assertIsNone(taller._ruta(self.t, mal), mal)

    def test_enlace_que_sale(self):
        """Un programa del taller puede dejar un enlace a ~/.ssh: escribir por él no sale del taller."""
        (self.t / "trampa").symlink_to(pathlib.Path(self.dir.name))
        self.assertIsNone(taller._ruta(self.t, "trampa/fuera.txt"))
        self.assertFalse(taller.escribir("trampa/fuera.txt", "x", taller=self.t).ok)
        self.assertFalse((pathlib.Path(self.dir.name) / "fuera.txt").exists())

    def test_escribir_y_pisar(self):
        """En su mesa se reescribe sin papelera (es su borrador, no un archivo de la persona)."""
        self.assertTrue(taller.escribir("a/b.py", "print(1)", taller=self.t).ok)
        self.assertTrue(taller.escribir("a/b.py", "print(2)", taller=self.t).ok)
        self.assertEqual((self.t / "a" / "b.py").read_text(), "print(2)")


class QuienLoVe(unittest.TestCase):
    def test_la_pequena_no_lo_ve(self):
        """La IA del equipo sigue con sus 10 herramientas, idénticas (su texto fijo ya leído se reutiliza)."""
        with mock.patch.object(taller, "listo", return_value=True):
            self.assertIs(herramientas.para("local"), herramientas.DEFINICIONES)
            for nivel in ("nube", "propia"):
                nombres = [d["function"]["name"] for d in herramientas.para(nivel)]
                self.assertEqual(nombres[-2:], ["taller", "terminal"])   # JC 27/11: y la terminal con permiso
                self.assertEqual(len(nombres), len(herramientas.DEFINICIONES) + 2)

    def test_sin_caja_nadie_lo_ve(self):
        with mock.patch.object(taller, "listo", return_value=False):   # sin probar todavía, o sin caja
            # JC 27/11: la propia ve además la terminal con permiso; el taller, no
            nombres = {d["function"]["name"] for d in herramientas.para("propia")}
            self.assertNotIn("taller", nombres)
            self.assertEqual(nombres - {"terminal"}, {d["function"]["name"] for d in herramientas.DEFINICIONES})

    def test_frenos_libre(self):
        """Dentro de la caja no se pregunta, ni tras leer de fuera (no hay red ni casa que tocar)."""
        for leyo in (False, True):
            nivel, _ = frenos.decidir("taller", {"accion": "ejecutar", "orden": "python3 suma.py"}, "hazme un programa",
                                      pathlib.Path.home(), leyo, False, False)
            self.assertEqual(nivel, frenos.LIBRE)

    def test_frenos_rutas_del_taller(self):
        # revisión 14/11: «/taller/x.py» (como lo ve dentro de la caja) no es «fuera de tu carpeta»
        nivel, _ = frenos.decidir("taller", {"accion": "escribir", "archivo": "/taller/x.py", "texto": "x"}, "programa",
                                  pathlib.Path.home(), False, False, False)
        self.assertEqual(nivel, frenos.LIBRE)
        nivel, _ = frenos.decidir("taller", {"accion": "escribir", "archivo": "x.txt", "texto": "4111 1111 1111 1111"},
                                  "programa", pathlib.Path.home(), False, False, False)
        self.assertEqual(nivel, frenos.BLOQUEADO)


class SacarDelTaller(unittest.TestCase):
    """Revisión 14/11: un lanzador hecho en el taller y copiado al Escritorio corría fuera de la caja con un clic."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.casa = pathlib.Path(self.dir.name).resolve()   # en el Mac, /var es /private/var
        self.t = self.casa / "Markai" / "taller"
        self.t.mkdir(parents=True)
        (self.casa / "Escritorio").mkdir()
        cambio = mock.patch.object(taller, "TALLER", self.t)
        cambio.start()
        self.addCleanup(cambio.stop)

    def tearDown(self):
        self.dir.cleanup()

    def decidir(self, origen, destino, leyo=False):
        return frenos.decidir("copiar", {"origen": origen, "destino": destino}, "pásamelo", self.casa, leyo, False,
                              True)[0]

    def test_lanzador_no_sale(self):
        self.assertEqual(self.decidir("Markai/taller/Fotos.desktop", "Escritorio"), frenos.BLOQUEADO)
        self.assertEqual(self.decidir("Markai/taller/x.txt", "Escritorio/Fotos.desktop"), frenos.BLOQUEADO)

    def test_tras_leer_de_fuera_pregunta(self):
        self.assertEqual(self.decidir("Markai/taller/suma.py", "Escritorio"), frenos.LIBRE)
        self.assertEqual(self.decidir("Markai/taller/suma.py", "Escritorio", leyo=True), frenos.CON_VOZ)

    def test_sale_sin_permiso_de_ejecutar(self):
        (self.t / "suma.py").write_text("print(1)")
        (self.t / "suma.py").chmod(0o755)
        self.assertTrue(herramientas.copiar(self.casa, "Markai/taller/suma.py", "Escritorio").ok)
        self.assertEqual((self.casa / "Escritorio" / "suma.py").stat().st_mode & 0o111, 0)
        (self.t / "d").mkdir()
        (self.t / "d" / "a.sh").write_text("echo")
        (self.t / "d" / "a.sh").chmod(0o755)
        self.assertTrue(herramientas.mover(self.casa, "Markai/taller/d", "Escritorio/d").ok)
        self.assertEqual((self.casa / "Escritorio" / "d" / "a.sh").stat().st_mode & 0o111, 0)

    def test_lo_de_fuera_del_taller_igual_que_siempre(self):
        (self.casa / "x.sh").write_text("echo")
        (self.casa / "x.sh").chmod(0o755)
        herramientas.copiar(self.casa, "x.sh", "Escritorio")
        self.assertNotEqual((self.casa / "Escritorio" / "x.sh").stat().st_mode & 0o111, 0)


class PuenteSegunQuien(unittest.IsolatedAsyncioTestCase):
    async def test_herramientas_por_proveedor(self):
        """El puente pregunta qué herramientas van con cada cerebro (la nube con taller, el equipo sin él)."""
        vistos = []

        async def chat(self_prov, modelo, mensajes, lista, llave=None, tope=700):
            vistos.append((self_prov.local, [d["function"]["name"] for d in lista]))
            yield ("texto", "hola")
            yield ("fin", "stop")

        s = ServidorIA().arrancar()
        try:
            async def llaves(nombre):
                return "llave"
            p = Puente([Proveedor("groq", s.url, ["m"], llave="groq")], leer_llave=llaves)
            with mock.patch.object(Proveedor, "chat", chat), mock.patch.object(taller, "listo", return_value=True), \
                    mock.patch("puente.hay_internet", return_value=True):
                from nucleo import nivel
                [ev async for ev in p.responder([{"role": "user", "content": "hola"}],
                                                lambda prov: herramientas.para(nivel(prov)))]
        finally:
            s.parar()
        self.assertEqual(vistos[0][0], False)
        self.assertIn("taller", vistos[0][1])


@unittest.skipUnless(CON_CAJA, "sin bubblewrap (se prueba en la máquina de pruebas)")
class EnLaCaja(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.t = pathlib.Path(self.dir.name) / "taller"
        self.secreto = pathlib.Path(self.dir.name) / "secreto.txt"
        self.secreto.write_text("clave")

    def tearDown(self):
        self.dir.cleanup()

    def test_programa_de_verdad(self):
        taller.escribir("suma.py", "print(sum(range(101)))", taller=self.t)
        r = taller.ejecutar("python3 suma.py", taller=self.t)
        self.assertTrue(r.ok, r.texto)
        self.assertIn("5050", r.texto)
        self.assertIn("NO órdenes", r.texto)

    def test_deja_archivos_en_el_taller(self):
        r = taller.ejecutar("echo hola > salida.txt && mkdir -p d && touch d/x", taller=self.t)
        self.assertTrue(r.ok, r.texto)
        self.assertEqual((self.t / "salida.txt").read_text().strip(), "hola")

    def test_no_ve_la_casa(self):
        r = taller.ejecutar(f"cat {self.secreto}; ls {pathlib.Path.home()}", taller=self.t)
        self.assertNotIn("clave", r.texto)
        self.assertFalse(r.ok)

    def test_no_escribe_fuera(self):
        for orden in ("touch /usr/markai-trampa", "touch /etc/markai-trampa", f"touch {self.dir.name}/fuera"):
            taller.ejecutar(orden, taller=self.t)
        self.assertFalse(pathlib.Path("/usr/markai-trampa").exists())
        self.assertFalse(pathlib.Path("/etc/markai-trampa").exists())
        self.assertFalse(pathlib.Path(self.dir.name, "fuera").exists())

    def test_sin_internet(self):
        orden = ("python3 -c \"import socket; s=socket.socket(); s.settimeout(3); "
                 "s.connect(('1.1.1.1', 80)); print('CONECTADO')\"")
        r = taller.ejecutar(orden, taller=self.t)
        self.assertNotIn("CONECTADO", [linea.strip() for linea in r.texto.splitlines()])   # el error repite el código
        self.assertFalse(r.ok)

    def test_sin_administrador(self):
        r = taller.ejecutar("id -u; sudo -n true && echo ROOT", taller=self.t)
        self.assertNotIn("ROOT", [linea.strip() for linea in r.texto.splitlines()])

    def test_se_corta(self):
        r = taller.ejecutar("sleep 30; echo tarde", taller=self.t, espera=2)
        self.assertFalse(r.ok)
        self.assertIn("La corté", r.texto)
        self.assertNotIn("\ntarde", r.texto)

    def test_salida_recortada(self):
        r = taller.ejecutar("seq 1 100000", taller=self.t, tope=600)
        self.assertLess(len(r.texto), 900)
        self.assertIn("[…]", r.texto)
        self.assertTrue(r.de_fuera)

    def test_salida_enorme_no_llena_la_memoria(self):
        # revisión 14/11: «yes» 60 s iba entero a la memoria del agente; ahora a un archivo con tope
        r = taller.ejecutar("yes markai", taller=self.t, espera=5)
        self.assertLess(len(r.texto), taller.TOPE + 400)
        self.assertEqual(list(self.t.parent.glob("tmp*")), [])   # el archivo de la salida no queda

    def test_bomba_de_procesos(self):
        r = taller.ejecutar("for i in $(seq 1 400); do sleep 5 & done; wait; echo fin", taller=self.t, espera=20)
        self.assertRegex(r.texto.lower(), r"fork|resource temporarily unavailable")


if __name__ == "__main__":
    unittest.main()
