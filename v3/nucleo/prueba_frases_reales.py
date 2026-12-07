# SPDX-License-Identifier: GPL-3.0-or-later
"""Frases reales (JC, 14/11: «cuando uno escribe mal o entiende mal debería ser más intuitivo»).

~400 pedidos como los diría una persona colombiana sin saber de computadores: por voz (con los errores del dictado:
«tierra» por «cierra», «habré» por «abre», «yutub»…), escritos (con faltas: «ciera», «decargas», «navegdor») y
coloquiales («súbele al volumen», «ponme algo de salsa», «ábrame el YouTube»). Para cada uno, lo que debe pasar:
  "herramienta.accion"           una acción del camino rápido («:texto» = tiene que salir en los argumentos)
  "decir" / "parar" / …           la respuesta del propio núcleo
  "varios:a.b+c.d"               varias órdenes seguidas (rapido.varios), en ese orden
  None                           no es cotidiano o es charla: lo piensa la IA (mejor lento que equivocado)

Uso: python3 -m unittest prueba_frases_reales      (desde v3/nucleo)
     python3 prueba_frases_reales.py               el informe por categorías (bien / equivocada / a la IA / de más)
"""
import datetime
import sys
import unittest
from unittest import mock

import dobles  # noqa: F401  (datos en una carpeta temporal)
import frenos
import rapido
import secretaria

AHORA = datetime.datetime(2026, 11, 14, 10, 0)  # sábado por la mañana
# Los programas con ventana de un Markai OS recién instalado (en el Mac no hay /usr/share/applications)
EQUIPO = {"calculadora", "navegador", "firefox", "internet", "configuracion", "ajustes", "editor de texto",
          "calendario", "camara", "reloj"}

