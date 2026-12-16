# SPDX-License-Identifier: GPL-3.0-or-later
"""impresora.complemento_hp (JC 20/11): la HP LaserJet M1120 MFP no imprimía sin el complemento de HP. Se baja solo de
la web de HP, se comprueba su firma con las llaves de HP fijadas en el código y solo entonces corre su instalador.
Uso: python3 -m unittest prueba_complemento_hp   (desde v3/brazo)
"""
import hashlib
import unittest

import reglas
import verbos
from prueba_brazo import Base, SistemaFalso

ESTADO = "/var/lib/hp/hplip.state"
CONF = "/etc/hp/hplip.conf"
FIRMA_BUENA = ("[GNUPG:] NEWSIG\n[GNUPG:] GOODSIG AC69536A2CF3A243 HPLIP (HP Linux Imaging and Printing) <hplip@hp.com>\n"
               "[GNUPG:] VALIDSIG 1E3D9B4E44475F51EC0845AB5E4E4D24A34ECD57 2025-07-01 1751000000 0 4 0 1 10 00 "
               "82FFA7C6AA7411D934BDE173AC69536A2CF3A243\n")


def huellas(datos):
    """Las huellas v4 de las llaves (y subllaves) de un anillo binario."""
    i, salida = 0, []
    while i < len(datos):
        c = datos[i]
        if c & 0x40:
            etiqueta, largo = c & 0x3F, datos[i + 1]
            if largo < 192:
                cabeza = 2
            elif largo < 224:
                largo, cabeza = ((largo - 192) << 8) + datos[i + 2] + 192, 3
            else:
                largo, cabeza = int.from_bytes(datos[i + 2:i + 6], "big"), 6
        else:
            etiqueta, n = (c >> 2) & 0xF, {0: 1, 1: 2, 2: 4}[c & 3]
            largo, cabeza = int.from_bytes(datos[i + 1:i + 1 + n], "big"), 1 + n
        cuerpo = datos[i + cabeza:i + cabeza + largo]
        if etiqueta in (6, 14):
            salida.append(hashlib.sha1(b"\x99" + len(cuerpo).to_bytes(2, "big") + cuerpo).hexdigest().upper())
        i += cabeza + largo
    return salida


class SistemaHP(SistemaFalso):
    def __init__(self):
        super().__init__()
        self.archivos[CONF] = "[hplip]\nversion=3.25.2\nhome=/usr/share/hplip\n"
        self.escritos, self.borradas, self.firma, self.instala_bien = {}, [], FIRMA_BUENA, True
        self.entradas, self.webs_caidas, self.motivo_caida = [], (), "web"
        self.bajadas, self.borrados = [], []
        self.abiertos, self.abre_bien, self.version_dentro, self.codigo_instala = [], True, "3.25.2", 0

    def bajar(self, url, destino, tope, espera=600):
        self.bajadas.append((url, destino, tope))
        return self.motivo_caida if url.startswith(self.webs_caidas or ("\0",)) else None

    def borrar(self, ruta):
        self.borrados.append(ruta)

    def correr(self, argv, espera=30):
        self.ordenes.append(argv)
        if argv[0] == "curl":
            return None, ""   # la ISO no trae curl (Asus 22/11)
        if argv[0] == "gpgv":
            return (0 if "GOODSIG" in self.firma else 1), self.firma
        return None, ""

    def carpeta_nueva(self, nombre):
        return f"/var/lib/markai-v3-brazo/{nombre}"

    def borrar_carpeta(self, ruta):
        self.borradas.append(ruta)

    def escribir(self, ruta, datos):
        self.escritos[ruta] = datos
        return True

    def abrir_makeself(self, run, destino):
        self.abiertos.append((run, destino))
        if self.abre_bien:
            self.archivos[f"{destino}/version.txt"] = self.version_dentro
        return self.abre_bien

    def tarea(self, argv, al_linea, espera=3600, entrada=None, carpeta=None):
        self.tareas.append(argv)
        self.entradas.append((entrada, carpeta))
        if self.instala_bien:
            self.archivos[ESTADO] = "[plugin]\ninstalled = 1\neula = 1\nversion = 3.25.2\n"
        return self.codigo_instala


