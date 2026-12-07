# SPDX-License-Identifier: GPL-3.0-or-later
"""Grupos finos y enrutador (paso 6 de la capa de herramientas).

Groq gratis deja 8.000 tokens por minuto y cada pedido con todas las herramientas pesaba ~6.500: un pedido por minuto
y «cuota agotada». Ahora la IA ve grupos pequeños (capacidades.VISTAS) y a cada pedido solo van los que vienen a
cuento (enrutador.elegir) + markai; al motor del equipo, uno de unos pocos juegos fijos (enrutador.KITS) para que lo
ya leído se guarde y se recupere. Por debajo, los mismos pares (grupo, acción): los frenos no cambian.
  - cada acción visible está en una sola vista; ninguna vista pasa de 12 acciones; toda vista está en algún juego;
  - con las ~900 frases etiquetadas del banco, la vista buena está entre las elegidas (≥ 98 % nube, ≥ 95 % equipo);
  - nunca cero herramientas; con faltas también; lo que tiene delante y el turno anterior cuentan;
  - en el núcleo: a la nube solo va lo elegido; una vista que no se mandó pero existe pasa por los frenos igual;
    los nombres de antes («sistema», «secretaria») siguen valiendo; el motor del equipo cambia de juego con su ranura.

Uso: python3 -m unittest prueba_enrutador     (desde v3/nucleo)
"""
import json
import pathlib
import unittest

import dobles  # noqa: F401
from dobles import ServidorIA
import capacidades
import enrutador
import herramientas
import puente as puente_mod
from prueba_nucleo import Base, herramienta, local, nube

CORPUS = pathlib.Path(__file__).parent.parent / "pruebas" / "eval_ia" / "frases.jsonl"


def nombres(pedido):
    return [d["function"]["name"] for d in pedido["cuerpo"].get("tools") or []]


class Vistas(unittest.TestCase):
    def test_cada_accion_en_una_sola_vista(self):
        pares = [p for v in capacidades.VISTAS.values() for p in v.pares]
        self.assertEqual(len(pares), len(set(pares)), "una acción en dos vistas")
        visibles = {(c.h, c.a) for c in capacidades.CAPS if c.visible}
        self.assertEqual(set(pares), visibles)

    def test_pequenas_y_sin_choques(self):
        for v, vista in capacidades.VISTAS.items():
            acciones = [a for _, a in vista.pares]
            with self.subTest(vista=v):
                self.assertLessEqual(len(acciones), 12)
                self.assertEqual(len(acciones), len(set(acciones)), "dos acciones con el mismo nombre")
                for h, a in vista.pares:
                    for campo in capacidades.POR_PAR[(h, a)].args:
                        self.assertIn(campo, vista.args, f"{h}.{a} usa «{campo}» y la vista no lo enseña")
                    # un nombre de vista que también es un grupo de antes: la misma acción es el mismo par
                    if v in capacidades.GRUPOS and (v, a) in herramientas.TABLA:
                        self.assertEqual(capacidades.DE_VISTA[(v, a)], (v, a))

    def test_los_nombres_de_antes_siguen_valiendo(self):
        for nombre, accion, par in (("sistema", "volumen", ("sistema", "volumen")),
                                    ("pantalla_sonido", "volumen", ("sistema", "volumen")),
                                    ("secretaria", "gasto", ("secretaria", "gasto")),
                                    ("cuentas", "gasto", ("secretaria", "gasto")),
                                    ("equipo", "bluetooth", ("equipo", "bluetooth")),
                                    ("red", "bluetooth", ("equipo", "bluetooth")),
                                    ("fotos", "rotar", ("archivos", "girar_foto")),
                                    ("archivos", "girar_foto", ("archivos", "girar_foto")),
                                    ("energia", "apgar", ("sistema", "apagar")),
                                    ("red", "apgar", ("red", "apagar")),
                                    ("libreta", "FICHA_DATO", ("secretaria", "ficha_dato"))):
            with self.subTest(nombre=nombre, accion=accion):
                self.assertEqual(herramientas.par(nombre, accion), par)
                self.assertIn(nombre, herramientas.NOMBRES)
        self.assertIsNone(herramientas.par("energia", "formatear"))
        self.assertIsNone(herramientas.par("pagar", "ya"))


