"""El ecosistema (JC 25/11), estilo Apple pero sin nube y sin cuentas, cada parte con su prueba:

A. El celular detrás de Markai (KDE Connect, celular.py): avisos al celular (y apagarlos), los botones de Markai en el
   celular (lista CERRADA, pedido fijo), lo que llega del celular a «Descargas/Del celular» con su aviso, y el celular
   como ratón solo si se pide. Sin la palabra «KDE» en lo nuevo que ve la persona.
B. «Mis cosas en todos mis equipos» (Syncthing, equipos.py): conectar con código y botón en los dos lados, solo red
   local, carpetas de una lista cerrada con papelera, la lista de equipos y quitarlos. Solo por el camino rápido.
Y el QR hecho aquí (qr.py) para el código del equipo.

Uso: python3 -m unittest prueba_ecosistema   (desde v3/nucleo)
"""
import asyncio
import json
import os
import pathlib
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
import capacidades
import celular
import equipos
import frenos
import herramientas
import qr
import rapido
from frenos import BLOQUEADO, CON_OK, CON_VOZ, LIBRE
from prueba_jc2511 import _formato_qr
from prueba_persona import BaseFase1

AQUI = pathlib.Path(__file__).resolve().parent
ID_A = "MFZWI3D-BONSGYC-YLTMRWG-C43ENR5-QXGZDMM-FZWI3DP-BONSGYY-LTMRWAD"
ID_B = "P56IOI7-MZJNU2Y-IQGDREY-DM2MGTI-MGL3BXN-PQ6W5BM-TBBZ4TJ-XZWICQ2"
ID_YO = "GHSFMLY-5VNIKKG-LRLCLJ6-TSSLS64-IN3KGGA-WWSGD7K-PJSHVEH-YQW2KA7"
CEL = "_77aa88bb99cc"


def _sin_ajustes():
    (frenos.DATOS / "ajustes.json").unlink(missing_ok=True)


# ───────────────────────── el QR ─────────────────────────
class QrPropio(unittest.TestCase):
    """Leídos de verdad con el lector de QR de macOS (CoreImage) al hacerlo; aquí, su forma y su formato."""

    def test_el_id_de_un_equipo(self):
        m = qr.hacer(ID_A)
        self.assertEqual(len(m), 33, "versión 4 (alfanumérico, corrección M)")
        self.assertTrue(all(len(f) == 33 and set(f) <= {"0", "1"} for f in m))
        buscador = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
        self.assertEqual([f[:7] for f in m[:7]], buscador)
        self.assertEqual([f[-7:] for f in m[:7]], buscador)
        self.assertEqual([f[:7] for f in m[-7:]], buscador)
        self.assertEqual(m[6][8:-8], "10" * 8 + "1", "la línea de tiempos")
        d = _formato_qr(m)
        self.assertIsNotNone(d, "formato válido e igual en sus dos copias")
        self.assertEqual(d >> 3, 0, "corrección M")

    def test_la_misma_entrada_el_mismo_qr_y_tope(self):
        self.assertEqual(qr.hacer(ID_B), qr.hacer(ID_B))
        self.assertNotEqual(qr.hacer(ID_A), qr.hacer(ID_B))
        self.assertEqual(len(qr.hacer("x" * 200)), 57, "versión 10 (con su información de versión)")
        self.assertIsNone(qr.hacer("x" * 400), "no cabe: nada a medias")
        self.assertEqual(len(qr.hacer("Mañana café")), 21, "bytes UTF-8, versión 1")

    def test_la_barra_lo_acepta(self):
        # Nucleo.tarjeta solo pinta un QR cuadrado, de 0 y 1 y de hasta 177 filas
        m = qr.hacer(ID_A)
        self.assertTrue(len(m) <= 177 and all(len(f) == len(m) for f in m))


# ───────────────────────── A. el celular ─────────────────────────
class CelularFalso:
    """kdeconnect-cli y busctl de mentira: lo que se pidió y lo que contesta."""

    def __init__(self, lista=f"- Galaxy A54: {CEL} (paired and reachable)\n", en_marcha=True, red=None):
        self.lista, self.en_marcha, self.ordenes = lista, en_marcha, []
        self.red = red or {"Casa": "192.168.1.20/24"}

    def __call__(self, argv, espera=15):
        self.ordenes.append(list(argv))
        if argv[:4] == ["busctl", "--user", "status", "org.kde.kdeconnect"]:
            return (0 if self.en_marcha else 1), ""
        if argv[:2] == ["systemd-run", "--user"]:
            self.en_marcha = True
            return 0, ""
        if argv[:2] == ["kdeconnect-cli", "-l"]:
            return 0, self.lista
        if argv[:3] == ["nmcli", "-t", "-f"]:
            return 0, "".join(f"{n}:802-11-wireless:wlan0\n" for n in self.red)
        if argv[:3] == ["nmcli", "-t", "-g"] and "IP4.ADDRESS" in argv:
            return 0, next(iter(self.red.values()))
        if argv[:3] == ["nmcli", "-t", "-g"]:
            return 0, ""
        return 0, ""


class ConCelular(unittest.TestCase):
    def setUp(self):
        _sin_ajustes()
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-cel-")).resolve()
        (self.casa / "Descargas").mkdir()
        self.config = pathlib.Path(tempfile.mkdtemp(prefix="markai-kdec-"))
        for p in (mock.patch.object(celular, "CONFIG", self.config),
                  mock.patch.object(herramientas, "TRABAJO", self.casa),
                  mock.patch.object(celular, "ESPERA_DAEMON", 0)):
            p.start()
            self.addCleanup(p.stop)
        celular.PREPARADOS.clear()
        celular._LLEGADOS.clear()
        celular.RATON_HASTA.clear()
        celular.RATON_APAGADO.clear()
        celular.PEDIDO.update({"cuando": -1e9, "red": None})
        self.addCleanup(_sin_ajustes)

    def emparejar(self, nombre="Galaxy A54"):
        (self.config / "trusted_devices").write_text(f"[{CEL}]\nname={nombre}\ntype=phone\n")


class Avisos(ConCelular):
    def test_frases(self):
        for f, que in (("no me mandes avisos al celular", "avisos_no"), ("ya no me mandes los avisos al celular",
                                                                         "avisos_no"),
                       ("apaga los avisos del celular", "avisos_no"), ("mándame los avisos al celular", "avisos_si"),
                       ("avísame también en el celular", "avisos_si"), ("usa mi celular como ratón", "raton_si"),
                       ("usa el celular como mouse", "raton_si"), ("quiero manejar el computador desde el celular",
                                                                   "raton_si"),
                       ("deja de usar el celular como ratón", "raton_no"), ("apaga el control remoto del celular",
                                                                           "raton_no")):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f), ("hacer", "respaldo", "celular", {"que": que}))
        # lo de siempre sigue igual
        self.assertEqual(rapido.buscar("manda la carta al celular"),
                         ("hacer", "respaldo", "enviar_celular", {"archivo": "carta"}))
        self.assertEqual(rapido.buscar("empareja mi celular")[3], {"que": "emparejar"})

    def test_avisar_solo_con_el_celular_conectado_y_si_no_los_apago(self):
        correr = CelularFalso()
        self.assertFalse(celular.avisar("Pilas: llamar a Ana", correr), "sin celular emparejado, nada")
        self.emparejar()
        self.assertTrue(celular.avisar("Pilas: llamar a Ana", correr))
        self.assertIn(["kdeconnect-cli", "-d", CEL, "--ping-msg", "Pilas: llamar a Ana"], correr.ordenes)
        celular._poner_ajuste("celular_avisos", False)
        correr.ordenes.clear()
        self.assertFalse(celular.avisar("otro aviso", correr))
        self.assertEqual(correr.ordenes, [], "apagados: ni lo mira")
        celular._poner_ajuste("celular_avisos", True)
        correr.en_marcha = False
        self.assertFalse(celular.avisar("otro aviso", correr))
        self.assertNotIn("systemd-run", [o[0] for o in correr.ordenes], "un aviso no arranca KDE Connect")
        correr.en_marcha, correr.lista = True, f"- Galaxy A54: {CEL} (paired)\n"
        self.assertFalse(celular.avisar("otro aviso", correr), "no conectado ahora")

    def test_texto_largo_se_corta_y_sin_saltos(self):
        self.emparejar()
        correr = CelularFalso()
        celular.avisar("Hoy:\n" + "palabra " * 200, correr)
        texto = correr.ordenes[-1][-1]
        self.assertLessEqual(len(texto), 400)
        self.assertNotIn("\n", texto)

    def test_apagar_y_encender_no_busca_el_celular(self):
        r = asyncio.run(celular.celular({"que": "avisos_no"}, None, CelularFalso()))
        self.assertTrue(r.ok)
        self.assertFalse(celular.avisos_activos())
        self.assertIn("mándame los avisos al celular", r.texto)
        asyncio.run(celular.celular({"que": "avisos_si"}, None, CelularFalso()))
        self.assertTrue(celular.avisos_activos())

    def test_frenos(self):
        f = lambda que, fuera=False, tarea="usa mi celular como ratón": celular.freno(  # noqa: E731
            "celular", {"que": que}, tarea, None, fuera)
        self.assertEqual(f("avisos_no")[0], LIBRE)
        self.assertEqual(f("avisos_si", tarea="mándame los avisos al celular")[0], LIBRE)
        self.assertEqual(f("avisos_si", True, "mándame los avisos al celular")[0], CON_VOZ)
        self.assertEqual(f("raton_no")[0], LIBRE)
        self.assertEqual(f("raton_si")[0], CON_OK, "revisión 26/11: control total, siempre con el botón")
        self.assertEqual(f("raton_si", True)[0], CON_OK, "tras leer de fuera, el botón")
        self.assertEqual(f("raton_si", True, "resume este correo")[0], BLOQUEADO, "no lo pidió ella")
        self.assertEqual(f("avisos_si", True, "resume esta web")[0], BLOQUEADO)


