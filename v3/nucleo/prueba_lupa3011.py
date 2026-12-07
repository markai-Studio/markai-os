# SPDX-License-Identifier: GPL-3.0-or-later
"""Lupa 3 (30/11, tareas de todos los días): el tema por voz, las citas con avisos de verdad que se quitan y se mueven,
el temporizador que se ve y se quita, buscar «el documento de ayer» y nada de «listo» falso (brillo, volumen). Sin red
ni IA: el brazo de la sesión con sus órdenes falsas."""
import asyncio
import datetime
import os
import pathlib
import tempfile
import time
import unittest
import zipfile
from unittest import mock

import brazo as brazo_mod
import capacidades
import frenos
import herramientas
import rapido
import secretaria

AHORA = datetime.datetime(2026, 11, 30, 10, 0)   # lunes


def ruta(texto):
    r = rapido.buscar(texto, AHORA)
    return r[1:4] if r and r[0] == "hacer" else r


class Ordenes:
    """Un _orden falso: apunta cada orden y contesta lo que diga `respuestas` (función argv → (código, salida))."""

    def __init__(self, respuestas=None):
        self.dadas, self.respuestas = [], respuestas or (lambda argv: (0, ""))

    async def __call__(self, *argv, **_):
        self.dadas.append(argv)
        return self.respuestas(argv)


class Tema(unittest.TestCase):
    def test_frases(self):
        for dicho, que in (("pon el tema oscuro", "oscuro"), ("pon el tema claro", "claro"), ("modo oscuro", "oscuro"),
                           ("tema claro", "claro"), ("activa el modo noche", "oscuro"), ("Pásate al modo claro", "claro"),
                           ("pon el modo oscuro por favor", "oscuro")):
            self.assertEqual(ruta(dicho), ("sistema", "tema", {"que": que}), dicho)

    def test_no_es_musica(self):
        self.assertIsNone(rapido.medios("pon el tema oscuro"))
        self.assertEqual(ruta("pon la canción de Shakira en YouTube")[:2], ("medios", "reproducir"))

    def test_registrado_y_directo(self):
        self.assertIn(("sistema", "tema"), herramientas.TABLA)
        self.assertEqual(herramientas.TABLA[("sistema", "tema")][0], "tema")
        self.assertIn("tema", frenos.LIGERAS_TRAS_PALABRA)
        self.assertIn(("sistema", "tema"), capacidades.VISTAS["pantalla_sonido"].pares)

    def test_brazo_aplica_el_aspecto_y_el_vidrio(self):
        casa = pathlib.Path(tempfile.mkdtemp())
        (casa / "aspectos" / "org.markai.os.claro").mkdir(parents=True)
        (casa / "aspectos" / "org.markai.os").mkdir()
        (casa / "config").mkdir()
        (casa / "config" / "kdeglobals").write_text("[KDE]\nLookAndFeelPackage=org.markai.os\n")
        efectos = casa / "efectos"
        efectos.write_text("#!/bin/sh\n")
        efectos.chmod(0o755)
        ordenes = Ordenes()
        with mock.patch.dict(os.environ, {"MARKAI_ASPECTOS": str(casa / "aspectos"), "XDG_CONFIG_HOME": str(casa / "config"),
                                          "MARKAI_EFECTOS": str(efectos)}), \
                mock.patch.object(brazo_mod, "_orden", ordenes):
            r = asyncio.run(brazo_mod.BrazoSesion()._sistema_tema(que="claro"))
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["texto"], "Listo, tema claro.")
            self.assertEqual(r["deshacer"], {"herramienta": "sistema", "accion": "tema", "args": {"que": "oscuro"}})
            self.assertEqual(ordenes.dadas, [("plasma-apply-lookandfeel", "-a", "org.markai.os.claro"),
                                             (str(efectos), "--reponer-vidrio")])
            ordenes.dadas.clear()
            r = asyncio.run(brazo_mod.BrazoSesion()._sistema_tema(que="oscuro"))
            self.assertEqual(r["texto"], "Ya tienes el tema oscuro.")
            self.assertEqual(ordenes.dadas, [])


class BrazoFalso:
    def __init__(self):
        self.llamadas, self.n = [], 0

    async def hacer(self, verbo, args, ficha=None):
        self.llamadas.append((verbo, dict(args)))
        if verbo == "sistema.recordatorio":
            self.n += 1
            return {"ok": True, "texto": "", "datos": {"unidad": f"markai-recordatorio-{self.n}"}}
        return {"ok": True, "texto": ""}