class Enrutador(unittest.TestCase):
    def filas(self):
        for linea in CORPUS.read_text(encoding="utf-8").splitlines():
            f = json.loads(linea)
            if f.get("esperado"):
                yield f

    def elegidas(self, f, local_=False):
        est = f.get("estado") or {}
        delante = {"archivo": est.get("ultimo_visto") or est.get("ultimo_archivo"),
                   "lista": bool(est.get("ultima_lista"))}
        antes = None
        if f.get("previo"):
            dichos = [m["content"] for m in f["previo"] if m["role"] == "user"]
            antes = enrutador.elegir(dichos[-1]) if dichos else None
        vistas = enrutador.elegir(f["frase"], delante, antes, nivel="local" if local_ else "nube")
        return enrutador.kit(vistas, f["frase"])[1] if local_ else vistas

    def acierto(self, local_):
        bien = total = 0
        for f in self.filas():
            pares = [(f["esperado"]["h"], f["esperado"]["a"])] + [(x["h"], x["a"]) for x in f.get("aceptables", [])]
            total += 1
            bien += bool({capacidades.VISTA_DE[p] for p in pares} & set(self.elegidas(f, local_)))
        return bien / total, total

    def test_la_buena_esta_entre_las_elegidas(self):
        nota, total = self.acierto(False)
        print(f"\n  enrutador (nube): la vista buena entre las elegidas en el {100 * nota:.1f} % de {total} frases")
        self.assertGreaterEqual(nota, 0.98)
        nota, _ = self.acierto(True)
        print(f"  enrutador (juegos del equipo): {100 * nota:.1f} %")
        self.assertGreaterEqual(nota, 0.95)

    def test_pocas_y_nunca_ninguna(self):
        for texto in ("", "sí", "eh", "xyz qwe", "cuéntame algo bonito", "pon música de salsa",
                      "instala vlc, sube el volumen, apaga el wifi, gasté 20 mil y recuérdame a las 3 la cita"):
            with self.subTest(texto=texto):
                vistas = enrutador.elegir(texto)
                self.assertIn("markai", vistas)
                self.assertGreaterEqual(len(vistas), 3, "markai + dos como mínimo")
                self.assertLessEqual(len(vistas), enrutador.MAX_NUBE + 1)
                self.assertEqual(vistas, [v for v in capacidades.VISTAS if v in vistas], "siempre en el mismo orden")

    def test_aguanta_faltas(self):
        for texto, vista in (("instalame el gim", "paquetes"), ("conectate al guifi Casa", "red"),
                             ("ponme musica de salsa", "medios"), ("gaste 20 mil en almuerso", "cuentas"),
                             ("recuerdame a las 3 yamar a mama", "recordatorios"), ("sube el bolumen", "pantalla_sonido"),
                             ("agrega lehe a la lista del mercado", "listas"), ("esribele un coreo a pedro", "comunicar"),
                             ("apaga el conputador", "energia"), ("comvierte la carta a pdf", "fotos")):
            with self.subTest(texto=texto):
                self.assertIn(vista, enrutador.elegir(texto))

    def test_lo_que_tiene_delante_y_lo_de_antes(self):
        self.assertIn("fotos", enrutador.elegir("hazla más grande", {"archivo": "Imágenes/playa.jpg"}))
        self.assertIn("archivos", enrutador.elegir("ábrelo", {"archivo": "Documentos/carta.odt"}))
        antes = enrutador.elegir("instala vlc")
        self.assertIn("paquetes", enrutador.elegir("sí, dale", antes=antes), "el «sí» sigue con lo de antes")
        self.assertNotIn("taller", enrutador.elegir("haz un programa en python que sume", nivel="local"))

    def test_juegos(self):
        cubiertas = {v for vs in enrutador.KITS.values() for v in vs}
        self.assertEqual(cubiertas, {v for v, x in capacidades.VISTAS.items() if x.nivel == "local"} - {"markai"})
        for nombre, vistas in enrutador.KITS.items():
            with self.subTest(juego=nombre):
                letras = len(json.dumps(herramientas.para("local", [*vistas, "markai"]), ensure_ascii=False))
                self.assertLessEqual(letras, 6500, "cada juego, poco (~1.500 tokens)")
        # el mismo juego da exactamente el mismo texto (lo ya leído se reutiliza)
        a = herramientas.para("local", enrutador.kit(enrutador.elegir("abre la carta"), "abre la carta")[1])
        b = herramientas.para("local", enrutador.kit(enrutador.elegir("lee la carta"), "lee la carta")[1])
        self.assertEqual(json.dumps(a), json.dumps(b))
        self.assertEqual(enrutador.kit(enrutador.elegir("sube el volumen"), "sube el volumen")[0], "dia")
        self.assertEqual(enrutador.kit(enrutador.elegir("instala vlc"), "instala vlc")[0], "equipo")

    def test_mucho_menos_que_todo(self):
        todo = len(json.dumps(herramientas.para("nube"), ensure_ascii=False))
        medias = [len(json.dumps(herramientas.para("nube", enrutador.elegir(f["frase"])), ensure_ascii=False))
                  for f in self.filas()]
        media = sum(medias) / len(medias)
        print(f"\n  herramientas por pedido a la nube: {media:.0f} letras de media (todas: {todo})")
        self.assertLess(media, todo / 3)