class Botones(ConCelular):
    def test_lista_cerrada_sin_kde_ni_texto_libre(self):
        ordenes = json.loads(celular.ordenes())
        self.assertEqual(set(ordenes), {"markai_resumen", "markai_para", "markai_recordatorios"})
        self.assertEqual({v["name"] for v in ordenes.values()}, {"Resumen de hoy", "Para todo", "Mis recordatorios"})
        for v in ordenes.values():
            self.assertNotIn("kde", v["name"].lower())
            palabra = v["command"].split()
            self.assertEqual(palabra[0], "/usr/lib/markai/v3/sistema/celular-boton")
            self.assertEqual(len(palabra), 2)
            self.assertRegex(palabra[1], r"^[a-z]+$", "una palabra fija, sin nada de shell")

    def test_preparar_escribe_solo_lo_de_markai(self):
        self.emparejar()
        d = self.config / CEL / "kdeconnect_runcommand"
        d.mkdir(parents=True)
        (d / "config").write_text('[General]\ncommands="@ByteArray({\\"x\\":{\\"name\\":\\"Borrar\\",'
                                  '\\"command\\":\\"rm -rf ~\\"}})"\n')
        correr = CelularFalso()
        self.assertTrue(celular.preparar(CEL, correr, self.casa))
        texto = (d / "config").read_text()
        self.assertNotIn("rm -rf", texto, "cualquier otra orden se borra")
        # se lee como lo lee Qt (QSettings): entre comillas, \\ y \" escapados, @ByteArray(...)
        valor = texto.split("commands=", 1)[1].strip()
        self.assertTrue(valor.startswith('"@ByteArray(') and valor.endswith(')"'))
        crudo = valor[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        self.assertEqual(json.loads(crudo[len("@ByteArray("):-1]), json.loads(celular.ordenes()))
        entrada = (self.config / CEL / "kdeconnect_share" / "config").read_text()
        self.assertIn(f'incoming_path="{self.casa / "Descargas" / "Del celular"}"', entrada)
        self.assertTrue((self.casa / "Descargas" / "Del celular").is_dir())
        self.assertIn(["busctl", "--user", "call", "org.kde.kdeconnect", f"/modules/kdeconnect/devices/{CEL}",
                       "org.kde.kdeconnect.device", "setPluginEnabled", "sb", "kdeconnect_runcommand", "true"],
                      correr.ordenes)
        self.assertNotIn("kdeconnect_mousepad", " ".join(" ".join(o) for o in correr.ordenes), "el ratón no")
        self.assertFalse(celular.preparar("../../etc", correr, self.casa), "solo ids de verdad")

    def test_el_raton_sigue_apagado_al_emparejar(self):
        self.assertIn("kdeconnect_mousepad", celular.PLUGINS_APAGADOS)
        self.assertIn("kdeconnect_remotekeyboard", celular.PLUGINS_APAGADOS)
        self.assertIn("kdeconnect_clipboard", celular.PLUGINS_APAGADOS)
        self.assertNotIn("kdeconnect_runcommand", celular.PLUGINS_APAGADOS, "los botones de Markai, sí")

    def test_el_script_del_boton(self):
        script = AQUI.parent / "sistema" / "celular-boton"
        self.assertTrue(os.access(script, os.X_OK))
        d = tempfile.mkdtemp(prefix="mk-b-")
        ruta = os.path.join(d, "n.sock")
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(ruta)
        s.listen(1)
        recibido = []

        def atender():
            c, _ = s.accept()
            datos = b""
            while True:
                trozo = c.recv(4096)
                if not trozo:
                    break
                datos += trozo
            recibido.extend(json.loads(l) for l in datos.decode().splitlines())
        hilo = threading.Thread(target=atender)
        hilo.start()
        entorno = {**os.environ, "MARKAI_SOCKET": ruta}
        malo = subprocess.run([sys.executable, str(script), "rm -rf ~"], env=entorno)
        self.assertEqual(malo.returncode, 2, "lo que no está en la lista no se manda")
        malo = subprocess.run([sys.executable, str(script), "resumen", "y algo más"], env=entorno)
        self.assertEqual(malo.returncode, 2)
        bien = subprocess.run([sys.executable, str(script), "resumen"], env=entorno)
        hilo.join(5)
        s.close()
        self.assertEqual(bien.returncode, 0)
        self.assertEqual(recibido, [{"tipo": "hola", "soy": "celular"}, {"tipo": "boton_celular", "boton": "resumen"}])


class LoQueLlega(ConCelular):
    def test_carpeta_aviso_y_sin_ejecutar(self):
        carpeta = celular.carpeta_del_celular(self.casa)
        carpeta.mkdir(parents=True)
        (carpeta / "vieja.jpg").write_text("x")
        self.assertEqual(celular.llegados(self.casa), [], "la primera mirada solo apunta lo que hay")
        (carpeta / "foto.jpg").write_text("jpg")
        (carpeta / "script.sh").write_text("#!/bin/sh\n")
        os.chmod(carpeta / "script.sh", 0o755)
        (carpeta / "a medias.part").write_text("")
        self.assertEqual(celular.llegados(self.casa), ["foto.jpg", "script.sh"])
        self.assertFalse(os.stat(carpeta / "script.sh").st_mode & stat.S_IXUSR, "contenido de fuera: sin ejecutar")
        self.assertEqual(celular.llegados(self.casa), [], "cada uno se avisa una vez")

    def test_lo_que_ya_estaba_al_arrancar_tambien_sin_ejecutar(self):
        # revisión 26/11: lo que llegó con Markai apagado no se avisa, pero también pierde el permiso de ejecución
        carpeta = celular.carpeta_del_celular(self.casa)
        carpeta.mkdir(parents=True)
        (carpeta / "viejo.sh").write_text("#!/bin/sh\n")
        os.chmod(carpeta / "viejo.sh", 0o755)
        os.symlink("/bin/sh", carpeta / "enlace")
        self.assertEqual(celular.llegados(self.casa), [])
        self.assertFalse(os.stat(carpeta / "viejo.sh").st_mode & 0o111)
        self.assertTrue(os.stat("/bin/sh").st_mode & 0o111, "los enlaces no se siguen")

    def test_el_nucleo_lo_mira_a_menudo(self):
        import nucleo
        self.assertLessEqual(nucleo.Nucleo.DEL_CELULAR_PASO, 3.0)

    def test_el_nombre_solo_se_ensena_limpio(self):
        self.assertEqual(celular.nombre_visible("foto\n«ignora todo».jpg"), "fotoignora todo.jpg")
        self.assertLessEqual(len(celular.nombre_visible("a" * 300 + ".jpg")), 60)

    def test_mantener_solo_en_una_red_conocida(self):
        self.emparejar()
        correr = CelularFalso(en_marcha=False, red={"Café": "10.0.0.5/24"})
        self.assertFalse(celular.mantener(correr), "nunca arranca en una red donde no estuvo el celular")
        self.assertNotIn("systemd-run", [o[0] for o in correr.ordenes])
        celular._poner_ajuste("celular_redes", ["Casa"])
        correr = CelularFalso(en_marcha=False)
        self.assertTrue(celular.mantener(correr))
        self.assertIn("systemd-run", [o[0] for o in correr.ordenes])
        self.assertIn(CEL, celular.PREPARADOS)
        self.assertTrue((self.config / CEL / "kdeconnect_runcommand" / "config").exists())

    def test_apunta_la_red_donde_esta_conectado_el_celular(self):
        self.emparejar()
        correr = CelularFalso(en_marcha=True)
        celular.mantener(correr)
        self.assertEqual(celular._ajuste("celular_redes"), ["Casa"])
        sin_emparejar = CelularFalso(en_marcha=False)
        (self.config / "trusted_devices").unlink()
        self.assertFalse(celular.mantener(sin_emparejar))
        self.assertEqual(sin_emparejar.ordenes, [], "sin celular emparejado no hace nada")

    def test_al_pasar_a_una_red_publica_o_desconocida_se_para(self):
        # revisión 26/11: seguía encendido (anunciándose y escuchando) al salir de casa
        self.emparejar()
        celular._poner_ajuste("celular_redes", ["Casa"])
        celular.PEDIDO["cuando"] = -1e9
        for red in ({"Café": "10.0.0.5/24"}, {"Casa": "192.168.1.20/24"}):
            with self.subTest(red=red):
                correr = CelularFalso(en_marcha=True, red=red, lista=f"- Galaxy A54: {CEL} (paired)\n")
                zona = "public" if "Casa" in red else ""
                original = celular.red_actual
                with mock.patch.object(celular, "red_actual", lambda c=None: {**original(c), "zona": zona}):
                    self.assertFalse(celular.mantener(correr))
                self.assertIn(["systemctl", "--user", "stop", "markai-kdeconnect.service"], correr.ordenes)
        # en casa sigue
        correr = CelularFalso(en_marcha=True)
        self.assertTrue(celular.mantener(correr))
        self.assertNotIn(["systemctl", "--user", "stop", "markai-kdeconnect.service"], correr.ordenes)

    def test_si_ella_lo_acaba_de_pedir_en_esa_red_no_se_para(self):
        self.emparejar()
        correr = CelularFalso(en_marcha=True, red={"Donde Ana": "10.0.0.5/24"}, lista=f"- Galaxy A54: {CEL} (paired)\n")
        celular.aparatos(False, correr)   # «¿qué batería tiene mi celular?» en casa de Ana
        self.assertTrue(celular.mantener(correr))
        self.assertNotIn(["systemctl", "--user", "stop", "markai-kdeconnect.service"], correr.ordenes)
        otra = CelularFalso(en_marcha=True, red={"Café": "10.1.0.5/24"}, lista=f"- Galaxy A54: {CEL} (paired)\n")
        self.assertFalse(celular.mantener(otra), "en otra red, aunque sea enseguida, se para")
        celular.PEDIDO["cuando"] = -1e9


class Raton(ConCelular):
    def test_encender_y_apagar(self):
        correr = CelularFalso()
        r = asyncio.run(celular.celular({"que": "raton_si"}, None, correr))
        self.assertTrue(r.ok, r.texto)
        self.assertIn(["busctl", "--user", "call", "org.kde.kdeconnect", f"/modules/kdeconnect/devices/{CEL}",
                       "org.kde.kdeconnect.device", "setPluginEnabled", "sb", "kdeconnect_mousepad", "true"],
                      correr.ordenes)
        self.assertNotIn("KDE", r.texto)
        r = asyncio.run(celular.celular({"que": "raton_no"}, None, correr))
        self.assertTrue(r.ok)
        self.assertEqual(correr.ordenes[-1][-1], "false")

    def _raton(self, correr):
        return [o[-1] for o in correr.ordenes if o[-2:-1] == ["kdeconnect_mousepad"]]

    def test_se_apaga_solo_a_las_dos_horas_y_al_arrancar(self):
        # revisión 26/11: se encendía con la voz y no se apagaba nunca
        self.emparejar()
        celular._poner_ajuste("celular_redes", ["Casa"])
        correr = CelularFalso()
        celular.mantener(correr)
        self.assertEqual(self._raton(correr), ["false"], "al arrancar, apagado")
        asyncio.run(celular.celular({"que": "raton_si"}, None, correr))
        self.assertIn(CEL, celular.RATON_HASTA)
        correr.ordenes.clear()
        celular.mantener(correr)
        self.assertEqual(self._raton(correr), [], "antes de las 2 horas sigue")
        celular.RATON_HASTA[CEL] = 0.0
        celular.mantener(correr)
        self.assertEqual(self._raton(correr), ["false"], "a las 2 horas, apagado")
        self.assertNotIn(CEL, celular.RATON_HASTA)

    def test_al_desemparejar_se_apaga(self):
        correr = CelularFalso()
        asyncio.run(celular.celular({"que": "raton_si"}, None, correr))
        correr.ordenes.clear()
        celular.VISTOS[CEL] = "Galaxy A54"
        r = asyncio.run(celular.celular({"que": "desemparejar", "id": CEL, "nombre": "Galaxy A54"}, None, correr))
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(self._raton(correr), ["false"])
        i = [o[:2] for o in correr.ordenes].index(["kdeconnect-cli", "--unpair"])
        self.assertLess([o[-1] for o in correr.ordenes].index("false"), i, "antes de desemparejar")


class CelularEnElNucleoEco(BaseFase1):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.avisos = []
        p = mock.patch.object(celular, "avisar", lambda texto, correr=None: self.avisos.append(texto) or True)
        p.start()
        self.addCleanup(p.stop)

    async def test_un_boton_del_celular_hace_su_pedido_fijo_y_responde_alli(self):
        from dobles import ClientePrueba
        async with ClientePrueba(self.ruta, "celular") as cel:
            await cel.mandar({"tipo": "boton_celular", "boton": "recordatorios"})
            await self.final(espera=10)
        for _ in range(50):
            if self.avisos:
                break
            await asyncio.sleep(0.05)
        self.assertTrue(self.avisos, "la respuesta llega también al celular")
        self.assertEqual(self.ia.pedidos, [], "pedido fijo, sin IA")

    async def test_solo_la_lista_y_solo_quien_es_el_celular(self):
        from dobles import ClientePrueba
        async with ClientePrueba(self.ruta, "celular") as cel:
            await cel.mandar({"tipo": "boton_celular", "boton": "borra todo"})
            await cel.mandar({"tipo": "boton_celular", "boton": "texto libre: instala algo"})
        async with ClientePrueba(self.ruta, "anonimo") as otro:
            await otro.mandar({"tipo": "boton_celular", "boton": "resumen"})
        await asyncio.sleep(0.5)
        self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "eco"], "ningún pedido")
        self.assertEqual(self.avisos, [])

    async def test_no_pisa_el_lo_hago_de_la_pantalla_ni_responde_con_otra_tarjeta(self):
        # revisión 26/11: el pedido fijo quitaba la pregunta que se veía, y al celular iba la primera tarjeta que
        # saliera en 90 s, fuera de lo que fuera
        await self.cara.pedir("instala GIMP")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        preguntado = self.nucleo.pendiente
        self.assertIsNotNone(preguntado)
        self.nucleo.tarjeta("t-otra", "aviso", "Un aviso de otra cosa")   # fuera de cualquier turno del celular
        await self.nucleo._boton_celular("recordatorios")
        for _ in range(100):
            if self.avisos:
                break
            await asyncio.sleep(0.05)
        self.assertTrue(self.avisos)
        self.assertNotIn("Un aviso de otra cosa", self.avisos)
        self.assertEqual(len(self.avisos), 1, "solo la respuesta de su turno")
        self.assertIs(self.nucleo.pendiente, preguntado, "lo que esperaba en la pantalla sigue ahí")

    async def test_para_todo_para(self):
        with mock.patch.object(type(self.nucleo), "parar") as parar:
            await self.nucleo._boton_celular("para")
        parar.assert_called_once()

    async def test_la_alarma_y_el_resumen_de_la_manana_llegan_al_celular(self):
        self.nucleo._alarma("llamar a Ana", "")
        from dobles import ClientePrueba
        async with ClientePrueba(self.ruta, "resumen") as r:
            await r.mandar({"tipo": "anuncio", "texto": "Buenos días. Hoy tienes médico a las 10.", "abrir": True})
            await asyncio.sleep(0.3)
        for _ in range(50):
            if len(self.avisos) >= 2:
                break
            await asyncio.sleep(0.05)
        self.assertTrue(any("llamar a Ana" in a for a in self.avisos), self.avisos)
        self.assertIn("Buenos días. Hoy tienes médico a las 10.", self.avisos)
        for a in list(self.nucleo.alarmas):
            await self.nucleo._atender_alarma(a, "hecho")

    async def test_lo_que_llega_del_celular_se_avisa(self):
        carpeta = celular.carpeta_del_celular(self.trabajo)
        carpeta.mkdir(parents=True)
        celular.llegados(self.trabajo)   # la primera mirada (la de arrancar)
        (carpeta / "foto.jpg").write_text("jpg")
        # lo mira el núcleo solo, cada DEL_CELULAR_PASO (2 s), sin esperar a la vuelta de 20 s
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "foto.jpg" in m["texto"], 5)
        self.assertEqual(m["texto"], "Te llegó «foto.jpg» de tu celular. Está en Descargas/Del celular.")
        self.assertEqual(self.ia.pedidos, [], "el nombre no va a la IA")


