# SPDX-License-Identifier: GPL-3.0-or-later
"""El verbo «cuentas.nivel» del brazo (JC 29/11): solo un administrador, a una cuenta estándar que existe, con el
código que su núcleo dejó antes de preguntar; el archivo de niveles se valida y se escribe de una vez (0644 de root).

Uso: python3 -m unittest prueba_cuentas -v   (desde v3/brazo; sin root, sin D-Bus)
"""
import json
import os
import pathlib
import stat
import tempfile
import unittest

import reglas
import sistema as sistema_mod
import verbos
from prueba_brazo import Base, SistemaFalso

ARCHIVO = verbos.CUENTAS_ARCHIVO


class SistemaConCuentas(SistemaFalso):
    def __init__(self):
        super().__init__()
        self.personas = {"ana": {"uid": 1000, "grupos": {"ana", "sudo", "markai-brazo"}},
                         "jose": {"uid": 1001, "grupos": {"jose"}},
                         "luis": {"uid": 1002, "grupos": {"luis", "sudo"}},
                         "www-data": {"uid": 33, "grupos": {"www-data"}}}
        self.escrito = []

    def grupos(self, uid):
        return next((set(c["grupos"]) for c in self.personas.values() if c["uid"] == uid), None)

    def cuenta(self, nombre):
        return self.personas.get(nombre)

    def escribir_cuentas(self, ruta, texto):
        self.escrito.append((ruta, texto))
        self.archivos[ruta] = texto
        return True


class Cuentas(Base):
    def setUp(self):
        super().setUp()
        self.sis = SistemaConCuentas()
        self.brazo = verbos.Brazo(self.sis, verbos.Auditoria(self.ruta_registro), reloj=lambda: self.reloj[0])

    def args(self, cuenta="jose", nivel="verificados", codigo="R457"):
        return {"cuenta": cuenta, "nivel": nivel, "codigo": codigo}

    def reto(self, llamador=None, **k):
        return self.brazo.hacer(llamador or self.yo(), "cuentas.reto", json.dumps(self.args(**k)))

    def permiso(self, llamador=None, **k):
        return self.brazo.permiso(llamador or self.yo(), "cuentas.nivel", json.dumps(self.args(**k)))

    def test_con_su_codigo_escribe(self):
        self.assertTrue(self.reto()["ok"])
        ficha, r = self.permiso()
        self.assertIsNotNone(ficha, r)
        r = self.hacer("cuentas.nivel", self.args(), ficha)
        self.assertTrue(r["ok"], r)
        self.assertEqual(json.loads(self.sis.archivos[ARCHIVO]), {"jose": "verificados"})
        # y de vuelta a «solo trabajo»: lo de fábrica no se apunta
        self.reto(nivel="trabajo", codigo="K321")
        ficha, _ = self.permiso(nivel="trabajo", codigo="K321")
        self.assertTrue(self.hacer("cuentas.nivel", self.args(nivel="trabajo", codigo="K321"), ficha)["ok"])
        self.assertEqual(json.loads(self.sis.archivos[ARCHIVO]), {})
        texto, lineas = self.registro()
        self.assertNotIn("R457", texto, "el código nunca va al registro")

    def test_sin_codigo_o_con_otro_no(self):
        ficha, r = self.permiso()
        self.assertIsNone(ficha)
        self.assertEqual(r["motivo"], "cuenta_codigo")
        self.reto()
        self.assertIsNone(self.permiso(codigo="R458")[0])
        self.assertIsNone(self.permiso(codigo="R459")[0])
        self.assertIsNone(self.permiso()[0], "dos códigos malos tiran el reto")
        # el código de un nivel no vale para otro, ni para otra cuenta
        self.reto(codigo="M222")
        self.assertIsNone(self.permiso(nivel="trabajo", codigo="M222")[0])
        self.assertIsNone(self.permiso(cuenta="luis", codigo="M222")[0])
        self.assertEqual(self.sis.escrito, [])

    def test_el_codigo_de_la_terminal_no_vale_para_cuentas(self):
        self.brazo.hacer(self.yo(), "terminal.reto", json.dumps({"orden": "cuentas jose verificados",
                                                                  "codigo": "R457"}))
        self.assertIsNone(self.permiso()[0])

    def test_quien_pide_tiene_que_ser_administrador(self):
        jose = self.yo(uid=1001)   # aunque llegara hasta aquí (polkit ya no le deja), una cuenta estándar no
        r = self.reto(llamador=jose, cuenta="jose")
        self.assertEqual(r["motivo"], "no_admin")
        ficha, r = self.permiso(llamador=jose, cuenta="jose")
        self.assertIsNone(ficha)
        self.assertEqual(r["motivo"], "no_admin")
        self.assertEqual(r["texto"], "Eso lo hace el administrador del equipo.")
        self.assertEqual(self.sis.escrito, [])

    def test_cuenta_destino_estandar_y_que_existe(self):
        for cuenta, motivo in (("luis", "cuenta_admin"), ("ana", "cuenta_admin"), ("pedro", "cuenta_no_existe"),
                               ("www-data", "cuenta_no_existe")):
            self.assertEqual(self.reto(cuenta=cuenta)["motivo"], motivo, cuenta)
            ficha, r = self.permiso(cuenta=cuenta)
            self.assertIsNone(ficha, cuenta)
            self.assertEqual(r["motivo"], motivo, cuenta)
        self.assertEqual(self.sis.escrito, [])

    def test_si_la_cuenta_pasa_a_administrador_entre_medias(self):
        self.reto()
        ficha, _ = self.permiso()
        self.sis.personas["jose"]["grupos"].add("sudo")
        r = self.hacer("cuentas.nivel", self.args(), ficha)
        self.assertFalse(r["ok"])
        self.assertEqual(self.sis.escrito, [])

    def test_argumentos_raros(self):
        for malo in ('{"cuenta": "jose", "nivel": "admin", "codigo": "R457"}',
                     '{"cuenta": "../etc/passwd", "nivel": "verificados", "codigo": "R457"}',
                     '{"cuenta": "Jose", "nivel": "verificados", "codigo": "R457"}',
                     '{"cuenta": "jose", "nivel": "verificados", "codigo": "1234"}',
                     '{"cuenta": "jose", "nivel": "verificados"}',
                     '{"cuenta": "jose", "nivel": "verificados", "codigo": "R457", "extra": 1}',
                     '["jose"]', '{no json'):
            with self.assertRaises(reglas.ArgumentosMalos, msg=malo):
                reglas.leer_args("cuentas.nivel", malo)
            ficha, r = self.brazo.permiso(self.yo(), "cuentas.nivel", malo)
            self.assertIsNone(ficha, malo)

    def test_el_archivo_que_habia_se_valida(self):
        self.sis.archivos[ARCHIVO] = json.dumps({"marta": "verificados", "pablo": "trabajo"})
        self.reto()
        ficha, _ = self.permiso()
        self.hacer("cuentas.nivel", self.args(), ficha)
        self.assertEqual(json.loads(self.sis.archivos[ARCHIVO]),
                         {"jose": "verificados", "marta": "verificados", "pablo": "trabajo"})
        for raro in ("{roto", json.dumps({"marta": "admin"}), json.dumps(["x"]), json.dumps({"../x": "trabajo"})):
            self.sis.archivos[ARCHIVO] = raro
            self.reto(codigo="T555")
            ficha, _ = self.permiso(codigo="T555")
            self.assertTrue(self.hacer("cuentas.nivel", self.args(codigo="T555"), ficha)["ok"])
            self.assertEqual(json.loads(self.sis.archivos[ARCHIVO]), {"jose": "verificados"}, raro)
        self.assertIsNone(reglas.niveles_cuentas({f"p{i}": "trabajo" for i in range(reglas.CUENTAS_MAX + 1)}))

    def test_sin_ficha_no_escribe(self):
        r = self.hacer("cuentas.nivel", self.args(), "ficha-inventada")
        self.assertFalse(r["ok"])
        self.assertEqual(self.sis.escrito, [])

    def test_pantalla_bloqueada_no(self):
        self.reto()
        ficha, r = self.permiso(llamador=self.yo(bloqueada=True))
        self.assertIsNone(ficha)