CASOS = {
    "abrir": [
        ("abre la calculadora", "apps.abrir"),
        ("Abre la calculadora.", "apps.abrir"),
        ("habré la calculadora", "apps.abrir"),
        ("Abré la calculadora", "apps.abrir"),
        ("abre la calculdora", "apps.abrir"),
        ("abre la calculasora", "apps.abrir"),
        ("ábreme la calculadora", "apps.abrir"),
        ("abre me la calculadora", "apps.abrir"),
        ("ábrame la calculadora", "apps.abrir"),
        ("abra la calculadora", "apps.abrir"),
        ("abreme la calcu", "apps.abrir"),
        ("abrir calculadora", "apps.abrir"),
        ("me abres la calculadora", "apps.abrir"),
        ("¿puedes abrir la calculadora?", "apps.abrir"),
        ("me puedes abrir la calculadora por favor", "apps.abrir"),
        ("quiero abrir la calculadora", "apps.abrir"),
        ("oye markai abre la calculadora", "apps.abrir"),
        ("lanza la calculadora", "apps.abrir"),
        ("Abre el navegador", "apps.abrir"),
        ("abreme el navegdor", "apps.abrir"),
        ("abre el navegador por favor", "apps.abrir"),
        ("abre el navegador de internet", "apps.abrir"),
        ("abre internet", "apps.abrir"),
        ("abre firefox", "apps.abrir"),
        ("abre el Firefox", "apps.abrir"),
        ("abre fire fox", "apps.abrir"),
        ("abre la configuración", "apps.abrir"),
        ("abre los ajustes", "apps.abrir"),
        ("abre el editor de texto", "apps.abrir"),
        ("abre la cámara", "apps.abrir"),
        ("abre el calendario", "apps.abrir"),
        ("abre Youtube", "web.abrir"),
        ("ABRE YOUTUBE", "web.abrir"),
        ("abre yutub", "web.abrir"),
        ("abre you tube", "web.abrir"),
        ("abre youtub", "web.abrir"),
        ("abre youtbe", "web.abrir"),
        ("habré youtube", "web.abrir"),
        ("ábreme YouTube por favor", "web.abrir"),
        ("Ábreme el YouTube, por favor.", "web.abrir"),
        ("ábrame el youtube", "web.abrir"),
        ("abra youtube", "web.abrir"),
        ("pon youtube", "web.abrir"),
        ("ponme youtube", "web.abrir"),
        ("entra a youtube", "web.abrir"),
        ("me puedes abrir youtube", "web.abrir"),
        ("quiero abrir youtube", "web.abrir"),
        ("markai abre youtube", "web.abrir"),
        ("abre youtube porfa", "web.abrir"),
        ("abre youtube en el navegador", "web.abrir"),
        ("abre gmail", "web.abrir"),
        ("abre gmial", "web.abrir"),
        ("abre el correo de google", "web.abrir"),
        ("abre whatsapp", "web.abrir"),
        ("abre whatsap", "web.abrir"),
        ("abre el guasap", "web.abrir"),
        ("abre wasap", "web.abrir"),
        ("abre el wasap web", "web.abrir"),
        ("abre facebook", "web.abrir"),
        ("abre el face", "web.abrir"),
        ("abre facebok", "web.abrir"),
        ("abre instagram", "web.abrir"),
        ("abre insta", "web.abrir"),
        ("abre netflix", "web.abrir"),
        ("abre spotify", "web.abrir"),
        ("abre spotifai", "web.abrir"),
        ("abre google", "web.abrir"),
        ("abre gugel", "web.abrir"),
        ("abre google maps", "web.abrir"),
        ("abre tiktok", "web.abrir"),
        ("abre tik tok", "web.abrir"),
        ("abre chatgpt", "web.abrir"),
        ("abre chat gpt", "web.abrir"),
        ("abre el archivo reunion.txt", "archivos.abrir"),
        # lo que no es un programa: a la IA
        ("abre la terminal", None),
        ("abre la puerta", None),
        ("abre los ojos", None),
        ("abre una pestaña nueva", None),
        ("abre la página de bancolombia", None),
        ("abre el archivo del contrato", "archivos.abrir"),   # JC 20/11: abrir lo suyo es básico
        ("habré hecho algo mal", None),
        ("quiero abrir un negocio", None),
    ],
    "cerrar": [
        ("cierra youtube", "apps.cerrar:navegador"),
        ("Cierra YouTube.", "apps.cerrar:navegador"),
        ("tierra youtube", "apps.cerrar:navegador"),
        ("sierra el youtube", "apps.cerrar:navegador"),
        ("ciérrame el YouTube", "apps.cerrar:navegador"),
        ("cierra me el youtube", "apps.cerrar:navegador"),
        ("ciérreme el youtube", "apps.cerrar:navegador"),
        ("ciera youtube", "apps.cerrar:navegador"),
        ("cierra el yutub", "apps.cerrar:navegador"),
        ("cierra yutu", "apps.cerrar:navegador"),
        ("cerrar youtube", "apps.cerrar:navegador"),
        ("me cierras youtube", "apps.cerrar:navegador"),
        ("puedes cerrar youtube", "apps.cerrar:navegador"),
        ("quita youtube", "apps.cerrar:navegador"),
        ("quítame el youtube", "apps.cerrar:navegador"),
        ("cierra el facebook", "apps.cerrar:navegador"),
        ("cierra el face", "apps.cerrar:navegador"),
        ("cierra whatsapp", "apps.cerrar:navegador"),
        ("cierra el guasap", "apps.cerrar:navegador"),
        ("cierra netflix", "apps.cerrar:navegador"),
        ("cierra la página", "apps.cerrar:navegador"),
        ("cierra el navegador", "apps.cerrar:navegador"),
        ("cierra el navegdor", "apps.cerrar:navegador"),
        ("cierra firefox", "apps.cerrar:navegador"),
        ("cierra internet", "apps.cerrar:navegador"),
        ("cierra la calculadora", "apps.cerrar:calculadora"),
        ("ciérrame la calculadora", "apps.cerrar:calculadora"),
        ("ciérreme la calculadora", "apps.cerrar:calculadora"),
        ("cierre la calculadora", "apps.cerrar:calculadora"),
        ("ciera la calculadora", "apps.cerrar:calculadora"),
        ("tierra la calculadora", "apps.cerrar:calculadora"),
        ("puedes cerrar la calculadora", "apps.cerrar:calculadora"),
        ("cierra las descargas", "apps.cerrar:dolphin"),
        ("tierra descargas", "apps.cerrar:dolphin"),
        ("ciera las decargas", "apps.cerrar:dolphin"),
        ("cierra la carpeta", "apps.cerrar:dolphin"),
        ("cierra los documentos", "apps.cerrar:dolphin"),
        ("cierra el explorador de archivos", "apps.cerrar:dolphin"),
        ("cierra la ventana", "apps.cerrar_ventanas"),   # JC 20/11: la de delante, como su ✕
        ("cierra todo", "apps.cerrar_ventanas"),   # JC 20/11: con un «sí»
        ("cierra la sesión", None),
        ("cierra el programa", None),
        ("cierra la boca", None),
        ("cierra los ojos y piensa", None),
        ("quítame eso", None),
        ("tierra caliente", None),
        ("sierra nevada de santa marta", None),
        ("ciérrale la puerta al perro", None),
    ],
    "carpetas": [
        ("abre descargas", "archivos.abrir:descargas"),
        ("abre las descargas", "archivos.abrir:descargas"),
        ("abre la carpeta de descargas", "archivos.abrir:descargas"),
        ("abre la carpeta de descarga", "archivos.abrir:descargas"),
        ("abre decargas", "archivos.abrir:descargas"),
        ("habré descargas", "archivos.abrir:descargas"),
        ("ábreme las descargas", "archivos.abrir:descargas"),
        ("abre mis documentos", "archivos.abrir:documentos"),
        ("abre documentos", "archivos.abrir:documentos"),
        ("abre la carpeta de docuemntos", "archivos.abrir:documentos"),
        ("abre los documentos", "archivos.abrir:documentos"),
        ("muéstrame mis fotos", "archivos.abrir:imagenes"),
        ("muestrame las fotos", "archivos.abrir:imagenes"),
        ("enséñame mis fotos", "archivos.abrir:imagenes"),
        ("muéstrame mis fotoss", "archivos.abrir:imagenes"),
        ("muéstreme las fotos", "archivos.abrir:imagenes"),
        ("abre mis imágenes", "archivos.abrir:imagenes"),
        ("qué hay en descargas", "archivos.abrir:descargas"),
        ("que hay en mis descargas", "archivos.abrir:descargas"),
        ("qué tengo en documentos", "archivos.abrir:documentos"),
        ("qué hay en la carpeta de descargas", "archivos.abrir:descargas"),
        ("dónde están mis descargas", "archivos.abrir:descargas"),
        ("abre el escritorio", "archivos.abrir:escritorio"),
        ("abre mis videos", "archivos.abrir:videos"),
        ("abre mi música", "archivos.abrir:musica"),
        ("abre la carpeta", "archivos.abrir"),
        ("abre mis archivos", "archivos.abrir"),
        ("ve a descargas", "archivos.abrir:descargas"),
        ("llévame a documentos", "archivos.abrir:documentos"),
        ("busca el archivo del contrato", "archivos.buscar"),
        ("dónde está el archivo de la factura", "archivos.buscar"),
        ("borra prueba.txt", "archivos.a_papelera"),
        ("borra el contrato", None),
    ],
    "musica": [
        ("ponme algo de salsa", "medios.reproducir:salsa"),
        ("pon algo de vallenato", "medios.reproducir:vallenato"),
        ("pon musica de salsa", "medios.reproducir:salsa"),
        ("ponme música de Diomedes", "medios.reproducir:diomedes"),
        ("ponme salsa", "medios.reproducir:salsa"),
        ("pon unos vallenatos", "medios.reproducir:vallenatos"),
        ("póngame una salsita", "medios.reproducir:salsita"),
        ("pon reguetón", "medios.reproducir"),
        ("ponme salsa vieja", "medios.reproducir:salsa vieja"),
        ("pon Despacito en YouTube", "medios.reproducir:despacito"),
        ("pon despacito en yutub", "medios.reproducir:despacito"),
        ("ponme la canción de Shakira", "medios.reproducir"),
        ("quiero escuchar a Karol G", "medios.reproducir"),
        ("quiero oír vallenatos", "medios.reproducir"),
        ("reproduce Joe Arroyo", "medios.reproducir"),
        ("busca videos de gatos en youtube", "medios.reproducir"),
        ("pon un video de recetas en youtube", "medios.reproducir"),
        ("quiero ver videos de fútbol", "medios.reproducir"),
        ("pausa", "medios.pausar"),
        ("pausa la música", "medios.pausar"),
        ("para la música", "medios.pausar"),
        ("detén la canción", "medios.pausar"),
        ("apaga la música", "medios.pausar"),
        ("quita la música", "medios.pausar"),
        ("siguiente canción", "medios.siguiente"),
        ("la siguiente", "medios.siguiente"),
        ("pasa la canción", "medios.siguiente"),
        ("otra canción", "medios.siguiente"),
        ("cambia la canción", "medios.siguiente"),
        ("sigue con la música", "medios.seguir"),
        ("dale play", "medios.seguir"),
        ("pon la anterior", "medios.anterior"),
        ("quiero ver a mi novia", None),
        ("quiero escuchar tu opinión", None),
        ("quiero ver cómo hago una tabla en excel", None),
        ("qué es mejor salsa o vallenato", None),
        ("cómo pongo música en el carro", None),
        ("pon la mesa", None),
        ("pon atención", None),
        ("pon cuidado", None),
        ("siguiente pregunta", None),
        ("sigue así", None),
    ],
    "volumen_brillo": [
        ("sube el volumen", "sistema.volumen:subir"),
        ("súbele al volumen", "sistema.volumen:subir"),
        ("subele al volumen", "sistema.volumen:subir"),
        ("súbale al volumen", "sistema.volumen:subir"),
        ("súbele", "sistema.volumen:subir"),
        ("sube le al volumen", "sistema.volumen:subir"),
        ("suba el volumen", "sistema.volumen:subir"),
        ("sube el bolumen", "sistema.volumen:subir"),
        ("sube volumen", "sistema.volumen:subir"),
        ("sube el volumen un poquito", "sistema.volumen:subir"),
        ("sube un poco el volumen", "sistema.volumen:subir"),
        ("súbele a la música", "sistema.volumen:subir"),
        ("súbele un poquito", "sistema.volumen:subir"),
        ("más duro", "sistema.volumen:subir"),
        ("ponlo más duro", "sistema.volumen:subir"),
        ("más fuerte", "sistema.volumen:subir"),
        ("más alto", "sistema.volumen:subir"),
        ("puedes subir el volumen", "sistema.volumen:subir"),
        ("baja el volumen", "sistema.volumen:bajar"),
        ("bájale al volumen", "sistema.volumen:bajar"),
        ("bájale", "sistema.volumen:bajar"),
        ("bájele al volumen", "sistema.volumen:bajar"),
        ("baje el volumen", "sistema.volumen:bajar"),
        ("baja el volumne", "sistema.volumen:bajar"),
        ("más pasito", "sistema.volumen:bajar"),
        ("más bajito", "sistema.volumen:bajar"),
        ("bájale un poquito", "sistema.volumen:bajar"),
        ("baja la música", "sistema.volumen:bajar"),
        ("silencio", "sistema.volumen:silenciar"),
        ("quita el sonido", "sistema.volumen:silenciar"),
        ("silencia el computador", "sistema.volumen:silenciar"),
        ("pon el volumen en 50", "sistema.volumen:50"),
        ("pon el volumen al 30%", "sistema.volumen:30"),
        ("volumen a cincuenta", "sistema.volumen:50"),
        ("volumen al máximo", "sistema.volumen:100"),
        ("pon el volumen a la mitad", "sistema.volumen:50"),
        ("sube el brillo", "sistema.brillo:subir"),
        ("súbele al brillo", "sistema.brillo:subir"),
        ("sube el briyo", "sistema.brillo:subir"),
        ("baja el brillo", "sistema.brillo:bajar"),
        ("bájale al brillo", "sistema.brillo:bajar"),
        ("baja el brilo", "sistema.brillo:bajar"),
        ("pon el brillo al 70", "sistema.brillo:70"),
        ("brillo al máximo", "sistema.brillo:100"),
        ("la pantalla está muy oscura", "sistema.brillo:subir"),
        ("cómo subo el volumen del celular", None),
        ("no se oye nada", None),
        ("baja a la tienda", None),
        ("súbete al bus", None),
        ("sube la foto a facebook", None),
    ],
    "wifi_bluetooth": [
        ("apágame el wifi", "red.apagar"),
        ("apaga el wifi", "red.apagar"),
        ("apaga el wi-fi", "red.apagar"),
        ("apaga el guifi", "red.apagar"),
        ("apaga el wiffi", "red.apagar"),
        ("apague el wifi", "red.apagar"),
        ("desconecta el wifi", "red.apagar"),
        ("quita el wifi", "red.apagar"),
        ("prende el wifi", "red.encender"),
        ("préndeme el wifi", "red.encender"),
        ("prenda el wifi", "red.encender"),
        ("enciende el wifi", "red.encender"),
        ("activa el wifi", "red.encender"),
        ("estoy conectado a internet", "red.estado"),
        ("tengo internet", "red.estado"),
        ("hay internet", "red.estado"),
        ("a qué wifi estoy conectado", "red.estado"),
        ("prende el bluetooth", "equipo.bluetooth"),
        ("préndeme el bluetooth", "equipo.bluetooth"),
        ("activa el bluetooth", "equipo.bluetooth"),
        ("enciende el blutu", "equipo.bluetooth"),
        ("prende el bluetuz", "equipo.bluetooth"),
        ("conecta mis audífonos", "equipo.bluetooth"),
        ("conecta los audifonos", "equipo.bluetooth"),
        ("conecta el parlante", "equipo.bluetooth"),
        ("apaga el bluetooth", None),
        ("no tengo internet", None),
        ("por qué no funciona el wifi", None),
        ("el wifi está muy lento", None),
        ("explícame qué es el wifi", None),
        ("cómo me conecto al wifi del vecino", None),
        ("para qué sirve el bluetooth", None),
    ],
    "plata": [
        ("cuánto he gastado este mes", "secretaria.cuentas"),
        ("cuanto e gastado este mes", "secretaria.cuentas"),
        ("cuánto llevo gastado", "secretaria.cuentas"),
        ("cuánto gasté este mes", "secretaria.cuentas"),
        ("en qué he gastado la plata", "secretaria.cuentas"),
        ("cómo voy de plata", "secretaria.cuentas"),
        ("muéstrame mis gastos", "secretaria.cuentas"),
        ("mis gastos", "secretaria.cuentas"),
        ("qué gastos tengo", "secretaria.cuentas"),
        ("cuánto me queda", "secretaria.cuentas"),
        ("dame mis cuentas", "secretaria.cuentas"),
        ("cuanto llevo", "secretaria.cuentas"),
        ("cuánto he ganado este mes", "secretaria.cuentas"),
        ("cuánto he gastado en comida", "secretaria.cuentas"),
        ("gasté 50 mil en mercado", "secretaria.gasto"),
        ("gaste 50000 en mercado", "secretaria.gasto"),
        ("anota un gasto de 20 mil en gasolina", "secretaria.gasto"),
        ("me gasté 30 lucas en el almuerzo", "secretaria.gasto"),
        ("pagué 120 mil de la luz", "secretaria.gasto"),
        ("compré pan por 5 mil", "secretaria.gasto"),
        ("hoy gasté 15 mil en taxi", "secretaria.gasto"),
        ("me pagaron 2 millones", "secretaria.ingreso"),
        ("me consignaron 500 mil", "secretaria.ingreso"),
        ("recibí 300 mil de la venta", "secretaria.ingreso"),
        ("anota un ingreso de 1 millón", "secretaria.ingreso"),
        ("cobré 80 mil por el arreglo", "secretaria.ingreso"),
        ("qué es un gasto fijo", None),
        ("cómo hago para gastar menos", None),
        ("por qué mis gastos están tan altos", None),
        ("gasté mucho este mes", None),
        ("cuánto cuesta un dólar hoy", None),
        ("compra leche", "decir"),
        ("cómprame un celular", "decir"),
        ("págale a Juan", "decir"),
    ],
    "listas": [
        ("agrégale leche a la lista", "secretaria.lista_agregar:leche"),
        ("agrega leche a la lista", "secretaria.lista_agregar:leche"),
        ("añade huevos a la lista del mercado", "secretaria.lista_agregar:huevos"),
        ("pon arroz en la lista de compras", "secretaria.lista_agregar:arroz"),
        ("apunta pan en la lista", "secretaria.lista_agregar:pan"),
        ("agregale lece a la lista", "secretaria.lista_agregar"),
        ("agrega leche y huevos a la lista", "secretaria.lista_agregar:huevos"),
        ("agrega a la lista leche y huevos", "secretaria.lista_agregar:huevos"),
        ("agrega a la lista del mercado papas", "secretaria.lista_agregar:papas"),
        ("anota en la lista del mercado papas", "secretaria.lista_agregar:papas"),
        ("agréguele leche a la lista", "secretaria.lista_agregar:leche"),
        ("qué hay en la lista", "secretaria.lista_ver"),
        ("muéstrame la lista del mercado", "secretaria.lista_ver"),
        ("léeme la lista", "secretaria.lista_ver"),
        ("déjame ver la lista", "secretaria.lista_ver"),
        ("mis listas", "secretaria.lista_ver"),
        ("quita la leche de la lista", "secretaria.lista_quitar:leche"),
        ("borra la leche de la lista del mercado", "secretaria.lista_quitar:leche"),
        ("borra la lista del mercado", "secretaria.lista_quitar"),
        ("tacha el pan de la lista", "secretaria.lista_quitar:pan"),
        ("saca el arroz de la lista de compras", "secretaria.lista_quitar:arroz"),
    ],
    "agenda": [
        ("recuérdame mañana a las 8 llamar a mi mamá", "sistema.recordatorio:llamar a mi mamá"),
        ("recuerdame mañana a las 8 llamar a mi mama", "sistema.recordatorio"),
        ("Recuérdame mañana a las 8 llamar a mi mamá.", "sistema.recordatorio"),
        ("recuérdame en 10 minutos sacar la ropa", "sistema.recordatorio"),
        ("recuérdame a las 3 tomarme la pastilla", "sistema.recordatorio"),
        ("recuérdame a las 3 de la tarde tomarme la pastilla", "sistema.recordatorio"),
        ("acuérdame el viernes a las 9 pagar el arriendo", "sistema.recordatorio"),
        ("recuérdeme mañana a las 7 sacar la basura", "sistema.recordatorio"),
        ("recuerda me mañana a las 7 sacar la basura", "sistema.recordatorio"),
        ("avísame en 5 minutos", "sistema.temporizador"),
        ("pon una alarma a las 6", "sistema.recordatorio"),
        ("ponme una alarma para mañana a las 5", "sistema.recordatorio"),
        ("pon una alarma a las 6 de la mañana", "sistema.recordatorio"),
        ("despiértame a las 6", "sistema.recordatorio"),
        ("despiértame mañana a las 5 y media", "sistema.recordatorio"),
        ("pon un temporizador de 10 minutos", "sistema.temporizador"),
        ("ponme un temporizador de cinco minutos", "sistema.temporizador"),
        ("temporizador de 3 minutos", "sistema.temporizador"),
        ("pon una alarma en 20 minutos", "sistema.temporizador"),
        ("qué tengo hoy", "sistema.resumen"),   # JC 25/11: el resumen del día, al momento (agenda, correo, listas…)
        ("qué tengo mañana", "secretaria.agenda"),
        ("qué tengo en la agenda", "secretaria.agenda"),
        ("mi agenda", "secretaria.agenda"),
        ("agéndame una cita con el médico el viernes a las 10", "secretaria.cita"),
        ("tengo cita con el odontólogo mañana a las 3", "secretaria.cita"),
        ("tengo reunión el lunes a las 9", "secretaria.cita"),
        ("qué recordatorios tengo", "sistema.recordatorios"),
        ("mis recordatorios", "sistema.recordatorios"),
        ("tengo que pagar el arriendo antes del 5", "secretaria.pendiente"),
        ("qué tengo pendiente", "secretaria.pendientes"),
        ("recuérdame comprar leche", None),
        ("mi mamá cumple años mañana", None),
        ("cómo saco una cita en el sisbén", None),
        ("recuérdame quién eres", None),
    ],
    "correo": [
        ("tengo correos nuevos", "comunicar.leer"),
        ("revisa mi correo", "comunicar.leer"),
        ("léeme los correos", "comunicar.leer"),
        ("mira el correo", "comunicar.leer"),
        ("hay correos", "comunicar.leer"),
        ("me llegó algún correo", "comunicar.leer"),
        ("me llegaron correos", "comunicar.leer"),
        ("revisa mi corro", "comunicar.leer"),
        ("revisa el coreo", "comunicar.leer"),
        ("conecta mi correo", "conectar_correo"),
        ("configura mi gmail", "conectar_correo"),
        ("envíale un correo a Ana diciendo que llego tarde", None),
        ("escríbele a mi jefe que no voy", None),
        ("ayúdame a escribir una carta para mi jefe", None),
    ],
    "pantalla": [
        ("toma una captura de pantalla", "sistema.captura"),
        ("haz un pantallazo", "sistema.captura"),
        ("sácame un pantallazo", "sistema.captura"),
        ("pantallaso", "sistema.captura"),
        ("captura de pantalla", "sistema.captura"),
        ("hazme una captura", "sistema.captura"),
        ("tómale una foto a la pantalla", "sistema.captura"),
        ("bloquea la pantalla", "sistema.bloquear"),
        ("bloquea el computador", "sistema.bloquear"),
        ("quita el zoom", "sistema.quitar_zoom"),
        ("la letra está muy pequeña", "tamano"),   # JC 22/11: el tamaño de todo (tamano.py)
        ("haz un resumen de este documento", None),
    ],
    "apagar": [
        ("apaga el computador", "sistema.apagar"),
        ("apágame el computador", "sistema.apagar"),
        ("apague el computador", "sistema.apagar"),
        ("apaga el pc", "sistema.apagar"),
        ("apaga el compu", "sistema.apagar"),
        ("apaga el portátil", "sistema.apagar"),
        ("apaga el conputador", "sistema.apagar"),
        ("apágate", "sistema.apagar"),
        ("quiero apagar el computador", "sistema.apagar"),
        ("reinicia el computador", "sistema.reiniciar"),
        ("reinicia el compu", "sistema.reiniciar"),
        ("reinicia el equipo", "sistema.reiniciar"),
        ("reinicie el computador", "sistema.reiniciar"),
        ("suspende el computador", "sistema.suspender"),
        ("pon el computador a dormir", "sistema.suspender"),
        ("apaga la luz", None),
        ("apaga el televisor", None),
        ("apaga la pantalla", None),
        ("por qué se apaga solo el computador", None),
    ],
    "sistema": [
        ("configura", "configurar"),
        ("configuración", "configurar"),
        ("cuánta batería me queda", "sistema.estado"),
        ("cuánta batería tengo", "sistema.estado"),
        ("cuanta bateria hay", "sistema.estado"),
        ("cuánto espacio tengo", "sistema.estado"),
        ("cuánta memoria tengo", "sistema.estado"),
        ("qué computador tengo", "sistema.estado"),
        ("revisa el micrófono", "probar_micro"),
        ("me escuchas", "probar_micro"),
        ("instala vlc", "paquetes.instalar"),
        ("desinstala vlc", "paquetes.quitar"),
        ("busca un programa para editar fotos", "paquetes.buscar"),
        ("qué hora es", "decir"),
        ("que horas son", "decir"),
        ("qué día es hoy", "decir"),
        ("cuánto es 15 por 12", "decir"),
        ("hola", "decir"),
        ("buenos días", "decir"),
        ("gracias", "decir"),
        ("muchas gracias", "decir"),
        ("qué puedes hacer", "decir"),
        ("borra todo para siempre", "decir"),
        ("para", "parar"),
        ("cállate", "parar"),
        ("detente", "parar"),
        ("basta", "parar"),
        ("deshaz eso", "deshacer"),
    ],
    "charla": [
        ("quiero hacer una pizza vegana", None),
        ("cuéntame un chiste", None),
        ("dime un chiste", None),
        ("cómo se hace un sancocho", None),
        ("qué es la inteligencia artificial", None),
        ("cuál es la capital de Francia", None),
        ("qué opinas del Junior", None),
        ("me siento triste", None),
        ("quiero aprender inglés", None),
        ("recomiéndame una película", None),
        ("quítame el estrés", None),
        ("qué es youtube", None),
        ("cuántos suscriptores tiene youtube", None),
        ("escríbeme un poema", None),
        ("tierra de promisión", None),
        ("la tierra es redonda", None),
        # JC 19/11: el clima se responde directo (clima.py), sin IA ni «¿lo hago?»
        ("qué tal el clima", "web.clima"),
        ("va a llover hoy", "web.clima"),
        ("traduce hola al inglés", None),
        ("tengo hambre", None),
        ("estoy aburrido", None),
        ("ponte serio", None),
        ("abre el ojo", None),
        ("pon un mensaje en el grupo", None),
        ("busca una receta de arepas", None),
        ("cómo bajo de peso", None),
        ("sube el archivo a drive", None),
        ("cuánto es la vida", None),
        ("qué es una calculadora", None),
        ("para qué sirve el volumen", None),
        ("mi computador está muy lento", "sistema.estado"),   # JC 02/12: mira por qué (mirar_equipo), con datos
        ("por qué youtube no carga", None),
        ("cómo cierro una pestaña", None),
        ("cómo abro un archivo pdf", None),
        ("quiero ver la final del mundial", None),
        ("hablame de salsa", None),
        ("qué es el reguetón", None),
        ("dime qué es un vallenato", None),
        ("la música de antes era mejor", None),
        ("mi hijo no quiere hacer las tareas", None),
        ("el volumen de ventas bajó", None),
        ("baja los precios", None),
        ("sube los precios un 10 por ciento", None),
        ("quiero escuchar consejos", None),
    ],
    "varias": [
        ("abre la calculadora y luego cierra YouTube", "varios:apps.abrir+apps.cerrar"),
        ("abre youtube y pon salsa", "varios:medios.reproducir"),
        ("abre youtube y ponme algo de salsa", "varios:medios.reproducir"),
        ("sube el volumen y abre youtube", "varios:sistema.volumen+web.abrir"),
        ("cierra youtube y abre la calculadora", "varios:apps.cerrar+apps.abrir"),
        ("apaga el wifi y baja el brillo", "varios:red.apagar+sistema.brillo"),
        ("abre la calculadora, sube el volumen y pon el brillo al 50",
         "varios:apps.abrir+sistema.volumen+sistema.brillo"),
        ("tierra youtube y habré la calculadora", "varios:apps.cerrar+apps.abrir"),
        ("cierra la calculadora y apaga el computador", "varios:apps.cerrar+sistema.apagar"),
        ("agrega leche a la lista y abre youtube", "varios:secretaria.lista_agregar+web.abrir"),
        ("abre descargas y sube el volumen", "varios:archivos.abrir+sistema.volumen"),
        ("cierra el navegador y luego apaga el wifi", "varios:apps.cerrar+red.apagar"),
        ("abre la calculadora y cuéntame un chiste", None),
        ("abre youtube y dime qué opinas", None),
    ],
    # Una segunda tanda escrita después de los arreglos, sin mirar los patrones: casi-órdenes y charla parecida
    "aparte": [
        ("ponme a sonar algo de champeta", "medios.reproducir"), ("pon la radio", None), ("pon el partido", None),
        ("pon una película", None), ("pon salsa de tomate en la lista", "secretaria.lista_agregar"),
        ("quiero escuchar música", "medios.reproducir"), ("quiero oír la radio", "medios.reproducir"),
        ("quiero escuchar lo que dijiste", None), ("quiero ver mis gastos", "secretaria.cuentas"),
        ("quiero ver la lista", "secretaria.lista_ver"), ("quiero ver videos de cocina", "medios.reproducir"),
        ("súbele que está buena", None), ("bájale dos rayitas", None), ("sube eso", None),
        ("más alto que la torre", None), ("más fuerte que yo", None), ("ponlo más duro", "sistema.volumen"),
        ("la pantalla está muy oscura en las fotos", None), ("baja la música un poquito", "sistema.volumen"),
        ("baja la musica y abre youtube", "varios:sistema.volumen+web.abrir"),
        ("abre el face y el insta", None), ("abre la app de bancolombia", None),
        ("cierra eso", None), ("cierra lo que abriste", None), ("quita la pausa", "medios.seguir"),
        ("pasa", None), ("pasa la página", None), ("pasa el video", "medios.siguiente"), ("cambia de canal", None),
        ("apaga eso", None), ("apaga la música de youtube", None), ("para la música por favor", "medios.pausar"),
        ("apágate ya", None), ("apaga el internet", "red.apagar"), ("prende el internet", "red.encender"),
        ("conéctate a internet", None), ("hay señal", "red.estado"), ("funciona el internet", "red.estado"),
        ("por qué no hay internet", None), ("tengo conexión", "red.estado"),
        ("recuérdame el lunes a las 10 la cita del médico", "sistema.recordatorio"),
        ("recuérdame pagar el agua", None), ("tengo que pagar el agua el 20", "secretaria.pendiente"),
        ("pon una alarma", None), ("pon una alarma a las 6 para ir al médico", None), ("pon la alarma a las 5:30", "sistema.recordatorio"),
        ("despiértame temprano", None), ("despiértame a las 5 de la mañana", "sistema.recordatorio"),
        ("despiértame en 20 minutos", None),
        ("añade pan", None), ("agrega pan a la lista y apaga el wifi", "varios:secretaria.lista_agregar+red.apagar"),
        ("agrega a la lista de mercado arroz, papa y yuca", "secretaria.lista_agregar"),
        ("quita el arroz de mi lista", "secretaria.lista_quitar"),
        ("gasté 20 mil en pan y apaga el wifi", "varios:secretaria.gasto+red.apagar"),
        ("cuánto he gastado en la casa", None),
        ("qué hay en la nevera", None), ("qué hay en internet sobre gatos", None), ("qué tengo en el bolsillo", None),
        ("dónde están mis llaves", None), ("dónde están mis documentos", "archivos.abrir"),
        ("me puedes ayudar con una tarea", None), ("puedes poner atención", None), ("puedes subir la foto", None),
        ("quiero poner una queja", None), ("necesito abrir una cuenta", "decir"), ("quiero cerrar la puerta", None),
        ("me pones salsa", "medios.reproducir"), ("me abres el guasap", "web.abrir"),
        ("abre el chat de mi mamá", None), ("insta a tu hijo a estudiar", None), ("face to face", None),
        ("compu", None), ("la compu está lenta", None), ("qué es el bluetooth", None),
        ("cuéntame del tiempo de antes", None), ("pon un temporizador", None), ("temporizador", None),
        ("silencia", None), ("silencia a Juan en el grupo", None), ("mutea el computador", "sistema.volumen"),
        ("tómale foto a la factura", None), ("sácale una foto a la pantalla", "sistema.captura"),
        ("bájale dos", None), ("subele al brillo un poco", "sistema.brillo"),
        ("la pantalla brilla mucho", "sistema.brillo"), ("volumen al 100", "sistema.volumen"),
        ("brillo a la mitad", "sistema.brillo"), ("pon todo al máximo", None),
        ("habré una sola vez", None), ("ábrete sésamo", None), ("cierra sesión en facebook", None),
        ("cierra el wasap", "apps.cerrar"), ("cierra el face", "apps.cerrar"),
        ("pasa la plata", None), ("transfiere 50 mil a mi hermano", "decir"),
        ("anota que pagué 50 mil de internet", "secretaria.gasto"),
        ("tengo cita el martes a las 4", "secretaria.cita"), ("hay reunión mañana a las 8", "secretaria.cita"),
        ("muéstreme mis documentos", "archivos.abrir"), ("enséñeme las descargas", "archivos.abrir"),
        ("apaga el bluetooth y el wifi", None), ("pon algo de música", "medios.reproducir"),
    ],
}


