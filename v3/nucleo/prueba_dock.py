# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 27/11 («la papelera tiene un icono distinto a los demás; tiene que ser fácil quitar y meter iconos»):
las apps fijas del dock (dock.py), la voz («pon la calculadora en el dock»), el dock (v3/dock) y la papelera.
    cd v3/nucleo && python3 -m unittest prueba_dock"""
import asyncio
import json
import os
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
V3 = AQUI.parent
RAIZ = V3.parent

import dock  # noqa: E402
import rapido  # noqa: E402


class ConArchivo(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.ruta = pathlib.Path(self.dir.name) / "markai" / "dock.json"
        p = mock.patch.dict(os.environ, {"MARKAI_DOCK": str(self.ruta)})
        p.start()
        self.addCleanup(p.stop)


class Agente(ConArchivo):
    """JC 01/12: el agente (la esfera) no se quita pero se mueve a cualquier sitio; las demás pueden ir a su derecha."""
    def test_de_serie_tres_a_su_izquierda(self):
        self.assertEqual(dock.leer_agente(), 3)
        dock.quitar("firefox")
        self.assertEqual(dock.leer_agente(), 2)    # firefox estaba a su izquierda
        self.assertEqual(json.loads(self.ruta.read_text())["agente"], 2)

    def test_mover_a_cualquier_sitio_y_guardar(self):
        self.assertEqual(dock.mover_agente(0), "movido")
        self.assertEqual(dock.leer_agente(), 0)
        self.assertEqual(json.loads(self.ruta.read_text())["agente"], 0)
        self.assertEqual(dock.mover_agente(0), "ya")
        self.assertEqual(dock.mover_agente(99), "movido")
        self.assertEqual(dock.leer_agente(), len(dock.SERIE))   # al final: nunca más que las que hay
        self.assertEqual(dock.mover_agente(-5), "movido")
        self.assertEqual(dock.leer_agente(), 0)
        self.assertEqual(oct(self.ruta.stat().st_mode & 0o777), "0o600")

    def test_nada_lo_quita(self):
        dock.mover_agente(2)
        for a in list(dock.leer()):
            dock.quitar(a)
        self.assertEqual(dock.leer(), [])
        self.assertEqual(dock.leer_agente(), 0)
        self.assertEqual(dock.poner("firefox"), "puesta")
        self.assertEqual(dock.leer_agente(), 0)     # lo nuevo entra por la derecha del agente

    def test_las_demas_van_a_su_derecha(self):
        dock.mover_agente(1)                        # dolphin | agente | firefox, okular, kate, ajustes
        self.assertEqual(dock.poner("org.kde.kcalc"), "puesta")
        self.assertEqual(dock.leer()[-1], "org.kde.kcalc")
        self.assertEqual(dock.leer_agente(), 1)
        self.assertEqual(dock.poner("org.kde.kcalc", en=0), "movida")   # a la izquierda: el agente la deja con él
        self.assertEqual(dock.leer_agente(), 2)
        self.assertEqual(dock.mover("org.kde.kcalc", 4), "movida")      # de vuelta a la derecha
        self.assertEqual(dock.leer_agente(), 1)

    def test_ponerla_a_la_izquierda_no_cambia_a_las_de_la_derecha(self):
        self.assertEqual(dock.poner("org.kde.kcalc", en=0), "puesta")
        self.assertEqual(dock.leer_agente(), 4)     # dolphin, firefox, okular y la nueva siguen a su izquierda

    def test_archivo_roto_o_agente_raro(self):
        self.ruta.parent.mkdir(parents=True)
        for raro in (-1, "dos", True, 2.5, None):
            self.ruta.write_text(json.dumps({"apps": ["firefox", "org.kde.kate"], "agente": raro}))
            self.assertEqual(dock.leer_agente(), 2, raro)     # el de serie (3) recortado a las que hay
        self.ruta.write_text(json.dumps({"apps": ["firefox", "org.kde.kate"], "agente": 1}))
        self.assertEqual(dock.leer(), ["firefox", "org.kde.kate"])
        self.assertEqual(dock.leer_agente(), 1)


class Lista(ConArchivo):
    def test_sin_archivo_las_de_serie(self):
        self.assertEqual(dock.leer(), list(dock.SERIE))

    def test_poner_y_quitar(self):
        self.assertEqual(dock.poner("/usr/share/applications/org.kde.kcalc.desktop"), "puesta")
        self.assertEqual(dock.leer()[-1], "org.kde.kcalc")
        self.assertEqual(dock.poner("org.kde.kcalc"), "ya")
        self.assertEqual(dock.quitar("firefox"), "quitada")
        self.assertNotIn("firefox", dock.leer())
        self.assertEqual(dock.quitar("firefox"), "no_esta")
        self.assertEqual(oct(self.ruta.stat().st_mode & 0o777), "0o600")
        self.assertEqual(json.loads(self.ruta.read_text())["version"], 1)

    def test_la_papelera_se_queda(self):
        self.assertEqual(dock.quitar("markai-papelera"), "papelera")
        self.assertEqual(dock.poner("markai-papelera.desktop"), "ya")
        self.assertNotIn("markai-papelera", dock.leer())

    def test_nada_raro_en_el_archivo(self):
        self.assertEqual(dock.poner("../../etc/passwd"), "no_vale")
        self.assertEqual(dock.poner("x" * 300), "no_vale")
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text(json.dumps({"apps": ["firefox", "../x", 3, "firefox", "markai-papelera", "org.kde.kate"]}))
        self.assertEqual(dock.leer(), ["firefox", "org.kde.kate"])
        self.ruta.write_text("{roto")
        self.assertEqual(dock.leer(), list(dock.SERIE))

    def test_lleno(self):
        for i in range(dock.MAXIMO):
            dock.poner(f"app{i}")
        self.assertEqual(dock.poner("otra"), "lleno")
        self.assertEqual(len(dock.leer()), dock.MAXIMO)

    def test_los_nombres_del_dock(self):
        self.assertEqual(dock.del_dock("Notas"), "org.kde.kate")
        self.assertEqual(dock.del_dock("la papelera"), "markai-papelera")
        self.assertIsNone(dock.del_dock("calculadora"))
        for dicho in ("Preferencias", "los ajustes", "la configuración"):
            self.assertEqual(dock.del_dock(dicho), "systemsettings")


class Voz(unittest.TestCase):
    CASOS = [
        ("pon la calculadora en el dock", ("dock", "poner", "calculadora")),
        ("Añade Firefox al dock", ("dock", "poner", "firefox")),
        ("mete la terminal en la barra de abajo", ("dock", "poner", "terminal")),
        ("pon en el dock la calculadora", ("dock", "poner", "calculadora")),
        ("quita Firefox del dock", ("dock", "quitar", "firefox")),
        ("sácame las notas del dock", ("dock", "quitar", "notas")),
        ("saca del dock la calculadora", ("dock", "quitar", "calculadora")),
        # Asus 30/11: «acceso» y «en el escritorio» también van al dock (no hay accesos sueltos en el escritorio)
        ("déjame un acceso de calculadora", ("dock", "poner", "calculadora")),
        # revisión 30/11: en el escritorio no: se dice claro (no se pone en el dock sin decirlo)
        ("ponme un acceso directo de la calculadora en el escritorio", ("dock", "escritorio", "calculadora")),
        ("crea un acceso directo a firefox en el escritorio", ("dock", "escritorio", "firefox")),
        ("hazme un acceso a la calculadora", ("dock", "poner", "calculadora")),
        ("pon el icono de la calculadora en el dock", ("dock", "poner", "calculadora")),
    ]

    def test_frases(self):
        for frase, esperado in self.CASOS:
            with self.subTest(frase=frase):
                self.assertEqual(rapido.buscar(frase), esperado)

    def test_no_se_cuela(self):
        for frase in ("pon música", "abre la calculadora", "quita el fondo de la foto", "pon el protector Corona",
                      "pon una alarma a las 7"):
            with self.subTest(frase=frase):
                r = rapido.buscar(frase)
                self.assertFalse(r and r[0] == "dock", r)

    def test_solo_camino_rapido_y_frases(self):
        import capacidades
        self.assertIn("dock", capacidades.SOLO_RAPIDO)
        es = json.loads((V3 / "idiomas" / "es.json").read_text())["frases"]
        for r in ("puesta", "ya", "lleno", "no_vale", "quitada", "no_esta", "papelera"):
            self.assertIn(f"dock_{r}", es)
        self.assertIn("dock_no_encuentro", es)


class Nucleo(ConArchivo):
    """El núcleo lo hace sin pedir «sí» y contesta con su frase."""

    def _nucleo(self):
        import nucleo
        n = nucleo.Nucleo.__new__(nucleo.Nucleo)
        n.tarjetas = []
        n.tarjeta = lambda id_t, clase, texto, **k: n.tarjetas.append((clase, texto))
        return n

    def test_poner_por_voz(self):
        import frenos
        n = self._nucleo()
        with mock.patch.object(frenos, "programa_instalado", lambda nombre: "org.kde.kcalc.desktop"):
            asyncio.run(n._dock("poner", "calculadora", "t1"))
        self.assertIn("org.kde.kcalc", dock.leer())
        self.assertEqual(n.tarjetas[-1][0], "hecho")
        self.assertIn("Calculadora", n.tarjetas[-1][1])

    def test_quitar_por_el_nombre_del_dock(self):
        n = self._nucleo()
        asyncio.run(n._dock("quitar", "notas", "t2"))
        self.assertNotIn("org.kde.kate", dock.leer())

    def test_no_encuentra(self):
        import frenos
        n = self._nucleo()
        with mock.patch.object(frenos, "programa_instalado", lambda nombre: None):
            asyncio.run(n._dock("poner", "xyzzy", "t3"))
        self.assertEqual(n.tarjetas[-1][0], "respuesta")
        self.assertEqual(dock.leer(), list(dock.SERIE))


class AMano(ConArchivo):
    """JC 30/11: el dock se cambia a mano como en el Mac: soltar un programa donde se quiere, sacarlo y reordenar."""

    def test_lo_que_llega_al_soltar(self):
        for url in ("file:///usr/share/applications/org.kde.kcalc.desktop", "applications:org.kde.kcalc.desktop",
                    "/usr/share/applications/org.kde.kcalc.desktop", "  file:///usr/share/applications/org.kde.kcalc.desktop\r\n"):
            self.assertEqual(dock.id_de_url(url), "org.kde.kcalc", url)
        # flatpak (enlace en exports) y snap: el nombre del archivo es el del lanzador
        self.assertEqual(dock.id_de_url("file:///var/lib/flatpak/exports/share/applications/org.gimp.GIMP.desktop"),
                         "org.gimp.GIMP")
        self.assertEqual(dock.id_de_url("file:///var/lib/snapd/desktop/applications/firefox_firefox.desktop"),
                         "firefox_firefox")
        self.assertEqual(dock.id_de_url("file:///home/ana/Mis%20cosas/org.kde.kate.desktop"), "org.kde.kate")
        for malo in ("file:///home/ana/factura.pdf", "https://x.org/a.desktop", "applications:", "", None,
                     "applications:../../etc/passwd.desktop", "file:///tmp/" + "x" * 300 + ".desktop", "org.kde.kcalc"):
            self.assertIsNone(dock.id_de_url(malo), malo)

    def test_poner_donde_se_suelta(self):
        self.assertEqual(dock.poner("applications:org.kde.kcalc.desktop", en=1), "puesta")
        self.assertEqual(dock.leer()[:3], ["org.kde.dolphin", "org.kde.kcalc", "firefox"])
        self.assertEqual(dock.poner("file:///usr/share/applications/org.kde.kcalc.desktop", en=0), "movida")
        self.assertEqual(dock.leer()[0], "org.kde.kcalc")
        self.assertEqual(dock.poner("org.kde.kcalc"), "ya")          # sin sitio: no se duplica ni se mueve
        self.assertEqual(dock.poner("org.kde.konsole", en=99), "puesta")
        self.assertEqual(dock.leer()[-1], "org.kde.konsole")
        self.assertEqual(dock.leer().count("org.kde.kcalc"), 1)

    def test_reordenar(self):
        self.assertEqual(dock.mover("firefox", 0), "movida")
        self.assertEqual(dock.leer(), ["firefox", "org.kde.dolphin", "org.kde.okular", "org.kde.kate", "systemsettings"])
        self.assertEqual(dock.mover("firefox", 0), "ya")
        self.assertEqual(dock.mover("FIREFOX", 4), "movida")           # el gestor de tareas puede darlo en minúsculas
        self.assertEqual(dock.leer()[-1], "firefox")
        self.assertEqual(dock.mover("org.kde.kcalc", 0), "no_esta")

    def test_sacar_y_lo_que_no_se_quita(self):
        self.assertEqual(dock.quitar("applications:org.kde.kate.desktop"), "quitada")
        self.assertNotIn("org.kde.kate", dock.leer())
        self.assertEqual(dock.quitar("SYSTEMSETTINGS"), "quitada")
        self.assertEqual(dock.quitar("markai-papelera"), "papelera")   # la papelera se queda siempre
        self.assertEqual(dock.poner("markai-papelera", en=0), "ya")    # y nunca entra en la lista (va al final)
        self.assertNotIn("markai-papelera", dock.leer())

    def test_el_dock_hace_lo_mismo(self):
        """Lo que hace el dock al arrastrar (Dock.qml) sigue estas reglas; no se puede abrir Qt aquí: se mira el código."""
        cpp = (V3 / "dock" / "main.cpp").read_text()
        for pieza in ('startsWith(QLatin1String("applications:"))', 'startsWith(QLatin1String("file://"))',
                      'endsWith(QLatin1String(".desktop"))', "QStandardPaths::ApplicationsLocation"):
            self.assertIn(pieza, cpp)
        qml = (V3 / "dock" / "qml" / "Dock.qml").read_text()
        # la papelera no se mueve ni se quita; la esfera y el botón de aplicaciones no son iconos del gestor de tareas
        self.assertIn('movible: !papelera && v.enFijas(model.AppId) !== ""', qml)
        self.assertIn("if (!h || arrastra || !movible) return 0", qml)              # las demás hacen sitio
        self.assertIn("Behavior on aparta { enabled: v.arrastrado !== null", qml)  # suave en vivo, sin salto al soltar
        self.assertIn("puf.lanzar(ic); ic.despedir()", qml)                         # el «puf» al sacarla
        self.assertIn("Suelta para quitarla", qml)
        # JC 01/12: sacar arrastrando HACIA ARRIBA: la subida se mide desde el borde inferior (la ventana crece pegada
        # abajo y el punto de pulsación en coordenadas de ventana quedaba obsoleto)
        self.assertIn("inicioAbajo = v.height - inicio.y", qml)
        self.assertIn("ddy = -(abajo - inicioAbajo)", qml)
        self.assertIn("punteroAbajo > v.altoCristal + v.margen + v.base * 0.3", qml)
        self.assertIn("v.pulsando = true", qml)                                    # ventana grande ya al pulsar
        self.assertNotIn("dy < -v.base * 0.9", qml)
        self.assertNotIn("ddy = p.y - inicio.y", qml)
        self.assertIn("margenLado: Math.round(30 * v.e)", qml)                      # margen lateral fijo en px
        self.assertIn('"preferencias": "systemsettings"', (V3 / "nucleo" / "dock.py").read_text())
        self.assertNotIn('"Ajustes"', qml)
        self.assertNotIn('"Ajustes"', (V3 / "cara" / "qml" / "Inicio.qml").read_text())
        # el inicio deja pasar el arrastre al dock y al escritorio (antes lo tapaba entero)
        inicio = (V3 / "cara" / "qml" / "Inicio.qml").read_text()
        self.assertIn("Drag.onDragStarted: celda.arrastrando(true, false)", inicio)
        self.assertIn("split(\"/\").map(encodeURIComponent)", inicio)               # # ? & bien codificados en la ruta
        self.assertNotIn("encodeURI(celda", inicio)
        self.assertEqual(inicio.count("onArrastrando: (si, hecho) => w.arrastra(si, hecho)"), 3)
        self.assertIn("puente.dejaPasar(w, si)", inicio)
        self.assertIn("Q_INVOKABLE void dejaPasar(QObject *ventana, bool pasa)", (V3 / "cara" / "main.cpp").read_text())


class ElDock(unittest.TestCase):
    """El dock lee y guarda la misma lista; la papelera con el estilo de los demás."""

    def test_mismas_de_serie(self):
        cpp = (V3 / "dock" / "main.cpp").read_text()
        qml = (V3 / "dock" / "qml" / "Dock.qml").read_text()
        for app in dock.SERIE:
            self.assertIn(f'QStringLiteral("{app}")', cpp)
            self.assertIn(f'"{app}"', qml)
        self.assertIn("/markai/dock.json", cpp)
        self.assertIn("QFileSystemWatcher", cpp)          # vigila: sin preguntar en bucle
        self.assertIn("QSaveFile", cpp)                   # escribe de una vez

    def test_poner_quitar_en_el_dock(self):
        qml = (V3 / "dock" / "qml" / "Dock.qml").read_text()
        self.assertIn("launcherList: v.fijas.map(", qml)
        self.assertIn('concat(["applications:markai-papelera.desktop"])', qml)
        self.assertIn("Qt.RightButton", qml)
        self.assertIn("DropArea", qml)
        for t in ("Quitar del dock", "Dejar en el dock", "Suelta para quitarla"):
            self.assertIn(t, qml)
        inicio = (V3 / "cara" / "qml" / "Inicio.qml").read_text()
        self.assertIn('tipo: "dock.poner"', inicio)
        self.assertIn('elif tipo == "dock.poner"', (AQUI / "nucleo.py").read_text())

    def test_papelera_con_el_mismo_estilo(self):
        apps = RAIZ / "sistema" / "debian" / "tema" / "iconos" / "markai" / "apps"
        estilo = (apps / "archivos.svg").read_text()
        for n in ("papelera", "papelera-llena"):
            svg = (apps / f"{n}.svg").read_text()
            for pieza in ('rx="15"', 'url(#b)', 'stroke-opacity=".18"', 'stroke="#fff" stroke-width="4.6"'):
                self.assertIn(pieza, svg, n)
                self.assertIn(pieza, estilo)
            self.assertEqual(os.readlink(apps / f"markai-{n}.svg"), f"{n}.svg")
        escritorio = (V3 / "dock" / "markai-papelera.desktop").read_text()
        self.assertIn("Icon=markai-papelera\n", escritorio)
        self.assertIn('"markai-papelera-llena"', (V3 / "dock" / "qml" / "Dock.qml").read_text())

    def test_las_ventanas_de_markai_no_salen(self):
        """JC 28/11: al abrirse la bienvenida salía un momento un icono «W» (app desconocida): las ventanas de Markai
        (la cara se presenta como «markai-cara») nunca salen en el dock, ni ocupan sitio."""
        qml = (V3 / "dock" / "qml" / "Dock.qml").read_text()
        self.assertIn('readonly property var propiasIds: ["markai-cara", "markai", "markai-dock"', qml)
        self.assertIn("oculta: v.esPropia(model.AppId, model.AppName)", qml)
        self.assertIn("visible: !oculta && v.barra < 0.99", qml)
        self.assertIn("readonly property int casillas: tareas.count - filasPropias.length + 2", qml)
        self.assertIn("if (i !== papeleraFila && filasPropias.indexOf(i) < 0) o++", qml)
        self.assertNotIn('"markai-papelera"', qml.split("propiasIds:")[1].split("\n")[0], "la papelera sí sale")
        cpp = (V3 / "cara" / "main.cpp").read_text()
        self.assertIn('app.setDesktopFileName(QStringLiteral("markai-cara"))', cpp)   # el id que se filtra


class LaPapelera(unittest.TestCase):
    """Lupa 30/11 (escritorio, punto 1): clic derecho → «Vaciar la papelera…» (borra para siempre: el mismo botón que
    por voz) y soltar archivos encima de la papelera los manda a ella (se recuperan)."""

    def test_vaciar_pasa_por_el_boton(self):
        qml = (V3 / "dock" / "qml" / "Dock.qml").read_text()
        self.assertIn('op.push({ t: T.t("Vaciar la papelera…"), a: "vaciar" })', qml)
        self.assertIn('if (puedeVaciar && puente.papeleraLlena === true)', qml)   # solo con algo dentro
        self.assertIn('if (a === "vaciar") puente.enviar({ tipo: "papelera.vaciar" })', qml)
        cpp = (V3 / "dock" / "main.cpp").read_text()
        self.assertIn('tipo == QLatin1String("papelera.vaciar")', cpp)
        # el núcleo: solo del dock; el pedido fijo de la voz, que acaba en vaciar_papelera y en el botón (CON_OK)
        nucleo_py = (AQUI / "nucleo.py").read_text()
        self.assertIn('tipo == "papelera.vaciar" and self.clientes.get(escritor) in ("dock", "prueba")', nucleo_py)
        import nucleo
        self.assertEqual(rapido.mirar(nucleo.Nucleo.PEDIDO_VACIAR), ("hacer", "archivos", "vaciar_papelera", {}))
        import frenos
        with mock.patch.object(frenos, "en_papelera", lambda trabajo: 3):
            nivel, motivo = frenos.decidir("vaciar_papelera", {}, "vacía la papelera", pathlib.Path(tempfile.gettempdir()),
                                           False, False, True)[:2]
        self.assertEqual(nivel, frenos.CON_OK, motivo)   # el botón en pantalla (borra para siempre)

    def test_vaciar_desde_el_dock_hace_el_pedido(self):
        import nucleo
        n = nucleo.Nucleo.__new__(nucleo.Nucleo)
        pedidos, mostrada = [], []

        async def bloqueada():
            return False

        async def pedido(texto, origen="texto", por_palabra=False):
            pedidos.append((texto, origen))

        async def mostrar():
            mostrada.append(True)
        n.bloqueada, n.pedido, n._mostrar = bloqueada, pedido, mostrar
        n._tareas = set()

        async def caso():
            await n._vaciar_desde_el_dock()
            await asyncio.sleep(0)
        asyncio.run(caso())
        self.assertEqual(pedidos, [("vacía la papelera", "texto")])
        self.assertEqual(mostrada, [True])   # la barra a la vista: ahí sale el botón

        async def si():
            return True
        n.bloqueada, pedidos[:] = si, []
        asyncio.run(n._vaciar_desde_el_dock())
        self.assertEqual(pedidos, [], "con la pantalla bloqueada, nada")

    def test_soltar_archivos_en_la_papelera(self):
        qml = (V3 / "dock" / "qml" / "Dock.qml").read_text()
        # solo archivos locales y solo encima del icono de la papelera; un programa sigue yendo al dock
        self.assertIn('if (String(d.urls[i]).startsWith("file:///")) r.push(String(d.urls[i]))', qml)
        self.assertIn("if (v.archivos) d.accepted = v.papeleraEn(d.x + x)", qml)
        self.assertIn("if (fs.length > 0 && v.papeleraEn(d.x + x) && puente.aLaPapelera(fs) > 0)", qml)
        self.assertIn('readonly property bool puedeVaciar: typeof puente.aLaPapelera === "function"', qml)
        cpp = (V3 / "dock" / "main.cpp").read_text()
        # nunca la carpeta personal (ni lo que la contiene), ni la propia papelera; KIO y, si no, gio trash
        for pieza in ("r == casa || casa.startsWith(r + QLatin1Char('/'))", "r.startsWith(basura + QLatin1Char('/'))",
                      'args << QStringLiteral("trash:/")', 'QStringLiteral("trash"), QStringLiteral("--")'):
            self.assertIn(pieza, cpp)

    def test_el_agente_se_mueve_y_el_icono_se_ve_en_todo_el_arrastre(self):
        """JC 01/12: línea invisible, puf visible, agente movible, soltar en el escritorio con una dirección de verdad."""
        qml = (V3 / "dock" / "qml" / "Dock.qml").read_text()
        cpp = (V3 / "dock" / "main.cpp").read_text()
        # 1 · la ventana crece mientras se arrastra (y mientras dura el puf): el icono no se corta
        self.assertIn("readonly property bool pideGrande: arrastrado !== null || esfera.arrastra || puf.t < 1", qml)
        self.assertIn("height: grande ? Math.max(Math.round(200 * e), Math.round(altoPantalla * 0.9))", qml)
        self.assertIn("onHeightChanged: Qt.callLater(zonas)", qml)     # el cristal y la zona del ratón siguen al borde de abajo
        # 3 · el puf: 380 ms, encoge, aro y ocho nubecitas; en ligero sin nubecitas
        self.assertIn("duration: 380", qml)
        self.assertIn("scale: 1 - 0.8 * puf.t", qml)
        self.assertIn("model: puente.ligero ? 0 : 8", qml)
        # 4 · el agente: se arrastra, se guarda, y el dock lo lee de «agente»
        self.assertIn("puente.fijarAgente(n)", qml)
        self.assertIn('typeof puente.agente === "number" ? puente.agente : 3', qml)
        self.assertIn("Q_INVOKABLE void fijarAgente(int izquierda)", cpp)
        self.assertIn("Q_PROPERTY(int agente READ agente NOTIFY fijasCambian)", cpp)
        self.assertIn('o.insert(QStringLiteral("agente"), agente)', cpp)
        # nunca se quita: ninguna acción del menú ni del arrastre lo mete en «fuera»
        self.assertNotIn("esfera.fuera", qml)
        # 2 · soltar un programa del inicio en el escritorio: file:/// absoluta con %XX y «enlace» permitido
        inicio = (V3 / "cara" / "qml" / "Inicio.qml").read_text()
        self.assertIn('"file://" + celda.app.ruta.split("/").map(encodeURIComponent)', inicio)
        self.assertIn("Drag.supportedActions: Qt.CopyAction | Qt.LinkAction", inicio)

    def test_el_json_del_agente_lo_lee_igual_el_dock_y_python(self):
        cpp = (V3 / "dock" / "main.cpp").read_text()
        self.assertIn('o.value(QStringLiteral("agente"))', cpp.replace("const QJsonValue a = ", ""))
        # el de serie son tres, como AGENTE_SERIE y como el 3 de Dock.qml
        self.assertEqual(dock.AGENTE_SERIE, 3)
        self.assertIn("int m_agente = 3;", cpp)


if __name__ == "__main__":
    unittest.main()
