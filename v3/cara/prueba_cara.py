# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de la cara (python3 -m unittest prueba_cara, en v3/cara). Sin red ni micrófono.

1. El núcleo falso habla el contrato (siempre).
2. La cara de verdad (si está construida y hay Qt): se conecta, se presenta, pinta los 7 tipos de tarjeta sin
   avisos de QML, manda «pedido» y «toque» bien formados; el panel lateral, el modo agente y el inicio cargan, se
   abren y se cierran sin avisos. Corre sin pantalla (QT_QPA_PLATFORM=offscreen).
"""
import re
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from nucleo_falso import NucleoFalso, para_registro  # noqa: E402

# Avisos de QML que no pueden salir nunca en el registro de la cara
AVISOS = (".qml:", "TypeError", "ReferenceError", "Unable to assign", "Binding loop", "Error:", "polish", "no cargó")
CRUDOS = ("Errno", "Traceback", "urlopen", "Connection", "HTTP", "None", "Exception", "undefined", "null", "NaN")


class PruebaNucleoFalso(unittest.TestCase):
    """El doble del núcleo responde con mensajes del contrato."""

    def conversar(self, envios, esperar=0.3):
        async def caso():
            d = tempfile.mkdtemp()
            ruta = os.path.join(d, "nucleo.sock")
            n = NucleoFalso(ruta, rapido=0)
            await n.arrancar()
            lector, escritor = await asyncio.open_unix_connection(ruta)
            escritor.write(b'{"tipo": "hola", "soy": "cara"}\n')
            for m in envios:
                escritor.write((json.dumps(m) + "\n").encode())
            await escritor.drain()
            recibidos = []
            fin = time.monotonic() + esperar
            while time.monotonic() < fin:
                try:
                    linea = await asyncio.wait_for(lector.readline(), 0.05)
                except asyncio.TimeoutError:
                    continue
                if not linea:
                    break
                recibidos.append(json.loads(linea))
            escritor.close()
            n.servidor.close()
            shutil.rmtree(d, ignore_errors=True)
            return recibidos
        return asyncio.run(caso())

    def test_hola_listo(self):
        r = self.conversar([])
        self.assertEqual(r[0]["tipo"], "listo")

    def test_pedido_hecho(self):
        r = self.conversar([{"tipo": "pedido", "texto": "abre la calculadora", "origen": "texto"}])
        tipos = [m["tipo"] for m in r]
        self.assertEqual(tipos[1:3], ["estado", "eco"])
        tarjetas = [m for m in r if m["tipo"] == "tarjeta"]
        self.assertEqual(tarjetas[0]["clase"], "hecho")
        self.assertEqual(r[-1], {"tipo": "estado", "estado": "reposo"})

    def test_no_entendi_tres_salidas(self):
        r = self.conversar([{"tipo": "pedido", "texto": "flurb", "origen": "voz"}])
        t = [m for m in r if m["tipo"] == "tarjeta"][0]
        self.assertEqual((t["clase"], t["botones"]), ("no_entendi", ["buscar", "nota", "corregir"]))

    def test_wifi_clave(self):
        r = self.conversar([{"tipo": "pedido", "texto": "conéctate al wifi Casa", "origen": "texto"}], esperar=1.2)
        t = [m for m in r if m["tipo"] == "tarjeta"][0]
        self.assertEqual((t["clase"], t["red"]), ("clave", "Casa"))

    def test_registro_sin_clave(self):
        linea = para_registro({"tipo": "clave_wifi", "red": "Casa", "clave": "secreta99"})
        self.assertNotIn("secreta99", linea)
        self.assertIn("9 caracteres", linea)

    def test_textos_sin_crudos(self):
        r = self.conversar([{"tipo": "pedido", "texto": t, "origen": "texto"} for t in
                            ("qué tiempo hace", "busca facturas", "vacía la papelera", "ordena las fotos")], esperar=0.5)
        for m in r:
            for k in ("texto", "detalle"):
                v = json.dumps(m.get(k, ""), ensure_ascii=False)
                for c in CRUDOS:
                    self.assertNotIn(c, v)


# revisión 28/11 (H1): la de pruebas (MARKAI_CARA_PRUEBAS=1 sh construir.sh); la instalada no lee MARKAI_CARA_*
BINARIO = os.path.join(AQUI, "markai-cara-prueba")


QML = os.path.join(AQUI, "qml")


def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


def qml(nombre):
    """El QML como lo ve una persona en español: los textos van envueltos en T.t("…") (rama idioma-en, 14/12) y
    aquí se quitan para que las pruebas sigan mirando los textos de siempre."""
    return re.sub(r'T\.t\(("(?:[^"\\]|\\.)*")\)', r"\1", leer(os.path.join(QML, nombre)))


class PruebaQmlSinQt(unittest.TestCase):
    """Lo que se puede mirar sin Qt (en el Mac): lo arreglado el 22/11 tras las fotos del Asus."""

    def test_ninguna_letra_bajo_13(self):
        # cada tamaño de letra pasa por px() / Math.max(13…) o sale de una letra que ya pasó por ahí
        seguras = ("px(", "Math.max(13", "letra", "t.tPeque", "filaT.letraFila", "parent.width * 0.7", "p.height * 0.085")
        archivos = [f for f in os.listdir(QML) if f.endswith(".qml")] + ["../../dock/qml/Dock.qml"]
        for nombre in archivos:
            for n, linea in enumerate(qml(nombre).splitlines(), 1):
                for m in re.finditer(r"pixelSize:\s*([^;}\n]+)", linea):
                    expr = m.group(1).strip()
                    self.assertTrue(any(s in expr for s in seguras), f"{nombre}:{n}: letra sin mínimo: {expr}")
                    self.assertNotRegex(expr, r"Math\.max\((?:1[0-2]|[0-9]),", f"{nombre}:{n}: mínimo bajo 13")
        for nombre, letra in (("Agente.qml", "letra: px("), ("Panel.qml", "letra: px("), ("Cara.qml", "letra: px("),
                              ("Inicio.qml", "letra: px(")):
            self.assertIn(letra, qml(nombre), nombre)
            self.assertIn("function px(n) { return Math.max(13, Math.round(n)) }", qml(nombre), nombre)

    def test_esfera_sin_recorte(self):
        """JC 22/11: en el modo agente la esfera salía dentro de un cuadrado («un JPG mal pegado»): estaba dentro de
        una lista que recorta (clip) y su resplandor se dibuja fuera de la esfera. Ahora va fuera de la lista."""
        texto = qml("Agente.qml")
        lista = texto.index("id: ladoLista")
        inicio_lista = texto.rindex("Flickable {", 0, lista)
        fin_lista = texto.index("\n            }\n", lista)
        esfera = texto.index("id: esfera\n")
        self.assertFalse(inicio_lista < esfera < fin_lista, "la esfera grande sigue dentro de la lista que recorta")
        # JC 23/11: «antes la esfera era bonita»: su tamaño de antes del 22/11 (la columna del 26 %, sin el «tamaño de
        # todo»: 221 px a 1366 × 768) y sobre un fondo oscuro
        self.assertIn("(Math.round(a.width * 0.26) - 48 * sBase) * 0.72", texto)
        # y ninguna esfera vive dentro de algo con clip en las demás superficies
        for nombre in ("Panel.qml", "Cara.qml", "Agente.qml"):
            t = qml(nombre)
            for m in re.finditer(r"MarkaiEsfera \{", t):
                antes = t[:m.start()]
                abiertos = []
                for linea in antes.splitlines():
                    sangria = len(linea) - len(linea.lstrip())
                    while abiertos and abiertos[-1][0] >= sangria and linea.strip().startswith("}"):
                        abiertos.pop()
                    if linea.rstrip().endswith("{"):
                        abiertos.append((sangria, linea.strip()))
                self.assertFalse(any(x[1].startswith("Flickable") for x in abiertos), f"{nombre}: esfera en una lista")
        # el sombreador ya da 0 fuera de su círculo (resplandor premultiplicado que llega a 0 en el borde del plano)
        frag = qml("esfera.frag")
        self.assertIn("float caida=1.-smoothstep(1.,fz,r);", frag)
        self.assertIn("fragColor=vec4(c*edge+luz,edge+al*(1.-edge))*qt_Opacity;", frag)

    def test_vidrio_mas_transparente_y_legible(self):
        """JC 22/11: «casi opaco»; JC 23/11: «se ve como muy puesto encima, no se ve la transparencia». Piezas de vidrio
        que flotan, con el desenfoque de KWin solo detrás de cada pieza, redondeado (puente.cristal). JC 24/11: un solo
        vidrio para todo (Vidrio.qml), algo más claro («como unas gafas»), con el texto a ≥ 4,5:1 aun con una ventana
        blanca detrás: 66 % detrás de lo que se lee, 54 % en lo demás, y la sombra solo por fuera."""
        agente, panel, vidrio = qml("Agente.qml"), qml("Panel.qml"), qml("Vidrio.qml")
        self.assertIn("readonly property color tinte: claro ? tema.tinte : Qt.rgba(0.04, 0.05, 0.09, 1)", vidrio)
        self.assertIn("readonly property real cuerpo: claro ? (desenfoque ? 0.55 : 0.88) : desenfoque ? 0.54 : 0.88", vidrio)
        self.assertIn("readonly property real leer: claro ? (desenfoque ? 0.56 : 0.93) : desenfoque ? 0.66 : 0.93", vidrio)
        # la pieza descuenta lo que ya hay debajo (el velo del modo agente) y la placa completa el cuerpo hasta lectura
        self.assertIn("1 - (1 - total) / Math.max(0.01, 1 - debajo)", vidrio)
        self.assertIn("1 - (1 - leer) / (1 - cuerpo)", vidrio)
        # la sombra son anillos por fuera: nada oscurece el vidrio por dentro (antes caía debajo: ~64 % y ~75 % de verdad)
        self.assertIn('color: "transparent"\n            border.width: modelData.d', vidrio)
        self.assertIn("GradientStop { position: 0.5; color: Qt.rgba(1, 1, 1, 0.45) }", vidrio)   # filo más claro arriba
        self.assertIn("readonly property real velo: puente.ligero ? 0.85 : 0.24", agente)
        self.assertEqual(agente.count("lectura: true; debajo: a.velo"), 3)   # cabecera, conversación y la esfera
        self.assertNotIn("component Vidrio", agente)
        self.assertIn("Vidrio {\n        id: fondo", panel)
        self.assertEqual(panel.count("color: fondo.placa"), 4)
        for t in (agente, panel):
            self.assertIn("puente.cristal(", t)
            self.assertIn('typeof puente.cristal !== "function"', t)   # con un programa anterior, sin errores
        # con un programa de la cara anterior al 20/11 (sin «desenfoque») el panel ya no sale opaco
        self.assertIn('typeof puente.desenfoque === "boolean" ? puente.desenfoque : !puente.ligero', panel)
        # los textos claros de las piezas, por encima del 4,5:1 (los grises de antes, #C2C9D3, no llegaban)
        for t in (agente, panel):
            self.assertNotIn('"#C2C9D3"', t)
        # sin desenfoques hechos en QML (caros en la HD 4000): el desenfoque es el de KWin
        for nombre in ("Agente.qml", "Panel.qml", "Cara.qml", "Vidrio.qml", "../../dock/qml/Dock.qml"):
            self.assertNotRegex(qml(nombre), r"MultiEffect|FastBlur|GaussianBlur|blurEnabled")

    def test_un_solo_vidrio(self):
        """JC 24/11: «ahora se ven tres diferentes: la barra de arriba es negra con media luz, el dock tiene una
        transparencia pero oscura y la ventana nueva se ve como azul… deben hablar el mismo idioma». La barra que nace de
        la esfera, el dock y la barra de arriba (el tema de Plasma) usan el mismo vidrio que el panel."""
        cara, dock = qml("Cara.qml"), qml("../../dock/qml/Dock.qml")
        self.assertEqual(cara.count("Vidrio { anchors.fill: parent; z: -1"), 4)   # pasos, aviso largo, hoja y barra
        self.assertNotIn("0.78 * barraZona.cristal", cara)
        self.assertNotIn('"#CC0E1015"', cara)
        for gris in ('"#8C8C8C"', '"#6B7380"'):   # grises que no llegaban a 4,5:1 sobre el vidrio
            self.assertNotIn(gris, cara)
        self.assertIn("Vidrio {\n            x: cristal.x", dock)
        self.assertNotIn("Qt.rgba(1, 1, 1, puente.ligero ? 0.22 : 0.14)", dock)
        construir = leer(os.path.join(AQUI, "../dock/construir.sh"))
        self.assertIn('"$AQUI/../cara/qml/Vidrio.qml"', construir)
        # la barra de arriba: los mismos números en el tema de Plasma, sin el efecto «contraste» ni volverse opaca
        tema = os.path.join(AQUI, "../../sistema/debian/tema/plasma")
        generar = leer(os.path.join(tema, "generar.py"))
        self.assertIn('VIDRIO = {"tinte": (0.04, 0.05, 0.09), "lectura": 0.66, "lectura_sin_desenfoque": 0.93}', generar)
        plasmarc = leer(os.path.join(tema, "markai/plasmarc"))
        self.assertRegex(plasmarc, r"\[ContrastEffect\]\nenabled=false")
        self.assertRegex(plasmarc, r"\[AdaptiveTransparency\]\nenabled=false")
        sal = tempfile.mkdtemp(prefix="markai-tema-")
        self.addCleanup(shutil.rmtree, sal, True)
        subprocess.run([sys.executable, os.path.join(tema, "generar.py"), sal], check=True)
        barra = leer(os.path.join(sal, "translucent/widgets/panel-background.svg"))
        self.assertIn('fill="rgb(10, 13, 23)" fill-opacity="0.66"', barra)
        menu = leer(os.path.join(sal, "translucent/dialogs/background.svg"))
        self.assertIn('fill="rgb(10, 13, 23)" fill-opacity="0.66"', menu)   # JC 26/11: como el panel (antes 80 %)

    def test_una_sola_esfera(self):
        """JC 23/11: «la esfera se baja, desaparece y aparece de nuevo»; «salta, salta y después aparece la barra». La
        esfera del inicio de Plasma, la del dock y la de la barra están en el mismo sitio y al mismo tamaño: el centro
        de la pantalla y el icono del dock (mismas cuentas en los tres)."""
        dock = qml("../../dock/qml/Dock.qml")
        splash = qml("../../../sistema/debian/tema/lnf/org.markai.os/contents/splash/Splash.qml")
        cara = qml("Cara.qml")
        cuenta = "Math.round(Math.max(36, Math.min(60, 40 + ("
        self.assertIn(cuenta + "altoPantalla - 768) * 8 / 312)) * tam)", dock)
        self.assertIn(cuenta + "height - 768) * 8 / 312)) * tam)", splash)
        self.assertIn(cuenta + "(Screen.height > 0 ? Screen.height : 768) - 768) * 8 / 312)) * tam)", cara)
        # el centro de la esfera, desde abajo: margen + relleno + medio icono
        self.assertIn("readonly property real margen: Math.round(base * 0.12)", dock)
        self.assertIn("readonly property real relleno: Math.round(base * 0.18)", dock)
        self.assertIn("height - Math.round(base * 0.12) - Math.round(base * 0.18) - base / 2", splash)
        self.assertIn("Math.round(dockBase * 0.12) + Math.round(dockBase * 0.18) + dockBase / 2", cara)
        # el dock reparte las apps a los lados de la esfera, que queda siempre en el centro
        self.assertIn("x[cE] = c0 - w[cE] / 2", dock)
        # el dock nace de la esfera cuando ya no cambia (no a cada app que llega) y la barra nace y se recoge en ella
        self.assertIn("property real nace: 0", dock)
        self.assertIn("Connections { target: tareas; function onCountChanged() { v.asentar() } }", dock)
        self.assertIn("width: 40 * v.e + (v.dockBase - 40 * v.e) * (1 - v.ap)", cara)
        self.assertNotIn("transform: Translate { y: (1 - v.ap) * 28 * v.e }", cara)
        # el inicio de Plasma usa la esfera viva del dock y su dibujo solo si no hay
        self.assertIn("file:///usr/lib/markai/v3/dock/qml/MarkaiEsfera.qml", splash)

    def test_inicio_con_vida(self):
        """JC 24/11: «la esfera parece quieta». En el inicio el líquido va más vivo y salen las ondas de Onde; al bajar
        al dock todo vuelve a la esfera quieta (mismo «tiempo») y el agua se para. El dock en reposo, sin cambios."""
        splash = qml("../../../sistema/debian/tema/lnf/org.markai.os/contents/splash/Splash.qml")
        esfera, dock = qml("MarkaiEsfera.qml"), qml("../../dock/qml/Dock.qml")
        self.assertIn('fragmentShader: "file:///usr/lib/markai/v3/cara/qml/onde.frag.qsb"', splash)
        self.assertIn("if (\"viveza\" in item) item.viveza = 2.5", splash)
        self.assertIn("agua.proxima = agua.t + 2.4", splash)
        self.assertIn('property: "tiempo"; to: 7', splash)
        self.assertIn("property real tiempo: 7", esfera)
        self.assertIn('NumberAnimation { target: agua; property: "opacity"; to: 0', splash)
        self.assertIn("running: agua.visible", splash)   # reloj parado al terminar
        self.assertIn('estado === "riposo" ? o[0] * viveza : o[0]', esfera)
        self.assertNotIn("viveza", dock)                  # el dock sigue quieto en reposo (respira: false)
        # los nombres de los uniformes de onde.frag que usa el inicio
        frag = qml("onde.frag")
        for u in ("vec2 res;", "float tempo;", "float fase;", "vec2 sfera;", "mat4 m5;"):
            self.assertIn(u, frag)

    def test_botones_con_teclado(self):
        t = qml("Tarjeta.qml")
        for cosa in ("activeFocusOnTab: !t.respondida", "Keys.onReturnPressed: pulsar()", "Keys.onEnterPressed: pulsar()",
                     "Keys.onEscapePressed:", "Keys.onShortcutOverride:", "Accessible.role: Accessible.Button",
                     "Accessible.name: etiqueta.text", "Accessible.onPressAction: pulsar()",
                     "border.color: activeFocus ? t.cAcento"):
            self.assertIn(cosa, t)
        # el teclado tampoco confirma un botón recién salido (como el ratón)
        self.assertIn("function pulsar() { if (!t.respondida && Date.now() - t.nacio > 400)", t)

    def test_clic_fuera_y_esc_sin_programa_nuevo(self):
        """JC 24/11: abierta por voz, un clic fuera no la cerraba (no perdía el teclado ni cambiaba la ventana activa) y
        Esc tampoco. Todo va en QML (la actualización no lleva el programa): la ventana mide la pantalla, abierta recibe
        todos los clics (un fondo invisible los cierra), el teclado es suyo mientras está abierta, y al cerrar devuelve
        clics y teclado lo primero de todo."""
        cara = qml("Cara.qml")
        self.assertIn("width: Screen.width > 0 ? Screen.width :", cara)
        self.assertIn("height: Screen.height > 0 ? Screen.height :", cara)
        self.assertIn("entrada = [{ x: 0, y: 0, w: v.width, h: v.height, r: 0 }]", cara)
        self.assertRegex(cara, r"MouseArea \{\s*id: fondo\s*anchors.fill: parent\s*enabled: v.abierta")
        self.assertIn("onPressed: (ev) => v.clicFondo(ev.x, ev.y)", cara)
        # el fondo va debajo de todo lo de la escena (primer hijo): la barra, la hoja y los pasos quedan encima
        escena = cara[cara.index("id: escena"):]
        self.assertLess(escena.index("id: fondo"), escena.index("id: barraFinal"))
        # abrir: teclado y zonas ya; cerrar: zonas vacías y teclado devuelto antes que nada
        abrir = cara[cara.index("function abrir(motivo)"):cara.index("function cerrar(")]
        self.assertIn("darTeclado(true)", abrir)
        self.assertIn("calcZonas()", abrir)
        self.assertIn("function darTeclado(si) {\n        tecladoDado = si\n        puente.teclado(si)", cara)
        cerrar = cara[cara.index("function cerrar("):cara.index("property bool haciaAgente")]
        self.assertLess(cerrar.index("puente.zonas([], [])"), cerrar.index("puente.cerrando()"))
        self.assertLess(cerrar.index("darTeclado(false)"), cerrar.index("puente.cerrando()"))
        # la gracia del segundo y medio sigue, solo para perder el teclado (revisión 25/11: no para un clic de verdad)
        self.assertIn('fuera("clic en la pantalla")', cara)
        self.assertIn('if (por !== "clic en la pantalla" && Date.now() - abiertaEn < 1500)', cara)
        # Esc: atajo de toda la app mientras está abierta, y además la tecla en la escena
        self.assertRegex(cara, r'Shortcut \{\s*sequence: "Esc"\s*context: Qt.ApplicationShortcut\s*enabled: v.abierta')
        self.assertIn('Keys.onEscapePressed: v.cerrar("esc")', cara)
        # en la barra, un botón con «No» no se queda la tecla Esc
        self.assertIn("escCierra: true", cara)
        self.assertIn("escCierra: c.escCierra", qml("Conversacion.qml"))
        self.assertIn("boton.conNo && !t.escCierra", qml("Tarjeta.qml"))
        # «Seguir en el panel →» siempre, sin tapar «Esc o un clic fuera para cerrar»
        boton = cara[cara.index("id: botonPanel"):cara.index("id: textoPanel")]
        self.assertNotIn("visible:", boton)
        self.assertNotIn("hayMas", cara)
        self.assertIn("width: Math.max(0, parent.width - botonPanel.width - Math.round(v.letra))", cara)
        # el programa de la ISO también lo devuelve todo al retirarse, y el teclado existe en el programa viejo
        with open(os.path.join(AQUI, "main.cpp"), encoding="utf-8") as f:
            cpp = f.read()
        self.assertIn("Q_INVOKABLE void teclado(bool exclusivo)", cpp)
        retirar = cpp[cpp.index("Q_INVOKABLE void retirar()"):cpp.index("Q_INVOKABLE void log(")]
        self.assertLess(retirar.index("setMask(QRegion(0, 0, 1, 1))"), retirar.index("setVisible(false)"))
        self.assertIn("teclado(false)", retirar)

    def test_aviso_sin_programa_nuevo(self):
        """Revisión 25/11 (robo del teclado), en QML (la actualización no lleva el programa): abierta por un aviso, ni
        teclado ni foco ni toda la pantalla; el programa de la ISO de antes no dice el motivo y se deduce."""
        cara = qml("Cara.qml")
        abrir = cara[cara.index("function abrir(motivo)"):cara.index("function tocada()")]
        aviso = abrir[abrir.index("if (deAviso) {"):abrir.index("darTeclado(true)")]
        self.assertIn("return", aviso)
        self.assertNotIn("forceActiveFocus", aviso)
        self.assertIn('function onPideAbrir(motivo) { v.pideAbrir(v.queMotivo(motivo)) }', cara)
        self.assertIn("if (guiaVisible) cerrarGuia()\n        abrir(motivo)", cara)   # JC 26/11: con la bienvenida a la vista
        self.assertIn('return Date.now() - avisoEn < 3000 ? "aviso" : "persona"', cara)
        # las zonas: solo lo que se ve
        self.assertIn('zonasDadas = "barra"', cara)
        # nada de lo que abre la barra desde QML pasa sin motivo
        self.assertNotIn("puente.mostrar(\"", cara)
        self.assertIn('cara.mostrarPor("inicio")', qml("Inicio.qml"))
        # perder el foco o que se active otra ventana no cierra un aviso
        self.assertIn("if (deAviso) return", cara[cara.index("function fuera(por)"):])
        # el programa la sigue llamando con un solo argumento
        self.assertIn("function activaCambia(activa) {", cara)

    def test_tamano_de_todo(self):
        cara = qml("Cara.qml")
        self.assertIn('case "tamano":', cara)
        self.assertIn("if (f >= 0.85 && f <= 1.15) tam = f", cara)
        for nombre in ("Agente.qml", "Panel.qml", "Inicio.qml"):
            self.assertIn("cara && cara.tam > 0 ? cara.tam : 1", qml(nombre), nombre)
        dock = qml("../../dock/qml/Dock.qml")
        self.assertIn("Kirigami.Theme.defaultFont.pointSize / 10", dock)
        # el dock y el inicio hacen la misma cuenta del icono (el menú sale justo encima)
        self.assertIn("Math.round(Math.max(36, Math.min(60, 40 + (altoPantalla - 768) * 8 / 312)) * tam)", dock)
        self.assertIn("Math.round(Math.max(36, Math.min(60, 40 + (height - 768) * 8 / 312)) * tam)", qml("Inicio.qml"))


class PruebaBienvenidaSinQt(unittest.TestCase):
    """JC 26/11: la bienvenida de la primera vez y la guía, mirando el QML (sin Qt, también en el Mac)."""

    def test_ligera_y_con_el_vidrio(self):
        b = qml("Bienvenida.qml")
        self.assertIn("Vidrio { anchors.fill: parent; desenfoque: !b.ligero; lectura: true; debajo: b.velo", b)
        self.assertIn("function px(n) { return Math.max(13, Math.round(n)) }", b)
        self.assertNotRegex(b, r"MultiEffect|FastBlur|GaussianBlur|blurEnabled|ShaderEffect")   # el único sombreador: la esfera
        self.assertEqual(b.count("MarkaiEsfera {"), 1, "un solo protagonista")
        self.assertIn("respira: !b.quieta && !b.ligero", b)       # quieta tras 45 s sin tocar nada: cero cuadros
        self.assertIn("Timer { id: reposo; interval: 45000", b)
        self.assertIn('typeof puente.cristal !== "function"', b)   # con un programa anterior, sin errores
        self.assertNotIn("Flickable", b)                           # la esfera nunca dentro de algo que recorta
        self.assertIn('font.family: b.fuente', b)
        self.assertIn('readonly property string fuente: "Schibsted Grotesk"', b)
        # solo cambia opacidad, posición y escala de capas; salida rápida y frenada suave, sin rebotes
        self.assertNotRegex(b, r"Easing\.(?:OutBack|OutElastic|OutBounce|InOutBack)")

    def test_accesible(self):
        b = qml("Bienvenida.qml")
        for cosa in ('Shortcut { sequence: "Esc"; onActivated: b.salir() }', 'Shortcut { sequence: "Right"',
                     "activeFocusOnTab: true", "Accessible.role: Accessible.Button", "Keys.onReturnPressed:",
                     "Keys.onSpacePressed:", 'border.color: activeFocus ? tema.acento', "Accessible.role: Accessible.Heading"):
            self.assertIn(cosa, b)
        for gris in ('"#8C8C8C"', '"#6B7380"', '"#9AA3B0"', '"#7C8593"'):   # grises que no llegan a 4,5:1 en el vidrio
            self.assertNotIn(gris, b)

    def test_frases_como_pedido_normal(self):
        b = qml("Bienvenida.qml")
        self.assertIn('cara.enviarTexto(texto, "", true)', b)       # el mismo camino que la barra: pasa por los frenos
        self.assertIn('puente.enviar({ tipo: "bienvenida", accion: "abierta", modo: modo })', b)
        self.assertIn('puente.enviar({ tipo: "bienvenida", accion: "cerrada", modo: modo })', b)
        cara = qml("Cara.qml")
        self.assertIn("if (guiaVisible && !deLaPersona(motivo)) return", cara)   # lo que contesta se ve en ella
        self.assertIn('source: v.guiaEnCapa ? "BienvenidaCapa.qml" : "Bienvenida.qml"', cara)
        self.assertIn("active: v.guiaModo.length > 0", cara)                  # oculta, no existe
        capa = qml("BienvenidaCapa.qml")
        self.assertIn("KeyboardInteractivityExclusive", capa)
        self.assertIn("LayerShell.Window.LayerOverlay", capa)

    def test_la_guia_en_el_inicio(self):
        self.assertIn('["markai-guia", "Guía"]', qml("Inicio.qml"))
        self.assertIn('puente.enviar({ tipo: "guia.abre" })', qml("Inicio.qml"))
        raiz = os.path.join(AQUI, "..", "..")
        lanzador = leer(os.path.join(raiz, "v3/sistema/markai-guia.desktop"))
        self.assertIn("Name[es]=Guía de Markai", lanzador)
        self.assertIn("Icon=markai-guia", lanzador)
        self.assertIn("Exec=/usr/bin/python3 /usr/lib/markai/v3/sistema/guia", lanzador)
        montar = leer(os.path.join(raiz, "sistema/montar-sistema.sh"))
        self.assertIn('install -m 755 "$ORIGEN/v3/sistema/guia" "$V3/sistema/"', montar)
        self.assertIn("/usr/share/applications/markai-guia.desktop", montar)
        icono = os.path.join(raiz, "sistema/debian/tema/iconos/markai/apps/markai-guia.svg")
        self.assertTrue(os.path.exists(icono), "el icono de la guía en el tema de Markai")
        self.assertIn('"guia": (', leer(os.path.join(raiz, "sistema/debian/tema/iconos/color/hacer.py")))

    def test_ventanas_de_markai_fuera_del_dock(self):
        """JC 28/11: al abrirse la bienvenida salía un momento en el dock un icono «W» (app desconocida). Sin la capa
        en QML, la bienvenida y el protector se hacen capa desde el programa antes de mostrarse; y los lanzadores de
        Markai no dejan el icono «abriéndose» (solo despiertan a la cara, que ya está en marcha)."""
        cpp = leer(os.path.join(AQUI, "main.cpp"))
        self.assertIn("Q_INVOKABLE bool capaPantallaCompleta(QObject *ventana, const QString &ambito)", cpp)
        self.assertIn("if (!m_wayland || !w || w->isVisible())", cpp)   # nunca una ventana ya mostrada
        cara = qml("Cara.qml")
        self.assertIn('puente.capaPantallaCompleta(item, "markai-bienvenida")) item.capa = true', cara)
        self.assertIn('puente.capaPantallaCompleta(item, "markai-reposo")) item.capa = true', cara)
        for q in ("Bienvenida.qml", "Reposo.qml"):
            self.assertIn("visible: false", qml(q), q)   # se crea oculta: la capa se pone antes de existir en pantalla
        raiz = os.path.join(AQUI, "..", "..")
        for d in ("markai-guia", "markai-agente", "markai-cara"):
            self.assertIn("\nStartupNotify=false\n", leer(os.path.join(raiz, f"v3/sistema/{d}.desktop")), d)


class PruebaProtectoresAjustesSinQt(unittest.TestCase):
    """JC 02/12: «Protector de pantalla» en Preferencias (junto a «Fondo de escritorio»)."""

    def test_ventana_y_conexion(self):
        v = qml("ProtectoresAjustes.qml")
        self.assertIn("Tema { id: tema }", v)
        sin_arte = v.replace('"#05070D"', "").replace('"#8EC2F2"', "").replace('"#2F5FB8"', "")
        self.assertNotRegex(sin_arte, r'"#[0-9A-Fa-f]{6}"')   # el resto, todo del Tema
        self.assertIn('puente.enviar({ tipo: "protector.elige", cual: modelData.cual })', v)
        self.assertIn('puente.enviar({ tipo: "protector.prueba" })', v)
        self.assertIn("sourceSize.width: 320", v)          # imágenes fijas pequeñas, sin vídeo ni shader
        self.assertNotIn("ShaderEffect", v)
        self.assertNotIn("Video", v)
        self.assertIn("Keys.onEscapePressed: w.close()", v)
        self.assertIn("transientParent: null", v)   # revisión VM 02/12: hija de la barra escondida no se veía
        cara = qml("Cara.qml")
        self.assertIn('case "protector.ajustes":', cara)
        self.assertIn("active: v.protectoresAbierta", cara)      # cerrada, no existe
        self.assertIn('source: "ProtectoresAjustes.qml"', cara)
        for nombre in ("onde", "corona", "risonanza"):
            self.assertTrue(os.path.isfile(os.path.join(QML, "protectores", nombre + ".jpg")), nombre)

    def test_aparece_en_preferencias_junto_al_fondo(self):
        raiz = os.path.join(AQUI, "..", "..")
        d = leer(os.path.join(raiz, "v3/sistema/markai-protector.desktop"))
        self.assertIn("X-KDE-ServiceTypes=SystemSettingsExternalApp", d)
        self.assertIn("X-KDE-System-Settings-Parent-Category=appearance", d)   # la de kcm_wallpaper (peso 10)
        self.assertIn("X-KDE-Weight=11", d)
        self.assertIn("Name[es]=Protector de pantalla", d)
        self.assertIn("Exec=/usr/bin/python3 /usr/lib/markai/v3/sistema/protector", d)
        self.assertTrue(os.access(os.path.join(raiz, "v3/sistema/protector"), os.X_OK))
        montar = leer(os.path.join(raiz, "sistema/montar-sistema.sh"))
        self.assertIn("/usr/share/plasma/systemsettings/externalmodules/markai-protector.desktop", montar)
        self.assertIn('install -m 755 "$ORIGEN/v3/sistema/protector" "$V3/sistema/"', montar)


class PruebaTemaSinQt(unittest.TestCase):
    """Lupa 30/11 (aspecto, punto 1): lo propio de Markai sigue el claro y el oscuro elegidos, en vivo. Los colores
    salen de Tema.qml (nunca sueltos) y en claro son los del cristal claro de la barra de arriba."""

    PIEZAS = ("Panel.qml", "Inicio.qml", "Tarjeta.qml", "Conversacion.qml", "Agente.qml", "Bienvenida.qml", "Cara.qml",
              "../../dock/qml/Dock.qml")
    # lo que puede quedar escrito a mano: los colores de las apps y sus luces en el dock, la carpeta del modo agente,
    # el avatar azul (con su letra blanca), el código QR (negro sobre blanco) y el brillo azul del modo agente
    PERMITIDOS = re.compile(r'fillStyle|GradientStop|tono:|\?\? "#|"org\.kde\.|"firefox"|"markai-papelera": "#|'
                            r'"#3E6FB8"|"#FFFFFF"   // sobre su azul|tema\.claro \? |Qt\.rgba\(0\.(4[37]|6[37]), |'
                            r'return Qt\.rgba\(\(n|icono\.pide \? "#F2A65A"')

    def test_sin_colores_sueltos(self):
        for nombre in self.PIEZAS:
            for n, linea in enumerate(qml(nombre).splitlines(), 1):
                if self.PERMITIDOS.search(linea) or linea.lstrip().startswith("//"):
                    continue
                self.assertNotRegex(linea, r'"#[0-9A-Fa-f]{6,8}"|Qt\.rgba\(', f"{nombre}:{n}: color suelto: {linea.strip()}")
            self.assertIn("Tema { id: tema }", qml(nombre), nombre)

    def test_claro_en_vivo_y_sus_numeros(self):
        tema = qml("Tema.qml")
        # sigue el esquema elegido (Qt y, si no lo sabe, la paleta de KDE), sin reiniciar
        self.assertIn("SystemPalette { colorGroup: SystemPalette.Active }", tema)
        self.assertIn("readonly property bool claro: esquema === 1 || (esquema !== 2 && paleta.window.hslLightness > 0.5)", tema)
        # los del cristal claro (generar.py VIDRIO_CLARO, MarkaiClaro.colors): blanco frío, texto y secundario, azul
        self.assertIn("Qt.rgba(250 / 255, 251 / 255, 254 / 255, 1)", tema)
        self.assertIn('readonly property color texto: claro ? "#0A0D17"', tema)
        self.assertIn('readonly property color secundario: claro ? "#1E2330"', tema)
        self.assertIn('readonly property color acento: claro ? "#2D6BD6"', tema)
        self.assertIn("Math.max(0.55, a)", tema)   # nunca menos que el 55 % en claro (texto oscuro con negro detrás)
        generar = leer(os.path.join(AQUI, "../../sistema/debian/tema/plasma/generar.py"))
        self.assertIn('VIDRIO_CLARO = {"tinte": (250, 251, 254), "lectura": 0.55', generar)
        vidrio = qml("Vidrio.qml")
        self.assertIn("Tema { id: tema }", vidrio)
        self.assertIn("border.color: tema.filo", vidrio)
        # la placa de lectura usa el tinte del momento (blanco frío en claro)
        self.assertIn("Qt.rgba(tinte.r, tinte.g, tinte.b, 1 - (1 - leer) / (1 - cuerpo))", vidrio)
        # Tema.qml no choca con otro «Tema» (la bienvenida tenía un componente con ese nombre)
        self.assertNotIn("component Tema:", qml("Bienvenida.qml"))

    def test_el_dock_lleva_el_tema(self):
        raiz = os.path.join(AQUI, "..", "..")
        self.assertIn('"$AQUI/../cara/qml/Tema.qml"', leer(os.path.join(AQUI, "../dock/construir.sh")))
        self.assertIn('install -m 644 "$ORIGEN/v3/cara/qml/Tema.qml" "$V3/dock/qml/Tema.qml"',
                      leer(os.path.join(raiz, "sistema/montar-sistema.sh")))
        self.assertIn('cp "$T/v3/cara/qml/Tema.qml" "$C/dock/"', leer(os.path.join(raiz, "sistema/actualizacion/hacer-actualizacion.sh")))
        # los iconos de línea del dock y del inicio, con la paleta del esquema (nunca negro sobre negro)
        dock = qml("../../dock/qml/Dock.qml")
        self.assertEqual(dock.count("Kirigami.Theme.colorSet: Kirigami.Theme.Window"), 2)
        self.assertIn('(tema.claro ? "?claro" : "?oscuro")', qml("Inicio.qml"))
        self.assertIn("pedidoId.section(QLatin1Char('?'), 0, 0)", leer(os.path.join(AQUI, "main.cpp")))

    def test_apagar_suspender_cerrar_sesion_y_cambiar(self):
        """Lupa 30/11 (escritorio, punto 3): en el pie del inicio, «Suspender»; al tocar a la persona, «Cerrar sesión»
        y «Cambiar de usuario» (este, con más de una cuenta). Las llamadas de siempre de KDE y logind."""
        inicio, cpp = qml("Inicio.qml"), leer(os.path.join(AQUI, "main.cpp"))
        for b in ('texto: "Suspender"', 'onPulsado: w.sistema("suspender")', 'texto: "Cerrar sesión"',
                  'onPulsado: w.sistema("salir")', 'visible: w.cuentas > 1; texto: "Cambiar de usuario"',
                  'onPulsado: w.sistema("cambiar")', '"¿Cierro la sesión ahora?"'):
            self.assertIn(b, inicio)
        # con un programa de la cara anterior (sin «cuentas»), no se enseña lo que no sabe hacer
        self.assertIn('readonly property bool masOpciones: typeof programas.cuentas === "function"', inicio)
        for c in ('{QStringLiteral("suspend")}', 'QStringLiteral("openSwitchUserDialog")', 'QStringLiteral("promptLogout")',
                  'QStringLiteral("org.kde.Shutdown"), QStringLiteral("logout")', "Q_INVOKABLE int cuentas() const"):
            self.assertIn(c, cpp)


class PruebaJC0312SinQt(unittest.TestCase):
    """JC 03/12 (update 2912g): «pensando» invisible, copiar lo que escribe, las rayas de la voz en el modo agente y la
    barra que tras «abre Claude» solo se cerraba con ✕. En QML (la actualización no lleva el programa)."""

    def test_trabajando_en_todas_las_superficies(self):
        trab = qml("Trabajando.qml")
        # ligero: un reloj de pocos pasos por segundo, solo mientras se ve; sin sombreadores
        self.assertIn("running: r.activo && r.visible", trab)
        self.assertIn("interval: 330", trab)
        self.assertNotIn("ShaderEffect", trab)
        self.assertIn("Tema { id: tema }", trab)
        cara = qml("Cara.qml")
        # trabajando delante o de fondo, hasta que acaba
        self.assertIn("readonly property bool ocupada: trabajando || trabajosFondo.length > 0", cara)
        self.assertIn("id: trabajandoBarra", cara)
        self.assertIn("activo: v.ocupada && v.abierta", cara)
        hoja = cara[cara.index("id: hoja"):cara.index("id: barraZona")]
        self.assertIn("id: trabajandoHoja", hoja)
        self.assertIn("activo: v.ocupada", hoja)
        self.assertIn("visible: !trabajandoHoja.visible", hoja)
        self.assertIn('v.ocupada ? "Puedes pedirme otra cosa" : "Pídeme algo"', cara)
        # con algo de fondo no se recoge sola (el «Trabajando» sigue a la vista)
        cierre = cara[cara.index("id: cierreSolo"):cara.index("id: hechoTimer")]
        self.assertIn("v.trabajosFondo.length === 0", cierre)
        agente = qml("Agente.qml")
        self.assertIn("id: trabajandoA", agente)
        self.assertIn("activo: !!a.cara && a.cara.ocupada", agente)
        self.assertIn("cara.trabajosFondo.length ? cara.textoTrabajando", agente)
        self.assertIn("activo: !!p.cara && p.cara.ocupada", qml("Panel.qml"))

    def test_sobre_que_pedido_contesta(self):
        cara = qml("Cara.qml")
        self.assertIn('sobre: typeof m.sobre === "string" ? m.sobre.slice(0, 120) : ""', cara)
        conv = qml("Conversacion.qml")
        self.assertIn("required sobre", conv)
        self.assertIn("required property string sobre", conv)
        self.assertIn("sobre: hueco.sobre", conv)
        tarjeta = qml("Tarjeta.qml")
        self.assertIn('text: "Sobre: " + t.sobre', tarjeta)
        self.assertIn("visible: t.sobre.length > 0 && !t.esYo", tarjeta)
        self.assertIn('textFormat: Text.PlainText\n                elide: Text.ElideRight', tarjeta[tarjeta.index("id: lineaSobre"):])
        nucleo = leer(os.path.join(AQUI, "../nucleo/nucleo.py"))
        self.assertIn('msg["sobre"] = turno.trabajo.titulo', nucleo)

    def test_copiar_toda_la_conversacion(self):
        # JC 03/12 (2912h): «solo deja copiar un mensaje»: clic derecho → «Copiar todo», Tú/Markai, sin códigos
        t, c = qml("Tarjeta.qml"), qml("Conversacion.qml")
        todo = t[t.index("id: menuTodo"):t.index("Component {\n        id: campoClave")]
        self.assertIn("visible: menuCopiar.abierto && t.conTodo && !t.privado", todo)
        self.assertIn("t.copiarTodo()", todo)
        self.assertIn("conTodo: true", c)
        self.assertIn("onCopiarTodo: copiar(c.textoTodo())", c)
        f = c[c.index("function textoTodo()"):c.index("function probarClave")]
        self.assertIn("it.privado", f)
        self.assertIn('"Tú: "', f)

    def test_lo_que_escribe_se_copia(self):
        t = qml("Tarjeta.qml")
        texto = t[t.index("id: textoYo") - 40:t.index("// los pasos: una línea")]
        self.assertIn("TextEdit {", texto)
        for cosa in ("readOnly: true", "selectByMouse: !t.privado", "activeFocusOnPress: !t.privado",
                     "textFormat: t.plano ? TextEdit.RichText : TextEdit.PlainText", "Accessible.ignored: t.privado"):
            self.assertIn(cosa, texto)
        # lo de la IA se sigue escapando antes de darle formato (nada de imágenes ni enlaces de fuera)
        self.assertIn('.replace(/</g, "&lt;")', t)
        # portapapeles sin C++, clic derecho solo con el botón derecho (el izquierdo sigue a lo de debajo)
        self.assertIn("TextEdit { id: portapapeles; visible: false", t)
        self.assertIn("portapapeles.copy()", t)
        derecha = t[t.index("id: zonaDerecha"):t.index("id: menuCopiar")]
        self.assertIn("acceptedButtons: Qt.RightButton", derecha)
        self.assertNotIn("LeftButton", derecha)
        # con el código de una orden delicada a la vista, la tarjeta no se copia (sí sus órdenes)
        self.assertIn("function copiarTarjeta() {\n        if (privado) return", t)
        # la orden de la terminal: entera, seleccionable y con su botón «Copiar»
        self.assertIn("wrapMode: TextEdit.WrapAnywhere", t)
        self.assertIn('filter(d => d.indexOf("$ ") === 0)', t)
        boton = t[t.index("id: botonCopiar"):t.index("id: zonaCopiar")]
        self.assertIn("visible: t.ordenes.length > 0", boton)
        self.assertIn("activeFocusOnTab: visible", boton)
        self.assertIn("function copiarOrdenes() { copiar(ordenes.map(o => o.slice(2))", t)
        # nada de C++ nuevo: la actualización no lleva el programa
        with open(os.path.join(AQUI, "main.cpp"), encoding="utf-8") as f:
            self.assertNotIn("clipboard", f.read().lower())

    def test_rayas_de_la_voz_en_el_modo_agente(self):
        a = qml("Agente.qml")
        self.assertIn("id: rayitosA", a)
        rayas = a[a.index("id: rayitosA"):a.index("id: mic")]
        self.assertIn("visible: !!a.cara && (a.cara.escuchando || a.cara.micPedido)", rayas)
        self.assertIn("a.cara.nivelVoz", rayas)
        self.assertIn("a.cara.pasoVoz", rayas)
        self.assertIn("model: rayitosA.visible ? 7 : 0", rayas)   # sin escuchar, ni se dibujan
        self.assertNotIn("Timer", rayas)                         # sin reloj propio

    def test_tras_abrir_una_app_el_estado_no_la_reabre_como_aviso(self):
        cara = qml("Cara.qml")
        estado = cara[cara.index('case "estado":'):cara.index('case "conversacion":')]
        self.assertIn('if (m.estado === "reposo") terminarPasos()\n            else if (!(dejoVentana && m.estado !== "permiso")) mostrarPor("estado")', estado)
        usa = cara[cara.index('case "usa":'):cara.index('case "prueba.pulsar":')]
        self.assertLess(usa.index("dejoVentana = true"), usa.index('cerrar("usa")'))
        # cada pedido nuevo vuelve a empezar
        nuevo = cara[cara.index("function nuevoTurno(texto)"):cara.index("function clave_o_vacio")]
        self.assertIn("dejoVentana = false", nuevo)


@unittest.skipUnless(os.path.exists(BINARIO), "markai-cara-prueba sin construir (MARKAI_CARA_PRUEBAS=1 sh construir.sh)")
class PruebaCaraReal(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.ruta = os.path.join(self.dir, "nucleo.sock")
        env = dict(os.environ, MARKAI_NUCLEO=self.ruta, PYTHONUNBUFFERED="1")
        self.log_n = open(os.path.join(self.dir, "nucleo.log"), "w+")
        self.nucleo = subprocess.Popen([sys.executable, os.path.join(AQUI, "nucleo_falso.py")], env=env,
                                       stdout=self.log_n, stderr=subprocess.STDOUT)
        self.esperar(lambda: os.path.exists(self.ruta), "el núcleo falso no abrió el socket")
        env.update(QT_QPA_PLATFORM=os.environ.get("MARKAI_QPA", "offscreen"), MARKAI_CARA_PRUEBA="1",
                   QT_LOGGING_RULES="qt.qpa.*=false")   # MARKAI_QPA: otra pantalla para las fotos (1366 × 768)
        self.log_c = open(os.path.join(self.dir, "cara.log"), "w+")
        self.cara = subprocess.Popen([BINARIO], env=env, stdout=self.log_c, stderr=subprocess.STDOUT)
        self.esperar(lambda: "conectada al núcleo" in self.leer(self.log_c), "la cara no se conectó")

    def tearDown(self):
        for p in (self.cara, self.nucleo):
            p.terminate()
            p.wait(5)
        for f in (self.log_c, self.log_n):
            f.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    @staticmethod
    def leer(f):
        f.flush()
        with open(f.name, encoding="utf-8", errors="replace") as g:
            return g.read()

    def esperar(self, cond, motivo, t=8.0):
        fin = time.monotonic() + t
        while time.monotonic() < fin:
            if cond():
                return
            time.sleep(0.05)
        self.fail(motivo)

    def mandar(self, m):
        subprocess.run([sys.executable, os.path.join(AQUI, "nucleo_falso.py"), "mandar", json.dumps(m)],
                       env=dict(os.environ, MARKAI_NUCLEO=self.ruta), check=True)

    def modo(self, **esperado):
        """¿La cara avisó al núcleo de este modo? ({"tipo": "modo", "agente": …, "panel": …})"""
        return any(m.get("tipo") == "modo" and all(m.get(k) == v for k, v in esperado.items()) for m in self.de_la_cara())

    def sin_avisos(self):
        # sin el tema de KDE (solo aquí, sin escritorio) los iconos no se dibujan: no es un fallo de la cara
        # ni el ratón de pruebas (PruebaRaton.qml), que sin el módulo QtTest no carga
        log = "\n".join(l for l in self.leer(self.log_c).splitlines()
                        if "Failed to get image from provider" not in l and "PruebaRaton" not in l)
        for mal in AVISOS:
            self.assertNotIn(mal, log, f"aviso en la cara:\n{log}")
        return log

    def de_la_cara(self):
        """Mensajes que la cara mandó al núcleo."""
        out = []
        for linea in self.leer(self.log_n).splitlines():
            if linea.startswith("← cara "):
                out.append(json.loads(linea[len("← cara "):]))
        return out

    def test_sesion_completa(self):
        # se espera (antes se miraba al instante y a veces el núcleo falso aún no lo había apuntado)
        self.esperar(lambda: {"soy": "cara", "tipo": "hola"} in self.de_la_cara(), "la cara no saludó")
        # los 7 tipos de tarjeta, más trozos, pasos y voz
        for m in ({"tipo": "listo", "partes": {"oido": True}}, {"tipo": "oido.despierto"},
                  {"tipo": "estado", "estado": "escucho"},
                  {"tipo": "voz.nivel", "nivel": 0.6}, {"tipo": "voz.nivel", "nivel": 0.1},  # la barrita (10/11)
                  {"tipo": "oido.procesando"}, {"tipo": "estado", "estado": "pienso"},
                  {"tipo": "oido.parcial", "texto": "abre la"}, {"tipo": "eco", "texto": "abre la cal", "origen": "voz"},
                  {"tipo": "estado", "estado": "trabajo"}, {"tipo": "paso", "texto": "Buscando…"},
                  {"tipo": "trozo", "id": "r1", "texto": "Hola, "}, {"tipo": "trozo", "id": "r1", "texto": "qué tal."},
                  {"tipo": "tarjeta", "id": "h1", "clase": "hecho", "texto": "Hecho.", "botones": ["deshacer"]},
                  {"tipo": "tarjeta", "id": "l1", "clase": "lista", "texto": "2", "detalle": ["a.pdf", "b.pdf"]},
                  {"tipo": "tarjeta", "id": "g1", "clase": "progreso", "texto": "Copiando", "progreso": 0.5},
                  {"tipo": "tarjeta", "id": "n1", "clase": "no_entendi", "texto": "flurb",
                   "botones": ["buscar", "nota", "corregir"]},
                  {"tipo": "tarjeta", "id": "a1", "clase": "aviso", "texto": "Sin internet."},
                  {"tipo": "tarjeta", "id": "p1", "clase": "pregunta", "texto": "¿Vacío la papelera?",
                   "botones": ["si", "no"]},
                  {"tipo": "estado", "estado": "permiso"}):
            self.mandar(m)
        self.esperar(lambda: '"pendientes":1' in self.leer(self.log_c), "la pregunta no quedó pendiente")
        # pulsar «Sí» en la pregunta → toque con su id
        self.mandar({"tipo": "prueba.pulsar", "id": "p1", "accion": "si"})
        self.esperar(lambda: {"tipo": "toque", "accion": "si", "id": "p1"} in self.de_la_cara(), "no llegó el toque «si»")
        # una fila de la lista
        self.mandar({"tipo": "prueba.pulsar", "id": "l1", "accion": "abrir", "fila": 1})
        self.esperar(lambda: {"tipo": "toque", "accion": "abrir", "id": "l1", "fila": 1} in self.de_la_cara(),
                     "no llegó la fila pulsada")
        # escribir en la barra → pedido
        self.mandar({"tipo": "prueba.escribir", "texto": "abre la calculadora"})
        self.esperar(lambda: {"tipo": "pedido", "texto": "abre la calculadora", "origen": "texto"} in self.de_la_cara(),
                     "no llegó el pedido")
        time.sleep(0.5)
        log = self.leer(self.log_c)
        for mal in (".qml:", "TypeError", "ReferenceError", "Unable to assign", "Binding loop", "Error:"):
            self.assertNotIn(mal, log, f"aviso de QML en la cara:\n{log}")

    def test_protectores_cargan(self):
        """JC 22/11: cada protector (Onde, Corona, Risonanza, Esfera) carga, se queda quieto y se quita sin errores de
        QML ni caer en el de la esfera. Sin pantalla puede faltar el shader o el vídeo (van sus reservas): eso no cuenta."""
        for cual in ("Onde", "Corona", "Risonanza", "Esfera"):
            self.mandar({"tipo": "protector", "accion": "muestra", "cual": cual, "fondo": ""})
            time.sleep(1.5)
            self.mandar({"tipo": "protector", "accion": "quieto"})
            time.sleep(0.3)
            self.mandar({"tipo": "protector", "accion": "quita"})
            time.sleep(0.5)
        log = self.leer(self.log_c)
        for mal in ("TypeError", "ReferenceError", "Unable to assign", "Binding loop", "no cargó", "is not a type"):
            self.assertNotIn(mal, log, f"aviso de QML en los protectores:\n{log}")

    def test_la_conversacion_sigue(self):
        """JC 11/11: «se responde y se oculta, no hay continuidad». Cada pedido deja su burbuja «yo» y la respuesta
        anterior se queda; una tabla en Markdown se dibuja sin avisos; lo viejo se ve deslizando (13/11: sin «N más»)."""
        self.mandar({"tipo": "listo", "partes": {}})
        for i, texto in enumerate(("capital de Colombia", "y de Perú", "hazme una tabla")):
            self.mandar({"tipo": "prueba.escribir", "texto": texto})
            self.esperar(lambda: {"tipo": "pedido", "texto": texto, "origen": "texto"} in self.de_la_cara(),
                         "no llegó el pedido")
            respuesta = "| gasto | valor |\n|---|---|\n| agua | 300 |" if i == 2 else f"Respuesta {i}."
            self.mandar({"tipo": "tarjeta", "id": f"r{i}", "clase": "respuesta", "texto": respuesta})
        self.esperar(lambda: '"tarjetas":6' in self.leer(self.log_c), "la conversación no se conservó (3 yo + 3 respuestas)")
        time.sleep(0.5)
        log = self.leer(self.log_c)
        for mal in (".qml:", "TypeError", "ReferenceError", "Unable to assign", "Binding loop", "Error:"):
            self.assertNotIn(mal, log, f"aviso de QML en la cara:\n{log}")

    def test_modo_agente_y_aplicaciones(self):
        """JC 14/11: el modo agente y la pantalla de aplicaciones se abren y se cierran sin avisos de QML; con una
        conversación corta el modo agente no se queda recolocando el texto (revisión 14/11: bucle de polish); el
        núcleo se entera del modo; la barra no sale encima."""
        self.mandar({"tipo": "listo", "partes": {}})
        self.mandar({"tipo": "tamano", "factor": 0.85})   # JC 22/11: lo más pequeño, sin avisos de QML
        self.mandar({"tipo": "prueba.escribir", "texto": "hola"})
        self.mandar({"tipo": "tarjeta", "id": "r1", "clase": "respuesta", "texto": "Hola, ¿en qué te ayudo?"})
        self.mandar({"tipo": "prueba.agente", "abrir": True})
        self.esperar(lambda: self.modo(agente=True), "el núcleo no supo del modo agente")
        # dos zonas (maqueta 14/11): pasos en «Haciendo ahora», archivos en «Lo que creó», tabla y dictado a medias
        self.mandar({"tipo": "listo", "partes": {"nube": True}, "ia": "Claude (tu llave)"})
        self.mandar({"tipo": "estado", "estado": "trabajo"})
        self.mandar({"tipo": "paso", "texto": "Buscando…"})
        self.mandar({"tipo": "paso", "texto": "Escribí ordenar_fotos.py"})
        self.mandar({"tipo": "creado", "ruta": "/tmp/taller/ordenar_fotos.py", "nombre": "ordenar_fotos.py"})
        self.mandar({"tipo": "dictado.parcial", "texto": "y luego"})
        self.mandar({"tipo": "tarjeta", "id": "r2", "clase": "respuesta",
                     "texto": "Listo. **Hecho** así:\n- uno\n- dos <img src=x>\n\n| gasto | valor |\n|---|---|\n| agua | 300 |"})
        self.mandar({"tipo": "estado", "estado": "reposo"})
        time.sleep(1.5)
        self.mandar({"tipo": "prueba.agente", "abrir": False})
        self.esperar(lambda: self.modo(agente=False), "no salió del modo agente")
        self.mandar({"tipo": "prueba.apps", "abrir": True, "filtro": "calc"})
        time.sleep(1.5)
        self.mandar({"tipo": "prueba.apps", "abrir": False})
        time.sleep(1)
        log = self.sin_avisos()
        self.assertIn("modo agente", log)
        self.assertIn("fuera del modo agente", log)

    def test_panel(self):
        """Maqueta 14/11: el panel lateral abre con la conversación entera, le avisa al núcleo, la barra no sale
        encima (lo nuevo va al panel), las preguntas se contestan desde él; ⤢ pasa al modo agente y, al salir, el
        panel vuelve. Todo sin avisos de QML."""
        self.mandar({"tipo": "listo", "partes": {}})
        self.mandar({"tipo": "tamano", "factor": 1.15})   # JC 22/11: lo más grande, sin avisos de QML
        for i, texto in enumerate(("hola", "y mañana")):
            self.mandar({"tipo": "prueba.escribir", "texto": texto})
            self.esperar(lambda: {"tipo": "pedido", "texto": texto, "origen": "texto"} in self.de_la_cara(),
                         "no llegó el pedido")
            self.mandar({"tipo": "tarjeta", "id": f"r{i}", "clase": "respuesta", "texto": f"Respuesta {i}. " * 40})
        self.mandar({"tipo": "prueba.panel", "abrir": True})
        self.esperar(lambda: self.modo(panel=True, agente=False), "el núcleo no supo del panel")
        self.esperar_ui('"abierta":false', "la barra no se recogió al abrir el panel")
        # con el panel abierto, lo que llega no saca la barra: se ve en el panel
        self.mandar({"tipo": "estado", "estado": "trabajo"})
        self.mandar({"tipo": "paso", "texto": "Mirando el calendario…"})
        self.mandar({"tipo": "oido.parcial", "texto": "y recuérdame el viernes"})
        self.mandar({"tipo": "tarjeta", "id": "p1", "clase": "pregunta", "texto": "¿Lo apunto?", "botones": ["si", "no"]})
        self.esperar_ui('"pendientes":1', "la pregunta no quedó pendiente")
        lineas = [l for l in self.leer(self.log_c).splitlines() if '"tipo":"tarjeta"' in l]
        self.assertIn('"abierta":false', lineas[-1], "la barra salió encima del panel")
        self.mandar({"tipo": "prueba.pulsar", "id": "p1", "accion": "si"})
        self.esperar(lambda: {"tipo": "toque", "accion": "si", "id": "p1"} in self.de_la_cara(), "no llegó el «sí»")
        self.mandar({"tipo": "estado", "estado": "reposo"})
        # ⤢: al modo agente (el panel se aparta) y, al salir, el panel vuelve
        self.mandar({"tipo": "prueba.agente", "abrir": True})
        self.esperar(lambda: self.modo(agente=True, panel=False), "no pasó al modo agente")
        time.sleep(1)
        self.mandar({"tipo": "prueba.agente", "abrir": False})
        self.esperar(lambda: len(re.findall(r"^cara \d+ panel$", self.leer(self.log_c), re.M)) >= 2,
                     "el panel no volvió al salir del modo agente")
        self.mandar({"tipo": "prueba.panel", "abrir": False})
        self.esperar(lambda: self.leer(self.log_c).count("fuera del panel") >= 2, "el panel no se cerró")
        time.sleep(1)
        self.sin_avisos()

    def test_esfera_abre_el_micro(self):
        """JC 20/11: tocar la esfera abre la barra y el micro de una (con «espera»); sin oído, no; si no habla, el
        micro se apaga sin «No te oí»."""
        self.mandar({"tipo": "listo", "partes": {}})   # sin IA de la nube para el dictado: no hay oído
        self.mandar({"tipo": "prueba.esfera"})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})  # cualquier mensaje: la cara apunta su estado
        self.esperar_ui('"tipo":"voz.nivel","estado":"reposo","abierta":true', "la esfera no abrió la barra")
        time.sleep(0.5)
        self.assertFalse([m for m in self.de_la_cara() if m.get("tipo") == "escucha"], "sin oído no se pide el micro")
        ocultas = self.leer(self.log_c).count(" oculta")
        self.mandar({"tipo": "prueba.esfera"})          # otra vez: se cierra (como el atajo)
        self.esperar(lambda: self.leer(self.log_c).count(" oculta") > ocultas, "la barra no se cerró")
        self.mandar({"tipo": "listo", "partes": {"oido": True}})
        self.mandar({"tipo": "prueba.esfera"})
        self.esperar(lambda: {"tipo": "escucha", "accion": "empieza", "espera": 4.5} in self.de_la_cara(),
                     "la esfera no abrió el micro")
        self.mandar({"tipo": "oido.nada"})
        self.esperar_ui('"tipo":"oido.nada"', "no llegó el oido.nada")
        linea = [l for l in self.leer(self.log_c).splitlines() if '"tipo":"oido.nada"' in l][-1]
        self.assertIn('"aviso":""', linea, "no habló: sin «No te oí»")
        self.assertIn('"mic":false', linea)
        self.sin_avisos()

    def test_clic_fuera_la_cierra(self):
        """JC 24/11 (ya pasó el 07/11 y el 13/11): con la barra abierta, un clic fuera (otra ventana o perder el
        teclado) la recoge al momento; lo que trabaja sigue (solo se manda «cerrar», nunca «parar»). El clic que la
        abre no cuenta, pero entonces la barra pide el teclado de vuelta para notar el siguiente clic fuera."""
        for por in ("otra", "teclado"):
            abiertas = self.leer(self.log_c).count('"estado":"trabajo","abierta":true')
            self.mandar({"tipo": "prueba.esfera"})
            self.mandar({"tipo": "estado", "estado": "trabajo"})
            self.esperar(lambda: self.leer(self.log_c).count('"estado":"trabajo","abierta":true') > abiertas,
                         "la barra no se abrió")
            ocultas = self.leer(self.log_c).count(" oculta")
            # el clic que la abre: no la cierra
            self.mandar({"tipo": "prueba.fuera", "por": por})
            time.sleep(0.8)
            self.assertEqual(self.leer(self.log_c).count(" oculta"), ocultas, "el clic que la abre la cerró")
            # un clic fuera de verdad: se recoge al momento
            self.mandar({"tipo": "prueba.abiertaHace", "ms": 5000})
            t = time.monotonic()
            self.mandar({"tipo": "prueba.fuera", "por": por})
            self.esperar(lambda: self.leer(self.log_c).count(" oculta") > ocultas, f"un clic fuera ({por}) no la cerró")
            self.assertLess(time.monotonic() - t, 1.5, "tarda en recogerse")
            self.assertIn("clic fuera", self.leer(self.log_c))
        self.assertFalse([m for m in self.de_la_cara() if m.get("tipo") in ("parar", "callar")], "cortó el trabajo")
        # el guion de KWin y su aviso existen (sin KWin aquí: se miran en el programa)
        with open(os.path.join(AQUI, "main.cpp"), encoding="utf-8") as f:
            cpp = f.read()
        self.assertIn("workspace.windowActivated.connect", cpp)
        self.assertIn("Q_SCRIPTABLE void OtraVentana", cpp)
        self.assertIn('"otraVentana"', cpp)
        self.assertRegex(cpp, r"!m_ventana->isActive\(\) && m_wayland && deLaPersona\(motivo\)\)\s*\{[^}]*requestActivate")
        self.sin_avisos()

    def ui(self):
        """El último estado que apuntó la cara (líneas «ui {…}» del registro)."""
        lineas = [l for l in self.leer(self.log_c).splitlines() if " ui {" in l]
        return json.loads(lineas[-1].split(" ui ", 1)[1]) if lineas else {}

    def abrir_escuchando(self):
        """Abierta con la esfera y el micro (como por voz): escuchando, sin ningún clic en la barra."""
        self.mandar({"tipo": "listo", "partes": {"oido": True}})
        self.mandar({"tipo": "prueba.esfera"})
        self.mandar({"tipo": "estado", "estado": "escucho"})
        self.esperar(lambda: self.ui().get("abierta") and self.ui().get("estado") == "escucho", "la barra no se abrió")

    def test_clic_en_la_pantalla_la_cierra(self):
        """JC 24/11: abierta (con la esfera, sin hablar), recibe los clics de toda la pantalla; un clic en la barra o en
        la hoja no la cierra; uno en cualquier otro punto, sí, en un paso y sin cortar nada. Revisión 25/11: también en
        el primer segundo y medio (la gracia es solo para perder el teclado). Al cerrarse, la pantalla vuelve a ser de
        los demás (zonas: ninguna)."""
        self.mandar({"tipo": "listo", "partes": {}})
        self.mandar({"tipo": "prueba.esfera"})
        self.mandar({"tipo": "tarjeta", "id": "r1", "clase": "respuesta", "texto": "Son las tres."})
        self.esperar(lambda: self.ui().get("botonPanel") is True, "no salió la hoja")
        self.assertEqual(self.ui().get("zonas"), "pantalla", "abierta no recibe los clics de toda la pantalla")
        self.assertEqual(self.ui().get("modo"), "persona")
        ocultas = self.leer(self.log_c).count(" oculta")
        # en la gracia, en la barra y en la hoja: no es fuera
        self.mandar({"tipo": "prueba.abiertaHace", "ms": 0})
        for donde in ("barra", "hoja"):
            self.mandar({"tipo": "prueba.clic", "donde": donde})
            self.mandar({"tipo": "voz.nivel", "nivel": 0})
            time.sleep(0.4)
            self.assertTrue(self.ui().get("abierta"), f"un clic en la {donde} la cerró")
        # en una esquina, aún en el segundo y medio: se recoge al momento
        self.mandar({"tipo": "prueba.abiertaHace", "ms": 300})
        t = time.monotonic()
        self.mandar({"tipo": "prueba.clic", "x": 3, "y": 3})
        self.esperar(lambda: self.leer(self.log_c).count(" oculta") > ocultas, "un clic en la pantalla no la cerró")
        self.assertLess(time.monotonic() - t, 1.5, "tarda en recogerse")
        log = self.leer(self.log_c)
        self.assertIn("clic fuera (clic en la pantalla): se recoge", log)
        self.assertIn("se recoge (fuera)", log)
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("zonas") == "ninguna", "cerrada, se quedó con los clics de la pantalla")
        self.assertFalse([m for m in self.de_la_cara() if m.get("tipo") in ("parar", "callar")], "cortó algo")
        # cerrada, un clic no hace nada (ni errores)
        self.mandar({"tipo": "prueba.clic", "x": 3, "y": 3})
        time.sleep(0.3)
        self.sin_avisos()

    def test_esc_la_cierra_siempre(self):
        """JC 24/11: Esc la cierra escuchando, con el foco en el campo o en un botón «Sí / No» de una pregunta (que
        queda como «no lo hago»: se manda «cerrar», nunca «si»)."""
        # 1 · escuchando, foco en el campo
        self.abrir_escuchando()
        self.assertEqual(self.ui().get("foco"), "campo")
        ocultas = self.leer(self.log_c).count(" oculta")
        self.mandar({"tipo": "prueba.tecla", "tecla": "esc"})
        self.esperar(lambda: self.leer(self.log_c).count(" oculta") > ocultas, "Esc no la cerró escuchando")
        self.assertIn("se recoge (esc)", self.leer(self.log_c))
        # 2 · una pregunta con «Sí / No» y el foco en un botón
        self.mandar({"tipo": "estado", "estado": "reposo"})
        self.mandar({"tipo": "tarjeta", "id": "p1", "clase": "pregunta", "texto": "¿Instalo los controladores?",
                     "botones": ["si", "no"]})
        self.esperar(lambda: self.ui().get("abierta") and self.ui().get("pendientes") == 1, "no salió la pregunta")
        time.sleep(0.7)   # la hoja ya se ve (y el botón, pasados sus 400 ms)
        self.mandar({"tipo": "prueba.foco"})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("foco") == "otro", "el foco no pasó al botón")
        ocultas = self.leer(self.log_c).count(" oculta")
        self.mandar({"tipo": "prueba.tecla", "tecla": "esc"})
        self.esperar(lambda: self.leer(self.log_c).count(" oculta") > ocultas, "Esc no la cerró con el foco en un botón")
        toques = [m for m in self.de_la_cara() if m.get("tipo") == "toque"]
        self.assertIn({"tipo": "toque", "accion": "cerrar", "id": "p1"}, toques)
        self.assertFalse([m for m in toques if m.get("accion") in ("si", "no")], "Esc solo cierra: ni sí ni no")
        self.sin_avisos()

    def test_bienvenida_y_guia(self):
        """JC 26/11: la bienvenida (5 pasos) y la guía cargan, se recorren y se cierran sin avisos de QML; le dicen al
        núcleo que se abrieron y se cerraron; tocar una frase manda un pedido normal; lo que contesta no saca la barra
        encima; una ventana que abre el agente cierra la guía; la esfera (la persona) la cierra y abre la barra.
        Con MARKAI_FOTOS=carpeta guarda una foto de cada paso."""
        from nucleo_falso import guia
        fotos = os.environ.get("MARKAI_FOTOS", "")
        self.mandar({"tipo": "listo", "partes": {}})
        self.mandar(guia("bienvenida"))
        self.esperar(lambda: {"tipo": "bienvenida", "accion": "abierta", "modo": "bienvenida"} in self.de_la_cara(),
                     "la bienvenida no se abrió")
        for n in range(5):
            self.mandar({"tipo": "prueba.guia", "accion": "paso", "n": n})
            time.sleep(1.6)
            # la esfera, en su sitio (la cabecera del vidrio) y el vidrio cabe en la pantalla
            self.mandar({"tipo": "prueba.guia", "accion": "medir"})
            self.esperar(lambda: self.leer(self.log_c).count("guia medida ") > n, "no se midió")
            medida = json.loads(self.leer(self.log_c).split("guia medida ")[-1].splitlines()[0])
            for i in range(3):
                self.assertAlmostEqual(medida["esfera"][i], medida["sitio"][i], delta=2, msg=f"paso {n + 1}: {medida}")
            self.assertTrue(medida["cabe"], f"paso {n + 1}: el vidrio no cabe en la pantalla: {medida}")
            if fotos:
                self.mandar({"tipo": "prueba.foto", "ventana": "guia", "ruta": os.path.join(fotos, f"paso{n + 1}.png")})
                time.sleep(0.6)
        self.esperar(lambda: re.search(r'guia \{"modo":"bienvenida","paso":4\}', self.leer(self.log_c)), "no llegó al paso 5")
        # tocar una frase: un pedido normal (pasa por los frenos del núcleo)
        self.mandar({"tipo": "prueba.guia", "accion": "paso", "n": 1})
        self.mandar({"tipo": "prueba.guia", "accion": "frase", "texto": "cuánto disco me queda"})
        self.esperar(lambda: {"tipo": "pedido", "texto": "cuánto disco me queda", "origen": "texto"} in self.de_la_cara(),
                     "tocar la frase no mandó el pedido")
        self.mandar({"tipo": "tarjeta", "id": "r9", "clase": "respuesta", "texto": "Te quedan 17 GB libres en el disco."})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        time.sleep(1.2)
        if fotos:
            self.mandar({"tipo": "prueba.foto", "ventana": "guia", "ruta": os.path.join(fotos, "paso2-respuesta.png")})
            time.sleep(0.6)
        self.assertFalse(self.ui().get("abierta"), "la barra salió encima de la bienvenida")
        self.assertEqual(self.ui().get("guia"), "bienvenida")
        # se cierra (Esc / Saltar): el núcleo se entera
        self.mandar({"tipo": "prueba.guia", "accion": "salir"})
        self.esperar(lambda: {"tipo": "bienvenida", "accion": "cerrada", "modo": "bienvenida"} in self.de_la_cara(),
                     "no avisó de que se cerró")
        # la guía (la manda el núcleo al pedirla el inicio)
        self.mandar(guia("guia"))
        self.esperar(lambda: {"tipo": "bienvenida", "accion": "abierta", "modo": "guia"} in self.de_la_cara(),
                     "la guía no se abrió")
        time.sleep(1.4)
        if fotos:
            self.mandar({"tipo": "prueba.foto", "ventana": "guia", "ruta": os.path.join(fotos, "guia.png")})
            time.sleep(0.6)
        self.mandar({"tipo": "usa", "app": "firefox"})   # el agente abrió una ventana: la guía se aparta para que se vea
        self.esperar(lambda: {"tipo": "bienvenida", "accion": "cerrada", "modo": "guia"} in self.de_la_cara(),
                     "la guía no se apartó al abrir una ventana")
        # con la guía a la vista, la esfera (la persona) la cierra y abre la barra
        self.mandar(guia("guia"))
        abiertas = lambda: [m for m in self.de_la_cara() if m == {"tipo": "bienvenida", "accion": "abierta", "modo": "guia"}]
        self.esperar(lambda: len(abiertas()) >= 2, "la guía no se abrió otra vez")
        time.sleep(1)
        self.mandar({"tipo": "prueba.esfera"})
        cerradas = lambda: [m for m in self.de_la_cara() if m == {"tipo": "bienvenida", "accion": "cerrada", "modo": "guia"}]
        self.esperar(lambda: len(cerradas()) >= 2, "la esfera no cerró la guía")
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("abierta") and not self.ui().get("guia"), "la esfera no pasó a la barra")
        time.sleep(0.5)
        self.sin_avisos()

    def test_seguir_en_el_panel_siempre(self):
        """JC 24/11: «Seguir en el panel →» sale siempre con la hoja, aunque sea un solo turno corto, y no tapa
        «Esc o un clic fuera para cerrar»."""
        self.mandar({"tipo": "tarjeta", "id": "r1", "clase": "respuesta", "texto": "Listo."})
        self.esperar(lambda: self.ui().get("abierta"), "la barra no se abrió")
        time.sleep(0.8)   # la hoja aparece a mitad de la apertura
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("botonPanel") is True, "no salió «Seguir en el panel»")
        self.assertFalse(self.ui().get("pieSolapa"), "el botón tapa «Esc o un clic fuera para cerrar»")
        self.sin_avisos()

    # ── revisión 25/11: abierta por un aviso, la barra no roba el teclado ──
    def test_aviso_no_roba_el_teclado(self):
        """Un aviso (una tarjeta, un cambio de estado) con la barra cerrada: sale, pero sin pedir el teclado ni el foco,
        y solo recibe clics en la barra y la hoja (la persona sigue escribiendo en otra app, aunque sea una contraseña).
        Perder el foco o que se active otra ventana no la cierra; su ✕ sí. Lo escrito en otra parte no entra."""
        self.mandar({"tipo": "listo", "partes": {}})
        self.mandar({"tipo": "tarjeta", "id": "a1", "clase": "respuesta", "texto": "Tu copia semanal está lista."})
        self.esperar(lambda: self.ui().get("abierta"), "el aviso no salió")
        time.sleep(0.8)   # la hoja aparece a mitad de la apertura
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("botonPanel") is True, "el aviso salió sin su hoja")
        ui = self.ui()
        self.assertEqual(ui.get("modo"), "aviso")
        self.assertFalse(ui.get("teclado"), "un aviso pidió el teclado")
        self.assertEqual(ui.get("foco"), "otro", "un aviso se quedó con el foco del campo")
        self.assertEqual(ui.get("zonas"), "barra", "un aviso tomó los clics de toda la pantalla")
        self.assertTrue(ui.get("cerrarBoton"), "sin su ✕")
        ocultas = self.leer(self.log_c).count(" oculta")
        self.mandar({"tipo": "prueba.abiertaHace", "ms": 5000})
        for por in ("otra", "teclado"):
            self.mandar({"tipo": "prueba.fuera", "por": por})
        self.mandar({"tipo": "prueba.clic", "x": 3, "y": 3})   # un clic en el escritorio: no le llega
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        time.sleep(0.5)
        self.assertTrue(self.ui().get("abierta"), "el aviso se cerró sin que la persona lo pidiera")
        self.assertEqual(self.ui().get("modo"), "aviso")
        # un cambio de estado tampoco se la da a la barra
        self.mandar({"tipo": "estado", "estado": "trabajo"})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        time.sleep(0.3)
        self.assertEqual(self.ui().get("modo"), "aviso")
        self.assertFalse(self.ui().get("teclado"))
        self.mandar({"tipo": "estado", "estado": "reposo"})
        time.sleep(0.8)   # trabajando, la barra se ensancha; espera a que vuelva a su ancho
        # su ✕ la cierra (de verdad, con el ratón)
        self.con_raton()
        self.mandar({"tipo": "prueba.clicReal", "donde": "cerrar"})
        self.esperar(lambda: self.leer(self.log_c).count(" oculta") > ocultas, "el ✕ no la cerró")
        self.assertIn("se recoge (boton)", self.leer(self.log_c))
        self.assertFalse([m for m in self.de_la_cara() if m.get("tipo") == "pedido"], "entró un pedido")
        self.sin_avisos()

    def test_estado_con_la_barra_cerrada_es_aviso(self):
        """Cara.qml:~188: un cambio de estado (un trabajo de fondo) abre la barra como aviso."""
        self.mandar({"tipo": "estado", "estado": "trabajo"})
        self.esperar(lambda: self.ui().get("abierta") and self.ui().get("estado") == "trabajo", "no salió")
        self.assertEqual(self.ui().get("modo"), "aviso")
        self.assertFalse(self.ui().get("teclado"))
        self.sin_avisos()

    def test_aviso_tocado_pasa_a_ser_suyo(self):
        """Si la persona toca el aviso (un clic en la barra o la hoja, que KWin convierte en darle el teclado), pasa al
        modo normal: teclado, clics de toda la pantalla y Esc. El clic llega igual al botón de debajo."""
        self.mandar({"tipo": "tarjeta", "id": "p1", "clase": "pregunta", "texto": "¿Hago la copia semanal?",
                     "botones": ["si", "no"]})
        self.esperar(lambda: self.ui().get("abierta") and self.ui().get("modo") == "aviso", "el aviso no salió")
        time.sleep(0.7)
        # un clic de verdad en «Seguir en el panel →» de la hoja: la toca y el botón recibe el clic
        self.con_raton()
        self.mandar({"tipo": "prueba.clicReal", "donde": "panel"})
        self.esperar(lambda: "la persona la toca" in self.leer(self.log_c), "el clic en la hoja no la hizo suya")
        self.esperar(lambda: self.modo(panel=True), "el clic no llegó al botón de debajo")
        self.mandar({"tipo": "prueba.panel", "abrir": False})
        self.esperar(lambda: self.leer(self.log_c).count("fuera del panel") >= 1, "el panel no se cerró")
        time.sleep(0.8)
        # otra vez como aviso; ahora KWin le da el teclado (la persona hizo clic en ella)
        self.mandar({"tipo": "tarjeta", "id": "r2", "clase": "respuesta", "texto": "Otra cosa."})
        self.esperar(lambda: self.ui().get("abierta") and self.ui().get("modo") == "aviso", "el aviso no volvió")
        time.sleep(0.5)
        self.mandar({"tipo": "prueba.activa"})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("modo") == "persona", "tocada, no pasó a ser suya")
        ui = self.ui()
        self.assertTrue(ui.get("teclado"))
        self.assertEqual(ui.get("zonas"), "pantalla")
        self.assertTrue(ui.get("cerrarBoton"), "su ✕ se queda hasta cerrarla")
        ocultas = self.leer(self.log_c).count(" oculta")
        self.mandar({"tipo": "prueba.tecla", "tecla": "esc"})
        self.esperar(lambda: self.leer(self.log_c).count(" oculta") > ocultas, "Esc no la cerró tras tocarla")
        self.sin_avisos()

    def test_aviso_y_la_esfera(self):
        """Con un aviso a la vista, la esfera del dock (o Super) no lo cierra: pasa a ser de la persona. Otra vez, sí."""
        self.mandar({"tipo": "listo", "partes": {}})
        self.mandar({"tipo": "tarjeta", "id": "a1", "clase": "aviso", "texto": "Hay una actualización de Markai."})
        self.esperar(lambda: self.ui().get("abierta") and self.ui().get("modo") == "aviso", "el aviso no salió")
        self.mandar({"tipo": "prueba.esfera"})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("modo") == "persona", "la esfera no la hizo suya")
        self.assertTrue(self.ui().get("abierta"))
        self.assertTrue(self.ui().get("teclado"))
        ocultas = self.leer(self.log_c).count(" oculta")
        self.mandar({"tipo": "prueba.esfera"})
        self.esperar(lambda: self.leer(self.log_c).count(" oculta") > ocultas, "la esfera otra vez no la cerró")
        # abierta por la persona (la esfera), es suya desde el principio
        self.mandar({"tipo": "prueba.esfera"})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("abierta"), "la esfera no la abrió")
        self.assertEqual(self.ui().get("modo"), "persona")
        self.assertTrue(self.ui().get("teclado"))
        self.sin_avisos()

    def test_micro_del_nucleo_es_aviso(self):
        """El núcleo abre el micro para el «sí» de una pregunta (oido.despierto sin «persona»): aviso. Con «Markai» o
        su micro («persona»: true), la barra es de la persona."""
        self.mandar({"tipo": "listo", "partes": {"oido": True}})
        self.mandar({"tipo": "oido.despierto", "persona": False})
        self.mandar({"tipo": "estado", "estado": "escucho"})
        self.esperar(lambda: self.ui().get("abierta") and self.ui().get("estado") == "escucho", "no salió")
        self.assertEqual(self.ui().get("modo"), "aviso")
        self.assertFalse(self.ui().get("teclado"))
        # lo que oye tampoco se la da
        self.mandar({"tipo": "oido.parcial", "texto": "sí"})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        time.sleep(0.3)
        self.assertEqual(self.ui().get("modo"), "aviso")
        # «Markai» (la persona): ya es suya
        self.mandar({"tipo": "oido.despierto", "persona": True})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("modo") == "persona", "«Markai» no la hizo suya")
        self.assertTrue(self.ui().get("teclado"))
        self.sin_avisos()

    def test_cerrar_escuchando_descarta(self):
        """Revisión 25/11: cerrarla mientras escucha (clic fuera) o pasa la voz a texto (Esc) manda «para» con
        «descarta»; lo que aún llegue de esa voz no la vuelve a abrir ni se pide. El micro de la barra sigue mandando
        «para» a secas (envía lo dicho)."""
        for como in ("clic", "esc"):
            self.abrir_escuchando()
            if como == "esc":
                self.mandar({"tipo": "oido.procesando"})
                self.mandar({"tipo": "voz.nivel", "nivel": 0})
                self.esperar(lambda: self.ui().get("escucha") is True, "no pasó a «Te entendí»")
            self.mandar({"tipo": "prueba.abiertaHace", "ms": 5000})
            ocultas = self.leer(self.log_c).count(" oculta")
            antes = len([m for m in self.de_la_cara() if m.get("descarta") is True])
            if como == "clic":
                self.mandar({"tipo": "prueba.clic", "x": 3, "y": 3})
            else:
                self.mandar({"tipo": "prueba.tecla", "tecla": "esc"})
            self.esperar(lambda: self.leer(self.log_c).count(" oculta") > ocultas, f"{como}: no se cerró")
            self.esperar(lambda: len([m for m in self.de_la_cara() if m.get("descarta") is True]) > antes,
                         f"{como}: no mandó parar el micro")
            self.assertIn({"tipo": "escucha", "accion": "para", "descarta": True}, self.de_la_cara())
            # el texto que ya venía de camino: ni abre la barra ni llena el campo
            self.mandar({"tipo": "oido.parcial", "texto": "borra mis fotos"})
            self.mandar({"tipo": "voz.nivel", "nivel": 0})
            time.sleep(0.6)
            ui = self.ui()
            self.assertFalse(ui.get("abierta"), f"{como}: lo oído la volvió a abrir")
            self.assertEqual(ui.get("campo"), "")
            self.mandar({"tipo": "estado", "estado": "reposo"})
            self.mandar({"tipo": "oido.nada"})
            self.esperar(lambda: self.ui().get("descarta") is False, "no dejó de descartar")
            self.assertEqual(self.ui().get("aviso"), "", "sin «No te oí»")
        self.assertFalse([m for m in self.de_la_cara() if m.get("tipo") == "pedido"], "lo descartado se pidió")
        # el micro de la barra, pulsado escuchando, sigue siendo «enviar»
        cara = qml("Cara.qml")
        self.assertIn('puente.enviar({ tipo: "escucha", accion: escuchando ? "para" : "empieza" })', cara)
        self.sin_avisos()

    def test_seguir_en_el_panel_sin_conversacion(self):
        """Revisión 25/11: con la conversación vacía (la primera vez o tras «+ Nueva») no hay hoja: «Seguir en el panel»
        va en la propia barra y funciona."""
        self.mandar({"tipo": "listo", "partes": {}})
        self.mandar({"tipo": "prueba.esfera"})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("abierta"), "la barra no se abrió")
        time.sleep(0.8)
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("seguirPanel") is True, "sin «Seguir en el panel» con la barra vacía")
        self.assertFalse(self.ui().get("botonPanel"), "no hay hoja")
        self.con_raton()
        self.mandar({"tipo": "prueba.clicReal", "donde": "panel"})
        self.esperar(lambda: self.modo(panel=True), "el botón de la barra no abrió el panel")
        self.sin_avisos()

    def test_dictado_en_la_nube_y_solo_en_el_equipo(self):
        """5c79572: lo dictado que se pasó a texto en la nube lleva una marca discreta (☁) junto al texto; con el
        dictado solo en el equipo y sin estar listo, se dice en la barra."""
        self.abrir_escuchando()
        self.mandar({"tipo": "oido.parcial", "texto": "abre la", "por_nube": True})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("nube") is True, "sin la marca ☁ de lo dictado en la nube")
        self.mandar({"tipo": "oido.parcial", "texto": "abre la cal", "por_nube": False})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("nube") is False and self.ui().get("campo") == "abre la cal",
                     "la marca ☁ con lo dictado en el equipo")
        self.mandar({"tipo": "eco", "texto": "abre la cal", "origen": "voz"})
        self.mandar({"tipo": "oido.nada", "motivo": "solo_equipo"})
        self.esperar(lambda: self.ui().get("aviso") == "El dictado sin internet aún no está listo en este equipo",
                     "no dijo que el dictado sin internet no está listo")
        self.sin_avisos()

    def con_raton(self):
        """Los clics de verdad necesitan el módulo QtTest (solo en pruebas): sin él, la prueba se salta."""
        if "sin QtTest" in self.leer(self.log_c):
            self.skipTest("sin el módulo QtTest de QML: no hay clic de verdad")

    def reiniciar_cara(self, **env):
        self.cara.terminate()
        self.cara.wait(5)
        self.log_c.close()
        self.log_c = open(os.path.join(self.dir, "cara2.log"), "w+")
        e = dict(os.environ, MARKAI_NUCLEO=self.ruta, PYTHONUNBUFFERED="1", QT_QPA_PLATFORM="offscreen",
                 MARKAI_CARA_PRUEBA="1", QT_LOGGING_RULES="qt.qpa.*=false", **env)
        self.cara = subprocess.Popen([BINARIO], env=e, stdout=self.log_c, stderr=subprocess.STDOUT)
        self.esperar(lambda: "conectada al núcleo" in self.leer(self.log_c), "la cara no se conectó")

    def test_red_de_seguridad(self):
        """Revisión 25/11 (programa nuevo): si la interfaz deja de latir con la barra abierta (pantalla y teclado
        tomados), el programa los devuelve; si se cuelga del todo, sale (systemd la vuelve a arrancar) y KWin quita su
        superficie. En QML, cerrada nunca se queda con la pantalla."""
        cara = qml("Cara.qml")
        self.assertIn('running: v.abierta || cierre.running || v.zonasDadas !== "ninguna" || v.tecladoDado', cara)
        with open(os.path.join(AQUI, "main.cpp"), encoding="utf-8") as f:
            cpp = f.read()
        self.assertIn("Q_INVOKABLE void latido(bool abierta)", cpp)
        self.assertIn("_exit(70)", cpp)
        with open(BINARIO, "rb") as f:
            nuevo = b"latido" in f.read()
        if not nuevo:
            self.skipTest("programa de antes (sin latido)")
        self.reiniciar_cara(MARKAI_CARA_VIGIA_MS="1500")
        self.mandar({"tipo": "listo", "partes": {}})
        self.mandar({"tipo": "prueba.esfera"})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("abierta") and self.ui().get("teclado"), "la barra no se abrió")
        time.sleep(2.5)   # latiendo, no pasa nada
        self.assertNotIn("devuelvo", self.leer(self.log_c))
        self.mandar({"tipo": "prueba.sinLatido"})
        self.esperar(lambda: "la interfaz no late con la pantalla tomada" in self.leer(self.log_c),
                     "sin latido, no devolvió la pantalla")
        # colgada del todo: el programa sale con error (Restart=on-failure)
        self.reiniciar_cara(MARKAI_CARA_VIGIA_MS="1500")
        self.mandar({"tipo": "prueba.esfera"})
        self.mandar({"tipo": "voz.nivel", "nivel": 0})
        self.esperar(lambda: self.ui().get("abierta") and self.ui().get("teclado"), "la barra no se abrió")
        self.mandar({"tipo": "prueba.cuelga", "ms": 15000})
        self.assertEqual(self.cara.wait(12), 70, "colgada, no salió")
        self.assertIn("la interfaz no responde", self.leer(self.log_c))
        self.cara = subprocess.Popen(["true"])   # para el tearDown

    def esperar_ui(self, trozo, motivo):
        self.esperar(lambda: trozo in self.leer(self.log_c), motivo)

    def test_clave_wifi(self):
        """La contraseña sale solo como clave_wifi, nunca en un pedido ni en ningún registro; si no vale, otra vez."""
        self.mandar({"tipo": "guion", "nombre": "wifi"})
        self.esperar_ui('"clave":true', "no apareció la tarjeta de la contraseña")
        # contraseña mala → misma tarjeta con nota
        self.mandar({"tipo": "prueba.clave", "id": "t1", "texto": "malamala1"})
        self.esperar(lambda: any(m["tipo"] == "clave_wifi" for m in self.de_la_cara()), "no llegó clave_wifi")
        self.esperar_ui('"notas":1', "no avisó de que la contraseña no valía")
        # contraseña buena → hecho
        self.mandar({"tipo": "prueba.clave", "id": "t1", "texto": "markai123"})
        self.esperar(lambda: "Conectado a «Casa»" in self.leer(self.log_n), "no conectó")
        self.esperar_ui('"clave":false', "la tarjeta de la contraseña no se cerró")
        enviados = [m for m in self.de_la_cara() if m["tipo"] == "clave_wifi"]
        self.assertEqual(len(enviados), 2)
        self.assertEqual(sorted(enviados[0]), ["clave", "red", "tipo"])
        for f in (self.log_c, self.log_n):
            texto = self.leer(f)
            self.assertNotIn("malamala1", texto)
            self.assertNotIn("markai123", texto)

    def test_clave_no_bloquea(self):
        """JC, 07/11: con una clave pendiente se puede pedir otra cosa (la tarjeta se va); y si en el campo de abajo
        se pega la clave de la IA, va como clave_ia a su tarjeta, nunca como pedido."""
        self.mandar({"tipo": "tarjeta", "id": "k1", "clase": "clave", "red": "ia:groq", "texto": "Pega tu clave"})
        self.esperar_ui('"clave":true', "no apareció la tarjeta de la clave")
        self.mandar({"tipo": "prueba.escribir", "texto": "gsk_0123456789abcdefXYZ"})
        self.esperar(lambda: any(m["tipo"] == "clave_ia" for m in self.de_la_cara()), "la clave no fue a su tarjeta")
        self.assertFalse([m for m in self.de_la_cara() if m["tipo"] == "pedido"], "la clave nunca como pedido")
        self.mandar({"tipo": "tarjeta", "id": "k2", "clase": "clave", "red": "ia:groq", "texto": "Pega tu clave"})
        self.esperar_ui('"clave":true', "no volvió la tarjeta de la clave")
        self.mandar({"tipo": "prueba.escribir", "texto": "qué hora es"})
        self.esperar(lambda: any(m["tipo"] == "pedido" for m in self.de_la_cara()), "no dejó pedir otra cosa")
        self.esperar_ui('"clave":false', "la tarjeta de la clave no se fue")
        self.assertNotIn("0123456789abcdef", self.leer(self.log_c))
        self.assertNotIn("0123456789abcdef", json.dumps(self.de_la_cara()))

    def test_clave_wifi_abajo_no_es_pedido(self):
        """Revisión 08/11: la contraseña del wifi escrita en el campo de abajo va a su tarjeta (clave_wifi), nunca
        como pedido a la IA ni al historial."""
        self.mandar({"tipo": "tarjeta", "id": "w1", "clase": "clave", "red": "Casa", "texto": "Escribe la contraseña"})
        self.esperar_ui('"clave":true', "no apareció la tarjeta del wifi")
        self.mandar({"tipo": "prueba.escribir", "texto": "miclave2024"})
        self.esperar(lambda: any(m["tipo"] == "clave_wifi" for m in self.de_la_cara()), "la clave no fue a su tarjeta")
        self.assertFalse([m for m in self.de_la_cara() if m["tipo"] == "pedido"], "la clave nunca como pedido")
        self.assertNotIn("miclave2024", self.leer(self.log_c))

    def test_intro_no_confirma(self):
        """Solo el botón Sí manda «toque si»; Intro (o escribir «sí») nunca confirma una pregunta."""
        self.mandar({"tipo": "guion", "nombre": "controladores"})
        self.esperar_ui('"pendientes":1', "no apareció la pregunta de los controladores")
        self.mandar({"tipo": "prueba.escribir", "texto": "sí"})
        self.esperar(lambda: {"tipo": "pedido", "texto": "sí", "origen": "texto"} in self.de_la_cara(), "no llegó el pedido")
        time.sleep(0.4)
        self.assertFalse([m for m in self.de_la_cara() if m["tipo"] == "toque" and m.get("accion") == "si"])
        self.mandar({"tipo": "prueba.pulsar", "id": "t1", "accion": "si"})
        self.esperar(lambda: any(m.get("accion") == "si" for m in self.de_la_cara()), "no llegó el sí del botón")
        si = [m for m in self.de_la_cara() if m.get("accion") == "si"]
        self.assertEqual(si, [{"tipo": "toque", "accion": "si", "id": "t1"}])
        self.esperar(lambda: "Instalé 2 controladores" in self.leer(self.log_n), "no instaló")

    def test_se_reconecta(self):
        """Si el núcleo se reinicia, la cara vuelve sola y se presenta otra vez."""
        self.nucleo.terminate()
        self.nucleo.wait(5)
        self.log_n.close()
        self.log_n = open(os.path.join(self.dir, "nucleo2.log"), "w+")
        self.nucleo = subprocess.Popen([sys.executable, os.path.join(AQUI, "nucleo_falso.py")],
                                       env=dict(os.environ, MARKAI_NUCLEO=self.ruta, PYTHONUNBUFFERED="1"),
                                       stdout=self.log_n, stderr=subprocess.STDOUT)
        self.esperar(lambda: {"soy": "cara", "tipo": "hola"} in self.de_la_cara(), "la cara no volvió", t=10)


if __name__ == "__main__":
    unittest.main()