class EscribirDeUnaVez(unittest.TestCase):
    """sistema.Sistema.escribir_cuentas: uno nuevo al lado y se cambia; 0644; nunca sigue un enlace."""

    def test_atomico_y_0644(self):
        d = pathlib.Path(tempfile.mkdtemp())
        ruta = d / "niveles.json"
        ruta.write_text("{}")
        viejo = os.umask(0o077)   # como el brazo (UMask=0077)
        try:
            self.assertTrue(sistema_mod.Sistema.escribir_cuentas(None, str(ruta), '{"jose": "verificados"}\n'))
        finally:
            os.umask(viejo)
        self.assertEqual(json.loads(ruta.read_text()), {"jose": "verificados"})
        self.assertEqual(stat.S_IMODE(ruta.stat().st_mode), 0o644)
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["niveles.json"], "sin restos")

    def test_la_unidad_solo_abre_esa_carpeta_de_etc(self):
        raiz = pathlib.Path(__file__).resolve().parents[2]
        unidad = (raiz / "v3/brazo/instalar/markai-brazo.service").read_text()
        self.assertRegex(unidad, r"(?m)^ReadWritePaths=-/etc/markai/cuentas$")
        self.assertNotRegex(unidad, r"(?m)^ReadWritePaths=-?/etc/markai/?$")
        self.assertTrue(verbos.CUENTAS_ARCHIVO.startswith("/etc/markai/cuentas/"))
        import sys
        sys.path.insert(0, str(raiz / "v3/nucleo"))
        import cuenta
        self.assertEqual(str(cuenta.ARCHIVO), verbos.CUENTAS_ARCHIVO, "el núcleo lee lo que escribe el brazo")


if __name__ == "__main__":
    unittest.main()
