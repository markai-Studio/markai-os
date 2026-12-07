# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 0 · prueba de motor: 5 tareas con IA local (Ollama), sin datos reales.

Uso: python3 prueba.py qwen3.5:4b qwen3.5:9b
Guarda las respuestas en resultados/<modelo>.json para revisarlas a mano.
"""
import json
import pathlib
import sys
import time
import urllib.request

AQUI = pathlib.Path(__file__).parent
DOCS = AQUI / "docs"
SALIDA = AQUI / "resultados"


def preguntar(modelo, texto):
    cuerpo = {
        "model": modelo,
        "messages": [{"role": "user", "content": texto}],
        "stream": False,
        "think": False,
        "options": {"temperature": 0},
    }
    pedido = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=json.dumps(cuerpo).encode(),
        headers={"Content-Type": "application/json"},
    )
    inicio = time.time()
    with urllib.request.urlopen(pedido, timeout=600) as r:
        respuesta = json.load(r)
    return respuesta["message"]["content"], round(time.time() - inicio, 1)


def sacar_json(texto):
    # El motor MLX de Ollama no admite "format": se recorta el JSON de la respuesta.
    return texto[texto.find("{"):texto.rfind("}") + 1]


def documentos():
    return "\n\n".join(
        f"[{p.name}]\n{p.read_text().strip()}" for p in sorted(DOCS.glob("*.txt"))
    )


# 1 · Buscar en documentos: 3 preguntas con respuesta conocida.
BUSCAR = [
    ("¿Cuánto se paga de alquiler al mes y qué día?", ["1.250", "5"], "contrato_local"),
    ("¿Cuándo vence el seguro del negocio?", ["15", "enero", "2027"], "seguro"),
    ("¿Quién hará el turno de los sábados?", ["Lucía"], "reunion_equipo"),
]

# 2 · Resumir: acta inventada; el resumen debe conservar estos datos.
ACTA = """Acta de la reunión con la gestoría, 20 de octubre de 2026.
Asisten Ana (dueña del café), Jorge (gestor) y Pablo (encargado).
Jorge explica que el tercer trimestre cerró con unas ventas de 48.000 euros, un 9 por ciento más que el año pasado,
sobre todo por la terraza en verano. Los gastos de personal subieron porque se contrató a Lucía a media jornada.
Se comenta que la factura de la luz se ha disparado y Jorge recomienda pedir presupuesto para cambiar a una tarifa con
discriminación horaria; Pablo se encarga de pedir tres presupuestos antes del 15 de noviembre.
Ana pregunta si conviene renovar la cafetera; Jorge dice que se puede amortizar en cuatro años y que conviene comprarla
antes del 31 de diciembre por temas fiscales. Se acuerda comprarla en diciembre con un tope de 3.000 euros.
También se habla de la web: Ana quiere el botón de reservas, pero se deja para enero por falta de presupuesto.
Próxima reunión: 19 de enero de 2027."""
RESUMEN_CLAVE = ["48.000", "9", "luz", "15 de noviembre", "cafetera", "3.000", "enero", "19 de enero"]

# 3 · Ordenar carpeta: el nombre de cada archivo y su carpeta correcta.
ARCHIVOS = {
    "factura_luz_septiembre.pdf": "Facturas",
    "IMG_2041.jpg": "Fotos",
    "contrato_alquiler_local.pdf": "Contratos",
    "factura_tostadero_luna_oct.pdf": "Facturas",
    "foto_terraza_verano.png": "Fotos",
    "poliza_seguro_faro.pdf": "Contratos",
    "carta_cafe_2026.docx": "Carta y menú",
    "menu_navidad_borrador.docx": "Carta y menú",
    "IMG_2042.jpg": "Fotos",
    "factura_electrica_norte_ago.pdf": "Facturas",
    "contrato_lucia_media_jornada.pdf": "Contratos",
    "precios_bebidas.xlsx": "Carta y menú",
}
CARPETAS = ["Facturas", "Fotos", "Contratos", "Carta y menú"]

# 4 · Agenda: citas sueltas en mensajes; hoy es sábado 24/10/2026.
MENSAJES = """Hoy es sábado 24 de octubre de 2026.
- Jorge (gestoría): «Nos vemos el martes que viene a las 10 para firmar lo del trimestre.»
- Tostadero Luna: «El pedido llega el jueves 29 por la tarde, sobre las 17:00.»
- Pablo: «Mañana a las 9 abro yo, tú no hace falta que vengas.»
- Dentista: «Le recordamos su cita el 3 de noviembre a las 18:30.»"""
CITAS = [
    ("2026-10-27", "10:00"),
    ("2026-10-29", "17:00"),
    ("2026-10-25", "09:00"),
    ("2026-11-03", "18:30"),
]

# 5 · Borrador de correo: se revisa a mano con estas condiciones.
CORREO = """Correo recibido de un cliente, Sergio Martín:
«Hola, quería reservar el local para un cumpleaños de 25 personas un sábado de noviembre por la tarde.
¿Es posible? ¿Cuánto costaría con merienda?»

