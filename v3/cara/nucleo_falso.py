#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Núcleo falso para probar la cara sin el núcleo de verdad (v3/CONTRATO.md).

Abre el mismo socket que el núcleo y juega sesiones guionizadas. Solo biblioteca estándar.

    python3 nucleo_falso.py                      # servidor; responde a lo que se escriba en la barra
    python3 nucleo_falso.py --demo               # además juega la demo completa cuando se conecta la cara
    python3 nucleo_falso.py escena trabajo       # (desde otra terminal) juega una escena y se para ahí
    python3 nucleo_falso.py mandar '{"tipo": "paso", "texto": "Hola"}'   # manda un mensaje suelto a la cara

Escenas: escucho, tiempo, trabajo, pregunta, lista, no_entendi, aviso, wifi, controladores, bienvenida, guia, demo.
Wifi: la contraseña buena de mentira es «markai123»; cualquier otra devuelve la misma tarjeta «clave».
Socket: $MARKAI_NUCLEO o $XDG_RUNTIME_DIR/markai/nucleo.sock.
"""
import asyncio
import json
import os
import sys

# Lo que el núcleo manda a los clientes; un cliente «prueba» puede pedir que se reenvíe a la cara.
TIPOS_NUCLEO = {"trabajo", "modo_dictado", "prueba.agente", "prueba.apps", "listo", "estado", "eco", "paso", "tarjeta", "trozo", "oido.parcial", "oido.despierto", "oido.nada",
                "prueba.pulsar", "prueba.escribir", "prueba.clave", "prueba.foto", "prueba.panel", "prueba.esfera", "prueba.fuera", "prueba.abiertaHace", "prueba.clic", "prueba.tecla", "prueba.foco",
                "prueba.clicReal", "prueba.activa", "prueba.sinLatido", "prueba.cuelga", "oido.procesando", "usa", "creado",
                "dictado.parcial", "voz.nivel", "guia", "prueba.guia"}
CLAVE_BUENA = "markai123"


def guia(abre, nivel="gratis"):
    """{"tipo": "guia", …} como lo manda el núcleo (v3/nucleo/bienvenida.py datos()), con los textos de es.json."""
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "idiomas", "es.json")
    with open(ruta, encoding="utf-8") as f:
        g = json.load(f)["guia"]
    claves = ("pasos", "llamar", "temas", "niveles", "nivel_aqui", "nivel_pista", "seguridad", "seguridad_pie", "conectar")
    return {"tipo": "guia", "abre": abre, **{k: g[k] for k in claves}, "palabra": False, "nivel": nivel, "oido": False}


def para_registro(m):
    """Lo que se puede escribir en el registro: la contraseña nunca, solo cuántos caracteres tenía."""
    if "clave" in m:
        m = dict(m, clave=f"<oculta: {len(str(m['clave']))} caracteres>")
    if m.get("tipo") == "prueba.clave":   # lo que las pruebas teclean en el campo de la contraseña
        m = dict(m, texto=f"<oculta: {len(str(m.get('texto', '')))} caracteres>")
    return json.dumps(m, ensure_ascii=False)


def ruta_socket():
    r = os.environ.get("MARKAI_NUCLEO")
    if r:
        return r
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "markai", "nucleo.sock")


def trozos(texto, n=3):
    """Parte una respuesta en trozos de n palabras, como llegaría en streaming."""
    p = texto.split(" ")
    return [" ".join(p[i:i + n]) + (" " if i + n < len(p) else "") for i in range(0, len(p), n)]


class NucleoFalso:
    def __init__(self, ruta, demo=False, rapido=1.0):
        self.ruta = ruta
        self.demo = demo
        self.rapido = rapido          # factor de pausas (0 en las pruebas)
        self.caras = set()
        self.recibido = []            # todo lo que llega de la cara (para las pruebas)
        self.cont = 0
        self.tarea = None
        self.preguntas = {}           # id → qué se hará con el «sí»
        self.claves = {}              # id → red que espera contraseña
        self.toques_si = []           # ids confirmados (para las pruebas)

    # ── red ──
    async def arrancar(self):
        os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
        if os.path.exists(self.ruta):
            os.unlink(self.ruta)
        self.servidor = await asyncio.start_unix_server(self.cliente, path=self.ruta)
        os.chmod(self.ruta, 0o600)
        print(f"núcleo falso escuchando en {self.ruta}", flush=True)

    async def cliente(self, lector, escritor):
        soy = None
        try:
            while True:
                linea = await lector.readline()
                if not linea:
                    break
                try:
                    m = json.loads(linea)
                except ValueError:
                    continue
                if m.get("tipo") == "hola":
                    soy = m.get("soy")
                print("←", soy or "?", para_registro(m), flush=True)
                if m.get("tipo") == "hola":
                    if soy == "cara":
                        self.caras.add(escritor)
                        await self.a(escritor, {"tipo": "listo", "partes": {"rapido": True, "nube": True, "local": False,
                                                                            "voz": True, "oido": True}})
                        if self.demo:
                            self.jugar("demo")
                    continue
                if soy == "prueba":
                    if m.get("tipo") == "guion":
                        self.jugar(m.get("nombre", "demo"))
                    elif m.get("tipo") in TIPOS_NUCLEO:
                        await self.todos(m)
                    continue
                if soy == "cara":
                    self.recibido.append(m)
                    await self.de_la_cara(m)
        finally:
            self.caras.discard(escritor)
            escritor.close()

    async def a(self, escritor, m):
        escritor.write((json.dumps(m, ensure_ascii=False) + "\n").encode())
        await escritor.drain()

    async def todos(self, m):
        print("→", para_registro(m), flush=True)
        for e in list(self.caras):
            try:
                await self.a(e, m)
            except (ConnectionError, OSError):
                self.caras.discard(e)

    async def esperar(self, s):
        if self.rapido:
            await asyncio.sleep(s * self.rapido)

    def jugar(self, nombre, *args):
        if self.tarea and not self.tarea.done():
            self.tarea.cancel()
        f = getattr(self, "escena_" + nombre, None)
        if f:
            self.tarea = asyncio.ensure_future(f(*args))

    def nid(self):
        self.cont += 1
        return f"t{self.cont}"

    # ── lo que manda la cara ──
    async def de_la_cara(self, m):
        tipo = m.get("tipo")
        if tipo == "pedido":
            self.jugar("pedido", m.get("texto", ""), m.get("origen", "texto"))
        elif tipo == "escucha":
            if m.get("accion") == "empieza" and "espera" in m:
                pass   # el micro de la esfera: el falso calla (la prueba manda el «oido.nada»)
            elif m.get("accion") == "empieza":
                self.jugar("escucho", True)
            elif m.get("descarta") is True:   # cerró la barra escuchando: como el núcleo, nada se pide (el
                if self.tarea and not self.tarea.done():   # «oido.nada» lo manda la prueba, cuando quiere)
                    self.tarea.cancel()
                await self.todos({"tipo": "estado", "estado": "reposo"})
            else:
                self.jugar("pedido", "¿qué tiempo hace mañana en Madrid?", "voz")
        elif tipo == "toque":
            await self.toque(m.get("accion"), m.get("id"))
        elif tipo == "clave_wifi":
            await self.clave_wifi(m.get("red"), m.get("clave", ""))
        elif tipo == "guia.abre":   # JC 26/11: el inicio abre la guía; el núcleo manda sus textos (es.json)
            await self.todos(guia("guia"))

    async def clave_wifi(self, red, clave):
        tid = next((t for t, r in self.claves.items() if r == red), None)
        if tid is None:
            return
        await self.todos({"tipo": "paso", "texto": f"Conectando a «{red}»…"})
        await self.esperar(0.6)
        if clave == CLAVE_BUENA:
            del self.claves[tid]
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "hecho", "texto": f"Conectado a «{red}».",
                              "botones": ["deshacer"]})
            await self.todos({"tipo": "estado", "estado": "reposo"})
        else:  # misma tarjeta otra vez: la cara añade la nota de que no valía
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "clave", "red": red,
                              "texto": f"Escribe la contraseña del wifi «{red}»."})

    async def toque(self, accion, tid):
        if accion == "si":
            self.toques_si.append(tid)
        if accion == "si" and self.preguntas.pop(tid, None) == "controladores":
            await self.todos({"tipo": "estado", "estado": "trabajo"})
            for p, paso in ((0.3, "Descargando firmware-iwlwifi…"), (0.7, "Instalando fprintd…"), (1.0, "Comprobando…")):
                await self.todos({"tipo": "paso", "texto": paso})
                await self.todos({"tipo": "tarjeta", "id": tid, "clase": "progreso", "texto": "Instalando controladores",
                                  "progreso": p})
                await self.esperar(0.6)
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "hecho",
                              "texto": "Instalé 2 controladores. El wifi y el lector de huellas ya funcionan.",
                              "botones": []})
            await self.todos({"tipo": "estado", "estado": "reposo"})
        elif accion == "si":
            await self.todos({"tipo": "estado", "estado": "trabajo"})
            await self.todos({"tipo": "paso", "texto": "Vaciando la papelera…"})
            await self.esperar(0.8)
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "hecho", "texto": "Papelera vacía: 1,2 GB libres.",
                              "botones": []})
            await self.todos({"tipo": "estado", "estado": "reposo"})
        elif accion == "no":
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "aviso", "texto": "Vale, no toco nada.", "botones": []})
            await self.todos({"tipo": "estado", "estado": "reposo"})
        elif accion == "deshacer":
            await self.todos({"tipo": "paso", "texto": "Devolviendo las fotos a su sitio…"})
            await self.esperar(0.6)
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "hecho", "texto": "Deshecho. Todo como estaba.",
                              "botones": []})
        elif accion == "buscar":
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "lista", "texto": "Busqué en tus archivos:",
                              "detalle": ["Notas/ideas.txt", "Documentos/flurb.odt"]})
        elif accion == "nota":
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "hecho", "texto": "Guardado en Notas.",
                              "botones": ["deshacer"]})

    # ── escenas ──
    async def escena_escucho(self, seguir=False):
        frase = "¿qué tiempo hace mañana en Madrid?"
        await self.todos({"tipo": "oido.despierto", "persona": True})
        await self.todos({"tipo": "estado", "estado": "escucho"})
        palabras = frase.split(" ")
        for i in range(1, len(palabras) + 1 if seguir else len(palabras) - 1):
            await self.esperar(0.3)
            await self.todos({"tipo": "oido.parcial", "texto": " ".join(palabras[:i])})
        if seguir:
            await self.esperar(0.6)
            await self.escena_pedido(frase, "voz")

    async def escena_tiempo(self):
        await self.escena_pedido("¿qué tiempo hace mañana en Madrid?", "texto")

    async def escena_trabajo(self, parar=True):
        await self.escena_pedido("ordena las fotos de octubre", "texto", parar=parar)

    async def escena_pregunta(self):
        await self.escena_pedido("vacía la papelera", "texto")

    async def escena_lista(self):
        await self.escena_pedido("busca las facturas de marzo", "texto")

    async def escena_no_entendi(self):
        await self.escena_pedido("flurb a la de tres", "texto")

    async def escena_wifi(self):
        await self.escena_pedido("conéctate al wifi Casa", "texto")

    async def escena_controladores(self):
        await self.escena_pedido("revisa los controladores", "texto")

    async def escena_bienvenida(self):   # JC 26/11: la bienvenida de la primera vez (5 pasos)
        await self.todos(guia("bienvenida"))

    async def escena_guia(self):
        await self.todos(guia("guia"))

    async def escena_aviso(self):
        await self.todos({"tipo": "tarjeta", "id": self.nid(), "clase": "aviso",
                          "texto": "Sin internet. Sigo con lo que puedo hacer aquí."})

    async def escena_pedido(self, texto, origen, parar=False):
        t = texto.lower()
        await self.todos({"tipo": "estado", "estado": "pienso"})
        await self.todos({"tipo": "eco", "texto": texto, "origen": origen})
        await self.esperar(0.5)
        if "tiempo" in t:
            tid = self.nid()
            await self.todos({"tipo": "paso", "texto": "Mirando el tiempo de Madrid…"})
            await self.esperar(0.9)
            await self.todos({"tipo": "estado", "estado": "hablo"})
            for trozo in trozos("Mañana en Madrid, sol y 19 grados por la tarde. Por la mañana, 8 grados: lleva chaqueta."):
                await self.todos({"tipo": "trozo", "id": tid, "texto": trozo})
                await self.esperar(0.12)
            await self.esperar(1.0)
            await self.todos({"tipo": "estado", "estado": "reposo"})
        elif "foto" in t:
            await self.todos({"tipo": "estado", "estado": "trabajo"})
            await self.todos({"tipo": "paso", "texto": "Buscando fotos de octubre en Imágenes…"})
            await self.esperar(0.8)
            await self.todos({"tipo": "paso", "texto": "Encontré 48 fotos de octubre"})
            await self.esperar(0.7)
            await self.todos({"tipo": "paso", "texto": "Moviéndolas a Imágenes/Octubre 2026…"})
            if parar:
                return
            tid = self.nid()
            for p in (0.25, 0.6, 1.0):
                await self.todos({"tipo": "tarjeta", "id": tid, "clase": "progreso", "texto": "Moviendo fotos",
                                  "progreso": p})
                await self.esperar(0.5)
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "hecho",
                              "texto": "Moví 48 fotos a Imágenes/Octubre 2026.", "botones": ["deshacer"]})
            await self.todos({"tipo": "estado", "estado": "reposo"})
        elif "papelera" in t or "borra" in t:
            await self.todos({"tipo": "estado", "estado": "permiso"})
            await self.todos({"tipo": "tarjeta", "id": self.nid(), "clase": "pregunta",
                              "texto": "Voy a vaciar la papelera: 23 archivos, 1,2 GB. No se pueden recuperar.",
                              "botones": ["si", "no"]})
        elif "wifi" in t:
            tid = self.nid()
            await self.todos({"tipo": "estado", "estado": "trabajo"})
            await self.todos({"tipo": "paso", "texto": "Buscando la red «Casa»…"})
            await self.esperar(0.6)
            self.claves[tid] = "Casa"
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "clave", "red": "Casa",
                              "texto": "Escribe la contraseña del wifi «Casa»."})
            await self.todos({"tipo": "estado", "estado": "reposo"})
        elif "controlador" in t:
            tid = self.nid()
            await self.todos({"tipo": "estado", "estado": "trabajo"})
            await self.todos({"tipo": "paso", "texto": "Mirando qué piezas tiene el equipo…"})
            await self.esperar(0.8)
            self.preguntas[tid] = "controladores"
            await self.todos({"tipo": "estado", "estado": "permiso"})
            await self.todos({"tipo": "tarjeta", "id": tid, "clase": "pregunta",
                              "texto": "Voy a instalar 2 controladores: el del wifi y el del lector de huellas.",
                              "detalle": ["Se instala ya: wifi Intel (firmware-iwlwifi)",
                                          "Se instala ya: lector de huellas (fprintd)",
                                          "Se prepara y tarda: gráfica NVIDIA, unos 10 minutos (no la toco ahora)",
                                          "No está en Debian: impresora Canon LBP2900",
                                          "Sin controlador: lector de tarjetas Realtek RTS5229"],
                              "botones": ["si", "no"]})
        elif "factura" in t or "busca" in t:
            await self.todos({"tipo": "estado", "estado": "trabajo"})
            await self.todos({"tipo": "paso", "texto": "Buscando en Documentos…"})
            await self.esperar(0.7)
            await self.todos({"tipo": "tarjeta", "id": self.nid(), "clase": "lista", "texto": "4 facturas de marzo",
                              "detalle": ["Factura 2026-031 · Luz.pdf", "Factura 2026-034 · Internet.pdf",
                                          "Factura 2026-040 · Imprenta Sol.pdf", "Factura 2026-041 · Gestoría.pdf"]})
            await self.todos({"tipo": "estado", "estado": "reposo"})
        elif "calculadora" in t:
            await self.todos({"tipo": "tarjeta", "id": self.nid(), "clase": "hecho", "texto": "Abrí la calculadora.",
                              "botones": []})
            await self.todos({"tipo": "estado", "estado": "reposo"})
        else:
            await self.todos({"tipo": "tarjeta", "id": self.nid(), "clase": "no_entendi", "texto": texto,
                              "botones": ["buscar", "nota", "corregir"]})
            await self.todos({"tipo": "estado", "estado": "reposo"})

    async def escena_demo(self):
        await self.esperar(1.5)
        await self.escena_escucho(seguir=True)
        await self.esperar(3)
        await self.escena_trabajo(parar=False)
        await self.esperar(3)
        await self.escena_pregunta()


async def mandar(m):
    lector, escritor = await asyncio.open_unix_connection(ruta_socket())
    escritor.write(b'{"tipo": "hola", "soy": "prueba"}\n' + (json.dumps(m, ensure_ascii=False) + "\n").encode())
    await escritor.drain()
    await asyncio.sleep(0.1)
    escritor.close()


def main(argv):
    if len(argv) >= 2 and argv[0] == "escena":
        asyncio.run(mandar({"tipo": "guion", "nombre": argv[1]}))
        return
    if len(argv) >= 2 and argv[0] == "mandar":
        asyncio.run(mandar(json.loads(argv[1])))
        return

    async def servir():
        n = NucleoFalso(ruta_socket(), demo="--demo" in argv)
        await n.arrancar()
        await asyncio.Event().wait()
    try:
        asyncio.run(servir())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main(sys.argv[1:])