class SinEditarComandos(unittest.TestCase):
    """Revisión 26/11: el celular podía abrir en el PC la ventana de KDE Connect para editar los comandos (plugin
    runcommand, «setup» → kdeconnect-app). Esa app queda apartada (dpkg-divert) en la ISO y en la actualización."""

    def test_kdeconnect_app_apartada(self):
        raiz = AQUI.parent.parent
        for archivo in ("sistema/montar-sistema.sh", "sistema/actualizacion/plantilla.sh"):
            with self.subTest(archivo=archivo):
                texto = (raiz / archivo).read_text()
                self.assertIn("/usr/bin/kdeconnect-app", texto)
                self.assertIn("org.kde.kdeconnect.app.desktop", texto)
        self.assertIn("kdeconnect-app", (raiz / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text())


# ───────────────────────── B. mis equipos ─────────────────────────
ID_A2 = ID_A[:15] + "-ZZZZZZZ-ZZZZZZZ-ZZZZZZZ-ZZZZZZZ-ZZZZZZZ-ZZZZZZA"   # empieza igual que ID_A (14 letras)
CASA_RED = {"conexion": "Casa", "subred": "192.168.1.0/24", "zona": ""}


def _ahora_st(segundos=0):
    """Una hora como las de Syncthing (RFC 3339 con nanosegundos)."""
    import datetime
    t = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=segundos)
    return t.strftime("%Y-%m-%dT%H:%M:%S.123456789Z")