class Rescate(unittest.TestCase):
    def test_groq_rechaza_una_que_no_se_mando(self):
        # Groq devuelve 400 si la IA llama a una herramienta que no iba en el pedido: si existe, se rescata
        cuerpo = json.dumps({"error": {"code": "tool_use_failed", "message": "tool 'paquetes' not in request.tools",
                                       "failed_generation": json.dumps({"name": "paquetes", "arguments": {
                                           "accion": "instalar", "nombre": "vlc"}})}})
        llamada, _ = puente_mod.rescatar_llamada(cuerpo, herramientas.para("nube", ["medios", "markai"]))
        self.assertEqual(llamada["nombre"], "paquetes")
        cuerpo = cuerpo.replace("paquetes", "instalar")
        llamada, _ = puente_mod.rescatar_llamada(cuerpo, herramientas.para("nube", ["medios", "markai"]))
        self.assertEqual((llamada["nombre"], json.loads(llamada["args"])["accion"]), ("paquetes", "instalar"))


class EnLaNube(Base):
    def proveedores(self):
        self.ia = ServidorIA(texto="Vale.").arrancar()
        return [nube("groq", self.ia)]

    async def test_solo_lo_elegido(self):
        await self.cara.pedir("cuéntame un chiste de música para bailar salsa")
        await self.final()
        enviadas = nombres(self.ia.pedidos[0])
        self.assertEqual(enviadas, [v for v in enrutador.elegir("cuéntame un chiste de música para bailar salsa")
                                    if v != "taller"])
        self.assertIn("medios", enviadas)
        self.assertIn("markai", enviadas)
        self.assertLessEqual(len(enviadas), enrutador.MAX_NUBE + 1)

    async def test_vista_nueva_llega_al_par_de_siempre(self):
        self.ia.guion = [herramienta("pantalla_sonido", {"accion": "volumen", "modo": "subir"}), "ok"]
        await self.cara.pedir("está muy pasito, no oigo nada de nada")
        await self.final()
        self.assertEqual([l[1] for l in self.brazo.hechas("sistema.volumen")], [{"modo": "subir"}])

    async def test_una_que_no_se_mando_pasa_por_los_frenos(self):
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "vlc"})]
        await self.cara.pedir("cuéntame un chiste de música para bailar salsa")
        m = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and x["clase"] == "pregunta")
        self.assertIn("VLC", m["texto"])
        self.assertNotIn("paquetes", nombres(self.ia.pedidos[0]))
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [], "sin el «sí» no se instala nada")

    async def test_se_suma_para_lo_que_queda_del_turno(self):
        self.ia.guion = [herramienta("red", {"accion": "estado"}), "ok"]
        await self.cara.pedir("cuéntame un chiste de música para bailar salsa")
        await self.final()
        self.assertNotIn("red", nombres(self.ia.pedidos[0]))
        self.assertIn("red", nombres(self.ia.pedidos[1]))

    async def test_el_turno_siguiente_sigue_con_lo_de_antes(self):
        await self.cara.pedir("quiero instalar un programa para editar fotos")
        await self.final()
        await self.cara.pedir("y cuál me recomiendas")
        await self.final()
        self.assertIn("paquetes", nombres(self.ia.pedidos[1]))


