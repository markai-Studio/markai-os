# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 0 · 2ª vuelta: ordenar y agenda más difíciles, comparando la forma de pedir de antes con la mejorada.

Uso: python3 prueba_v2.py qwen3.5:4b qwen3.5:9b
"""
import datetime
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parents[2] / "agente"))
from fechas import resolver  # noqa: E402

from prueba import SALIDA, preguntar, sacar_json

ARCHIVOS = {
    "factura_luz_septiembre.pdf": "Facturas", "IMG_2041.jpg": "Fotos", "contrato_alquiler_local.pdf": "Contratos",
    "factura_tostadero_luna_oct.pdf": "Facturas", "foto_terraza_verano.png": "Fotos", "poliza_seguro_faro.pdf": "Contratos",
    "carta_cafe_2026.docx": "Carta y menú", "menu_navidad_borrador.docx": "Carta y menú", "IMG_2042.jpg": "Fotos",
    "factura_electrica_norte_ago.pdf": "Facturas", "contrato_lucia_media_jornada.pdf": "Contratos",
    "precios_bebidas.xlsx": "Carta y menú", "recibo_agua_julio.pdf": "Facturas", "WhatsApp Image 2026-08-02.jpeg": "Fotos",
    "seguro_responsabilidad_civil.pdf": "Contratos", "alergenos_platos.pdf": "Carta y menú",
    "ticket_makro_0923.pdf": "Facturas", "acuerdo_proveedor_leche.pdf": "Contratos",
    "logo_fondo_blanco.png": "Fotos", "tarifas_desayunos.docx": "Carta y menú",
}
CARPETAS = {
    "Facturas": "facturas, recibos y tickets de compra",
    "Fotos": "fotos e imágenes",
    "Contratos": "contratos, acuerdos y pólizas de seguro",
    "Carta y menú": "carta, menús, precios de venta y alérgenos",
}

HOY = datetime.date(2026, 10, 24)  # sábado
MENSAJES = """- Pablo: «Mañana a las 9 abro yo.»
- Lucía: «Pasado mañana a las 11 tengo médico, llego tarde.»
- Jorge (gestoría): «Nos vemos el martes que viene a las 10 para firmar.»
- Técnico cafetera: «Paso este viernes a las 16:30.»
- Marta (Tostadero Luna): «Te llamo dentro de una semana a las 12 para el pedido de Navidad.»
- Dentista: «Le recordamos su cita el 3 de noviembre a las 18:30.»
- Inmobiliaria: «El lunes 2 a las 8 pasamos a revisar la persiana.»
- Tostadero Luna: «El pedido llega el jueves 29 sobre las 17:00.»"""
CITAS = {("2026-10-25", "09:00"), ("2026-10-26", "11:00"), ("2026-10-27", "10:00"), ("2026-10-30", "16:30"),
         ("2026-10-31", "12:00"), ("2026-11-03", "18:30"), ("2026-11-02", "08:00"), ("2026-10-29", "17:00")}
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def calendario():
    # Igual que en el agente (agente/agente.py): las fechas se dan hechas.
    dias = [HOY + datetime.timedelta(d) for d in range(15)]
    return "Calendario (usa estas fechas, no las calcules):\n" + "\n".join(
        f"{'hoy' if d == HOY else 'mañana' if d == HOY + datetime.timedelta(1) else '-'} {DIAS[d.weekday()]} {d.isoformat()}"
        for d in dias)


def ordenar(modelo, mejorado):
    if mejorado:
        texto = ("Clasifica cada archivo en UNA de estas carpetas. Copia el nombre de la carpeta exacto, entre comillas:\n"
                 + "\n".join(f'- "{c}": {d}' for c, d in CARPETAS.items()))
    else:
        texto = f"Ordena estos archivos en estas carpetas: {', '.join(CARPETAS)}.\nUsa solo esas carpetas, tal cual están escritas."
    texto += ("\nDevuelve solo un JSON donde cada clave es el nombre del archivo y cada valor su carpeta, "
              "por ejemplo {\"recibo_gas.pdf\": \"Facturas\"}.\n\nArchivos:\n" + "\n".join(ARCHIVOS))
    r, t = preguntar(modelo, texto)
    try:
        propuesta = json.loads(sacar_json(r))
    except json.JSONDecodeError:
        propuesta = {}
    fallos = {a: propuesta.get(a) for a, c in ARCHIVOS.items() if propuesta.get(a) != c}
    return len(ARCHIVOS) - len(fallos), len(ARCHIVOS), t, fallos


def agenda(modelo, mejorado):
    cabecera = calendario() if mejorado else "Hoy es sábado 24 de octubre de 2026."
    texto = (cabecera + "\n\nMensajes:\n" + MENSAJES + "\n\nSaca las citas para mi agenda. Devuelve solo un JSON "
             "{\"citas\": [{\"fecha\": \"AAAA-MM-DD\", \"hora\": \"HH:MM\", \"que\": \"...\"}]}.")
    r, t = preguntar(modelo, texto)
    try:
        citas = {(c.get("fecha"), c.get("hora")) for c in json.loads(sacar_json(r)).get("citas", [])}
    except (json.JSONDecodeError, AttributeError):
        citas = set()
    return len(CITAS & citas), len(CITAS), t, sorted(CITAS - citas)


def agenda_programa(modelo, _mejorado):
    """La IA copia la expresión de fecha tal cual y el programa calcula el día."""
    texto = ("Mensajes:\n" + MENSAJES + "\n\nSaca las citas para mi agenda. NO calcules fechas: en «cuando» copia "
             "literalmente cómo lo dice el mensaje (por ejemplo «pasado mañana» o «el jueves 29»). Devuelve solo un JSON "
             "{\"citas\": [{\"cuando\": \"...\", \"hora\": \"HH:MM\", \"que\": \"...\"}]}.")
    r, t = preguntar(modelo, texto)
    try:
        crudas = json.loads(sacar_json(r)).get("citas", [])
    except (json.JSONDecodeError, AttributeError):
        crudas = []
    citas = set()
    for c in crudas:
        fecha = resolver(c.get("cuando", ""), HOY)
        citas.add((fecha.isoformat() if fecha else None, c.get("hora")))
    return len(CITAS & citas), len(CITAS), t, sorted(CITAS - citas)


def main():
    SALIDA.mkdir(exist_ok=True)
    todo = {}
    for modelo in sys.argv[1:]:
        preguntar(modelo, "hola")
        for tarea in (ordenar, agenda, agenda_programa):
            for mejorado in ((True,) if tarea is agenda_programa else (False, True)):
                bien, total, t, fallos = tarea(modelo, mejorado)
                clave = f"{modelo} · {tarea.__name__} · {'mejorado' if mejorado else 'antes'}"
                todo[clave] = {"bien": f"{bien}/{total}", "segundos": t, "fallos": fallos}
                print(f"{clave}: {bien}/{total} · {t}s · fallos: {fallos}", flush=True)
    (SALIDA / "v2.json").write_text(json.dumps(todo, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
