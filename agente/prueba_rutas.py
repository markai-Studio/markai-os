#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba de las rutas rápidas: lo cotidiano se reconoce, lo demás va a la IA, y una ruta nunca salta un freno."""
import datetime
import os
import sys
import tempfile

os.environ.setdefault("MARKAI_DATOS", tempfile.mkdtemp())
os.makedirs(os.path.join(os.environ["MARKAI_DATOS"], "registro"), exist_ok=True)
import frenos  # noqa: E402
import rutas  # noqa: E402

AHORA = datetime.datetime(2026, 10, 29, 9, 5)
frenos.programa_instalado = lambda n: n in {"calculadora", "navegador", "konsole"}  # el equipo de la prueba

# (pedido, lo que tiene que salir: texto que dice, herramienta que usa, o None = lo piensa la IA)
CASOS = [
    ("¿Qué hora es?", "Son las 09:05."),
    ("Markai, ¿qué día es hoy?", "Hoy es jueves, 29 de octubre de 2026."),
    ("¿Cuánto es 15 por 12?", "Son 180."),
    ("cuánto es quince por doce", "Son 180."),
    ("¿Cuánto es 340 entre 4?", "Son 85."),
    ("¿Cuánto es el 20 % de 150?", "Son 30."),
    ("cuánto es 2,5 más 3,25", "Son 5,75."),
    ("Calcula la raíz cuadrada de 144", "Son 12."),
    ("¿Cuánto es mil doscientos menos trescientos cuarenta y cinco?", "Son 855."),
    ("Convierte 5 kilómetros a metros", "Son 5.000 metros."),
    ("cuántos son 30 grados celsius en fahrenheit", "Son 86 grados."),
    ("¿Qué día será dentro de 10 días?", "Será domingo, 8 de noviembre de 2026."),
    ("Abre la calculadora", "abrir_programa"),
    ("Cierra la calculadora", "cerrar_programa"),
    ("Sube el volumen", "volumen"),
    ("quita el sonido", "volumen"),
    ("Sube el brillo", "brillo"),
    ("¿Cuánta batería queda?", "bateria"),
    ("¿A qué wifi estoy conectado?", "wifi_actual"),
    ("Haz una captura de pantalla", "captura"),
    ("pon un temporizador de cinco minutos", "temporizador"),
    ("Busca el archivo del contrato", "buscar"),
    # Lo que no es cotidiano o no casa del todo: a la IA
    ("Abre el archivo reunion.txt", "abrir_archivo"),
    ("Abre el archivo del contrato", None),
    ("abre la puerta del garaje y ponle cera", None),
    ("cuánto es la vida", None),
    ("¿Cuánto es 15 por 12 y mándaselo a Ana?", None),
    ("Borra el contrato", None),
    ("Borra prueba.txt", "borrar"),
    ("Markai, deshaz eso", "deshacer"),
    ("Instala VLC", None),
    ("Envía un correo a Ana", None),
    ("Resume el contrato", None),
    ("calcula 2 elevado a 1000000", None),
]

fallos = 0
for pedido, esperado in CASOS:
    ruta = rutas.buscar(pedido, AHORA)
    sale = None if ruta is None else ruta[1]
    bien = sale == esperado
    fallos += not bien
    print(f"{'✓' if bien else '✗'} {pedido:55} → {sale}")

# Rutas aprendidas: a la segunda vez igual queda aprendida; las preguntas no se aprenden; se pueden olvidar
apunte = ("Apunta leche en compras.txt", "anadir", {"archivo": "compras.txt", "texto": "leche"}, "Apuntado.")
aprendida_1 = rutas.apuntar(*apunte)
antes = rutas.buscar(apunte[0], AHORA)
aprendida_2 = rutas.apuntar(*apunte)
despues = rutas.buscar(apunte[0], AHORA)
pregunta = rutas.apuntar("¿Cuántas facturas hay?", "listar", {"carpeta": "facturas"}, "Hay 3.") or \
    rutas.apuntar("¿Cuántas facturas hay?", "listar", {"carpeta": "facturas"}, "Hay 3.")
olvidada = rutas.olvidar(rutas.normal(apunte[0])) and rutas.buscar(apunte[0], AHORA) is None
for texto, bien in [("a la primera no se aprende", not aprendida_1 and antes is None),
                    ("a la segunda, sí", aprendida_2 and despues and despues[1] == "anadir" and despues[2] == apunte[2]),
                    ("una pregunta no se aprende", not pregunta),
                    ("se puede olvidar", olvidada)]:
    fallos += not bien
    print(f"{'✓' if bien else '✗'} aprendidas: {texto}")
CASOS += [None] * 4  # para la cuenta

# Una ruta que hace algo no salta los frenos: abrir un terminal sigue bloqueado aunque casara con «abre…»
ruta = rutas.buscar("abre konsole", AHORA)
nivel, _ = frenos.decidir(ruta[1], ruta[2], "abre konsole", tempfile.gettempdir(), False, False, True)
bien = nivel == frenos.BLOQUEADO
fallos += not bien
print(f"{'✓' if bien else '✗'} abre konsole: la ruta casa, pero los frenos la bloquean ({nivel})")
print(f"\n{len(CASOS) + 1 - fallos}/{len(CASOS) + 1} bien")
sys.exit(1 if fallos else 0)