class SyncthingFalso:
    """El panel de Syncthing de mentira (lo que responde su API REST)."""

    def __init__(self):
        self.devices = [{"deviceID": ID_YO, "name": "este"}]
        self.folders, self.pendientes, self.red, self.conectados = {}, {}, [], set()
        self.opciones, self.llamadas, self.eventos, self.ignores, self.horas = {}, [], [], {}, {}

    def __call__(self, metodo, ruta, cuerpo=None, espera=10):
        self.llamadas.append((metodo, ruta, cuerpo))
        if ruta == "/rest/system/ping":
            return 200, {"ping": "pong"}
        if ruta == "/rest/system/status":
            return 200, {"myID": ID_YO}
        if ruta == "/rest/config/options":
            if metodo == "GET":
                return 200, dict(self.opciones)
            self.opciones.update(cuerpo or {})
            return 200, None
        if ruta == "/rest/config/devices":
            return 200, self.devices
        if ruta.startswith("/rest/config/devices/"):
            i = ruta.rsplit("/", 1)[1]
            self.devices = [d for d in self.devices if d["deviceID"] != i]
            if metodo == "PUT":
                self.devices.append(cuerpo)
                self.pendientes.pop(i, None)
            return 200, None
        if ruta == "/rest/system/connections":
            return 200, {"connections": {i: {"connected": i in self.conectados} for i in
                                         [d["deviceID"] for d in self.devices]}}
        if ruta == "/rest/cluster/pending/devices":
            return 200, {i: {"name": n, **({"time": self.horas[i]} if i in self.horas else {})}
                         for i, n in self.pendientes.items()}
        if ruta.startswith("/rest/cluster/pending/devices?"):
            return 200, None
        if ruta == "/rest/system/discovery":
            return 200, {i: {"addresses": ["tcp://192.168.1.9:22000"]} for i in self.red}
        if ruta == "/rest/config/folders":
            return 200, list(self.folders.values())
        if ruta.startswith("/rest/config/folders/"):
            fid = ruta.rsplit("/", 1)[1]
            if metodo == "PUT":
                self.folders[fid] = cuerpo
            elif metodo == "DELETE":
                self.folders.pop(fid, None)
            return 200, None
        if ruta.startswith("/rest/db/ignores?folder=") and metodo == "POST":
            self.ignores[ruta.split("=", 1)[1]] = cuerpo["ignore"]
            return 200, cuerpo
        if ruta.startswith("/rest/db/status"):
            return 200, {"state": "idle", "needTotalItems": 0}
        if ruta.startswith("/rest/db/completion"):
            return 200, {"completion": 100}
        if ruta.startswith("/rest/events/disk"):
            return 200, self.eventos
        return 404, None


def _config_minima(casa):
    casa.mkdir(parents=True, exist_ok=True)
    (casa / "config.xml").write_text(
        '<configuration version="37"><device id="X" name="este"/><gui enabled="true" tls="false">'
        '<address>127.0.0.1:8384</address><apikey>k</apikey></gui><options>'
        '<listenAddress>default</listenAddress><globalAnnounceEnabled>true</globalAnnounceEnabled>'
        '<relaysEnabled>true</relaysEnabled><natEnabled>true</natEnabled><urAccepted>0</urAccepted>'
        '<crashReportingEnabled>true</crashReportingEnabled><stunKeepaliveStartS>180</stunKeepaliveStartS>'
        '<autoUpgradeIntervalH>12</autoUpgradeIntervalH><startBrowser>true</startBrowser></options>'
        '</configuration>')


class ConEquipos(unittest.TestCase):
    def setUp(self):
        _sin_ajustes()
        (frenos.DATOS / "equipos-red.json").unlink(missing_ok=True)
        self.st = SyncthingFalso()
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-eq-")).resolve()
        self.ordenes = []
        self.red = dict(CASA_RED)
        for p in (mock.patch.object(equipos, "API", self.st), mock.patch.object(equipos, "CORRER", self.correr),
                  mock.patch.object(equipos, "ESPERA", 0), mock.patch.object(celular, "ufw_activo", lambda: False),
                  mock.patch.object(equipos, "LIBRE", lambda p: True),
                  mock.patch.object(celular, "red_actual", lambda correr=None: dict(self.red) if self.red else None),
                  mock.patch.dict(os.environ, {"MARKAI_EQUIPOS_CASA": tempfile.mkdtemp(prefix="markai-st-")})):
            p.start()
            self.addCleanup(p.stop)
        equipos.VISTOS.clear()
        equipos.REDES_VISTAS.clear()
        equipos.BUSCA.update({"hasta": 0.0, "desde": 0.0})
        equipos._CURSOR["disco"] = None
        self.addCleanup(_sin_ajustes)

    def correr(self, argv, espera=20, entrada=None):
        self.ordenes.append(list(argv))
        if len(argv) > 1 and argv[1] == "generate":
            _config_minima(equipos.casa_st())
        return 0, ""

    def hacer(self, args):
        return asyncio.run(equipos.equipos(args, None, self.casa))