class Reglas(unittest.TestCase):
    def test_las_llaves_son_las_de_hp(self):
        anillo = reglas.desarmar(verbos.HP_LLAVES)
        principales = set(huellas(anillo))
        self.assertTrue(verbos.HP_HUELLAS <= principales, "las llaves fijadas tienen justo esas huellas")
        self.assertIn(b"HPLIP (HP Linux Imaging and Printing) <hplip@hp.com>", anillo)

    def test_version(self):
        self.assertEqual(reglas.version_hplip("[hplip]\nversion = 3.25.2\n"), "3.25.2")
        self.assertEqual(reglas.version_hplip("[hplip]\nversion=3.12.10a\n"), "3.12.10a")
        for malo in ("[hplip]\nversion=3.25.2/../../x\n", "[otro]\nversion=3.25.2\n", ""):
            self.assertIsNone(reglas.version_hplip(malo), malo)

    def test_firma(self):
        self.assertTrue(reglas.firma_buena(FIRMA_BUENA, verbos.HP_HUELLAS))
        otra = FIRMA_BUENA.replace("82FFA7C6AA7411D934BDE173AC69536A2CF3A243", "0" * 40) \
            .replace("1E3D9B4E44475F51EC0845AB5E4E4D24A34ECD57", "1" * 40)
        self.assertFalse(reglas.firma_buena(otra, verbos.HP_HUELLAS), "la firma de otra llave no vale")
        self.assertFalse(reglas.firma_buena(FIRMA_BUENA.replace("GOODSIG", "BADSIG"), verbos.HP_HUELLAS))
        self.assertFalse(reglas.firma_buena("", verbos.HP_HUELLAS))

    def test_puesto(self):
        self.assertTrue(reglas.complemento_hp_puesto("[plugin]\ninstalled=1\nversion=3.25.2\n", "3.25.2"))
        self.assertFalse(reglas.complemento_hp_puesto("[plugin]\ninstalled=1\nversion=3.23.12\n", "3.25.2"))
        self.assertFalse(reglas.complemento_hp_puesto("", "3.25.2"))

    def test_verbo_cerrado(self):
        necesita, cambia, _ = reglas.VERBOS["impresora.complemento_hp"]
        self.assertTrue(necesita and cambia, "con ficha (el «sí» de la persona) y de uno en uno")
        with self.assertRaises(reglas.ArgumentosMalos):
            reglas.leer_args("impresora.complemento_hp", '{"url": "https://otro.sitio/x.run"}')