class Citas(unittest.TestCase):
    def setUp(self):
        self.lib = secretaria.Libreta(pathlib.Path(tempfile.mkdtemp()) / "s.json")
        self.brazo = BrazoFalso()
        herramientas.PASOS.clear()

    def cita(self, cuando, que, aviso=""):
        args = {"cuando": f"{cuando:%Y-%m-%d %H:%M}", "que": que, **({"aviso": aviso} if aviso else {})}
        return asyncio.run(herramientas.de_la_secretaria("cita", args, self.brazo, self.lib)).texto

    def test_solo_dice_los_avisos_que_puso(self):
        # para dentro de 3 horas: la víspera ya pasó → no la promete; una hora antes y a la hora
        pronto = datetime.datetime.now().replace(second=0, microsecond=0) + datetime.timedelta(hours=3)
        texto = self.cita(pronto, "médico")
        self.assertNotIn("día antes", texto)
        self.assertNotIn("víspera", texto)
        self.assertIn("Te aviso a esa hora y una hora antes.", texto)
        self.assertEqual(len(self.brazo.llamadas), 2)
        # dentro de 3 días: la víspera, de verdad
        self.brazo.llamadas.clear()
        luego = pronto + datetime.timedelta(days=3)
        texto = self.cita(luego, "dentista")
        self.assertIn("Te aviso a esa hora y la víspera a las 7 de la noche.", texto)
        self.assertTrue(self.brazo.llamadas[0][1]["cuando"].endswith("19:00"))

    def test_media_hora_antes(self):
        luego = datetime.datetime.now().replace(second=0, microsecond=0) + datetime.timedelta(days=2)
        texto = self.cita(luego, "reunión", "media hora antes")
        self.assertIn("Te aviso a esa hora y media hora antes.", texto)
        antes = luego - datetime.timedelta(minutes=30)
        self.assertEqual(self.brazo.llamadas[0][1]["cuando"], f"{antes:%Y-%m-%d %H:%M}")
        self.assertEqual(self.lib.leer()["agenda"][0]["avisos"], ["markai-recordatorio-1", "markai-recordatorio-2"])

    def test_aviso_entendido(self):
        self.assertEqual(herramientas.aviso_de_cita("30 minutos antes"), datetime.timedelta(minutes=30))
        self.assertEqual(herramientas.aviso_de_cita("una hora antes"), datetime.timedelta(hours=1))
        self.assertEqual(herramientas.aviso_de_cita("dos horas antes"), datetime.timedelta(hours=2))
        self.assertEqual(herramientas.aviso_de_cita("el día antes"), "vispera")
        self.assertIsNone(herramientas.aviso_de_cita(""))
        r = ruta("agéndame una cita con el médico el viernes a las 10, avísame media hora antes")
        self.assertEqual(r, ("secretaria", "cita", {"cuando": "2026-12-04 10:00", "que": "médico",
                                                    "aviso": "media hora antes"}))

    def test_quitar_con_sus_avisos_y_deshacer(self):
        luego = datetime.datetime.now().replace(second=0, microsecond=0) + datetime.timedelta(days=2)
        self.cita(luego, "médico")
        self.cita(luego + datetime.timedelta(days=1), "Reunión")
        self.brazo.llamadas.clear()
        r = asyncio.run(herramientas.de_la_secretaria("quitar_cita", {"que": "cita medico"}, self.brazo, self.lib))
        self.assertTrue(r.ok, r.texto)
        self.assertIn("Quitada de tu agenda", r.texto)
        self.assertEqual([c["que"] for c in self.lib.leer()["agenda"]], ["Reunión"])
        self.assertEqual(self.brazo.llamadas, [("sistema.quitar_aviso", {"unidad": "markai-recordatorio-1"}),
                                               ("sistema.quitar_aviso", {"unidad": "markai-recordatorio-2"})])
        self.assertEqual(herramientas.PASOS[-1]["accion"], "cita")
        self.assertEqual(herramientas.PASOS[-1]["args"]["que"], "médico")

    def test_mover(self):
        luego = (datetime.datetime.now() + datetime.timedelta(days=2)).replace(hour=10, minute=0, second=0,
                                                                                microsecond=0)
        self.cita(luego, "médico")
        self.brazo.llamadas.clear()
        r = asyncio.run(herramientas.de_la_secretaria("mover_cita", {"que": "cita medico", "cuando": "a las 4"},
                                                      self.brazo, self.lib))
        self.assertTrue(r.ok, r.texto)
        self.assertIn("ahora", r.texto)
        agenda = self.lib.leer()["agenda"]
        self.assertEqual(agenda[0]["cuando"], luego.replace(hour=16).isoformat(timespec="minutes"))
        self.assertEqual([v for v, _ in self.brazo.llamadas][:2], ["sistema.quitar_aviso"] * 2)
        self.assertIn("sistema.recordatorio", [v for v, _ in self.brazo.llamadas])
        self.assertEqual(herramientas.PASOS[-1]["accion"], "mover_cita")

    def test_varias_o_ninguna(self):
        r = asyncio.run(herramientas.de_la_secretaria("quitar_cita", {"que": "cita medico"}, self.brazo, self.lib))
        self.assertFalse(r.ok)
        self.assertEqual(r.texto, "No tienes citas en la agenda.")
        luego = datetime.datetime.now().replace(second=0, microsecond=0) + datetime.timedelta(days=2)
        self.cita(luego, "médico")
        self.cita(luego + datetime.timedelta(days=1), "médico")
        r = asyncio.run(herramientas.de_la_secretaria("quitar_cita", {"que": "cita medico"}, self.brazo, self.lib))
        self.assertFalse(r.ok)
        self.assertIn("¿Cuál quito?", r.texto)

    def test_frases(self):
        self.assertEqual(ruta("cancela la cita del médico"), ("secretaria", "quitar_cita", {"que": "cita medico"}))
        self.assertEqual(ruta("quita la reunión del lunes"), ("secretaria", "quitar_cita", {"que": "reunion lunes"}))
        self.assertEqual(ruta("mueve la cita del médico al jueves a las 4"),
                         ("secretaria", "mover_cita", {"que": "cita medico", "cuando": "al jueves a las 4"}))
        for h, a in (("secretaria", "quitar_cita"), ("secretaria", "mover_cita")):
            self.assertIn((h, a), herramientas.TABLA)
            self.assertIn((h, a), capacidades.VISTAS["agenda"].pares)