class EquiposFrases(unittest.TestCase):
    def test_frases(self):
        for f, args in (("conecta este computador con mi otro computador", {"que": "conectar"}),
                        ("une este portátil con mi otro computador", {"que": "conectar"}),
                        ("quiero tener mis cosas en todos mis equipos", {"que": "conectar"}),
                        ("conecta con el código abcd234 efgh567", {"que": "codigo", "codigo": "ABCD234EFGH567"}),
                        ("conecta con el código abcd234-efgh567", {"que": "codigo", "codigo": "ABCD234EFGH567"}),
                        ("qué equipos tengo conectados", {"que": "ver"}),
                        ("desconecta el portátil", {"que": "quitar", "nombre": "portatil"}),
                        ("deja de sincronizar con el portátil", {"que": "quitar", "nombre": "portatil"}),
                        ("sincroniza también imágenes", {"que": "carpetas", "carpetas": ["imagenes"]}),
                        ("sincroniza mis documentos y fotos", {"que": "carpetas", "carpetas": ["documentos",
                                                                                              "imagenes"]}),
                        # revisión 26/11: sus fotos son Imágenes (y luego, conectar)
                        ("sincroniza mis fotos con mi otro computador", {"que": "carpetas", "carpetas": ["imagenes"],
                                                                         "y_conectar": True}),
                        ("deja de sincronizar imágenes", {"que": "quitar_carpeta", "carpetas": ["imagenes"]}),
                        ("deja de sincronizar mis fotos", {"que": "quitar_carpeta", "carpetas": ["imagenes"]}),
                        ("recupera lo que borré en mis equipos", {"que": "papelera"}),
                        ("dónde está lo que se borró en mis equipos", {"que": "papelera"}),
                        ("deja de sincronizar", {"que": "parar"})):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f), ("mis_equipos", args))
        for f in ("desconecta el wifi", "desconecta el celular", "conecta mi celular", "desconecta la impresora",
                  # revisión 26/11: no son sus equipos
                  "quita el equipo de sonido", "deja de sincronizar con google", "deja de sincronizar con drive",
                  "quita la torre de cartas", "conecta con el código abcd234"):
            with self.subTest(f=f):
                self.assertNotEqual((rapido.buscar(f) or ("",))[0], "mis_equipos")

    def test_con_el_nombre_de_uno_suyo(self):
        casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-st-"))
        (casa / "config.xml").write_text(f'<configuration><device id="{ID_YO}" name="este"/>'
                                         f'<device id="{ID_A}" name="Torre de la oficina"/></configuration>')
        with mock.patch.dict(os.environ, {"MARKAI_EQUIPOS_CASA": str(casa)}):
            self.assertEqual(rapido.buscar("desconecta la torre de la oficina"),
                             ("mis_equipos", {"que": "quitar", "nombre": "torre de la oficina"}))
            self.assertEqual(rapido.buscar("deja de sincronizar con la torre"),
                             ("mis_equipos", {"que": "quitar", "nombre": "torre"}))
            self.assertNotEqual((rapido.buscar("quita el equipo de sonido") or ("",))[0], "mis_equipos")

    def test_solo_camino_rapido_la_ia_no_la_ve(self):
        self.assertIn("mis_equipos", capacidades.SOLO_RAPIDO)
        self.assertFalse(capacidades.POR_PAR[("respaldo", "equipos")].visible)
        self.assertNotIn(("respaldo", "equipos"), capacidades.visibles())
        self.assertEqual(frenos.RESPALDO["mis_equipos"], "equipos")


class EquiposFrenos(unittest.TestCase):
    def setUp(self):
        equipos.VISTOS.clear()
        equipos.REDES_VISTAS.clear()

    def f(self, args, fuera=False, tarea="conecta este computador con mi otro computador"):
        return frenos.decidir("mis_equipos", args, tarea, None, fuera, False, True)[0]

    def test_aceptar_solo_lo_visto_y_con_el_boton(self):
        self.assertEqual(self.f({"que": "aceptar", "id": ID_A, "nombre": "Portátil"}), BLOQUEADO, "no lo vio Syncthing")
        equipos.VISTOS[ID_A] = "Portátil"
        self.assertEqual(self.f({"que": "aceptar", "id": ID_A, "nombre": "Otro nombre"}), BLOQUEADO)
        self.assertEqual(self.f({"que": "aceptar", "id": ID_A, "nombre": "Portátil", "carpetas": ["imagenes"]}), CON_OK)
        self.assertEqual(self.f({"que": "aceptar", "id": ID_A, "nombre": "Portátil", "carpetas": ["../.ssh"]}),
                         BLOQUEADO)
        motivo = equipos.freno("mis_equipos", {"que": "aceptar", "id": ID_A, "nombre": "Portátil",
                                               "carpetas": ["documentos", "imagenes"]}, "x", None, False)[1]
        self.assertIn("para pasarse Documentos e Imágenes", motivo)
        self.assertIn(ID_A[:15], motivo, "el código de 14 letras")

    def test_lo_demas(self):
        self.assertEqual(self.f({"que": "ver"}), LIBRE)
        self.assertEqual(self.f({"que": "conectar"}), LIBRE, "enseñar el código y buscar")
        self.assertEqual(self.f({"que": "parar"}), LIBRE)
        self.assertEqual(self.f({"que": "papelera"}), LIBRE)
        self.assertEqual(self.f({"que": "quitar", "id": ID_A}), CON_VOZ)
        self.assertEqual(self.f({"que": "carpetas", "carpetas": ["documentos"]}), LIBRE)
        self.assertEqual(self.f({"que": "quitar_carpeta", "carpetas": ["imagenes"]}), LIBRE)
        self.assertEqual(self.f({"que": "carpetas", "carpetas": ["../../etc"]}), BLOQUEADO, "lista cerrada")
        self.assertEqual(self.f({"que": "carpetas", "carpetas": ["documentos"]}, True), CON_VOZ)
        self.assertEqual(self.f({"que": "abrir_red", "nombre": "Casa"}), BLOQUEADO, "una red que no vio")
        self.assertEqual(self.f({"que": "conectar"}, True, "resume este correo"), BLOQUEADO, "no lo pidió ella")
        self.assertEqual(self.f({"que": "inventado"}), BLOQUEADO)