class Instalar(Base):
    def setUp(self):
        super().setUp()
        self.sis = SistemaHP()
        self.brazo = verbos.Brazo(self.sis, verbos.Auditoria(self.ruta_registro), reloj=lambda: self.reloj[0])

    def instalar(self):
        return self.con_permiso("impresora.complemento_hp", {})

    def test_sin_ficha_no(self):
        r = self.hacer("impresora.complemento_hp", {}, "")
        self.assertFalse(r["ok"])
        self.assertEqual(self.sis.ordenes, [])

    def test_baja_comprueba_e_instala(self):
        r = self.instalar()
        self.assertTrue(r["ok"], r)
        self.assertEqual([o for o in self.sis.ordenes if o[0] in ("curl", "wget")], [], "sin curl: la ISO no lo trae")
        self.assertEqual([(u, d) for u, d, _ in self.sis.bajadas],
                         [("https://www.openprinting.org/download/printdriver/auxfiles/HP/plugins/hplip-3.25.2-plugin.run",
                           "/var/lib/markai-v3-brazo/hp/hplip-3.25.2-plugin.run"),
                          ("https://www.openprinting.org/download/printdriver/auxfiles/HP/plugins/hplip-3.25.2-plugin.run.asc",
                           "/var/lib/markai-v3-brazo/hp/hplip-3.25.2-plugin.run.asc")])
        self.assertTrue(all(t == verbos.HP_TOPE for _, _, t in self.sis.bajadas), "con tope de tamaño")
        gpgv = next(o for o in self.sis.ordenes if o[0] == "gpgv")
        self.assertIn("--keyring", gpgv)
        self.assertEqual(self.sis.escritos["/var/lib/markai-v3-brazo/hp/hp.gpg"], reglas.desarmar(verbos.HP_LLAVES))
        # Asus 23/11: ni el guion de HP (makeself) ni su plugin_install.py (pide base.pkit, que Ubuntu quitó): se abre
        # el archivo firmado y root corre solo installPlugin.py, con -I
        self.assertEqual(self.sis.abiertos, [("/var/lib/markai-v3-brazo/hp/hplip-3.25.2-plugin.run",
                                              "/var/lib/markai-v3-brazo/hp/plugin")])
        self.assertEqual(self.sis.tareas, [["/usr/bin/python3", "-I",
                                            "/var/lib/markai-v3-brazo/hp/plugin/installPlugin.py"]])
        self.assertEqual(self.sis.entradas, [(None, "/var/lib/markai-v3-brazo/hp/plugin")])
        self.assertEqual(self.sis.borradas, ["/var/lib/markai-v3-brazo/hp"], "lo bajado no se queda")

    def test_si_una_web_cierra_la_puerta_usa_la_otra(self):
        """Asus 20/11: la web de HP contestó 403 a curl y Markai dijo «¿hay internet?»."""
        self.sis.webs_caidas = ("https://www.openprinting.org/",)
        r = self.instalar()
        self.assertTrue(r["ok"], r)
        bajadas = [u for u, _, _ in self.sis.bajadas]
        self.assertEqual(bajadas[-2:], ["https://developers.hp.com/sites/default/files/hplip-3.25.2-plugin.run",
                                     "https://developers.hp.com/sites/default/files/hplip-3.25.2-plugin.run.asc"])

    def test_sin_ninguna_web_dice_internet(self):
        self.sis.webs_caidas, self.sis.motivo_caida = ("https://",), "red"
        r = self.instalar()
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "sin_red")
        self.assertIn("internet", r["texto"])
        self.assertEqual(self.sis.tareas, [])

    def test_webs_que_cierran_la_puerta_no_es_falta_de_internet(self):
        """Asus 22/11: con internet, Markai preguntó «¿Hay internet?». Si las webs contestan pero no dejan, se dice eso."""
        self.sis.webs_caidas = ("https://",)
        r = self.instalar()
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "no_disponible")
        self.assertNotIn("internet", r["texto"].lower())
        self.assertEqual(self.sis.tareas, [])
        self.assertIn("/var/lib/markai-v3-brazo/hp/hplip-3.25.2-plugin.run", self.sis.borrados, "lo bajado a medias fuera")

    def test_sin_firma_de_hp_no_se_ejecuta_nada(self):
        self.sis.firma = "[GNUPG:] BADSIG AC69536A2CF3A243 HPLIP\n"
        r = self.instalar()
        self.assertFalse(r["ok"])
        self.assertIn("firma de HP", r["texto"])
        self.assertEqual(self.sis.tareas, [], "nada sin verificar corre como root")
        self.assertEqual(self.sis.borradas, ["/var/lib/markai-v3-brazo/hp"])

    def test_firma_buena_de_otra_llave_tampoco(self):
        self.sis.firma = FIRMA_BUENA.replace("82FFA7C6AA7411D934BDE173AC69536A2CF3A243", "A" * 40) \
            .replace("1E3D9B4E44475F51EC0845AB5E4E4D24A34ECD57", "B" * 40)
        self.assertFalse(self.instalar()["ok"])
        self.assertEqual(self.sis.tareas, [])

    def test_ya_puesto_no_baja_nada(self):
        self.sis.archivos[ESTADO] = "[plugin]\ninstalled=1\nversion=3.25.2\n"
        r = self.instalar()
        self.assertTrue(r["ok"])
        self.assertEqual(self.sis.bajadas, [])

    def test_sin_hplip(self):
        del self.sis.archivos[CONF]
        self.assertFalse(self.instalar()["ok"])
        self.assertEqual(self.sis.ordenes, [])

    def test_si_no_queda_puesto_lo_dice(self):
        """Asus 23/11: el fallo dice la causa una vez y con un motivo propio (el núcleo no lo vuelve a ofrecer)."""
        self.sis.instala_bien = False
        r = self.instalar()
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "fallo_hp")
        self.assertIn("no es tu impresora ni tu internet", r["texto"])
        self.assertEqual(self.sis.borradas, ["/var/lib/markai-v3-brazo/hp"])

    def test_si_no_se_abre_no_corre_nada(self):
        self.sis.abre_bien = False
        r = self.instalar()
        self.assertEqual((r["ok"], r["motivo"]), (False, "fallo_hp"))
        self.assertEqual(self.sis.tareas, [])

    def test_dentro_otra_version_no_se_instala(self):
        """La firma cubre el archivo, no su nombre: uno firmado de otra versión con este nombre no se pone."""
        self.sis.version_dentro = "3.20.5\n"
        r = self.instalar()
        self.assertEqual((r["ok"], r["motivo"]), (False, "fallo_hp"))
        self.assertEqual(self.sis.tareas, [])

    def test_puesto_aunque_falle_la_linea_del_escaner(self):
        """installPlugin.py apunta la versión en hplip.state tras copiar; si luego falla dll.conf (escáner), imprime."""
        self.sis.codigo_instala = 1
        self.assertTrue(self.instalar()["ok"])