class Temporizador(unittest.TestCase):
    def test_suena_como_la_alarma_y_se_ve(self):
        ordenes = Ordenes()
        with mock.patch.object(brazo_mod, "_orden", ordenes):
            r = asyncio.run(brazo_mod.BrazoSesion()._sistema_temporizador(segundos="300"))
        self.assertEqual(r["texto"], "Listo, te aviso en 5 min.")
        argv = ordenes.dadas[0]
        self.assertIn("/usr/lib/markai/v3/sistema/alarma", argv)
        self.assertNotIn("pw-play", " ".join(argv))
        unidad = next(a for a in argv if a.startswith("--unit="))
        self.assertRegex(unidad, r"^--unit=markai-temporizador-\d+-300$")

    def test_cuanto_falta_y_quitar(self):
        fin = int(time.time()) + 200
        lista = (f"markai-temporizador-{fin}-300.timer loaded active waiting Markai · temporizador de 5 min\n"
                 f"markai-temporizador-{fin + 400}-600.timer loaded active waiting Markai · temporizador de 10 min\n"
                 f"markai-temporizador-{int(time.time()) - 5}-60.timer loaded active elapsed Markai\n")
        ordenes = Ordenes(lambda argv: (0, lista) if "list-units" in argv else (0, ""))
        b = brazo_mod.BrazoSesion()
        with mock.patch.object(brazo_mod, "_orden", ordenes):
            r = asyncio.run(b._sistema_temporizadores())
            self.assertIn("Tienes 2 temporizadores", r["texto"])
            self.assertIn("el de 5 min, faltan 3 min", r["texto"])
            r = asyncio.run(b._sistema_quitar_temporizador())
            self.assertFalse(r["ok"])
            self.assertIn("¿Cuál quito?", r["texto"])
            r = asyncio.run(b._sistema_quitar_temporizador(que="10 minutos"))
            self.assertTrue(r["ok"], r)
            self.assertIn(("systemctl", "--user", "stop", f"markai-temporizador-{fin + 400}-600.timer"), ordenes.dadas)
            self.assertEqual(r["deshacer"]["accion"], "temporizador")
            r = asyncio.run(b._sistema_quitar_recordatorio(que="el temporizador de 5 minutos"))
            self.assertIn("Quitado el temporizador de 5 min", r["texto"])
        ordenes = Ordenes(lambda argv: (0, ""))
        with mock.patch.object(brazo_mod, "_orden", ordenes):
            self.assertEqual(asyncio.run(b._sistema_temporizadores())["texto"], "No tienes ningún temporizador puesto.")

    def test_frases(self):
        self.assertEqual(ruta("¿cuánto falta?"), ("sistema", "temporizadores", {}))
        self.assertEqual(ruta("cuánto le queda al temporizador"), ("sistema", "temporizadores", {}))
        self.assertEqual(ruta("quita el temporizador"), ("sistema", "quitar_temporizador", {"que": ""}))
        self.assertEqual(ruta("cancela todos los temporizadores"), ("sistema", "quitar_temporizador", {"que": "todos"}))
        self.assertEqual(ruta("pon un temporizador de 5 minutos"), ("sistema", "temporizador", {"segundos": "300"}))


