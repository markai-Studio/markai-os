# SPDX-License-Identifier: GPL-3.0-or-later
"""Asus 23/11: el complemento de HP falló («Unable to load pkit») y Markai daba vueltas: «no se puede» → «¿por qué?» →
«te falta el complemento» → «¿lo instalo?» → otra vez lo mismo. Si falla, se dice la causa una vez y en un rato no se
vuelve a ofrecer. Y las impresoras en general: nombres de cola y direcciones validados y el controlador de su modelo.
Uso: python3 -m unittest prueba_jc2311   (desde v3/nucleo)
"""
import pathlib
import shutil
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401
import impresion
from prueba_fase1 import Cups
from prueba_jc2011 import CONF, MODELOS, URI
from prueba_nucleo import Base

CAUSA = "El instalador de HP no terminó en este equipo (no es tu impresora ni tu internet). Lo he dejado como estaba."


class ComplementoQueFalla(Base):
    def _preparar(self, motivo="fallo_hp"):
        t = self.nucleo.trabajo
        (t / "Documentos").mkdir(exist_ok=True)
        (t / "Documentos" / "carta.txt").write_text("hola")
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-hp-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "models.dat").write_text(MODELOS)
        (d / "hplip.state").write_text("")
        (d / "hplip.conf").write_text(CONF)
        hacer = self.brazo.hacer

        async def hacer_con_hp(verbo, args, ficha=None):
            if verbo == "equipo.complemento_hp":   # root falla: hplip.state sigue sin el complemento
                self.brazo.llamadas.append((verbo, args, ficha))
                return {"ok": False, "motivo": motivo, "texto": CAUSA}
            return await hacer(verbo, args, ficha)
        self.cups = Cups(defecto="HP_LaserJet_M1120n_MFP", colas={"HP_LaserJet_M1120n_MFP": URI})
        return [self.cups, mock.patch.multiple(impresion, MODELOS_HP=str(d / "models.dat"),
                                               ESTADO_HP=str(d / "hplip.state"), CONF_HP=str(d / "hplip.conf"),
                                               ESPERA_TRABAJO=0),
                mock.patch.object(self.brazo, "hacer", hacer_con_hp)]

    async def _falla_una_vez(self):
        clase, _ = await self.nucleo._accion("archivos", "imprimir", {"archivo": "Documentos/carta.txt"},
                                             "imprime la carta", None)
        self.assertEqual(clase, "pregunta")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.pedir("sí")
        return await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("fallo", "aviso", "hecho"))

    async def test_falla_dice_la_causa_y_no_lo_reofrece(self):
        a, b, c = self._preparar()
        with a, b, c:
            m = await self._falla_una_vez()
            self.assertIn("no es tu impresora ni tu internet", m["texto"])
            self.assertIn("No lo vuelvo a intentar", m["texto"])
            self.assertEqual(self.nucleo.hp_fallo[1], "fallo_hp")
            # «imprime la carta» otra vez: ya no pregunta «¿lo instalo?»; dice por qué y para
            clase, texto = await self.nucleo._accion("archivos", "imprimir", {"archivo": "Documentos/carta.txt"},
                                                     "imprime la carta", None)
            self.assertEqual(clase, "fallo")
            self.assertIn("ya falló hace un rato", texto)
            self.assertIn("no es tu impresora", texto)
            self.assertNotIn("¿Lo instalo?", texto)
            # la IA lo pide sola («¿lo instalo?» en su respuesta → «sí»): tampoco
            clase, texto = await self.nucleo._accion("equipo", "complemento_hp", {}, "sí, instálalo", None)
            self.assertEqual(clase, "fallo")
            self.assertIn("No lo vuelvo a intentar", texto)
        self.assertEqual([v for v, *_ in self.brazo.llamadas], ["equipo.complemento_hp"], "una sola vez")
        self.assertIsNone(self.nucleo.pendiente)
        self.assertEqual(self.cups.impreso, [])

    async def test_pasado_el_rato_se_puede_otra_vez(self):
        a, b, c = self._preparar(motivo="sin_red")
        with a, b, c:
            await self._falla_una_vez()
            hora, motivo, causa = self.nucleo.hp_fallo
            self.nucleo.hp_fallo = (hora - self.nucleo.HP_REINTENTO["sin_red"] - 1, motivo, causa)
            clase, _ = await self.nucleo._accion("archivos", "imprimir", {"archivo": "Documentos/carta.txt"},
                                                 "imprime la carta", None)
            self.assertEqual(clase, "pregunta", "sin internet era pasajero: pasado el rato, se ofrece otra vez")

    def test_el_fallo_del_instalador_dura_mas(self):
        self.nucleo.hp_fallo = (time.monotonic() - 3600, "fallo_hp", CAUSA)
        self.assertEqual(self.nucleo._hp_ya_fallo(), CAUSA)
        self.nucleo.hp_fallo = (time.monotonic() - 3600, "sin_red", CAUSA)
        self.assertIsNone(self.nucleo._hp_ya_fallo())


