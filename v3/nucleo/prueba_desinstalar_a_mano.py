# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 03/12 («estas cosas requieren varios caminos»): «Desinstalar» con el ratón (Preferencias › Aplicaciones, el
inicio) va por el mismo camino que «desinstala X» dicho: paquetes.quitar con el nombre que comprobó el núcleo, los
frenos (quitar_app) y el brazo. Lo de serie no se quita por aquí.
    cd v3/nucleo && python3 -m unittest prueba_desinstalar_a_mano"""
import asyncio
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import aplicaciones  # noqa: E402
import frenos  # noqa: E402
import nucleo  # noqa: E402

FLATPAK = ("md.obsidian.Obsidian\tObsidian\tsystem\n"
           "org.videolan.VLC\tVLC\tsystem\n"
           "com.example.Suya\tSuya\tuser\n")


def correr_falso(orden):
    if orden[:2] == ["flatpak", "list"]:
        return 0, FLATPAK
    if orden[0] == "dpkg-query":
        return (0, "ii ") if orden[-1] == "gimp" else (1, "")
    if orden[:2] == ["dpkg", "-L"]:
        return 0, "/usr/share/applications/gimp.desktop\n/usr/bin/gimp\n"
    return None


FILAS = aplicaciones.lista(correr_falso, registro=["obsidian", "gimp", "krita"])


def nucleo_falso(bloqueada=False):
    n = nucleo.Nucleo.__new__(nucleo.Nucleo)
    n.cola = asyncio.Queue()
    n._tareas = set()
    n.actual = None
    n.tarjetas, n.enviados = [], []
    n.trabajando = None

    async def bloq():
        return bloqueada

    async def mostrar():
        return None
    n.bloqueada, n._mostrar = bloq, mostrar
    n.tarjeta = lambda id_t, clase, texto, *a, **k: n.tarjetas.append((clase, texto))
    n.enviar = lambda m: n.enviados.append(m)
    n._estado = lambda *a, **k: None
    n._id = lambda p: p + "1"
    return n


def quitar(n, app):
    async def caso():
        with mock.patch.object(aplicaciones, "actual", lambda nueva=False: FILAS):
            await n._quitar_a_mano(app)
        await asyncio.sleep(0)
    asyncio.run(caso())
    return n.cola.get_nowait()[1] if not n.cola.empty() else None


class Lista(unittest.TestCase):
    def test_solo_lo_que_puso_la_persona(self):
        por_id = {f["id"]: f for f in FILAS}
        self.assertEqual(set(por_id), {"md.obsidian.Obsidian", "org.videolan.VLC", "com.example.Suya", "gimp"})
        self.assertNotIn("krita", por_id)                           # apuntada, pero ya no está
        self.assertEqual(por_id["md.obsidian.Obsidian"]["freno"], "obsidian")   # la puso Markai: su nombre del registro
        self.assertTrue(por_id["md.obsidian.Obsidian"]["de_markai"])
        self.assertEqual(por_id["org.videolan.VLC"]["freno"], "org.videolan.VLC")
        self.assertFalse(por_id["org.videolan.VLC"]["de_markai"])
        self.assertFalse(por_id["com.example.Suya"]["quitar"])      # de la cuenta: el brazo quita las del sistema
        self.assertEqual(por_id["gimp"]["escritorio"], ["gimp"])

    def test_buscar(self):
        self.assertEqual(aplicaciones.buscar("/var/lib/flatpak/exports/share/applications/org.videolan.VLC.desktop",
                                             FILAS)["id"], "org.videolan.VLC")
        self.assertEqual(aplicaciones.buscar("gimp.desktop", FILAS)["id"], "gimp")
        for nada in ("org.kde.dolphin", "firefox", "", "../../etc/passwd", "a b; rm -rf", "x" * 400):
            self.assertIsNone(aplicaciones.buscar(nada, FILAS), nada)

    def test_quitables_y_cara(self):
        self.assertEqual(aplicaciones.quitables(FILAS), ["gimp", "md.obsidian.Obsidian", "org.videolan.VLC"])
        cara = aplicaciones.para_la_cara(FILAS, "org.videolan.VLC")
        self.assertNotIn("freno", json.dumps(cara))
        self.assertEqual([c["id"] for c in cara if c["marcada"]], ["org.videolan.VLC"])


class PorLosFrenos(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        reg = pathlib.Path(d.name) / "instaladas.json"
        reg.write_text(json.dumps(["obsidian", "gimp"]))
        p = mock.patch.object(frenos, "INSTALADAS", reg)
        p.start()
        self.addCleanup(p.stop)
        self.trabajo = pathlib.Path(d.name)

    def nivel(self, texto):
        r = texto.accion
        self.assertEqual(r[:3], ("hacer", "paquetes", "quitar"))
        return frenos.decidir("quitar_app", r[3], str(texto), self.trabajo, False, False, True)[0]

    def test_lo_de_markai_un_si(self):
        t = quitar(nucleo_falso(), "md.obsidian.Obsidian")
        self.assertIsInstance(t, nucleo.AMano)
        self.assertEqual(str(t), "Desinstalar Obsidian")
        self.assertEqual(t.accion[3], {"nombre": "obsidian"})
        self.assertEqual(self.nivel(t), frenos.CON_VOZ)            # una confirmación, como dicho

    def test_lo_demas_el_boton(self):
        t = quitar(nucleo_falso(), "org.videolan.VLC")
        self.assertEqual(self.nivel(t), frenos.CON_OK)             # no la puso Markai: el botón en la barra

    def test_lo_de_serie_no(self):
        for app in ("org.kde.dolphin", "firefox", "com.example.Suya"):
            n = nucleo_falso()
            self.assertIsNone(quitar(n, app), app)
            self.assertEqual(n.tarjetas[0][0], "aviso")

    def test_con_la_pantalla_bloqueada_nada(self):
        n = nucleo_falso(bloqueada=True)
        self.assertIsNone(quitar(n, "md.obsidian.Obsidian"))
        self.assertEqual(n.tarjetas, [])

    def test_el_pedido_va_sin_ia(self):
        """_de_contexto devuelve la acción ya comprobada: ni la IA ni rapido adivinan el nombre."""
        t = quitar(nucleo_falso(), "gimp")
        n = nucleo_falso()
        n.ofrecido = n.recien_creado = n.eleccion = None
        self.assertEqual(n._de_contexto(t), ("hacer", "paquetes", "quitar", {"nombre": "gimp"}))

    def test_solo_de_la_cara_de_verdad(self):
        src = (AQUI / "nucleo.py").read_text()
        self.assertIn('tipo == "apps.quitar" and escritor in self.confiables and self.clientes.get(escritor) in '
                      '("cara", "prueba")', src)

    def test_el_brazo_de_siempre(self):
        """El mismo _args_root que la voz: el id de Flathub, tal cual; el nombre del registro, a su id instalado."""
        import brazo
        import catalogo
        clase = next(c for c in vars(brazo).values() if isinstance(c, type) and hasattr(c, "_args_root"))
        b = clase.__new__(clase)
        self.assertEqual(b._args_root("paquetes.quitar", {"nombre": "org.videolan.VLC"}), {"nombre": "org.videolan.VLC"})
        with mock.patch.object(catalogo, "flatpak_instalado", lambda n, correr=None: "md.obsidian.Obsidian"):
            self.assertEqual(b._args_root("paquetes.quitar", {"nombre": "obsidian"}), {"nombre": "md.obsidian.Obsidian"})


if __name__ == "__main__":
    unittest.main()