class BuscarPorFecha(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp()).resolve()
        (self.casa / "Documentos").mkdir()
        self.ahora = datetime.datetime.now()

    def poner(self, nombre, dias, texto="x"):
        p = self.casa / "Documentos" / nombre
        if p.suffix == ".docx":
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/'
                           f'2006/main"><w:body><w:p><w:r><w:t>{texto}</w:t></w:r></w:p></w:body></w:document>')
        else:
            p.write_text(texto)
        t = (self.ahora - datetime.timedelta(days=dias)).timestamp()
        os.utime(p, (t, t))

    def test_de_ayer_el_ultimo_y_por_dentro(self):
        self.poner("hoy.odt", 0)
        self.poner("informe.docx", 1, "el presupuesto del colegio")
        self.poner("foto.png", 1)
        self.poner("viejo.pdf", 20)
        r = herramientas.buscar(self.casa, "el documento de ayer", ahora=self.ahora)
        self.assertEqual(r.texto.splitlines()[0].split(":")[0], "Documentos/informe.docx")
        self.assertIn("(ayer, ", r.texto)
        self.assertNotIn("foto.png", r.texto)
        r = herramientas.buscar(self.casa, "el último documento", ahora=self.ahora)
        self.assertEqual(r.texto.split(":")[0], "Documentos/hoy.odt")
        self.assertEqual(len(r.texto.splitlines()), 1)
        r = herramientas.buscar(self.casa, "presupuesto", ahora=self.ahora)   # dentro de un .docx
        self.assertIn("Documentos/informe.docx", r.texto)
        r = herramientas.buscar(self.casa, "el PDF de la semana pasada", ahora=self.ahora)
        self.assertIn("No he encontrado nada de la semana pasada", r.texto)

    def test_frases(self):
        self.assertEqual(ruta("búscame el documento de ayer"), ("archivos", "buscar", {"texto": "el documento de ayer"}))
        self.assertEqual(ruta("el último documento"), ("archivos", "buscar", {"texto": "el ultimo documento"}))
        self.assertEqual(ruta("busca el PDF de la semana pasada"),
                         ("archivos", "buscar", {"texto": "el pdf de la semana pasada"}))


class SinListoFalso(unittest.TestCase):
    def test_volumen_silenciado(self):
        estado = {"mudo": True, "nivel": 0.5}

        def responder(argv):
            if argv[1] == "get-volume":
                return 0, f"Volume: {estado['nivel']:.2f}" + (" [MUTED]" if estado["mudo"] else "")
            if argv[1] == "set-mute":
                estado["mudo"] = argv[-1] == "1"
            elif argv[1] == "set-volume":
                estado["nivel"] = min(1.0, estado["nivel"] + 0.05)
            return 0, ""
        ordenes = Ordenes(responder)
        with mock.patch.object(brazo_mod, "_orden", ordenes):
            r = asyncio.run(brazo_mod.BrazoSesion()._sistema_volumen(modo="subir"))
        self.assertEqual(r["texto"], "Quité el silencio. Volumen al 55 %.")
        self.assertIn(("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"), ordenes.dadas)
        self.assertIn("-l", next(a for a in ordenes.dadas if a[1] == "set-volume"))
        # al bajar no se quita el silencio, pero se dice
        estado["mudo"] = True
        with mock.patch.object(brazo_mod, "_orden", ordenes):
            r = asyncio.run(brazo_mod.BrazoSesion()._sistema_volumen(modo="bajar"))
        self.assertIn("El sonido está silenciado", r["texto"])

    def test_brillo_sin_pantalla_que_lo_deje(self):
        ordenes = Ordenes(lambda argv: (1, "") if argv[0] in ("gdbus", "brightnessctl") else (0, ""))
        with mock.patch.object(brazo_mod, "_orden", ordenes):
            r = asyncio.run(brazo_mod.BrazoSesion()._sistema_brillo(modo="subir"))
        self.assertFalse(r["ok"])
        self.assertNotIn("Listo", r["texto"])
        self.assertIn("botones del monitor", r["texto"])
        self.assertFalse(any("invokeShortcut" in a for a in ordenes.dadas))   # ni se tocó la tecla a ciegas


if __name__ == "__main__":
    unittest.main()