class Makeself(unittest.TestCase):
    """Asus 23/11: el .run de HP se abre sin ejecutar su guion (reglas.makeself + sistema.abrir_makeself)."""
    @staticmethod
    def hacer(piezas, tamano=None):
        import io
        import tarfile
        crudo = io.BytesIO()
        with tarfile.open(fileobj=crudo, mode="w:gz") as tar:
            for nombre, datos in piezas:
                info = tarfile.TarInfo(nombre)
                info.size, info.uid, info.mode = len(datos), 1000, 0o4755
                tar.addfile(info, io.BytesIO(datos))
        carga = crudo.getvalue()
        cabeza = ['#!/bin/sh', '# This script was generated using Makeself 2.4.0',
                  f'filesizes="{len(carga) if tamano is None else tamano}"',
                  'MS_Check()', '{', '    offset=`head -n NN "$1" | wc -c | tr -d " "`', '}',
                  'offset=`head -n NN "$0" | wc -c | tr -d " "`', 'exit 0']
        texto = "\n".join(cabeza).replace("NN", str(len(cabeza))) + "\n"
        return texto.encode() + carga

    def test_cabecera(self):
        run = self.hacer([("./version.txt", b"3.25.2")])
        inicio, tam = reglas.makeself(run[:65536], len(run))
        self.assertEqual(run[inicio:inicio + 2], b"\x1f\x8b")
        self.assertEqual(inicio + tam, len(run))
        self.assertIsNone(reglas.makeself(run[:65536], len(run) - 1), "no cabe: cortado")
        self.assertIsNone(reglas.makeself(b"#!/bin/bash\n" + run[10:], len(run)))
        self.assertIsNone(reglas.makeself(run.replace(b'filesizes="', b'filesizes="1 '), len(run)), "un solo trozo")

    def test_abre_sin_duenos_ni_setuid(self):
        import os
        import pathlib
        import tempfile
        import sistema
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-mk-"))
        run = d / "x.run"
        run.write_bytes(self.hacer([("./version.txt", b"3.25.2"), ("./installPlugin.py", b"print(1)")]))
        self.assertTrue(sistema.abrir_makeself(str(run), str(d / "plugin")))
        self.assertEqual((d / "plugin" / "version.txt").read_text(), "3.25.2")
        self.assertFalse(os.stat(d / "plugin" / "installPlugin.py").st_mode & 0o6000, "sin setuid")
        self.assertFalse(sistema.abrir_makeself(str(run), str(d / "plugin")), "nunca dentro de algo que ya estaba")

    def test_rutas_fuera_y_tope(self):
        import pathlib
        import tempfile
        import sistema
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-mk-"))
        run = d / "x.run"
        run.write_bytes(self.hacer([("../fuera.txt", b"no")]))
        self.assertFalse(sistema.abrir_makeself(str(run), str(d / "plugin")))
        self.assertFalse((d / "fuera.txt").exists())
        run.write_bytes(self.hacer([("./a", b"x" * 5000)]))
        self.assertFalse(sistema.abrir_makeself(str(run), str(d / "otra"), tope=1000), "demasiado grande abierto")


class SistemaDeVerdad(unittest.TestCase):
    """Las piezas nuevas de sistema.py, sin systemd (MARKAI_BRAZO_SIN_UNIDAD=1)."""
    def test_tarea_con_respuesta_y_carpeta(self):
        import os
        import pathlib
        import tempfile
        from unittest import mock
        import sistema
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-hp-")).resolve()
        lineas = []
        with mock.patch.dict(os.environ, {"MARKAI_BRAZO_SIN_UNIDAD": "1"}):
            codigo = sistema.Sistema().tarea(["sh", "-c", "read r; pwd; echo r=$r"], lineas.append, 30,
                                             entrada="y\n", carpeta=str(d))
        self.assertEqual(codigo, 0)
        self.assertEqual([pathlib.Path(lineas[0]).resolve(), lineas[1]], [d, "r=y"])
        with mock.patch.object(sistema, "ESTADO", d):
            s = sistema.Sistema()
            carpeta = s.carpeta_nueva("hp")
            self.assertEqual(oct(os.stat(carpeta).st_mode & 0o777), "0o700")
            self.assertTrue(s.escribir(f"{carpeta}/hp.gpg", b"x"))
            self.assertFalse(s.escribir(f"{carpeta}/hp.gpg", b"y"), "nunca pisa lo que ya hay")
            self.assertIsNone(s.carpeta_nueva("../x"))
            s.borrar_carpeta("/etc")   # fuera de su estado: no se toca
            s.borrar_carpeta(carpeta)
            self.assertFalse(os.path.exists(carpeta))


