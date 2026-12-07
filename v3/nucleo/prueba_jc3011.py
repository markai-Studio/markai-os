"""Lo que JC probó en el Asus con la actualización 2911 (30/11), cada arreglo con su prueba:

1. Lo que no está en la tienda se instala por la terminal. «Instala Google Chrome» → «sí» → el brazo no lo encontró en
   Flathub → «no está en los oficiales ni en Flathub… no te lo vuelvo a ofrecer», y la terminal nunca apareció. Ahora:
   la IA sigue por la terminal (cada orden a la vista y con su «sí»); con solo la IA del equipo, se dice que eso lo hace
   una IA de la nube. Nunca «no te lo vuelvo a ofrecer» para algo que se puede hacer así.
2. Nunca otro programa en su lugar: «AnyDesk» ofrecía Remmina y «Chrome» Chromium (la lista curada). Si nombra un
   programa que existe, se ofrece ese.
3. «Instala Spotify» tras leer algo de fuera en un turno anterior: «eso no lo hago… después de leer contenido de fuera»
   (com.spotify.Client no lleva «spotify» al final). El nombre que dijo la persona cuenta.
4. La IA del equipo repetía el mismo paso 6 veces (67 s): al segundo repetido se corta y se dice lo que hay.
5. «¿Busco en la web?» → «busca» → «¿qué quieres que busque?»: lo corto sigue lo de justo antes.

Uso: python3 -m unittest prueba_jc3011   (desde v3/nucleo)
"""
import asyncio
import json
import os
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import ServidorIA
import brazo as brazo_mod
import catalogo
import frenos
import nucleo as nucleo_mod
from prueba_jc2511 import BrazoSinPaquete
from prueba_nucleo import herramienta, nube
from prueba_persona import BaseFase1


def _tools(pedido):
    return [t["function"]["name"] for t in pedido["cuerpo"].get("tools") or []]


def _todo_lo_dicho(cara):
    return " ".join(str(m.get("texto", "")) for m in cara.recibido if m.get("tipo") in ("tarjeta", "paso"))


# ───────────────────────── 1. la terminal para lo que no está en la tienda ─────────────────────────
class _ConNube(BaseFase1):
    def proveedores(self):
        self.ia = ServidorIA(texto="Vale.").arrancar()
        return [nube("groq", self.ia)]


class ChromePorLaTerminal(_ConNube):
    # Asus 2912 (30/11): Google Chrome y AnyDesk ya van por su fuente oficial (prueba_fuentes_oficiales); aquí, un
    # programa que no está en esa lista (Obsidian), que sigue por la terminal como antes
    async def test_el_brazo_no_lo_encuentra_y_sigue_por_la_terminal(self):
        self.nucleo.brazo = self.brazo = BrazoSinPaquete()
        orden = "flatpak install --user -y flathub md.obsidian.Obsidian"
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "md.obsidian.Obsidian"}),
                         herramienta("terminal", {"accion": "ejecutar", "orden": orden,
                                                  "explicacion": "Instala Obsidian desde Flathub"}), "ok"]
        await self.cara.pedir("pon Obsidian en el equipo")   # (lo decide la IA; «instala X» va directo: prueba_jc0212b)
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        t = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta"
                                    and m["id"] != p["id"], 10)
        self.assertIn(f"$ {orden}", t.get("detalle") or [], "la orden exacta, a la vista, con su «sí»")
        self.assertEqual(len(self.brazo.hechas("paquetes.instalar")), 1)
        ultimo = self.ia.pedidos[-1]
        self.assertIn("terminal", _tools(ultimo), "la IA ve la terminal")
        self.assertIn("Instálalo con la terminal", json.dumps(ultimo["cuerpo"]["messages"][-1], ensure_ascii=False))
        self.assertIn("no ofrezcas otro", json.dumps(ultimo["cuerpo"]["messages"][-1], ensure_ascii=False))
        dicho = _todo_lo_dicho(self.cara)
        self.assertIn("Puedo buscarlo por otro camino", dicho)
        self.assertNotIn("No te lo vuelvo a ofrecer", dicho)
        self.assertEqual(self.nucleo.no_instalables, {}, "se puede: no se apunta como imposible")

    # JC 03/12 (DaVinci Resolve, prueba_jc0312b): lo que no está en ninguna parte ya no sigue solo por la terminal
    # (preguntas orden a orden y «busco otro método»): una respuesta, «¿me dices de dónde se baja?». La terminal
    # sigue si la persona lo pide («búscalo por otro camino») o cuando el brazo falla con algo que sí se encontró
    async def test_lo_que_no_esta_en_ninguna_parte_una_respuesta(self):
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "obsidian"}), "ok"]
        with mock.patch.object(catalogo, "en_repos", return_value=False), \
                mock.patch.object(catalogo, "resolver", return_value=None), \
                mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=True):
            await self.cara.pedir("pon la app obsidian en el equipo")   # (lo decide la IA)
            await self.final(espera=10)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        self.assertNotIn("Instálalo con la terminal", self.ia.pedidos[-1]["cuerpo"]["messages"][-1]["content"])
        self.assertIn("obsidian", self.nucleo.no_instalables)

    async def test_un_nombre_que_no_se_encontro_tambien(self):
        with mock.patch.object(catalogo, "resolver", return_value=None), \
                mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=True):
            await self.cara.pedir("instala obsidian notes")
            await self.final(espera=10)
        self.assertEqual(self.cara.tarjetas("pregunta"), [])
        self.assertEqual(self.ia.pedidos, [], "ni la IA ni la terminal")
        self.assertIn("¿Me dices de dónde se baja?", _todo_lo_dicho(self.cara))

    async def test_una_cuenta_estandar_no(self):
        with mock.patch.object(nucleo_mod.cuenta, "es_estandar", return_value=True):
            self.assertEqual(self.nucleo._por_terminal("anydesk"), "")

    async def test_los_controladores_como_siempre(self):
        for p in ("nvidia-driver-390", "libnvidia-gl-470", "firmware-realtek"):
            self.assertEqual(self.nucleo._por_terminal(p), "", p)
        self.assertEqual(self.nucleo._por_terminal("anydesk", sin_ia=True), "nube")