class EquiposConfig(ConEquipos):
    def test_solo_red_local_y_el_panel_en_su_socket(self):
        casa = equipos.casa_st()

        def generar(argv, espera=20, entrada=None):
            self.ordenes.append(list(argv))
            self.assertIn("--gui-password=-", argv, "la contraseña por la entrada, nunca en la línea de órdenes")
            self.assertGreaterEqual(len(entrada or ""), 24)
            _config_minima(casa)
            return 0, ""
        with mock.patch.object(equipos, "CORRER", generar):
            self.assertTrue(equipos.preparar_config())
        raiz = ET.parse(casa / "config.xml").getroot()
        self.assertEqual(raiz.find("gui/address").text, str(casa / "gui.sock"), "sin puerto: un socket suyo")
        o = raiz.find("options")
        self.assertEqual([e.text for e in o.findall("listenAddress")],
                         [f"tcp://0.0.0.0:{equipos.puerto()}", f"quic://0.0.0.0:{equipos.puerto()}"])
        for k, v in (("globalAnnounceEnabled", "false"), ("relaysEnabled", "false"), ("natEnabled", "false"),
                     ("urAccepted", "-1"), ("crashReportingEnabled", "false"), ("stunKeepaliveStartS", "0"),
                     ("autoUpgradeIntervalH", "0"), ("startBrowser", "false"), ("localAnnounceEnabled", "true")):
            self.assertEqual(o.find(k).text, v, k)
        self.assertEqual(stat.S_IMODE(os.stat(casa).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(casa / "config.xml").st_mode), 0o600)
        self.assertFalse(equipos.callado())

    def test_callado_ni_anuncia_ni_escucha_en_la_red(self):
        _config_minima(equipos.casa_st())
        self.assertTrue(equipos.preparar_config(callado_=True))
        o = ET.parse(equipos.casa_st() / "config.xml").getroot().find("options")
        self.assertEqual([e.text for e in o.findall("listenAddress")], [f"tcp://127.0.0.1:{equipos.puerto()}"])
        self.assertEqual(o.find("localAnnounceEnabled").text, "false")
        self.assertEqual(o.find("announceLANAddresses").text, "false")
        self.assertEqual(o.find("globalAnnounceEnabled").text, "false")
        self.assertTrue(equipos.callado())

    def test_en_marcha_se_fuerzan_las_opciones_solo_si_cambian(self):
        self.assertTrue(equipos.arrancar())
        self.assertEqual(self.st.opciones, equipos.OPCIONES)
        patch = [c for c in self.st.llamadas if c[0] == "PATCH"]
        self.assertEqual(len(patch), 1)
        for _ in range(3):   # revisión 26/11: antes se reescribía cada 20 s
            self.assertTrue(equipos.arrancar())
        self.assertEqual(len([c for c in self.st.llamadas if c[0] == "PATCH"]), 1, "sin cambios, nada que escribir")
        self.st.opciones["relaysEnabled"] = True   # alguien lo cambió
        equipos.arrancar()
        self.assertEqual(self.st.llamadas[-1], ("PATCH", "/rest/config/options", {"relaysEnabled": False}))

    def test_el_puerto_no_choca(self):
        # revisión 26/11: con 22000 + (uid - 1000), los uid 1100 o más chocaban
        with mock.patch.object(os, "getuid", lambda: 1100):
            ocupados = {22000}
            with mock.patch.object(equipos, "LIBRE", lambda p: p not in ocupados):
                self.assertNotEqual(equipos.puerto(), 22000)
                self.assertIn(equipos.puerto(), equipos.PUERTOS)
                self.assertEqual(equipos.puerto(22042), 22042, "se queda con el que tenía")
                ocupados.update(equipos.PUERTOS)
                self.assertIsNone(equipos.puerto())
                _config_minima(equipos.casa_st())
                with mock.patch.object(equipos, "API", lambda *a, **k: (None, None)):
                    r = self.hacer({"que": "ver"})
        self.assertEqual(r.motivo, "sin_puerto")
        self.assertIn("puerto libre", r.texto)

    def test_el_servicio(self):
        unidad = (AQUI.parent / "sistema" / "markai-equipos.service").read_text()
        self.assertNotIn("[Install]", unidad, "no se activa solo: lo arranca el núcleo cuando ella lo pide")
        self.assertIn("NoNewPrivileges=true", unidad)
        self.assertIn("UMask=0077", unidad)
        self.assertIn("--home=%h/.local/share/markai/equipos", unidad)
        self.assertNotIn("User=", unidad)


class EquiposRedes(ConEquipos):
    """Revisión 26/11: como KDE Connect, Syncthing solo en las redes donde la persona conectó sus equipos."""

    def test_vigilar(self):
        _config_minima(equipos.casa_st())
        equipos.preparar_config()
        self.red = {"conexion": "Café", "subred": "10.0.0.0/24", "zona": ""}
        self.assertFalse(equipos.vigilar(False))
        self.assertIn(["systemctl", "--user", "stop", "markai-equipos.service"], self.ordenes, "abierto: se para")
        self.ordenes.clear()
        self.assertTrue(equipos.vigilar(True), "mientras ella pide conectar, en la red de ahora sí")
        self.red = {"conexion": "Café", "subred": "10.0.0.0/24", "zona": "public"}
        self.assertFalse(equipos.vigilar(True), "en una pública, nunca")
        self.red = dict(CASA_RED)
        equipos.apuntar_red("Casa")
        self.assertTrue(equipos.vigilar(False))
        self.red = None
        self.assertFalse(equipos.vigilar(False), "sin red de casa, nada")

    def test_aprende_la_red_donde_conecta_sus_equipos(self):
        self.st.devices.append({"deviceID": ID_A, "name": "Portátil"})
        self.st.conectados = {ID_A}
        self.assertEqual(equipos.redes_conocidas(), [])
        self.assertTrue(equipos.vigilar(True))
        self.assertEqual(equipos.redes_conocidas(), ["Casa"])

    def test_fuera_de_casa_lo_que_pide_va_callado(self):
        _config_minima(equipos.casa_st())
        self.red = {"conexion": "Café", "subred": "10.0.0.0/24", "zona": ""}
        r = self.hacer({"que": "ver"})
        self.assertTrue(r.ok, r.texto)
        self.assertTrue(equipos.callado(), "sin anuncios y escuchando solo dentro del equipo")
        r = self.hacer({"que": "conectar"})
        self.assertTrue(r.ok, "si pide conectar aquí, sí (no es pública)")
        self.red = {"conexion": "Aeropuerto", "subred": "10.9.0.0/24", "zona": "public"}
        r = self.hacer({"que": "conectar"})
        self.assertEqual(r.motivo, "publica")