class Bajar(unittest.TestCase):
    """sistema.bajar_https: lo que hacía curl (solo https, también al redirigir; tope; certificados), con Python."""
    def setUp(self):
        import pathlib
        import tempfile
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-bajar-")).resolve()
        self.destino = str(self.d / "x.run")

    def abrir(self, cuerpo=b"hola", largo=None, final="https://web/x.run", error=None):
        import io
        import sistema  # noqa: F401

        class Resp(io.BytesIO):
            headers = {"Content-Length": str(largo if largo is not None else len(cuerpo))}

            def geturl(self):
                return final

        def abrir(pedido, timeout=None):
            self.pedido = pedido
            if error:
                raise error
            return Resp(cuerpo)
        return abrir

    def test_baja(self):
        import sistema
        self.assertIsNone(sistema.bajar_https("https://web/x.run", self.destino, 100, abrir=self.abrir()))
        self.assertEqual(open(self.destino, "rb").read(), b"hola")
        self.assertIn("Mozilla", self.pedido.get_header("User-agent"))   # de serie, como un navegador

    def test_actualizaciones_sin_mozilla(self):
        """07/12: a un «Mozilla» SourceForge le da su página HTML en vez del archivo; las actualizaciones no lo dicen."""
        import canal
        import sistema
        self.assertIsNone(sistema.bajar_https("https://web/x.run", self.destino, 100, abrir=self.abrir(),
                                              agente=canal.AGENTE))
        self.assertNotIn("Mozilla", self.pedido.get_header("User-agent"))
        self.assertTrue(self.pedido.get_header("User-agent").startswith("MarkaiOS/"))
        self.assertNotIn("curl", self.pedido.get_header("User-agent").lower())

    def test_solo_https(self):
        import sistema
        self.assertEqual(sistema.bajar_https("http://web/x.run", self.destino, 100, abrir=self.abrir()), "web")
        self.assertEqual(sistema.bajar_https("https://web/x.run", self.destino, 100,
                                             abrir=self.abrir(final="http://otra/x.run")), "web")
        import os
        self.assertFalse(os.path.exists(self.destino), "no queda nada a medias")

    def test_redireccion_a_http_no(self):
        import email.message
        import urllib.error
        import urllib.request
        import sistema
        h = sistema._SoloHttps()
        pedido = urllib.request.Request("https://web/x.run")
        with self.assertRaises(urllib.error.HTTPError):
            h.redirect_request(pedido, None, 302, "Found", email.message.Message(), "http://web/x.run")
        self.assertIsNotNone(h.redirect_request(pedido, None, 302, "Found", email.message.Message(),
                                                "https://espejo/x.run"))

    def test_tope(self):
        import sistema
        self.assertEqual(sistema.bajar_https("https://web/x.run", self.destino, 3, abrir=self.abrir()), "tope")
        self.assertEqual(sistema.bajar_https("https://web/x.run", self.destino, 3, abrir=self.abrir(largo=0)), "tope",
                         "aunque la web mienta en el tamaño")

    def test_red_y_web(self):
        import socket
        import urllib.error
        import sistema
        caida = urllib.error.URLError(socket.gaierror(-3, "Temporary failure in name resolution"))
        self.assertEqual(sistema.bajar_https("https://web/x.run", self.destino, 100, abrir=self.abrir(error=caida)), "red")
        self.assertEqual(sistema.bajar_https("https://web/x.run", self.destino, 100,
                                             abrir=self.abrir(error=TimeoutError())), "red")
        prohibido = urllib.error.HTTPError("https://web/x.run", 403, "Forbidden", {}, None)
        self.assertEqual(sistema.bajar_https("https://web/x.run", self.destino, 100,
                                             abrir=self.abrir(error=prohibido)), "web")

    def test_nunca_pisa(self):
        import sistema
        open(self.destino, "wb").write(b"otro")
        self.assertEqual(sistema.bajar_https("https://web/x.run", self.destino, 100, abrir=self.abrir()), "disco")
        self.assertEqual(open(self.destino, "rb").read(), b"otro")


if __name__ == "__main__":
    unittest.main()