class SinNubeSeDiceComo(BaseFase1):
    async def test_la_ia_del_equipo_dice_que_hace_falta_la_nube(self):
        self.nucleo.brazo = self.brazo = BrazoSinPaquete()
        self.assertEqual(self.nucleo._por_terminal("org.telegram.desktop", sin_ia=True), "conectar")
        # Asus 2912: Spotify tiene fuente oficial (prueba_fuentes_oficiales); Telegram no, y sigue como antes
        await self.cara.pedir("instala telegram")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"]
                                    and m["clase"] == "aviso", 10)
        self.assertIn("necesito una IA de internet", m["texto"])
        self.assertIn("«Telegram»", m["texto"])
        self.assertNotIn("No te lo vuelvo", m["texto"])


# ───────────────────────── 2. nunca otro programa en su lugar ─────────────────────────
class NuncaOtroPrograma(unittest.TestCase):
    def test_las_marcas_no_traen_sustitutos(self):
        for pedido, intruso in (("anydesk", "remmina"), ("teamviewer", "remmina"), ("google chrome", "org.chromium.Chromium"),
                                ("chrome", "org.chromium.Chromium")):
            self.assertNotIn(intruso, [p for _, p, _ in catalogo.buscar(pedido)], pedido)
        self.assertIn("remmina", [p for _, p, _ in catalogo.buscar("escritorio remoto")], "pedir el tipo sí")
        self.assertIn("org.chromium.Chromium", [p for _, p, _ in catalogo.buscar("otro navegador")])

    def test_buscar_un_programa_con_nombre_ofrece_ese(self):
        # Asus 2912: AnyDesk, de su web oficial (no el de Flathub «sin verificar»); uno sin receta, el que se encontró
        r = asyncio.run(brazo_mod.BrazoSesion()._paquetes_buscar(nombre="anydesk"))
        filas = r["datos"]["opciones"]
        self.assertEqual([f["args"]["nombre"] for f in filas], ["anydesk"])
        self.assertTrue(filas[0]["texto"].startswith("AnyDesk"))
        obsidian = {"paquete": "md.obsidian.Obsidian", "nombre": "Obsidian", "fuente": "flathub", "verificado": None}
        with mock.patch.object(catalogo, "resolver", return_value=obsidian):
            r = asyncio.run(brazo_mod.BrazoSesion()._paquetes_buscar(nombre="obsidian"))
        self.assertEqual([f["args"]["nombre"] for f in r["datos"]["opciones"]], ["md.obsidian.Obsidian"])


# ───────────────────────── 3. lo que nombró la persona cuenta ─────────────────────────
class LoQueNombro(unittest.TestCase):
    def test_el_nombre_que_dijo(self):
        self.assertTrue(frenos.app_pedida("com.spotify.Client", "instala spotify"))
        self.assertTrue(frenos.app_pedida("com.spotify.Client", "Instálame Spotify, porfa"))
        self.assertFalse(frenos.app_pedida("com.spotify.Client", "sí"))
        self.assertFalse(frenos.app_pedida("com.spotify.Client", "resume esa web"))

    def test_tras_leer_de_fuera_sigue_con_su_si(self):
        nivel, _ = frenos.decidir("instalar_app", {"nombre": "com.spotify.Client"}, "instala spotify", "/tmp", True,
                                  False, True)
        self.assertEqual(nivel, frenos.CON_VOZ, "lo pidió ella: su «sí» de siempre")
        nivel, _ = frenos.decidir("instalar_app", {"nombre": "com.spotify.Client"}, "resume esa web", "/tmp", True,
                                  False, True)
        self.assertEqual(nivel, frenos.BLOQUEADO, "lo que no nombró, tras leer de fuera, sigue bloqueado")