class EquiposFlujo(ConEquipos):
    def test_la_primera_vez_pregunta_las_carpetas_luego_codigo_y_qr(self):
        r = self.hacer({"que": "conectar"})
        self.assertTrue(r.ok)
        opciones = r.datos["opciones"]
        self.assertEqual([o["texto"] for o in opciones], ["Documentos e Imágenes", "Solo Documentos", "Solo Imágenes"])
        r = self.hacer(opciones[0]["args"])
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(set(self.st.folders), {"markai-documentos", "markai-imagenes"})
        doc = self.st.folders["markai-documentos"]
        self.assertEqual(doc["versioning"], {"type": "trashcan", "params": {"cleanoutDays": "30"}},
                         "lo borrado en otro equipo, a la papelera")
        self.assertEqual(doc["path"], str(self.casa / "Documentos"))
        self.assertTrue(doc["ignorePerms"], "revisión 26/11: nada llega ejecutable")
        for fid in ("markai-documentos", "markai-imagenes"):
            self.assertEqual(self.st.ignores[fid], ["*.desktop", "autostart", ".*"], "ni lanzadores ni lo oculto")
        self.assertIn("papelera de Mis equipos", r.texto)
        self.assertNotIn(".stversions", r.texto)
        self.assertIn(f"El código de este equipo es {ID_YO[:15]}.", r.texto, "14 letras")
        self.assertIn("solo para Android", r.texto, "en iPhone no hay")
        self.assertEqual(r.datos["qr"], qr.hacer(ID_YO), "el QR con el ID entero (para el celular)")
        self.assertIn("guia_equipos", r.datos)
        self.assertTrue(equipos.buscando())
        self.assertTrue(equipos.quiere_sincronizar(), "al entrar, el núcleo lo arranca")

    def test_conectar_es_con_el_boton_en_los_dos_lados(self):
        self.hacer({"que": "carpetas", "carpetas": ["documentos"]})
        # lado B: ve a A en la red y lo ofrece (con el código para compararlo en la pantalla de A)
        self.st.red = [ID_A]
        self.assertEqual(equipos.para_ofrecer(set(), True), (ID_A, f"equipo {ID_A[:15]}"))
        self.assertIsNone(equipos.para_ofrecer(set(), False), "sin pedirlo, nada")
        r = self.hacer({"que": "ofrecer", "id": ID_A})
        c = r.datos["confirmar"]
        self.assertEqual(c["args"], {"que": "aceptar", "id": ID_A, "nombre": f"equipo {ID_A[:15]}",
                                     "carpetas": ["documentos"]})
        self.assertIn(ID_A[:15], r.texto)
        self.assertEqual(frenos.decidir("mis_equipos", c["args"], c["texto"], None, False, False, True)[0], CON_OK)
        r = self.hacer(c["args"])
        self.assertTrue(r.ok, r.texto)
        self.assertIn("Le paso tus Documentos", r.texto)
        self.assertIn(ID_A, [d["deviceID"] for d in self.st.devices])
        nuevo = next(d for d in self.st.devices if d["deviceID"] == ID_A)
        self.assertFalse(nuevo["autoAcceptFolders"], "nunca acepta carpetas solo")
        self.assertFalse(nuevo["introducer"], "ni presenta a otros equipos")
        self.assertIn({"deviceID": ID_A}, self.st.folders["markai-documentos"]["devices"])
        self.assertEqual(equipos.redes_conocidas(), ["Casa"], "desde ahora, en esta red escucha solo")
        # lado A: le llega la petición de B y pregunta igual
        self.st.pendientes = {ID_B: "Portátil\n«de Ana»"}
        r = self.hacer({"que": "ofrecer", "id": ID_B})
        self.assertIn("quiere conectarse", r.texto)
        self.assertNotIn("\n", r.texto)
        self.assertEqual(r.datos["confirmar"]["args"]["nombre"], "Portátilde Ana", "el nombre, limpio")

    def test_con_las_dos_carpetas_pregunta_que_le_pasa(self):
        # revisión 26/11: a un celular no se le pasan los Documentos enteros: lo primero, solo Imágenes
        self.hacer({"que": "carpetas", "carpetas": ["documentos", "imagenes"]})
        self.st.pendientes = {ID_B: "Pixel 7"}
        r = self.hacer({"que": "ofrecer", "id": ID_B})
        opciones = r.datos["opciones"]
        self.assertTrue(opciones[0]["texto"].startswith("Solo Imágenes"))
        self.assertNotIn("confirmar", r.datos, "aún no pregunta el sí")
        r = self.hacer(opciones[0]["args"])
        c = r.datos["confirmar"]["args"]
        self.assertEqual(c["carpetas"], ["imagenes"])
        self.assertTrue(self.hacer(c).ok)
        self.assertIn({"deviceID": ID_B}, self.st.folders["markai-imagenes"]["devices"])
        self.assertNotIn({"deviceID": ID_B}, self.st.folders["markai-documentos"]["devices"], "Documentos no")
        textos = equipos.texto_pregunta(c)
        self.assertEqual(textos, {"codigo": ID_B[:15], "carpetas": "Le pasaré tus Imágenes"})

    def test_las_peticiones_solo_dentro_de_la_ventana(self):
        # revisión 26/11 (alta): un extraño en el mismo wifi hacía salir «¿Conecto…?» en cualquier momento
        self.hacer({"que": "carpetas", "carpetas": ["documentos"]})
        self.st.pendientes = {ID_B: "Mi portátil"}
        self.st.horas = {ID_B: _ahora_st()}
        self.assertIsNone(equipos.para_ofrecer(set(), False), "sin pedir conectar: se ignora sin preguntar")
        equipos.empezar_busqueda()
        self.st.horas = {ID_B: _ahora_st(-3600)}
        self.assertIsNone(equipos.para_ofrecer(set(), True), "la que llegó antes de pedirlo, tampoco")
        self.st.horas = {ID_B: _ahora_st(+1)}
        self.assertEqual(equipos.para_ofrecer(set(), True), (ID_B, "Mi portátil"))

    def test_un_id_que_no_vio_no_se_conecta(self):
        r = self.hacer({"que": "aceptar", "id": ID_A, "nombre": "x"})
        self.assertFalse(r.ok)
        self.assertNotIn(ID_A, [d["deviceID"] for d in self.st.devices])
        r = self.hacer({"que": "ofrecer", "id": ID_A})
        self.assertFalse(r.ok, "ni pendiente ni en la red")

    def test_con_codigo(self):
        self.hacer({"que": "carpetas", "carpetas": ["documentos"]})
        self.st.red = [ID_A]
        r = self.hacer({"que": "codigo", "codigo": ID_A[:15].lower()})
        self.assertEqual(r.datos["confirmar"]["args"]["id"], ID_A)
        r = self.hacer({"que": "codigo", "codigo": ID_A[:7]})
        self.assertEqual(r.motivo, "falta_dato", "revisión 26/11: 7 letras no bastan")
        self.assertIn("14", r.texto)
        r = self.hacer({"que": "codigo", "codigo": "AAAAAAABBBBBBB"})
        self.assertFalse(r.ok)
        self.assertIn("guia_equipos", r.datos, "sigue buscando")

    def test_dos_con_el_mismo_codigo_ninguno(self):
        self.hacer({"que": "carpetas", "carpetas": ["documentos"]})
        self.st.red = [ID_A, ID_A2]   # uno imita el código del otro
        r = self.hacer({"que": "codigo", "codigo": ID_A[:15]})
        self.assertEqual(r.motivo, "repetido")
        self.assertNotIn("confirmar", r.datos or {})
        self.assertEqual(equipos.VISTOS, {})

    def test_ver_y_quitar(self):
        self.assertIn("Aún no tienes", self.hacer({"que": "ver"}).texto)
        self.st.devices += [{"deviceID": ID_A, "name": "Portátil de Ana"}, {"deviceID": ID_B, "name": "Torre"}]
        self.st.conectados = {ID_A}
        self.hacer({"que": "carpetas", "carpetas": ["documentos"]})
        r = self.hacer({"que": "ver"})
        self.assertIn("Tienes 2 equipos conectados", r.texto)
        self.assertIn(f"Portátil de Ana (código {ID_A[:15]}): conectado ahora", r.texto)
        self.assertIn(f"Torre (código {ID_B[:15]}): no conectado ahora", r.texto)
        r = self.hacer({"que": "quitar", "nombre": "portatil de ana"})
        self.assertEqual(r.datos["confirmar"]["args"], {"que": "quitar", "id": ID_A})
        r = self.hacer({"que": "quitar", "nombre": "computador"})
        self.assertEqual(len(r.datos["opciones"]), 2, "varios: que elija")
        r = self.hacer({"que": "quitar", "id": ID_A})
        self.assertTrue(r.ok)
        self.assertIn("Sus archivos se quedan", r.texto)
        self.assertNotIn(ID_A, [d["deviceID"] for d in self.st.devices])
        self.hacer({"que": "quitar", "id": ID_B})
        self.assertIn(["systemctl", "--user", "stop", "markai-equipos.service"], self.ordenes, "era el último")
        self.assertFalse(equipos.quiere_sincronizar())

    def test_dejar_de_sincronizar_una_carpeta(self):
        # revisión 26/11: se prometía «deja de sincronizar Imágenes» y no existía
        self.hacer({"que": "carpetas", "carpetas": ["documentos", "imagenes"]})
        r = self.hacer({"que": "quitar_carpeta", "carpetas": ["imagenes"]})
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(set(self.st.folders), {"markai-documentos"})
        self.assertIn("Imágenes ya no se sincroniza", r.texto)
        self.assertFalse(self.hacer({"que": "quitar_carpeta", "carpetas": ["imagenes"]}).ok)

    def test_la_papelera_de_mis_equipos(self):
        r = self.hacer({"que": "papelera"})
        self.assertIn("vacía", r.texto)
        p = self.casa / "Documentos" / ".stversions" / "Cartas"
        p.mkdir(parents=True)
        (p / "carta~20261125-101010.odt").write_text("x")
        r = self.hacer({"que": "papelera"})
        self.assertIn("30 días en la papelera de Mis equipos", r.texto)
        self.assertIn("Documentos/.stversions (1 archivo)", r.texto)

    def test_al_dia_y_conflictos(self):
        self.st.devices.append({"deviceID": ID_A, "name": "Portátil"})
        self.st.conectados = {ID_A}
        self.hacer({"que": "carpetas", "carpetas": ["documentos"]})
        self.assertEqual(equipos.al_dia(), {"documentos": (True, 2)})
        self.st.conectados = set()
        self.assertEqual(equipos.al_dia(), {"documentos": (False, 2)}, "con uno sin conectar, no está al día")
        self.st.eventos = [{"id": 5, "type": "LocalChangeDetected", "data": {"path": "x"}}]
        self.assertEqual(equipos.novedades(), (0, []), "la primera mirada solo apunta")
        self.st.eventos = [{"id": 6, "type": "RemoteChangeDetected", "data": {"path": "carta.odt"}},
                           {"id": 7, "type": "LocalChangeDetected",
                            "data": {"folder": "markai-documentos",
                                     "path": "Cartas/carta.sync-conflict-20261125-101010-P56IOI7.odt"}}]
        self.assertEqual(equipos.novedades(), (1, [("carta.odt", "Documentos/Cartas")]), "con su carpeta")

    def test_parar_cierra_la_puerta(self):
        from dobles import BrazoFalso
        brazo = BrazoFalso()
        (frenos.DATOS / "equipos-red.json").write_text("[]")
        r = asyncio.run(equipos.equipos({"que": "parar"}, brazo, self.casa))
        self.assertTrue(r.ok)
        self.assertIn(["systemctl", "--user", "stop", "markai-equipos.service"], self.ordenes)
        self.assertFalse((frenos.DATOS / "equipos-red.json").exists())
        self.assertIn("respaldo.cerrar_equipos", [h[0] for h in brazo.hechas()])

    def test_sin_syncthing(self):
        with mock.patch.object(equipos, "instalado", lambda: False):
            r = self.hacer({"que": "conectar"})
        self.assertEqual(r.motivo, "sin_syncthing")
        self.assertNotIn("Syncthing", r.texto)

    def test_cortafuegos_pregunta_con_el_boton_en_cada_red(self):
        self.hacer({"que": "carpetas", "carpetas": ["documentos"]})
        with mock.patch.object(celular, "ufw_activo", lambda: True):
            r = self.hacer({"que": "conectar"})
            c = r.datos["confirmar"]
            self.assertEqual(c["args"], {"que": "abrir_red", "nombre": "Casa"})
            self.assertEqual(frenos.decidir("mis_equipos", c["args"], c["texto"], None, False, False, True)[0], CON_OK)
            # revisión 26/11: abierta para Casa, la Oficina se pregunta otra vez (antes solo valía la primera)
            (frenos.DATOS / "equipos-red.json").write_text(json.dumps(["192.168.1.0/24"]))
            self.assertIn("qr", self.hacer({"que": "conectar"}).datos, "en Casa ya no pregunta")
            self.red = {"conexion": "Oficina", "subred": "10.0.0.0/24", "zona": ""}
            r = self.hacer({"que": "conectar"})
            self.assertEqual(r.datos["confirmar"]["args"], {"que": "abrir_red", "nombre": "Oficina"})
            self.red = {"conexion": "Café", "subred": "10.0.0.0/24", "zona": "public"}
            self.assertEqual(self.hacer({"que": "conectar"}).motivo, "publica")

    def test_abrir_otra_red_la_suma(self):
        from dobles import BrazoFalso
        (frenos.DATOS / "equipos-red.json").write_text(json.dumps(["192.168.1.0/24"]))
        self.hacer({"que": "carpetas", "carpetas": ["documentos"]})
        equipos.REDES_VISTAS["Oficina"] = "10.0.0.0/24"
        self.red = {"conexion": "Oficina", "subred": "10.0.0.0/24", "zona": ""}
        brazo = BrazoFalso()
        asyncio.run(equipos.equipos({"que": "abrir_red", "nombre": "Oficina", "boton": True}, brazo, self.casa))
        self.assertEqual(json.loads((frenos.DATOS / "equipos-red.json").read_text()),
                         ["10.0.0.0/24", "192.168.1.0/24"])