Escribe un borrador de respuesta en español, amable y corto, firmado por Ana.
Condiciones: di que los sábados de noviembre por la tarde hay hueco, propón el sábado 14 o el 21,
y NO des un precio: di que se lo enviamos cuando confirme fecha y menú."""


def tarea_buscar(modelo):
    aciertos, tiempos, respuestas = 0, [], []
    for pregunta, claves, fuente in BUSCAR:
        texto = (
            "Estos son mis documentos:\n\n" + documentos() +
            f"\n\nResponde en una frase y di de qué archivo sale.\nPregunta: {pregunta}"
        )
        r, t = preguntar(modelo, texto)
        ok = all(c.lower() in r.lower() for c in claves) and fuente in r
        aciertos += ok
        tiempos.append(t)
        respuestas.append({"pregunta": pregunta, "respuesta": r, "ok": ok})
    return {"aciertos": f"{aciertos}/{len(BUSCAR)}", "segundos": sum(tiempos), "detalle": respuestas}


def tarea_resumir(modelo):
    r, t = preguntar(modelo, "Resume este acta en 5 puntos cortos, sin perder cifras ni fechas:\n\n" + ACTA)
    presentes = [c for c in RESUMEN_CLAVE if c.lower() in r.lower()]
    return {"aciertos": f"{len(presentes)}/{len(RESUMEN_CLAVE)}", "faltan": [c for c in RESUMEN_CLAVE if c not in presentes],
            "segundos": t, "respuesta": r}


def tarea_ordenar(modelo):
    texto = (
        f"Ordena estos archivos en estas carpetas: {', '.join(CARPETAS)}.\n"
        "Usa solo esas carpetas, tal cual están escritas. Devuelve solo un JSON donde cada clave es el nombre "
        "del archivo y cada valor su carpeta, por ejemplo {\"recibo_agua.pdf\": \"Facturas\"}.\n\n" + "\n".join(ARCHIVOS)
    )
    r, t = preguntar(modelo, texto)
    try:
        propuesta = json.loads(sacar_json(r))
    except json.JSONDecodeError:
        propuesta = {}
    bien = sum(propuesta.get(a) == c for a, c in ARCHIVOS.items())
    return {"aciertos": f"{bien}/{len(ARCHIVOS)}", "segundos": t, "respuesta": propuesta or r}


def tarea_agenda(modelo):
    texto = (
        MENSAJES + "\n\nSaca las citas para mi agenda. Devuelve solo un JSON "
        "{\"citas\": [{\"fecha\": \"AAAA-MM-DD\", \"hora\": \"HH:MM\", \"que\": \"...\"}]}."
    )
    r, t = preguntar(modelo, texto)
    try:
        citas = {(c.get("fecha"), c.get("hora")) for c in json.loads(sacar_json(r)).get("citas", [])}
    except (json.JSONDecodeError, AttributeError):
        citas = set()
    bien = sum(c in citas for c in CITAS)
    return {"aciertos": f"{bien}/{len(CITAS)}", "segundos": t, "respuesta": r}


def tarea_correo(modelo):
    r, t = preguntar(modelo, CORREO)
    return {"aciertos": "revisar a mano", "segundos": t, "respuesta": r}


def main():
    SALIDA.mkdir(exist_ok=True)
    for modelo in sys.argv[1:]:
        preguntar(modelo, "hola")  # carga la IA en memoria para no contar el arranque
        resultado = {}
        for nombre, tarea in [("buscar", tarea_buscar), ("resumir", tarea_resumir), ("ordenar", tarea_ordenar),
                              ("agenda", tarea_agenda), ("correo", tarea_correo)]:
            resultado[nombre] = tarea(modelo)
            print(modelo, nombre, resultado[nombre]["aciertos"], f"{resultado[nombre]['segundos']}s", flush=True)
        (SALIDA / f"{modelo.replace(':', '_')}.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