class SiNoLeLlegoLaBuena(Base):
    """Revisión 17/11: si el enrutador no mandó la vista buena, la IA contesta «no puedo» y el turno acaba en una
    negativa. Una vez, se vuelve a preguntar con todas las vistas."""

    def proveedores(self):
        self.ia = ServidorIA(texto="Lo siento, no puedo hacer eso: no tengo una herramienta para el sonido.").arrancar()
        return [nube("groq", self.ia)]

    async def test_una_negativa_se_reintenta_con_todo(self):
        self.ia.guion = ["ok", herramienta("pantalla_sonido", {"accion": "volumen", "modo": "subir"})]
        await self.cara.pedir("cuéntame un chiste de gatos")
        await self.final()
        self.assertNotIn("pantalla_sonido", nombres(self.ia.pedidos[0]))
        # el taller, nunca fuera del modo agente (prueba en Linux 28/11: con la caja lista, para("nube") lo trae)
        self.assertEqual(set(nombres(self.ia.pedidos[1])),
                         {d["function"]["name"] for d in herramientas.para("nube")} - {"taller"})
        self.assertEqual([l[1] for l in self.brazo.hechas("sistema.volumen")], [{"modo": "subir"}])
        self.assertEqual(len(self.ia.pedidos), 3, "una sola vez")

    async def test_una_respuesta_normal_no_se_reintenta(self):
        self.ia.texto = "Ahí va uno: ¿qué le dijo la maraca al tambor? ¡Qué ritmo!"
        await self.cara.pedir("cuéntame un chiste de gatos")
        await self.final()
        self.assertEqual(len(self.ia.pedidos), 1)

    def test_suena_a_negativa(self):
        for t in ("No puedo hacer eso.", "Lo siento, no tengo acceso a tu impresora.", "No sé hacer eso todavía.",
                  "No tengo una herramienta para eso", "No me es posible cambiar el brillo."):
            self.assertTrue(enrutador.negativa(t), t)
        for t in ("Listo, ya está.", "Hay 3 archivos en Documentos.", "¿Quieres que lo abra?", ""):
            self.assertFalse(enrutador.negativa(t), t)


class EnGemini(Base):
    """Revisión 17/11: Gemini firma sus llamadas; el paso 2 tiene que llevar la firma o da 400."""

    def proveedores(self):
        self.ia = ServidorIA(texto="Listo.").arrancar()
        return [nube("gemini", self.ia)]

    async def test_el_paso_dos_lleva_la_firma(self):
        firma = {"google": {"thought_signature": "FIRMA-XYZ"}}
        self.ia.guion = ["herramienta:" + json.dumps({"nombre": "pantalla_sonido", "args": {
            "accion": "volumen", "modo": "subir"}, "extra": firma}), "ok"]
        await self.cara.pedir("ponle más fuerza al sonido que no oigo")
        await self.final()
        self.assertEqual(len(self.ia.pedidos), 2)
        asistente = [m for m in self.ia.pedidos[1]["cuerpo"]["messages"] if m.get("tool_calls")]
        self.assertEqual(asistente[0]["tool_calls"][0].get("extra_content"), firma)


class EnElEquipo(Base):
    async def test_cambia_de_juego_con_su_ranura(self):
        import asyncio
        prov = self.puente.proveedores[0]
        for _ in range(100):   # el arranque calienta el juego de casa (lo lee y lo guarda en el disco del motor)
            if prov.huella:
                break
            await asyncio.sleep(0.05)
        self.assertEqual([a for a, _ in self.ia.ranuras], ["restore", "save"])

        async def pedir(texto):
            antes = len(self.ia.ranuras)
            await self.cara.pedir(texto)
            await self.final()
            return [a for a, _ in self.ia.ranuras[antes:]]
        self.assertEqual(await pedir("cuéntame algo de las fotos de la playa"), [], "el mismo juego: nada que hacer")
        self.assertEqual(await pedir("y otra cosa de las fotos de la playa"), [])   # JC 24/11: con dos vistas más, «de las fotos» a secas quedaba a 0,1 puntos de otro juego
        self.assertEqual(json.dumps(self.ia.pedidos[0]["cuerpo"]["tools"]),
                         json.dumps(self.ia.pedidos[1]["cuerpo"]["tools"]))
        self.nucleo.historial = []   # otra conversación
        self.assertEqual(await pedir("me debo una cita con el dentista y no sé cuándo es"), ["restore", "save"],
                         "otro juego: no está en disco; se lee aparte solo lo fijo y se guarda eso (revisión 17/11)")
        self.assertNotEqual(nombres(self.ia.pedidos[2]), nombres(self.ia.pedidos[0]))
        self.nucleo.historial = []
        self.assertEqual(await pedir("cuéntame algo de las fotos de la playa"), ["restore"],
                         "vuelta a casa: se recupera casa; lo de la charla nunca se guarda")


if __name__ == "__main__":
    unittest.main()
