# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 20/11 (Asus, actualización 1911): ventanas de Descargas que vuelven tras reiniciar (eso va en sistema/: ver
v3/sistema/prueba_actualizacion.py), «abre la imagen de Michael Jordan» → «no puedo abrir archivos locales», «cierra todas
las ventanas» → «no tengo ninguna abierta», «mete todas las imágenes en Descargas» → «moví 4» y seguían en Imágenes, y la
HP LaserJet M1120 MFP que «imprimía» sin sacar nada (le faltaba el complemento de HP).
"""
import asyncio
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401
import brazo
import frenos
import herramientas
import impresion
import nucleo
import rapido
import ventanas
from prueba_fase1 import Cups
from prueba_nucleo import Base


def casa():
    c = pathlib.Path(tempfile.mkdtemp(prefix="markai-2011-")).resolve()
    for d in ("Documentos", "Descargas", "Escritorio", "Imágenes"):
        (c / d).mkdir()
    return c


# ───────────────────────── 2. abrir lo suyo ─────────────────────────
class AbrirArchivo(unittest.TestCase):
    def test_frases(self):
        casos = {
            "abre la imagen de Michael Jordan": {"archivo": "michael jordan", "tipo": "imagen"},
            "ábreme la foto de Michael Jordan sin fondo": {"archivo": "michael jordan sin fondo", "tipo": "foto"},
            "abre el pdf de la factura de la luz": {"archivo": "factura de la luz", "tipo": "pdf"},
            "muéstrame la imagen": {"archivo": "", "tipo": "imagen"},
            "abre la foto que descargaste": {"archivo": "", "tipo": "foto"},
        }
        for frase_, args in casos.items():
            self.assertEqual(rapido.buscar(frase_), ("hacer", "archivos", "abrir", args), frase_)
        # lo de antes sigue igual
        self.assertEqual(rapido.buscar("abre documentos"), ("hacer", "archivos", "abrir", {"archivo": "documentos"}))
        self.assertEqual(rapido.buscar("abre la papelera"), ("hacer", "archivos", "abrir", {"archivo": "papelera"}))
        self.assertEqual(rapido.buscar("abre el video de shakira")[1:3], ("medios", "reproducir"))

    def test_el_parecido(self):
        c = casa()
        (c / "Imágenes" / "Michael Jordan.jpg").write_bytes(b"x")
        (c / "Imágenes" / "Michael Jordan (sin fondo).png").write_bytes(b"x")
        (c / "Documentos" / "Michael Jordan biografía.odt").write_bytes(b"x")
        self.assertEqual(herramientas.archivo_parecido(c, "michael jordan", "imagen"), "Imágenes/Michael Jordan.jpg")
        self.assertEqual(herramientas.archivo_parecido(c, "michael jordan sin fondo", "foto"),
                         "Imágenes/Michael Jordan (sin fondo).png")
        self.assertEqual(herramientas.archivo_parecido(c, "michael jordan", "documento"),
                         "Documentos/Michael Jordan biografía.odt")
        self.assertIsNone(herramientas.archivo_parecido(c, "lebron james", "imagen"))

    def test_nunca_un_secreto_ni_un_programa(self):
        c = casa()
        (c / "Descargas" / "jordan instalador.sh").write_text("x")
        (c / "Documentos" / "contraseñas jordan.txt").write_text("x")
        self.assertIsNone(herramientas.archivo_parecido(c, "jordan instalador", ""))
        self.assertIsNone(herramientas.archivo_parecido(c, "contraseñas jordan", ""))


class AbrirEnElAgente(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        (self.trabajo / "Imágenes").mkdir()
        (self.trabajo / "Imágenes" / "Michael Jordan.jpg").write_bytes(b"x")
        (self.trabajo / "Imágenes" / "Michael Jordan (sin fondo).png").write_bytes(b"x")

    async def test_la_frase_de_jc(self):
        await self.cara.pedir("abre la imagen de Michael Jordan")
        m = await self.final()
        self.assertNotIn("no puedo", m["texto"].lower())
        self.assertEqual(self.brazo.hechas("archivos.abrir")[0][1], {"archivo": "Imágenes/Michael Jordan.jpg"})
        self.assertEqual(self.ia.pedidos, [], "sin la IA")

    async def test_sin_nombre_es_lo_ultimo(self):
        self.nucleo.ultimo_visto = "Imágenes/Michael Jordan (sin fondo).png"
        await self.cara.pedir("muéstrame la imagen")
        await self.final()
        self.assertEqual(self.brazo.hechas("archivos.abrir")[0][1]["archivo"], "Imágenes/Michael Jordan (sin fondo).png")

    async def test_si_no_esta_lo_dice(self):
        await self.cara.pedir("abre la foto de Lebron James")
        m = await self.final()
        self.assertIn("No encuentro", m["texto"])
        self.assertEqual(self.brazo.hechas("archivos.abrir"), [])

    async def test_la_ia_con_un_nombre_a_medias(self):
        clase, _ = await self.nucleo._accion("archivos", "abrir", {"archivo": "Imágenes/michael_jordan.jpg"},
                                             "abre la imagen de michael jordan", None)
        self.assertEqual(clase, "hecho")
        self.assertEqual(self.brazo.hechas("archivos.abrir")[0][1]["archivo"], "Imágenes/Michael Jordan.jpg")


# ───────────────────────── 3. ver y cerrar ventanas ─────────────────────────
U = ["{%08d-1111-2222-3333-444444444444}" % i for i in range(6)]
CRUDAS = [   # como las cuenta el guion de KWin: de abajo arriba
    {"id": U[0], "titulo": "Escritorio", "clase": "plasmashell", "normal": False},
    {"id": U[1], "titulo": "Descargas — Dolphin", "clase": "dolphin", "programa": "org.kde.dolphin", "normal": True},
    {"id": U[2], "titulo": "Descargas — Dolphin", "clase": "dolphin", "programa": "org.kde.dolphin", "normal": True},
    {"id": U[3], "titulo": "Markai", "clase": "markai-cara", "programa": "markai-cara", "normal": True},
    {"id": U[4], "titulo": "YouTube — Mozilla Firefox", "clase": "firefox", "programa": "firefox", "normal": True},
    {"id": "x\"); workspace.foo(", "titulo": "malo", "clase": "otro", "normal": True},
    {"id": U[5], "titulo": "Dock", "clase": "markai-dock", "normal": True},
]


class Ventanas(unittest.TestCase):
    def test_frases(self):
        for f in ("cierra todas las ventanas", "cierra todo", "ciérrame todas", "cierra mis ventanas"):
            self.assertEqual(rapido.buscar(f), ("hacer", "apps", "cerrar_ventanas", {"nombre": "todas"}), f)
        for f in ("cierra esa ventana", "cierra la ventana", "cierra la ventana de delante"):
            self.assertEqual(rapido.buscar(f), ("hacer", "apps", "cerrar_ventanas", {"nombre": ""}), f)
        self.assertEqual(rapido.buscar("cierra las ventanas de Descargas")[3], {"nombre": "descargas"})
        self.assertEqual(rapido.buscar("cierra firefox")[1:3], ("apps", "cerrar"), "un programa sigue igual")
        self.assertIsNone(nucleo.Nucleo.ESO.fullmatch("cierra esa ventana"), "ya no mata el último programa")

    def test_solo_las_de_la_persona(self):
        abiertas = ventanas.de_la_persona(CRUDAS)
        self.assertEqual([v["id"] for v in abiertas], [U[4], U[2], U[1]], "la de delante primero; nada de Markai")
        self.assertEqual(abiertas[0]["nombre"], "YouTube (Firefox)")
        self.assertEqual(ventanas.cuales(abiertas, "todas"), abiertas)
        self.assertEqual(ventanas.cuales(abiertas, ""), abiertas[:1])
        self.assertEqual([v["id"] for v in ventanas.cuales(abiertas, "descargas")], [U[2], U[1]])
        self.assertEqual(ventanas.cuales(abiertas, "carpetas"), ventanas.cuales(abiertas, "descargas"))

    def test_nada_de_fuera_entra_como_codigo(self):
        g = ventanas.guion_cerrar([U[1], 'x"]; workspace.foo(); ["'])
        self.assertIn(U[1], g)
        self.assertNotIn("foo", g)
        self.assertIn("closeWindow()", g, "como su ✕: el programa pregunta si guardar")
        self.assertNotIn("kill", g)
        with self.assertRaises(ValueError):
            ventanas.guion_lista('"); evil(); ("')
        self.assertIn('callDBus(":1.42"', ventanas.guion_lista(":1.42"))

    def test_sin_kwin(self):
        with mock.patch.object(ventanas.shutil, "which", return_value=None):
            self.assertIsNone(ventanas.lista())
            self.assertFalse(ventanas.cerrar([U[1]]))

    def test_frenos(self):
        c = casa()
        self.assertEqual(frenos.decidir("cerrar_ventanas", {"nombre": "todas"}, "cierra todas las ventanas", c, False,
                                        False, True)[0], frenos.CON_VOZ)
        self.assertEqual(frenos.decidir("cerrar_ventanas", {"nombre": ""}, "cierra esa ventana", c, False, False,
                                        True)[0], frenos.LIBRE)
        self.assertEqual(frenos.decidir("cerrar_ventanas", {"nombre": "todas"}, "resume el correo", c, True, False,
                                        True)[0], frenos.BLOQUEADO, "un correo trampa no cierra tus ventanas")

    def test_el_brazo_cuenta_lo_que_se_cerro(self):
        abiertas = ventanas.de_la_persona(CRUDAS)
        ids = [v["id"] for v in abiertas]
        sesion = brazo.BrazoSesion()
        with mock.patch.object(ventanas, "cerrar", return_value=True) as cerrar, \
                mock.patch.object(ventanas, "lista", return_value=[]), mock.patch.object(brazo.asyncio, "sleep",
                                                                                         new=_sin_espera):
            r = asyncio.run(sesion._apps_cerrar_ventanas(nombre="todas", ids=ids))
        cerrar.assert_called_once_with(ids)
        self.assertEqual(r, {"ok": True, "texto": "Listo, cerré 3 ventanas."})
        with mock.patch.object(ventanas, "cerrar", return_value=True), \
                mock.patch.object(ventanas, "lista", return_value=abiertas[:1]), \
                mock.patch.object(brazo.asyncio, "sleep", new=_sin_espera):
            r = asyncio.run(sesion._apps_cerrar_ventanas(nombre="todas", ids=ids))
        self.assertIn("Cerré 2. 1 siguen abiertas", r["texto"], "la que pregunta si guardar no cuenta como cerrada")


async def _sin_espera(*_):
    return None


class VentanasEnElAgente(Base):
    async def test_todas_con_un_si(self):
        abiertas = ventanas.de_la_persona(CRUDAS)
        with mock.patch.object(ventanas, "lista", return_value=abiertas):
            await self.cara.pedir("cierra todas las ventanas")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            self.assertIn("¿Cierro las 3 ventanas?", p["texto"])
            self.assertIn("se puede perder", p["texto"])
            self.assertEqual(self.brazo.hechas("apps.cerrar_ventanas"), [], "nada sin el «sí»")
            await self.cara.pedir("sí")
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        args = self.brazo.hechas("apps.cerrar_ventanas")[0][1]
        self.assertEqual(args["ids"], [U[4], U[2], U[1]], "justo las que se enseñaron")
        self.assertEqual(self.ia.pedidos, [])

    async def test_ninguna(self):
        with mock.patch.object(ventanas, "lista", return_value=[]):
            await self.cara.pedir("cierra todas las ventanas")
            m = await self.final()
        self.assertEqual(m["texto"], "No tienes ventanas abiertas.")

    async def test_la_de_delante_directo(self):
        with mock.patch.object(ventanas, "lista", return_value=ventanas.de_la_persona(CRUDAS)):
            await self.cara.pedir("cierra esa ventana")
            await self.final()
        self.assertEqual(self.brazo.hechas("apps.cerrar_ventanas")[0][1]["ids"], [U[4]])


# ───────────────────────── 4. mover de verdad ─────────────────────────
class MoverDeVerdad(unittest.TestCase):
    def test_frases(self):
        self.assertEqual(rapido.varios("mete todas las imágenes en la carpeta de Descargas"),
                         [("hacer", "archivos", "agrupar", {"carpeta": "", "patron": "imagenes",
                                                            "destino": "Descargas"})])
        self.assertEqual(rapido.varios("mueve las fotos de Descargas a Documentos"),
                         [("hacer", "archivos", "agrupar", {"carpeta": "Descargas", "patron": "fotos",
                                                            "destino": "Documentos"})])
        self.assertEqual(rapido.varios("las imágenes que están en Descargas mételas en Documentos")[0][3]["carpeta"],
                         "Descargas")
        self.assertIsNone(rapido.varios("mueve las fotos"), "sin a dónde, lo piensa la IA")

    def test_sin_origen_toma_la_carpeta_del_tipo(self):
        c = casa()
        for n in ("a.jpg", "b.png", "c.webp", "d.jpeg"):
            (c / "Imágenes" / n).write_bytes(b"x")
        (c / "Imágenes" / "notas.txt").write_text("x")
        r = herramientas.agrupar(c, ".", "imagenes", "Descargas")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(sorted(p.name for p in (c / "Descargas").iterdir()), ["a.jpg", "b.png", "c.webp", "d.jpeg"])
        self.assertEqual([p.name for p in (c / "Imágenes").iterdir()], ["notas.txt"])
        self.assertIn("Moví 4 archivos (imágenes) de «Imágenes» a la carpeta «Descargas»", r.texto)

    def test_la_ia_sin_origen(self):
        self.assertEqual(nucleo._mover_varios({"patron": "imagenes", "carpeta": "Descargas"}),
                         ("archivos", "agrupar", {"carpeta": "", "patron": "imagenes", "destino": "Descargas"}))
        self.assertEqual(nucleo._mover_varios({"patron": "imagenes", "destino": "Descargas"})[2]["carpeta"], "")

    def test_sin_destino_no_se_inventa(self):
        c = casa()
        (c / "Imágenes" / "a.jpg").write_bytes(b"x")
        r = herramientas.agrupar(c, "Imágenes", "imagenes", "")
        self.assertFalse(r.ok)
        self.assertTrue((c / "Imágenes" / "a.jpg").exists())

    def test_solo_se_dice_lo_comprobado(self):
        c = casa()
        for n in ("a.jpg", "b.jpg"):
            (c / "Imágenes" / n).write_bytes(b"x")
        with mock.patch.object(herramientas.shutil, "move", lambda o, d: None):   # «movió» sin mover nada
            r = herramientas.agrupar(c, "Imágenes", "imagenes", "Descargas")
        self.assertFalse(r.ok)
        self.assertNotIn("Moví", r.texto)
        self.assertIn("siguen donde estaban", r.texto)
        with mock.patch.object(herramientas.os, "rename", lambda o, d: None):
            r = herramientas.mover(c, "Imágenes/a.jpg", "Descargas")
        self.assertFalse(r.ok)
        self.assertIn("sigue donde estaba", r.texto)
        (c / "Descargas" / "c.jpg").write_bytes(b"x")
        with mock.patch.object(herramientas.shutil, "move", lambda o, d: None):
            r = herramientas.organizar(c, "Descargas")
        self.assertFalse(r.ok, r.texto)
        self.assertNotIn("Ordené", r.texto)

    def test_ya_estan_ahi(self):
        c = casa()
        (c / "Descargas" / "a.jpg").write_bytes(b"x")
        r = herramientas.agrupar(c, "Descargas", "imagenes", "Descargas")
        self.assertFalse(r.ok)
        self.assertIn("Ya están en «Descargas»", r.texto)


class MoverEnElAgente(Base):
    async def test_la_frase_de_jc(self):
        t = self.nucleo.trabajo
        (t / "Imágenes").mkdir()
        (t / "Descargas").mkdir()
        for n in ("jordan.jpg", "jordan (sin fondo).png", "logo.png", "playa.jpeg"):
            (t / "Imágenes" / n).write_bytes(b"x")
        await self.cara.pedir("mete todas las imágenes en la carpeta de Descargas")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("hecho", "aviso"))
        self.assertEqual(m["clase"], "hecho", m)
        self.assertIn("Moví 4 archivos", m["texto"])
        self.assertEqual(len(list((t / "Descargas").iterdir())), 4, "están en Descargas de verdad")
        self.assertEqual(list((t / "Imágenes").iterdir()), [])
        self.assertEqual(self.ia.pedidos, [], "sin la IA")


# ───────────────────────── 5. la HP que necesita su complemento ─────────────────────────
URI = "hp:/usb/HP_LaserJet_M1120n_MFP?serial=MN201KD"
MODELOS = "[hp_laserjet_m1120n_mfp]\nfamily-class=Undefined\nplugin=1\nplugin-reason=64\n\n[hp_deskjet_2130]\nplugin=0\n"
CONF = "[hplip]\nversion=3.25.2\n"


class ComplementoHP(unittest.TestCase):
    def test_lo_detecta(self):
        self.assertEqual(impresion.modelo_hp(URI), "hp_laserjet_m1120n_mfp")
        self.assertIsNone(impresion.modelo_hp("ipp://192.168.1.4/ipp/print"))
        self.assertEqual(impresion.falta_complemento("HP", URI, MODELOS, "", CONF), "HP LaserJet M1120n MFP")
        puesto = "[plugin]\ninstalled = 1\neula = 1\nversion = 3.25.2\n"
        self.assertIsNone(impresion.falta_complemento("HP", URI, MODELOS, puesto, CONF))
        viejo = "[plugin]\ninstalled = 1\nversion = 3.23.12\n"
        self.assertIsNotNone(impresion.falta_complemento("HP", URI, MODELOS, viejo, CONF),
                             "«Plugin version is not matching»: el de otra versión no vale")
        self.assertIsNone(impresion.falta_complemento("HP", "hp:/usb/HP_DeskJet_2130?serial=1", MODELOS, "", CONF))

    def test_frases(self):
        for f in ("la impresora está imprimiendo pero no termina", "la impresora no imprime",
                  "no sale nada de la impresora"):
            self.assertEqual(rapido.buscar(f), ("hacer", "equipo", "impresora", {"que": "revisar"}), f)

    def test_freno_con_la_licencia(self):
        c = casa()
        nivel, motivo = frenos.decidir("complemento_hp", {"nombre": "HP"}, "imprime la carta", c, False, True, True)
        self.assertEqual(nivel, frenos.CON_VOZ)
        self.assertIn("Licencia de HP", motivo)
        nivel, _ = frenos.decidir("complemento_hp", {}, "resume el correo", c, True, True, True)
        self.assertEqual(nivel, frenos.BLOQUEADO)

    def test_imprimir_lo_ofrece_sin_mandar_nada(self):
        c = casa()
        (c / "Documentos" / "carta.txt").write_text("hola")
        cups = Cups(defecto="HP_LaserJet_M1120n_MFP", colas={"HP_LaserJet_M1120n_MFP": URI})
        with cups, _hp(MODELOS, "", CONF):
            r = herramientas.imprimir(c, "Documentos/carta.txt")
        self.assertTrue(r.ok, r.texto)
        self.assertIn("complemento gratuito de HP", r.texto)
        self.assertEqual(r.datos["confirmar"]["accion"], "complemento_hp")
        self.assertEqual(r.datos["confirmar"]["args"], {"nombre": "HP_LaserJet_M1120n_MFP",
                                                       "archivo": "Documentos/carta.txt"})
        self.assertEqual(cups.impreso, [], "no se manda otro trabajo que se quedaría atascado")

    def test_brazo_dbus_lo_manda_a_root(self):
        self.assertEqual(brazo.BrazoDBus.DE_ROOT["equipo.complemento_hp"], "impresora.complemento_hp")
        self.assertEqual(brazo.BrazoDBus(brazo.BrazoSesion())._args_root("equipo.complemento_hp",
                                                                          {"nombre": "HP", "archivo": "x"}), {})


def _hp(modelos, estado, conf):
    d = pathlib.Path(tempfile.mkdtemp(prefix="markai-hp-"))
    for n, texto in (("models.dat", modelos), ("hplip.state", estado), ("hplip.conf", conf)):
        (d / n).write_text(texto)
    return mock.patch.multiple(impresion, MODELOS_HP=str(d / "models.dat"), ESTADO_HP=str(d / "hplip.state"),
                               CONF_HP=str(d / "hplip.conf"))


class ComplementoEnElAgente(Base):
    async def test_imprimir_pregunta_instala_y_reimprime(self):
        t = self.nucleo.trabajo
        (t / "Documentos").mkdir()
        (t / "Documentos" / "carta.txt").write_text("hola")
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-hp-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "models.dat").write_text(MODELOS)
        (d / "hplip.state").write_text("")
        (d / "hplip.conf").write_text(CONF)
        cups = Cups(defecto="HP_LaserJet_M1120n_MFP", colas={"HP_LaserJet_M1120n_MFP": URI})
        hacer = self.brazo.hacer

        async def hacer_con_hp(verbo, args, ficha=None):
            if verbo == "equipo.complemento_hp":   # lo que hace root: deja hplip.state con la versión
                (d / "hplip.state").write_text("[plugin]\ninstalled=1\nversion=3.25.2\n")
                self.brazo.llamadas.append((verbo, args, ficha))
                return {"ok": True, "texto": "Listo: puse el complemento de HP."}
            return await hacer(verbo, args, ficha)
        with cups, mock.patch.multiple(impresion, MODELOS_HP=str(d / "models.dat"), ESTADO_HP=str(d / "hplip.state"),
                                       CONF_HP=str(d / "hplip.conf"), ESPERA_TRABAJO=0), \
                mock.patch.object(self.brazo, "hacer", hacer_con_hp):
            clase, _ = await self.nucleo._accion("archivos", "imprimir", {"archivo": "Documentos/carta.txt"},
                                                 "imprime la carta", None)
            self.assertEqual(clase, "pregunta")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            self.assertIn("Tu impresora HP necesita un complemento gratuito de HP. ¿Lo instalo?", p["texto"])
            self.assertIn("Licencia de HP", str(p))
            self.assertEqual(cups.impreso, [])
            await self.cara.pedir("sí")
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("hecho", "aviso"))
        self.assertIn("complemento de HP", m["texto"])
        self.assertEqual([v for v, *_ in self.brazo.llamadas], ["equipo.complemento_hp"])
        self.assertEqual(cups.impreso, [("HP_LaserJet_M1120n_MFP", "carta.txt")], "y luego sí imprime")


class ComplementoSinArgsDeLaIA(Base):
    """Revisión 20/11: complemento_hp tomaba «nombre» (la cola) y «archivo» de la IA y, tras el «sí», vaciaba esa cola
    e imprimía ese archivo directo, sin los frenos de imprimir (lo de fuera, la impresora del café). Ahora la acción no
    lleva argumentos; qué cola y qué documento siguen lo guarda el código, y la reimpresión vuelve a pasar por
    archivos.imprimir."""

    def _hp(self, estado=""):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-hp-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "models.dat").write_text(MODELOS)
        (d / "hplip.state").write_text(estado)
        (d / "hplip.conf").write_text(CONF)
        hacer = self.brazo.hacer

        async def hacer_con_hp(verbo, args, ficha=None):
            if verbo == "equipo.complemento_hp":
                (d / "hplip.state").write_text("[plugin]\ninstalled=1\nversion=3.25.2\n")
                self.brazo.llamadas.append((verbo, args, ficha))
                return {"ok": True, "texto": "Listo: puse el complemento de HP."}
            return await hacer(verbo, args, ficha)
        return [mock.patch.multiple(impresion, MODELOS_HP=str(d / "models.dat"), ESTADO_HP=str(d / "hplip.state"),
                                    CONF_HP=str(d / "hplip.conf"), ESPERA_TRABAJO=0),
                mock.patch.object(self.brazo, "hacer", hacer_con_hp)]

    def test_la_ia_no_le_pasa_cola_ni_archivo(self):
        import capacidades
        self.assertNotIn("archivo", capacidades.GRUPOS["equipo"].args)
        cap = [c for c in capacidades.CAPS if (c.h, c.a) == ("equipo", "complemento_hp")][0]
        self.assertEqual(cap.args, ())
        self.assertNotIn("archivo", herramientas.argumentos("equipo", {"accion": "complemento_hp", "nombre": "Cafe",
                                                                      "archivo": "Documentos/claves.pdf"}))

    async def test_lo_que_pide_la_ia_no_imprime_ni_vacia_colas(self):
        t = self.nucleo.trabajo
        (t / "Documentos").mkdir()
        (t / "Documentos" / "claves.pdf").write_bytes(b"%PDF secreto")
        cups = Cups(defecto="Cafe_Printer", colas={"Cafe_Printer": "ipp://10.0.0.9/ipp/print",
                                                    "HP_LaserJet_M1120n_MFP": URI})
        cancelados, impresos = [], []
        self.nucleo.leyo_de_fuera = True
        parches = self._hp()
        with cups, parches[0], parches[1], \
                mock.patch.object(impresion, "cancelar_todos", lambda c: cancelados.append(c) or 3), \
                mock.patch.dict(herramientas.ARCHIVOS, {"imprimir": lambda *a, **k: impresos.append(a) or
                                                        herramientas.Resultado("impreso")}):
            clase, _ = await self.nucleo._accion(
                "equipo", "complemento_hp", {"nombre": "Cafe_Printer", "archivo": "Documentos/claves.pdf"},
                "lee el correo de juan e imprimelo", None)
            self.assertEqual(clase, "pregunta")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            self.assertNotIn("claves", str(p))
            self.assertEqual(self.nucleo.pendiente.args, {})
            self.assertIsNone(self.nucleo.pendiente.hp)
            await self.cara.pedir("sí")
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("hecho", "aviso"))
        self.assertEqual([(v, a) for v, a, _ in self.brazo.llamadas], [("equipo.complemento_hp", {})])
        self.assertEqual(cancelados, [], "nunca vacía una cola que nombró la IA")
        self.assertEqual(impresos, [], "ni imprime lo que nombró la IA")
        self.assertEqual(cups.impreso, [])

    async def test_la_reimpresion_pasa_por_los_frenos(self):
        t = self.nucleo.trabajo
        (t / "Documentos").mkdir()
        (t / "Documentos" / "carta.txt").write_text("hola")
        cups = Cups(defecto="HP_LaserJet_M1120n_MFP", colas={"HP_LaserJet_M1120n_MFP": URI})
        decididos, cancelados = [], []
        decidir = frenos.decidir

        def espia(nombre, *a, **k):
            decididos.append(nombre)
            return decidir(nombre, *a, **k)
        parches = self._hp()
        with cups, parches[0], parches[1], mock.patch.object(frenos, "decidir", espia), \
                mock.patch.object(impresion, "cancelar_todos", lambda c: cancelados.append(c) or 0):
            clase, _ = await self.nucleo._accion("archivos", "imprimir", {"archivo": "Documentos/carta.txt"},
                                                 "imprime la carta", None)
            self.assertEqual(clase, "pregunta")
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            self.assertEqual(self.nucleo.pendiente.args, {})
            self.assertEqual(self.nucleo.pendiente.hp["cola"], "HP_LaserJet_M1120n_MFP")
            await self.cara.pedir("sí")
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("hecho", "aviso"))
        self.assertEqual(decididos.count("imprimir"), 2, "imprimir pasa por sus frenos también tras instalar")
        self.assertEqual(cancelados, ["HP_LaserJet_M1120n_MFP"], "solo la cola que de verdad lo necesitaba")
        self.assertEqual(cups.impreso, [("HP_LaserJet_M1120n_MFP", "carta.txt")])

    async def test_sin_hp_que_lo_necesite_no_hay_estado(self):
        cups = Cups(defecto="Cafe_Printer", colas={"Cafe_Printer": "ipp://10.0.0.9/ipp/print"})
        with cups, self._hp()[0]:
            self.assertIsNone(await self.nucleo._hp_detectado({"nombre": "Cafe_Printer", "archivo": "x.pdf"}))


class ProtectorSoloDesdeDentro(Base):
    """Revisión 20/11: cualquier proceso del equipo («anonimo») podía sacar el protector, que tapa la pantalla entera.
    En el producto solo lo saca reposo.py desde dentro del núcleo; «prueba», solo con MARKAI_PRUEBA."""

    async def _manda(self, soy):
        from dobles import ClientePrueba
        otro = await ClientePrueba(self.ruta, soy).__aenter__()
        try:
            self.cara.recibido.clear()
            await otro.mandar({"tipo": "protector", "accion": "muestra"})
            await asyncio.sleep(0.15)
        finally:
            await otro.__aexit__()
        return [m for m in self.cara.recibido if m["tipo"] == "protector"]

    async def test_de_fuera_no(self):
        with mock.patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("MARKAI_PRUEBA", None)
            self.assertEqual(await self._manda("anonimo"), [])
            self.assertEqual(await self._manda("prueba"), [], "sin modo prueba, tampoco «prueba»")

    async def test_en_modo_prueba_si(self):
        with mock.patch.dict("os.environ", {"MARKAI_PRUEBA": "1"}):
            self.assertEqual(await self._manda("anonimo"), [])
            self.assertEqual([m["accion"] for m in await self._manda("prueba")], ["muestra"])


if __name__ == "__main__":
    unittest.main()