def resultado(frase):
    """Lo que sale del camino rápido, en el mismo formato que lo esperado (con los argumentos para «:texto»)."""
    secretaria.ESPERA = None
    r = rapido.buscar(frase, AHORA)
    if r is None:
        v = rapido.varios(frase, AHORA)
        secretaria.ESPERA = None
        if v:
            return "varios:" + "+".join(f"{h[1]}.{h[2]}" for h in v), " ".join(str(h[3]) for h in v)
        return None, ""
    secretaria.ESPERA = None
    if r[0] == "hacer":
        return f"{r[1]}.{r[2]}", str(r[3])
    return r[0], ""


def _quitar_tildes(t):
    return t.lower().translate(str.maketrans("áéíóúü", "aeiouu"))


def cumple(esperado, sale, args):
    if esperado is None or sale is None:
        return esperado == sale
    base, _, dentro = esperado.partition(":") if not esperado.startswith("varios:") else (esperado, "", "")
    return sale == base and (not dentro or _quitar_tildes(dentro) in _quitar_tildes(args))


def clase(esperado, sale, args):
    if cumple(esperado, sale, args):
        return "bien"
    if sale is None:
        return "a la IA (debería ser rápida)"
    if esperado is None:
        return "rápida de más (debería ir a la IA)"
    return "acción equivocada"