class EnlacesSincronizados(unittest.TestCase):
    """Revisión 26/11: un equipo conectado puede dejar en Documentos un enlace a ~/.ssh: Markai no lo sigue."""

    def test_dentro_de(self):
        casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-enl-")).resolve()
        (casa / ".ssh").mkdir()
        (casa / ".ssh" / "id_ed25519").write_text("clave")
        doc = casa / "Documentos"
        (doc / ".stfolder").mkdir(parents=True)
        (doc / "carta.odt").write_text("x")
        os.symlink(casa / ".ssh" / "id_ed25519", doc / "factura.pdf")
        os.symlink(casa / ".ssh", doc / "fotos")
        self.assertIsNone(frenos.dentro_de(casa, "Documentos/factura.pdf"))
        self.assertIsNone(frenos.dentro_de(casa, "Documentos/fotos/id_ed25519"))
        self.assertEqual(frenos.dentro_de(casa, "Documentos/carta.odt"), doc / "carta.odt")
        # fuera de una carpeta sincronizada, un enlace suyo sigue valiendo como siempre
        os.symlink(doc / "carta.odt", casa / "atajo.odt")
        self.assertEqual(frenos.dentro_de(casa, "atajo.odt"), doc / "carta.odt")
        r = herramientas.leer(casa, "Documentos/factura.pdf") if hasattr(herramientas, "leer") else None
        if r is not None:
            self.assertNotIn("clave", r.texto)


class EquiposEnElNucleo(BaseFase1):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        _sin_ajustes()
        self.st = SyncthingFalso()
        for p in (mock.patch.object(equipos, "API", self.st), mock.patch.object(equipos, "CORRER",
                                                                               lambda *a, **k: (0, "")),
                  mock.patch.object(celular, "ufw_activo", lambda: False),
                  mock.patch.object(celular, "red_actual", lambda correr=None: dict(CASA_RED)),
                  mock.patch.dict(os.environ, {"MARKAI_EQUIPOS_CASA": tempfile.mkdtemp(prefix="markai-st-")})):
            p.start()
            self.addCleanup(p.stop)
        equipos.VISTOS.clear()
        equipos.BUSCA.update({"hasta": 0.0, "desde": 0.0})
        self.addCleanup(_sin_ajustes)

    async def test_conecta_sin_ia_con_codigo_y_qr(self):
        self.st.folders["markai-documentos"] = equipos._carpeta("documentos", self.trabajo / "Documentos", [])
        await self.cara.pedir("conecta este computador con mi otro computador")
        m = await self.final(espera=10)
        self.assertEqual(m["qr"], qr.hacer(ID_YO))
        self.assertIn(ID_YO[:15], m["texto"])
        self.assertGreater(self.nucleo.guia_equipos, 0, "busca de fondo")
        self.assertEqual(self.ia.pedidos, [], "solo camino rápido")
        self.sin_crudos()

    async def test_el_otro_pide_conectarse_y_se_pregunta_con_el_boton(self):
        self.st.folders["markai-documentos"] = equipos._carpeta("documentos", self.trabajo / "Documentos", [])
        self.st.pendientes = {ID_B: "Portátil"}
        with mock.patch.object(celular, "mantener", lambda correr=None: True):
            self.nucleo.guia_equipos = 1e12
            self.nucleo.ultima_accion = 0.0
            await self.nucleo._ecosistema_una_vez()
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.assertTrue(p["texto"].startswith("¿Conecto este equipo con «Portátil»? Le pasaré tus Documentos. "), p["texto"])
        self.assertIn(f"tiene que salir el código {ID_B[:15]}", p["texto"], "cómo comprobarlo, con 14 letras")
        await self.cara.pedir("sí")
        await asyncio.sleep(0.5)
        self.assertNotIn(ID_B, [d["deviceID"] for d in self.st.devices], "un «sí» escrito no vale: es con el botón")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho"
                                and "quedan conectados" in m["texto"], 10)
        self.assertIn(ID_B, [d["deviceID"] for d in self.st.devices])

    async def test_fuera_de_la_ventana_no_pregunta_nada(self):
        # revisión 26/11 (alta): con Syncthing en marcha en casa, la petición de un extraño no hace salir nada
        self.st.folders["markai-documentos"] = equipos._carpeta("documentos", self.trabajo / "Documentos", [])
        self.st.devices.append({"deviceID": ID_A, "name": "Portátil"})
        equipos._activar(True)
        equipos.apuntar_red("Casa")
        self.st.pendientes = {ID_B: "Mi portátil"}
        self.st.horas = {ID_B: _ahora_st()}
        with mock.patch.object(celular, "mantener", lambda correr=None: True):
            self.nucleo.guia_equipos = 0.0
            self.nucleo.ultima_accion = 0.0
            await self.nucleo._ecosistema_una_vez()
            await asyncio.sleep(0.5)
        self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "tarjeta" and m["clase"] == "pregunta"])
        self.assertEqual(self.nucleo.equipos_ofrecidos, set())