class Validar(unittest.TestCase):
    def test_direcciones(self):
        for uri in ("usb://HP/LaserJet%20M1120n%20MFP?serial=MN201KD", "hp:/usb/HP_LaserJet_M1120n_MFP?serial=MN2",
                    "dnssd://EPSON%20L3250%20Series._ipp._tcp.local/?uuid=cfe92100-67c4-11d4-a45f-e0bb9e8f31a3",
                    "ipp://192.168.1.77/ipp/print", "ipps://[fe80::1%25wlan0]:631/ipp/print",
                    "socket://192.168.1.50:9100"):
            self.assertTrue(impresion.uri_valida(uri), uri)
        for uri in ("", "-v", "file:///etc/shadow", "usb://HP/x y", "ipp://a/b\n-E", "cups-pdf:/", "ipp://a/'b'",
                    "ipp://a/`id`", "x" * 600, "http://a/b", "usb:/" + "a" * 600, "ipp://a/b;rm"):
            self.assertFalse(impresion.uri_valida(uri), uri)

    def test_nombres_de_cola(self):
        for n in ("HP_LaserJet_M1120n_MFP", "EPSON-L3250-Series", "Oficina2"):
            self.assertTrue(impresion.cola_valida(n), n)
        for n in ("", "-E", "a b", "a/b", "a#b", "x" * 128, "café", "..", "_a"):
            self.assertFalse(impresion.cola_valida(n), n)
        self.assertTrue(impresion.cola_valida(impresion.nombre_de_cola("EPSON L3250 Series @ oficina")))
        self.assertTrue(impresion.cola_valida(impresion.nombre_de_cola("--«ñ»--")))

    def test_poner_no_usa_una_direccion_mala(self):
        ordenes = []
        with mock.patch.object(impresion, "_correr", lambda argv, espera=30: ordenes.append(argv) or (0, "")):
            self.assertIsNone(impresion.poner({"modelo": "Rara", "uri": "file:///dev/sda"}))
        self.assertEqual(ordenes, [])


class Controlador(unittest.TestCase):
    """Sin controlador (IPP Everywhere) si se puede; si no, el de su marca y modelo: HPLIP para HP, Gutenprint para
    Epson/Canon; nunca uno genérico que saque hojas de basura."""
    LPINFO_HP = ("drv:///sample.drv/generic.ppd Generic PCL Laser Printer\n"
                 "drv:///hpijs.drv/hp-laserjet_m1120n_mfp-hpijs.ppd HP LaserJet m1120n mfp hpijs, 3.24.4\n"
                 "drv:///hpcups.drv/hp-laserjet_m1120n_mfp.ppd HP LaserJet m1120n mfp, hpcups 3.24.4\n"
                 "foo2zjs:0/ppd/foo2zjs/HP-LaserJet_M1120_MFP.ppd HP LaserJet M1120 MFP Foomatic/foo2xqx\n")
    LPINFO_EPSON = ("lsb/usr/epson-inkjet-printer-escpr/Epson-L3250_Series-epson-escpr-en.ppd.gz Epson L3250 Series, "
                    "Epson Inkjet Printer Driver (ESC/P-R) for Linux\n"
                    "gutenprint.5.3://escp-l3250/expert Epson L3250 Series - CUPS+Gutenprint v5.3.5\n")

    def test_hp_con_hplip(self):
        self.assertEqual(impresion.elegir_controlador(self.LPINFO_HP, "HP LaserJet M1120n MFP"),
                         "drv:///hpcups.drv/hp-laserjet_m1120n_mfp.ppd")

    def test_epson_el_de_su_modelo(self):
        self.assertEqual(impresion.elegir_controlador(self.LPINFO_EPSON, "EPSON L3250 Series"),
                         "lsb/usr/epson-inkjet-printer-escpr/Epson-L3250_Series-epson-escpr-en.ppd.gz")
        solo_gutenprint = self.LPINFO_EPSON.splitlines()[1]
        self.assertEqual(impresion.elegir_controlador(solo_gutenprint, "EPSON L3250 Series"),
                         "gutenprint.5.3://escp-l3250/expert")

    def test_nada_de_su_modelo_ninguno(self):
        self.assertIsNone(impresion.elegir_controlador("drv:///sample.drv/generic.ppd Generic PCL Laser Printer\n",
                                                       "Brother HL-1110"))
        self.assertIsNone(impresion.elegir_controlador("", "Brother HL-1110"))

    def test_poner_sin_controlador_primero_y_si_no_el_de_su_modelo(self):
        ordenes = []

        def correr(argv, espera=30):
            ordenes.append(argv)
            if argv[:1] == ["lpadmin"] and "everywhere" in argv:
                return 1, ""
            if argv[:1] == ["lpinfo"]:
                return 0, self.LPINFO_HP
            return 0, ""
        with mock.patch.object(impresion, "_correr", correr):
            cola = impresion.poner({"modelo": "HP LaserJet M1120n MFP",
                                    "uri": "usb://HP/LaserJet%20M1120n%20MFP?serial=MN201KD"})
        self.assertEqual(cola, "HP-LaserJet-M1120n-MFP")
        self.assertEqual(ordenes[0][-2:], ["-m", "everywhere"])
        self.assertEqual(ordenes[-1], ["lpadmin", "-p", "HP-LaserJet-M1120n-MFP", "-E", "-v",
                                       "usb://HP/LaserJet%20M1120n%20MFP?serial=MN201KD", "-m",
                                       "drv:///hpcups.drv/hp-laserjet_m1120n_mfp.ppd"])

    def test_usb_de_hp_tambien_sabe_si_falta_el_complemento(self):
        self.assertEqual(impresion.modelo_hp("usb://HP/LaserJet%20M1120n%20MFP?serial=MN201KD"),
                         "hp_laserjet_m1120n_mfp")
        self.assertEqual(impresion.modelo_hp(URI), "hp_laserjet_m1120n_mfp")
        self.assertIsNone(impresion.modelo_hp("usb://EPSON/L3250%20Series?serial=X"))
        self.assertEqual(impresion.falta_complemento("HP", uri="usb://HP/LaserJet%20M1120n%20MFP?serial=MN201KD",
                                                     modelos=MODELOS, estado="", conf=CONF), "HP LaserJet M1120n MFP")


if __name__ == "__main__":
    unittest.main()