def _con_equipo():
    return mock.patch.object(frenos, "programa_instalado", lambda n: n if str(n) in EQUIPO else None)


class FrasesReales(unittest.TestCase):
    def setUp(self):
        parche = _con_equipo()
        parche.start()
        self.addCleanup(parche.stop)
        pend = mock.patch.object(secretaria.Libreta, "pendientes", lambda self: [])
        pend.start()
        self.addCleanup(pend.stop)

    def test_frases_reales(self):
        for categoria, casos in CASOS.items():
            for frase, esperado in casos:
                with self.subTest(categoria=categoria, frase=frase):
                    sale, args = resultado(frase)
                    self.assertTrue(cumple(esperado, sale, args), f"«{frase}»: sale {sale} {args}, se esperaba {esperado}")

    def test_cuantas(self):
        self.assertGreaterEqual(sum(len(c) for c in CASOS.values()), 400)


def informe():
    with _con_equipo(), mock.patch.object(secretaria.Libreta, "pendientes", lambda self: []):
        totales, fallos = {}, []
        for categoria, casos in CASOS.items():
            cuenta = totales.setdefault(categoria, {})
            for frase, esperado in casos:
                sale, args = resultado(frase)
                c = clase(esperado, sale, args)
                cuenta[c] = cuenta.get(c, 0) + 1
                if c != "bien":
                    fallos.append((categoria, c, frase, esperado, sale, args))
    clases = ["bien", "acción equivocada", "a la IA (debería ser rápida)", "rápida de más (debería ir a la IA)"]
    print(f"{'categoría':16}" + "".join(f"{c[:22]:>24}" for c in clases))
    for categoria, cuenta in totales.items():
        print(f"{categoria:16}" + "".join(f"{cuenta.get(c, 0):>24}" for c in clases))
    print(f"{'TOTAL':16}" + "".join(f"{sum(t.get(c, 0) for t in totales.values()):>24}" for c in clases))
    if "-v" in sys.argv:
        for f in fallos:
            print(" · ".join(map(str, f)))


if __name__ == "__main__":
    informe()