class SpotifyTrasLeerDeFuera(BaseFase1):
    async def test_instala_spotify_pregunta_y_no_bloquea(self):
        self.nucleo.historial = [{"role": "user", "content": "lee esa web"}, {"role": "assistant", "content": "Dice…"}]
        self.nucleo.marcas = [(True, False)]   # el turno de antes leyó algo de fuera
        await self.cara.pedir("instala spotify")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("pregunta", "aviso"), 10)
        self.assertEqual(p["clase"], "pregunta", p.get("texto"))
        self.assertNotIn("contenido de fuera", _todo_lo_dicho(self.cara))


# ───────────────────────── 4. el mismo paso una y otra vez ─────────────────────────
class PasoRepetido(BaseFase1):
    async def test_se_corta_al_segundo_repetido(self):
        llamada = herramienta("paquetes", {"accion": "instalar", "nombre": "programa-x"})
        self.ia.guion = [llamada] * 6 + ["ok"]
        with mock.patch.object(catalogo, "en_repos", return_value=False), \
                mock.patch.object(catalogo, "resolver", return_value=None), \
                mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=True), \
                self.assertLogs("markai.nucleo", "INFO") as log:
            await self.cara.pedir("pon programa-x en el equipo")   # (lo decide la IA)
            m = await self.final(espera=15)
            await asyncio.sleep(0.1)
        self.assertEqual(len(self.ia.pedidos), 3, "tres iguales seguidos y se corta")
        self.assertEqual(m["clase"], "respuesta")
        # JC 03/12: lo que no está en ninguna parte, dicho una vez (antes: «necesito una IA de internet»)
        self.assertIn("No encuentro ese programa en la tienda", m["texto"], "lo que hay, dicho a la persona")
        self.assertTrue(any("· repite ·" in l for l in log.output), log.output)

    async def test_con_algo_hecho_se_dice_lo_hecho(self):
        self.ia.guion = [herramienta("nada_de_esto", {"x": 1}), herramienta("apps", {"accion": "listar"}),
                         herramienta("apps", {"accion": "listar"}), herramienta("apps", {"accion": "listar"}), "ok"]
        await self.cara.pedir("haz lo tuyo con las apps")
        m = await self.final(espera=15)
        self.assertEqual(len(self.ia.pedidos), 4, "la rara, y luego tres iguales")
        self.assertIn("Lo que sí hice", m["texto"])

    async def test_pasos_distintos_siguen(self):
        self.ia.guion = [herramienta("apps", {"accion": "listar"}), herramienta("apps", {"accion": "abrir",
                                                                                         "nombre": "kate"}), "ok"]
        await self.cara.pedir("mira las apps y abre kate")
        await self.final(espera=15)
        self.assertEqual(len(self.ia.pedidos), 3)


# ───────────────────────── 5. lo corto sigue lo de antes ─────────────────────────
class SeguimientoCorto(BaseFase1):
    def test_la_pista(self):
        self.assertEqual(nucleo_mod.pista_seguimiento("", ""), "")
        p = nucleo_mod.pista_seguimiento("instala spotify", "¿Busco en la web cómo instalar Spotify?")
        self.assertIn("instala spotify", p)
        self.assertIn("¿Busco en la web cómo instalar Spotify?", p)

    def test_cuando_vale(self):
        self.nucleo.historial = [{"role": "user", "content": "instala spotify\n\n(Ya intenté…)"},
                                 {"role": "assistant", "content": "No pude. ¿Busco en la web cómo instalarlo?"}]
        self.nucleo.recordado_t = time.monotonic()
        self.assertEqual(self.nucleo._seguimiento("busca"), ("instala spotify",
                                                             "No pude. ¿Busco en la web cómo instalarlo?"))
        self.assertEqual(self.nucleo._seguimiento("sí, dale")[0], "instala spotify")
        self.assertEqual(self.nucleo._seguimiento("¿cuál es la capital de Francia y por qué?"), ("", ""), "lo largo no")
        self.nucleo.historial[-1]["content"] = "Listo, instalado."
        self.assertEqual(self.nucleo._seguimiento("abre firefox"), ("", ""), "una orden suelta no")
        self.assertEqual(self.nucleo._seguimiento("ese")[0], "instala spotify")

    async def test_busca_lleva_lo_de_antes(self):
        self.nucleo.historial = [{"role": "user", "content": "instala spotify"},
                                 {"role": "assistant", "content": "No pude. ¿Busco en la web cómo instalar Spotify?"}]
        self.nucleo.marcas = [(False, False)]
        self.nucleo.recordado_t = time.monotonic()
        await self.cara.pedir("busca")
        await self.final(espera=10)
        ultimo = self.ia.pedidos[-1]["cuerpo"]["messages"][-1]["content"]
        self.assertIn("Sigue lo de justo antes", ultimo)
        self.assertIn("¿Busco en la web cómo instalar Spotify?", ultimo)


if __name__ == "__main__":
    unittest.main()
