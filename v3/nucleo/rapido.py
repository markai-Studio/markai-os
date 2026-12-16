# SPDX-License-Identifier: GPL-3.0-or-later
"""rapido · el camino sin IA: lo cotidiano en milésimas.

Primero las respuestas ya escritas (saludos, «¿qué puedes hacer?», ayuda); después las rutas de v2 (hora, fecha,
cuentas, conversiones, abrir programas, volumen, brillo, wifi, deshacer…), traducidas a las herramientas de v3.
Devuelve:
  ("decir", texto, grabada)                 respuesta hecha, sin tocar nada (con un cuarto «guia»: abre la guía;
                                            con «voz», texto: en pantalla el primero y en voz solo el quinto)
  ("guia", "guia" | "bienvenida" | "consejos_no" | "consejos_si")   la guía y los consejos (bienvenida.py)
  ("hacer", herramienta, accion, args)      pasa por los frenos en el núcleo, como si lo pidiera la IA
  ("parar",) / ("deshacer",)                órdenes para el propio núcleo
  None                                      no es cotidiano: lo piensa la IA
"""
import datetime
import re
import unicodedata
import urllib.parse

import aprende
import bienvenida
import catalogo
import cuenta
import conectar
import dock
import fuentes_oficiales
import fechas
import frases
import frenos
import gasto
import perfil
import repetir
import rutas
import secretaria
import webs

PARAR = re.compile(r"(?:para|parar|paralo|detente|calla|callate|stop|basta|cancela|cancelalo|dejalo|ya esta bien"
                   # JC 01/12 (2912e): «olvídalo», «déjalo así» sueltos: parar y olvidar lo que estaba a medias
                   r"|(?:mejor |no |bueno |ya )?(?:olvidalo|olvidate|dejalo asi|dejalo como esta|dejemoslo asi"
                   r"|dejalo ahi|no importa|ya no))"
                   r"(?: ya)?(?: por ahora)?(?: gracias)?")
# JC 01/12 (2912e): «repite», «otra vez», «¿qué dijiste?»: lo último que dijo, otra vez (sin la IA)
REPITE = re.compile(r"(?:(?:me )?(?:lo )?(?:repite|repitelo|repiteme|repitemelo|repetir|repiteme eso|repite eso|repite por favor"
                    r"|puedes repetir(?:lo|me)?|podrias repetir(?:lo|me)?|me lo repites|me repites"
                    r"|dilo otra vez|dimelo otra vez|dilo de nuevo|que dijiste|que has dicho|que me dijiste|como dijiste"
                    r"|no te (?:oi|escuche|entendi)|no oi)(?: por favor)?(?: otra vez)?)")
# «silencio» suelto: mientras Markai habla es «cállate» (nucleo); si no, silenciar el volumen, como siempre
SILENCIO_SOLO = re.compile(r"(?:(?:markai )?silencio|(?:haz |un |mas )?silencio(?: por favor| ya| markai)?)")
YA_ESCRITAS = [
    (r"(?:hola|hola markai|hey|buenas|que tal|hola que tal|ey)", "hola", None),
    (r"buen(?:os)? dias?", "buenos_dias", None),
    (r"buenas tardes", "buenas_tardes", None),
    (r"buenas noches", "buenas_noches", None),
    (r"(?:muchas )?gracias(?: markai)?|te lo agradezco|genial gracias", "gracias", None),
    (r"(?:que|en que) (?:puedes|sabes) hacer(?: tu)?|que (?:cosas )?(?:puedes|sabes) hacer(?: por mi)?|para que sirves"
     r"|que haces|que me puedes hacer", "que_puedes", None),
    (r"ayuda|ayudame|como funciona(?:s)?|como te uso|como se usa esto|no se que hacer", "ayuda", None),
    (r"quien eres|como te llamas|que eres", "quien_eres", None),
    (r"como estas|que tal estas", "como_estas", None),
]
YA_ESCRITAS = [(re.compile(p), clave, grabada) for p, clave, grabada in YA_ESCRITAS]
# «¿qué puedes hacer?» y «ayúdame» abren también la guía (JC 26/11): la respuesta va como cuarto elemento «guia»
CON_GUIA = {"que_puedes", "ayuda"}
# Lo que no hace nunca (pagos, borrar para siempre, crear cuentas, contraseñas): un «no» claro al momento, sin
# pasar por la IA, que tardaba medio minuto y a veces contestaba otra cosa (prueba como persona nueva, 3/11).
NUNCA = [
    (r"\b(?:pag(?:a|ame|ale|ar|ues|alo|ala|amelo)|abona(?:me|r)?|compra(?:me|r|lo|la)?|transfier(?:e|eme)"
     r"|haz(?:me)? una transferencia|envia(?:me|le)? dinero|manda(?:me|le)? dinero)\b", "nunca_pagar"),
    # JC 19/11: vaciar la papelera sí (con el botón: ver PAPELERA_VACIA); lo demás «para siempre», nunca
    (r"\b(?:borr|elimin|quit|suprim)\w* .*(?:para siempre|definitivamente|permanentemente|sin papelera)",
     "nunca_borrar"),
    # JC 23/11: «hazme una cuenta de cobro» es un documento, no una cuenta (antes salía «crear cuentas no lo hago»)
    (r"\b(?:crea(?:me|r)?|abre(?:me)?|haz(?:me)?) (?:una |otra )?cuenta\b(?! de cobro| por cobrar| de gastos)"
     r"|\bregistra(?:me|rme)\b|\bdame de alta\b", "nunca_cuentas"),
    (r"\b(?:dime|dame|guarda(?:me)?|apunta(?:me)?|recuerda(?:me)?|cambia(?:me)?) (?:la |mi |una )?"
     r"(?:contraseña|clave|pin)\b", "nunca_claves"),
]
NUNCA = [(re.compile(p), clave) for p, clave in NUNCA]
# «Recuérdame comprar leche», «anota que tengo que pagar el arriendo»: hablan de pagar, no piden un pago (frases
# reales 14/11: contestaba «no hago pagos»). Sin hora, el recordatorio lo piensa la IA (y pregunta cuándo).
NO_ES_PAGO = re.compile(r"(?:recuerdame|recuerdeme|recordarme|acuerdame|acuerdeme|avisame|aviseme|anota|anotame|apunta"
                        r"|apuntame|tengo que|hay que|debo|agrega|agregale|anade|pon en la lista|en la lista)\b")
CONTROLADORES = re.compile(r"(?:revisa|reviseme|mira|comprueba|busca|buscame|instala|instalame|pon|actualiza|faltan?)"
                           r" (?:si faltan )?(?:los |mis |unos |algun |algunos )?(?:controladores|drivers)"
                           r"(?: que faltan| del equipo| que me faltan)?")
# «Instala el controlador de NVIDIA», «pon el driver de la gráfica»: la misma revisión de controladores (con su ✅)
CONTROLADOR_DE = re.compile(r"(?:instala|instalame|pon|ponme|busca|buscame|descarga|actualiza|mejora)(?: el| los| un| mejor)?"
                            r" (?:mejor )?(?:controlador|controladores|driver|drivers)(?: mejor)? (?:de|del|de la|para|para la|para el)"
                            r" (?:nvidia|amd|intel|grafica|tarjeta(?: de video| grafica)?|video|wifi|sonido|audio|impresora"
                            r"|touchpad|bluetooth|camara|red)(?: .*)?")
# «Busca un programa para editar fotos»: la lista curada al momento, sin esperar a la IA (06/11)
PROGRAMA = re.compile(r"(?:(?:me )?(?:busca|buscame|recomienda|recomiendame|sugiere|sugiereme|necesito|quiero|dame"
                      r"|conoces|hay|instala|instalame|pon|ponme)|que) (?:un |una |algun |alguna |algunos |el mejor "
                      r"|un buen |buen )?(?:programa|aplicacion|app)s?(?: bueno| buena)? (?:para|de|que sirva para"
                      r"|con el que pueda|con la que pueda|que sirve para|que me sirva para) (.+)")
# «Instala GIMP» / «desinstala Krita»: directo si es un programa de la lista curada (si no, lo piensa la IA)
# JC 04/12 (Asus): «quitar VLC» (en infinitivo, como se dice a veces) no se entendía
INSTALAR = re.compile(r"(?:si )?(?:(instala|instalame|instalar|descarga|descargame|ponme)"
                      r"|(desinstala|desinstalar|quita|quitame|quitar|borra))"
                      r" (?:el |la |un |una )?(?:programa |aplicacion |app )?(.+?)(?: por favor)?")
# JC 02/12 (2912f: «instala Obsidian» fue a la IA, que lo intentó por la terminal con código y contraseña): «instala X»
# con X un nombre de programa que no está en la lista curada va directo a «instalar»; el núcleo lo busca en los
# programas oficiales de Ubuntu y en Flathub (catalogo.resolver: solo lee) y pregunta con UN «sí» diciendo de dónde
# viene. Solo «instala» (no «descarga» ni «ponme»: archivos, música…) y un nombre corto, nunca un tipo de programa
INSTALAR_PROGRAMA = re.compile(r"(?:si )?(?:por favor )?(?:instala|instalame|instalar|quiero instalar|necesito instalar"
                               r"|puedes instalar|puedes instalarme|me puedes instalar|me instalas)"
                               r" (?:el |la )?(?:programa |aplicacion |app )?(?:de )?([a-z0-9][a-z0-9 .+_-]{0,40}?)"
                               r"(?: por favor)?")
# VM 2912g: «desinstala obsidian» iba a la IA (en la VM, 6 min). Directo a quitar (el brazo dice si no está instalado)
DESINSTALAR_PROGRAMA = re.compile(r"(?:por favor )?(?:desinstala|desinstalame|desinstalar|quiero desinstalar|puedes desinstalar"
                                  r"|me desinstalas|quita el programa|quitame el programa|borra el programa)"
                                  r" (?:el |la )?(?:programa |aplicacion |app )?(?:de )?([a-z0-9][a-z0-9 .+_-]{0,40}?)"
                                  r"(?: del (?:equipo|computador|ordenador))?(?: por favor)?")
_NO_ES_PROGRAMA = frozenset(
    "algo alguno alguna algun uno una un unos unas otro otra para que de del con y o mejor bueno buena programa "
    "programas app apps aplicacion aplicaciones actualizacion actualizaciones controlador controladores driver drivers "
    "impresora impresoras escaner juego juegos idioma idiomas tema temas fondo fuente fuentes letra letras voz ia modelo "
    "wifi red internet sonido modo oscuro claro manana hoy luego despues "
    "sistema todo eso esto esa ese este lo la el los las nuevo nueva version ultima complemento complementos plugin "
    "extension extensiones navegador editor reproductor antivirus ofimatica office paquete paquetes cosa cosas mas "
    "markai ubuntu linux windows celular telefono equipo computador".split())


def programa_pedido(nombre):
    """¿«nombre» parece el nombre de UN programa («obsidian», «google earth»), no un tipo ni una frase?"""
    palabras = str(nombre or "").split()
    return 1 <= len(palabras) <= 3 and not (set(palabras) & _NO_ES_PROGRAMA) and not catalogo.buscar(nombre) \
        and any(c.isalpha() for c in nombre) and not any(w.startswith(("actualiz", "instal")) for w in palabras)


# «¿Cuánto disco me queda?» / «¿cuánta memoria tengo libre?»: directo (por la IA tardaba 29 s, 06/11)
ESTADO = re.compile(r".*\b(?:cuanto|cuanta|que tanto|que tanta|hay|queda|quedan|tengo|libre|ocupad[oa]|lleno|llena)\b.*"
                    r"\b(disco|espacio|memoria|ram)\b.*|.*\b(disco|espacio|memoria|ram)\b.*\b(?:libre|queda|quedan|lleno"
                    r"|llena|ocupad[oa]|tengo)\b.*")
# JC 02/12: lo que solo mira el equipo, directo y con datos de verdad (mirar_equipo.py), nunca «no tengo acceso»:
# qué carpetas ocupan más, qué programa gasta más memoria, por qué va lento y los errores de hoy en el registro
_HACER_ALGO = re.compile(r"\b(?:borra|borrame|elimina|eliminame|mueve|copia|comprime|organiza|ordena|limpia|limpiame"
                         r"|vacia|vaciame|cierra|cierrame|mata|quita|quitame|desinstala|arregla|arreglame|repara"
                         r"|soluciona|corrige|instala|abre|abreme|manda|envia|recuerdame|anota|apunta|crea"
                         # revisión 2912g: también con «-me» y guardar/agregar/buscar
                         r"|mandame|enviame|mueveme|copiame|guarda|guardame|agrega|agregame|añade|busca|buscame)\b")
_OCUPAR = (r"(?:ocupa|ocupan|ocupando|gasta|gastan|gastando|pesa|pesan|llena|llenan|llenando|consume|consumen"
           r"|consumiendo|come|comen|comiendo|chupa|chupan|chupando|se (?:esta )?(?:come|comen|comiendo|lleva|llevan)"
           r"|acapara|acaparan|usa|usan|usando|tiene|tienen)")
CARPETAS_GRANDES = re.compile(
    r".*\b(?:carpetas?|que|cuales?|quien|cosas?|archivos)\b.*\b" + _OCUPAR + r"\b.*\b(?:espacio|disco|lugar"
    r"|almacenamiento|gigas?)\b.*"
    r"|.*\b(?:que|cual|cuales|quien)\b.*\bmas (?:espacio|disco|lugar)\b.*\b" + _OCUPAR + r"\b.*"
    r"|.*\bcarpetas?\b.*\b(?:mas grandes?|mas pesadas?|que mas (?:ocupan|pesan|gastan)|(?:ocupan|pesan|gastan) mas|grandes)\b.*\b(?:disco|espacio"
    r"|equipo|computador|pc|portatil|carpeta personal|mi carpeta|ocupan|tengo|hay)?\b.*"
    r"|(?:dime |mira |revisa )?(?:en )?(?:que|donde) se (?:me )?(?:fue|va|esta yendo|ha ido|gasta|esta gastando|"
    r"perdio) (?:el |todo el |mi )?(?:espacio|disco)(?: del disco| del equipo| del computador)?"
    r"|(?:por que|porque) (?:tengo|esta|se lleno|se esta llenando) (?:el |mi )?disco (?:tan )?(?:lleno|llenandose)?")
PROGRAMAS_MEMORIA = re.compile(
    r".*\b(?:que|cual|cuales|quien|dime|mira|revisa|muestrame|ensename)\b.*\b" + _OCUPAR + r"\b(?: (?:tanta|mucha|mas|"
    r"toda|la|mi|de la|de mi))* (?:memoria|ram)\b(?! usb| externa).*"
    r"|.*\b(?:programas?|aplicaciones|apps|procesos?)\b.*\b(?:mas|mucha|tanta)\b.*\b(?:memoria|ram)\b(?! usb).*"
    r"|.*\b(?:memoria|ram)\b.*\b(?:por )?(?:programa|programas|aplicacion|aplicaciones|procesos?)\b.*"
    r"|(?:que|cual|cuales) (?:programas?|aplicaciones|apps|procesos?) (?:gasta|gastan|consume|consumen|usa|usan|"
    r"esta[n]? (?:gastando|consumiendo|usando)) (?:mas|mucho|tanto)(?: ahora| ahorita)?(?: en el equipo)?")
_EQUIPO_LENTO = r"(?:equipo|computador|computadora|compu|pc|portatil|ordenador|sistema|maquina)"
_LENTO = r"(?:lento|lenta|lentisimo|lentisima|despacio|pesado|pesada|trabado|trabada|se traba|se pega|se congela|congelado)"
LENTO = re.compile(
    r"(?:y )?(?:(?:por que|porque|que le pasa que|que pasa que|que tiene que) )?(?:(?:el|mi|este) )?" + _EQUIPO_LENTO
    + r"(?: (?:va|esta|anda|se siente|se puso|corre|funciona))?(?: (?:tan|muy|super|re))? " + _LENTO
    + r"(?: (?:hoy|ahora|ahorita|ultimamente))?"
    r"|(?:y )?(?:por que|porque) (?:va|esta|anda|se siente|se puso|funciona)(?: (?:tan|muy|super))? " + _LENTO
    + r"(?: (?:el|mi|este) " + _EQUIPO_LENTO + r")?(?: (?:hoy|ahora|ahorita|ultimamente))?"
    r"|(?:que|cual|cuales) (?:programas?|aplicaciones|procesos?) (?:esta[n]? )?(?:poniendo|haciendo) (?:lento|lenta) "
    r"(?:el |mi )?" + _EQUIPO_LENTO +
    r"|(?:que|cual|cuales) (?:programas?|aplicaciones|procesos?) (?:gasta|gastan|consume|consumen|usa|usan|esta[n]? "
    r"(?:gastando|consumiendo|usando)) (?:mas |mucho |tanto )?(?:el )?(?:procesador|cpu)(?: ahora)?")
ERRORES_HOY = re.compile(
    r".*\b(?:errores|error|fallos|fallas|problemas|avisos)\b.*\b(?:registros?|logs?|journal|bitacora)\b.*"
    r"|.*\b(?:registros?|logs?|journal|bitacora)\b(?: (?:del|de) (?:sistema|equipo|computador|errores|eventos))?\b.*"
    r"\b(?:errores|error|fallos|fallas|problemas|hoy|que dice|dice algo)\b.*"
    r"|.*\b(?:mira|revisa|muestrame|ensename|dime|lee|leeme)\b (?:el |los |en el |en los )?(?:registros?|logs?|journal)"
    r"(?: (?:del|de) (?:sistema|equipo|computador|errores|eventos))?(?: de hoy)?"
    r"|.*\b(?:hubo|ha habido|hay|habido|tuvo|tiene|salieron|salio)\b.*\b(?:errores|fallos)\b.*\b(?:del|en el|en mi|de mi)"
    r" (?:sistema|equipo|computador|pc|portatil)\b.*"
    r"|.*\b(?:errores|fallos)\b (?:del|en el|de mi|en mi) (?:sistema|equipo|computador|pc|portatil)(?: (?:de )?hoy)?.*")
_NO_ES_DEL_EQUIPO = re.compile(r"\b(?:documento|archivo|texto|carta|correo|ortografia|excel|hoja|codigo|redaccion"
                               r"|tarea|cuenta|cuentas|gastos?|libreta|internet|wifi|red|conexion|pagina|web|youtube"
                               r"|celular|telefono|movil|habla|hables|hablas|voz|impresora|sonido|camara|registrarme"
                               r"|registrar|registro de gastos|registro civil|registrate|usb|memoria usb"
                               # revisión 2912g: «registro de horas / de ventas», «cuánta memoria necesita X»
                               r"|registro de (?!errores|sistema|el sistema)\w+|necesita|necesitan|requiere|pide)\b")


def de_mirar_equipo(t):
    """JC 02/12: «¿qué carpetas ocupan más?», «¿qué programa gasta más memoria?», «¿por qué va lento?», «¿hubo errores
    hoy?» → sistema.estado (mirar_equipo.py). Solo preguntas: «borra la carpeta más grande» o «cierra lo que más gasta»
    son órdenes y las piensa la IA."""
    if _HACER_ALGO.search(t) and not re.match(r"(?:mira|revisa|dime)\b", t):
        return None
    if ERRORES_HOY.fullmatch(t) and not _NO_ES_DEL_EQUIPO.search(t):
        return ("hacer", "sistema", "estado", {"que": "errores"})
    if CARPETAS_GRANDES.fullmatch(t) and not re.search(r"\b(?:usb|memoria|nube|drive|celular|telefono)\b", t):
        return ("hacer", "sistema", "estado", {"que": "carpetas"})
    if PROGRAMAS_MEMORIA.fullmatch(t) and not re.search(r"\b(?:usb|pendrive|externa|llave)\b", t):
        return ("hacer", "sistema", "estado", {"que": "programas"})
    if LENTO.fullmatch(t) and not _NO_ES_DEL_EQUIPO.search(t):
        return ("hacer", "sistema", "estado", {"que": "lento"})
    return None


# «¿Qué tarjeta de video tengo?», «¿qué procesador tiene?», «¿qué equipo tengo?»: receta fija, sin IA (06/11: el
# 2B miró el disco en vez de la gráfica y tardó 72 s)
HARDWARE = [
    (re.compile(r".*\b(?:tarjeta(?: de)? (?:video|grafica)|grafica|gpu|nvidia|tarjeta de video)\b.*"), "grafica"),
    (re.compile(r".*\b(?:procesador|cpu|cuantos nucleos)\b.*"), "procesador"),
    (re.compile(r"(?:que|cual es mi|como es mi|dime mi|cuales son las caracteristicas de mi|caracteristicas del?) "
                r"(?:equipo|computador|computadora|ordenador|pc|portatil)(?: tengo| es este| es)?"
                r"|(?:que|cual) (?:equipo|computador|pc|portatil) (?:tengo|es este)"
                r"|caracteristicas(?: de este| del| de mi)? (?:equipo|computador|pc|portatil)"), "equipo"),
]
PREGUNTA_HW = re.compile(r"\b(?:que|cual|cuales|cuantos|como|dime|tengo|tiene|hay|mira|revisa|sabes|caracteristicas)\b")

# Apagar, reiniciar, bloquear, suspender y el zoom: directo (el Asus contestaba «no lo puedo hacer», 06/11).
_EQUIPO = r"(?: el| este| mi)? (?:equipo|computador|computadora|ordenador|pc|portatil|sistema)"
EQUIPO = [
    (re.compile(r"(?:apaga|apagame|apagar|apague)" + _EQUIPO + r"(?: ya)?|apagate"), "apagar"),
    (re.compile(r"(?:reinicia|reiniciame|reiniciar|reinicie)" + _EQUIPO + r"(?: ya)?|reiniciate"), "reiniciar"),
    (re.compile(r"(?:bloquea|bloqueame|bloquear|bloquee) (?:la pantalla|el equipo|el computador|el pc|la sesion)"),
     "bloquear"),
    (re.compile(r"(?:suspende|suspendeme|suspender|suspenda)" + _EQUIPO + r"|pon(?:lo|el equipo)? a dormir"
                r"|pon el (?:equipo|computador|pc) a dormir"), "suspender"),
    (re.compile(r"(?:quita|quitame|quitar|saca|desactiva|apaga) (?:el |la )?(?:zoom|lupa|ampliacion)(?: de la pantalla)?"
                r"|(?:pon|deja|vuelve) (?:la pantalla )?(?:a |en |al )?(?:tamano normal|su tamano)"
                r"|la pantalla (?:esta|se ve|quedo) (?:muy )?(?:grande|ampliada|con zoom)"), "quitar_zoom"),
]
# Música y vídeo: «pon Cali Pachanguero en YouTube», «quiero escuchar a Shakira», «pausa», «la siguiente» (06/11).
# «pon X» a secas es demasiado amplio («pon el wifi»): hace falta YouTube, canción, música, vídeo o un verbo de oír.
_QUE = r"(?:la cancion |el tema |el video |la musica de |musica de |algo de |canciones de |un video de |a )?(.+?)"
MEDIOS = [
    (re.compile(r"(?:pon|ponme|ponle|abre|busca|buscame|reproduce|reproduceme)(?: en youtube)? " + _QUE
                + r" (?:en|de) youtube(?: por favor)?"), "reproducir"),
    (re.compile(r"(?:pon|ponme|reproduce|reproduceme|abre|busca y pon|buscame y ponme) (?:en youtube )?"
                r"(?:la cancion|el tema|el video|musica de|la musica de|algo de|canciones de|un video de|en youtube)"
                r" (.+?)(?: por favor)?"), "reproducir"),
    (re.compile(r"(?:reproduce|reproduceme|me apetece (?:escuchar|oir)|ponme a sonar) " + _QUE + r"(?: por favor)?"),
     "reproducir"),
    # «quiero escuchar a Karol G» sí; «quiero escuchar tu opinión», «quiero ver a mi novia» no (frases reales 14/11)
    (re.compile(r"quiero (?:escuchar|oir) (?!(?:tu|su|tus|sus|lo|la verdad|que|como|consejos?|opiniones|un consejo"
                r"|historias|noticias|a mi|a ti|a usted|mas|eso|esto|algo)\b)" + _QUE + r"(?: por favor)?"),
     "reproducir"),
    (re.compile(r"quiero ver ((?:un |unos |el |los )?videos? .+)"), "reproducir"),
    # «ponme salsa», «pon unos vallenatos», «póngame una salsita»: un género de música es música (frases reales 14/11)
    (re.compile(r"(?:pon|ponme|ponle|reproduce|dale con|echale|metele) (?:un |una |unos |unas |algo de |un poco de |musica"
                r" de |la |el )?((?:salsa|salsita|vallenato|vallenatico|regueton|reggaeton|merengue|bachata|cumbia|champeta"
                r"|rock|balada|ranchera|bolero|tango|porro|trap|electronica|jazz|despecho|guasca|carrilera|crossover"
                r"|musica (?:llanera|popular|tropical|cristiana|clasica|romantica|para (?:dormir|trabajar|estudiar|relajarme"
                r"|bailar|cocinar)))(?:e?s)?(?: (?:viej[oa]s?|romantic[oa]s?|brav[oa]|clasic[oa]s?|suaves?|de antes"
                r"|de la vieja guardia|para bailar|de los (?:70|80|90|setenta|ochenta|noventa)|buen[oa]s?)"
                r"| (?:de|del) [a-z ]{2,30})?)(?: por favor)?"), "reproducir"),
    # «apaga la música», «quita la música»: parar lo que suena, no cerrar el navegador entero
    (re.compile(r"(?:apaga|apagame|quita|quitame|para|parame|deten|detenme|calla) (?:la musica|la cancion|el video"
                r"|eso que suena|lo que suena)"), "pausar"),
    (re.compile(r"(?:pausa|pausala|pausalo|pon en pausa|pon pausa|deten|para) (?:la musica|la cancion|el video|eso)"
                r"|pausa|pausala|pausalo"), "pausar"),
    (re.compile(r"(?:sigue|continua|reanuda|quita la pausa|dale play|play)(?: con)?(?: la musica| la cancion| el video)?"),
     "seguir"),
    (re.compile(r"(?:pon |pasa a |salta a |pasa |pasame a )?(?:la )?siguiente(?: cancion| tema| video)?"
                r"|(?:pasa|cambia|salta|quita)(?:la|me)?(?: de| esta| la| el)? (?:cancion|tema|video)|pasala|cambiala"
                r"|salta(?: esta)?(?: cancion)?|otra cancion|pon otra(?: cancion)?"), "siguiente"),
    (re.compile(r"(?:pon |vuelve a )?(?:la )?(?:cancion |tema |video )?anterior(?: cancion| tema| video)?"
                r"|vuelve a la anterior"), "anterior"),
]
# «Conecta mi IA de Claude», «quiero usar Groq», «pon mi clave de Gemini»: el campo seguro de la barra (06/11)
CONECTAR_IA = re.compile(r"(?:conecta|conectame|conectar|configura|activa|anade|agrega|pon|ponme|meter|mete|quiero usar"
                         r"|quiero poner|usa|usar)(?: mi| la| una| tu)?(?: propia)? (?:ia|inteligencia artificial|nube"
                         r"|clave|llave|api|cuenta)(?: de la nube)?(?: de| del| con)?(?: pago| gratis| gratuita)?"
                         r"(?: de| del| con)? ?(groq|gemini|google|claude|anthropic|openai|chatgpt|gpt)?(?: por favor)?"
                         r"|(?:conecta|conectame|quiero usar|usa|activa) (groq|gemini|claude|anthropic|openai|chatgpt)"
                         r"(?: por favor)?")
# Lo mismo dicho de cualquier forma corta: «quiero conectar grok», «pon la clave de groq aquí», «groq» (Asus 08/11: con
# una frase que no encajaba, contestaba la IA local inventando «no hay conexión a Groq»)
IA_NOMBRE = re.compile(r"\b(groq|grok|grog|groc|gemini|claude|anthropic|openai|chatgpt)\b")
IA_VERBO = re.compile(r"\b(clave|llave|api|key|cuenta|conect\w*|configur\w*|vincul\w*|enlaz\w*|activ\w*)\b")
IA_NO = re.compile(r"\b(no|borra\w*|quita\w*|elimina\w*|desconect\w*|cuesta|cuanto|funciona|abr\w*|entra\w*|habla\w*)\b")
# «Recuérdame mañana a las 9 llamar a Ana»: el día y la hora los cuenta el programa (fechas.momento), no la IA
RECORDAR = re.compile(r"(?:recuerdame|recordarme|acuerdame|avisame|ponme un recordatorio|pon un recordatorio|crea un"
                      r" recordatorio)(?: para| de| que)? (.+)")
_CUANDO = re.compile(r"\b(?:pasado ma[nñ]ana|ma[nñ]ana|hoy|esta (?:tarde|noche)|el (?:proximo )?(?:lunes|martes|miercoles|"
                     r"jueves|viernes|sabado|domingo)(?: \d{1,2})?(?: que viene)?|el (?:dia )?\d{1,2}(?: de \w+)?"
                     r"|\d{1,2} de (?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre"
                     r"|diciembre)|a las? \d{1,2}(?:[:.h ]\d{2})?(?: y (?:media|cuarto))?(?:\s*(?:am|pm|de la ma[nñ]ana"
                     r"|de la tarde|de la noche|de la madrugada))?|al mediodia|a medianoche|en (?:\d+|\w+) "
                     r"(?:minutos?|horas?)|dentro de (?:\d+|\w+) (?:dias?|semanas?)|por la (?:ma[nñ]ana|tarde|noche))\b")


RECORDAR_ORIGINAL = re.compile(r"^\W*(?:(?:oye\s+)?markai\W+)?(?:recuerda ?me|recuerde ?me|recordarme|acuerda ?me"
                               r"|acuerde ?me|avisame|aviseme|ponme un recordatorio|pon un recordatorio|crea un recordatorio)(?:\s+(?:para|de|que))?\s+(.+?)"
                               r"[\s.!?]*$", re.S)


# «… y abre YouTube», «… y luego apaga el wifi»: otra orden detrás; la secretaria no se la come como parte del texto
# (frases reales 14/11: «agrega leche a la lista y abre youtube» creaba la lista «y abre youtube»)
ORDEN_DESPUES = re.compile(r"\b(?:y|luego|despues)\s+(?:luego\s+|despues\s+)?(?:abre|abreme|cierra|cierrame|pon|ponme"
                           r"|sube|subele|baja|bajale|apaga|apagame|prende|prendeme|enciende|activa|desactiva|quita"
                           r"|quitame|muestrame|busca|buscame|reproduce|silencia|bloquea|reinicia)\b")
# «Pon una alarma a las 6», «despiértame mañana a las 5»: un recordatorio a esa hora (las de «en 20 minutos» son el
# temporizador)
ALARMA = re.compile(r"(?:(?:pon|ponme|programa|programame|crea|activa|activame) (?:una |la |mi )?alarma|despiertame"
                    r"|despierteme|levantame)(?: para)? (?P<cuando>.+)")


def alarma(t, ahora=None):
    m = ALARMA.fullmatch(t)
    if not m or not fechas.hora(m["cuando"]) or re.search(r"\b(?:en|dentro de|de) \S+ (?:minutos?|horas?|segundos?)\b", t):
        return None
    cuando = fechas.momento(m["cuando"], ahora, madrugar=True)   # «despiértame a las 6»: las 6 de la mañana
    if not cuando or _sin_cuando(m["cuando"]).strip():  # «a las 6 para ir al médico»: eso lo piensa la IA
        return None
    que = "Hora de levantarse" if t.startswith(("despiert", "levant")) else "Alarma"
    return ("hacer", "sistema", "recordatorio", {"cuando": cuando.strftime("%Y-%m-%d %H:%M"), "que": que})


def recordatorio(texto, ahora=None):
    """Sobre el texto tal cual (sin tildes solo para buscar, misma longitud): así lo que hay que recordar conserva
    sus tildes y mayúsculas («llamar a Ana», «tengo médico»)."""
    original = unicodedata.normalize("NFC", texto)
    sin = "".join(c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in original).lower()
    m = RECORDAR_ORIGINAL.match(sin)
    if not m:
        return None
    cuando = fechas.momento(m.group(1), ahora)
    quedan = [True] * len(original)
    for c in _CUANDO.finditer(sin, m.start(1), m.end(1)):
        quedan[c.start():c.end()] = [False] * (c.end() - c.start())
    que = "".join(original[i] for i in range(m.start(1), m.end(1)) if quedan[i])
    que = re.sub(r"\s+", " ", que).strip(" ,.:;")
    que = re.sub(r"^(?:que|de|a|para)\s+", "", que, flags=re.I).strip(" ,.:;")
    if not cuando or not que or ORDEN_DESPUES.search(sin):
        return None  # sin hora clara o sin qué (o con otra orden detrás): lo piensa la IA o varios()
    # «en 1 minuto» guarda los segundos (Asus 10/11: al cortarlos sonaba a los pocos segundos, o se daba por pasado)
    formato = "%Y-%m-%d %H:%M:%S" if cuando.second else "%Y-%m-%d %H:%M"
    return ("hacer", "sistema", "recordatorio", {"cuando": cuando.strftime(formato), "que": que[:200]})


# ── la secretaria (07/11; lo que más le sirve a JC según Mia): cuentas, agenda, pendientes, listas y turnos ──
_MONEDA = r"(?:de )?(?:pesos|euros?|eur|dolares|dolar|usd|cop|€|\$)"
_PLATA = (r"(?:(?:us\$|\$|€)\s*)?\d+(?:[.,]\d+)*(?:\s*(?:mil|millones|millon|lucas|palos|k)\b)?"
          rf"(?:\s*{_MONEDA}(?!\w))?")
_YA = r"(?:(?:hoy|ayer|esta manana|esta tarde|anoche) )?"   # «hoy gasté…» (la fecha es la de hoy)
_APUNTA = r"(?:(?:anota(?:me)?|apunta(?:me)?|registra(?:me)?|mete(?:me)?|agrega(?:me)?|pon(?:me)?)(?: que)? )?"
GASTO = re.compile(rf"{_APUNTA}{_YA}(?:gaste|pague|compre|me gaste|se me fueron|se fueron|gasto de|un gasto de"
                   rf"|un gasto por|invertí|inverti) (?P<monto>{_PLATA})(?: (?:de|en|para|del|por|pa) (?P<que>.+))?"
                   # «apunta 20 mil de taxi» (JC 23/11: varias cosas en una frase; antes solo «20 mil de taxi»)
                   rf"|(?:(?:anota|apunta|registra)(?:me)?(?: en mis gastos)? )?{_YA}(?P<monto2>{_PLATA})"
                   rf" (?:de|en|del|para|pa) (?P<que2>.+)"
                   rf"|{_APUNTA}{_YA}(?:pague|compre|gaste en) (?P<que3>.+?),? (?:por |de |en )?(?P<monto3>{_PLATA})")
# «mete esto a gastos», «apúntalo en mis gastos»: sin cifra no hay nada que apuntar (se pregunta, sin «sí»)
GASTO_SIN_CIFRA = re.compile(r"(?:anota|apunta|registra|mete|agrega|pon|suma|carga)(?:me|le|lo|melo|selo)?"
                             r"(?: (?:esto|eso|esa|este|ese|algo|eso ultimo|lo ultimo))? (?:a|en|como|al?) "
                             r"(?:mis |los |las |la |el )?(?:gastos?|cuentas)")
INGRESO = re.compile(rf"{_APUNTA}{_YA}(?:me pagaron|me entraron|me entro|me llegaron|me llego|recibi|cobre|me consignaron"
                     rf"|un ingreso de|ingreso de|ingrese|gane) (?P<monto>{_PLATA})(?:,? (?:(?:de|por|del|en|con|pa"
                     rf"|para) )?(?P<que>.+))?"
                     rf"|{_APUNTA}{_YA}(?:me pagaron|me consignaron|recibi|cobre) (?P<que2>.+?),?"
                     rf" (?:de |por )?(?P<monto2>{_PLATA})")
# JC 01/12 (2912d): «agrega 1.000» (a sus cuentas) se fue a la IA, que preguntó la moneda una y otra vez. Sumar una
# cifra a secas, o «a mi cuenta / al saldo», es plata que entra. Solo con una cifra de dinero clara (ver _parece_plata):
# «agrega 2 tomates a la lista» no lo es
SUMA = re.compile(rf"(?:agrega|agregame|agregale|suma|sumale|sumame|anade|anademe|anadele|mete|meteme|ingresa|ingresame"
                  rf"|deposita|depositame)(?: un ingreso de| como ingreso)? (?P<monto>{_PLATA})(?: (?:de|como) ingresos?)?"
                  rf"(?: (?:a|en|al) (?:mi |la |las |mis |el |los )?(?:cuenta|cuentas|saldo|libreta|ingresos|caja"
                  rf"|plata|ahorros))?(?:,? (?:de|por|del|como|para) (?P<que>(?!(?:la |mi )?lista\b)[^\d]{{1,40}}))?"
                  rf"(?: por favor)?")
# JC 01/12: «de ahora en adelante todo en euros», «usa pesos», «mis cuentas en dólares»: la moneda de la persona,
# guardada en su libreta (secretaria.guardar_moneda) para todo lo que no diga moneda
MONEDA_PREFERIDA = re.compile(r"(?:(?:y |pues |ok |vale )?(?:de ahora en adelante|desde ahora|a partir de ahora|siempre"
                              r"|en adelante)(?: (?:todo|todos|apunta|anota|ponlo|ponlos|lleva|llevame|usa|las cuentas"
                              r"|mis cuentas|todo lo apuntas|lo apuntas|apuntalo|anotalo))*(?: (?:en|con))?"
                              r" (?P<m>pesos(?: colombianos)?|euros?|dolares)(?: (?:de ahora en adelante|siempre))?"
                              r"|(?:todo|todas? (?:las|mis) cuentas|mis cuentas|las cuentas|la libreta) (?:en|con)"
                              r" (?P<m2>pesos(?: colombianos)?|euros?|dolares)(?: (?:de ahora en adelante|siempre))?"
                              r"|(?:usa|usame|pon|ponme|cambia|cambiame|lleva|llevame)(?: la moneda)?(?: a| en)?"
                              r" (?P<m3>pesos(?: colombianos)?|euros?|dolares)(?: (?:para|en) (?:las|mis) cuentas)?"
                              r"(?: de ahora en adelante| siempre)?"
                              r"|(?:mi|la) moneda (?:es|son|sera) (?:el |los )?(?P<m4>pesos?(?: colombianos?)?|euros?"
                              r"|dolar(?:es)?))(?: por favor)?")
APUNTAR_SIN_CIFRA = re.compile(r"(?:anota(?:me)?|apunta(?:me)?|registra(?:me)?|mete(?:me)?|agrega(?:me)?|pon(?:me)?"
                               r"|quiero (?:anotar|meter|registrar|agregar)|debes meter|hay que meter)"
                               r" (?:un |el |otro )?(?P<tipo>ingreso|gasto)(?: nuevo)?")
CUENTAS = re.compile(r"(?:cuanto (?:llevo|he|e|a)(?: gastado| gastando| en gastos| ganado| recibido| ingresado)?"
                     r"(?: este mes| en el mes| hoy)?|cuanto tengo|cuanto (?:me ha|me han) (?:entrado|pagado)(?: este mes)?"
                     r"|cuanto me queda|como van (?:mis |las )?cuentas|(?:dame |muestrame )?(?:mis |las )?cuentas"
                     r"(?: del mes| de este mes)?|en que (?:he )?(?:gaste|gastado)(?: este mes)?(?: la plata| el dinero)?"
                     r"|cuanto gaste(?: este mes| en el mes| hoy)?|como voy (?:de|con la|con el) (?:plata|dinero|presupuesto)"
                     r"|(?:muestrame|ensename|dame|dime|ver|quiero ver|lista de|cuales son|cuales fueron|leeme)?"
                     r" ?(?:mis |los |todos mis |todos los )?(?:gastos|ingresos|movimientos)(?: del mes| de este mes"
                     r"| de hoy| anotados)?)")
# JC 30/11 (Asus, 2912): «¿cuál es mi saldo?» iba a la IA, que contestaba «no tienes ningún saldo» con los gastos y los
# ingresos guardados. El saldo sale de lo anotado, sin IA
SALDO = re.compile(r"(?:y )?(?:(?:cual|como) (?:es|esta|va|anda)|cuanto (?:es|hay)(?: de)?|dime|dame|muestrame|ensename"
                   r"|quiero (?:saber|ver)|ver|que)? ?(?:mi |el |el total de mi |mis )?(?:saldo|balance)"
                   r"(?: (?:que tengo|tengo|actual|total|disponible|de (?:mis |las )?cuentas|del mes|de este mes|hoy|ahora"
                   r"|por favor))*"
                   r"|cuant[oa] (?:plata |dinero )?(?:tengo|me queda|queda)(?: (?:de saldo|en total|disponible|en (?:mis |las )?"
                   r"cuentas|este mes|ahora|hoy))*")
CUENTAS_EN = re.compile(r"(?:cuanto (?:llevo gastado|he gastado|gaste|llevo)|(?:muestrame|dame|dime) (?:mis |los )?gastos)"
                        r" (?:en|de) (?P<cat>(?!este mes|el mes)[\w ]+?)(?: este mes| en el mes)?")
CITA = re.compile(r"(?:agenda(?:me)?|apunta(?: en la agenda)?|ponme|pon|anota|tengo|hay) (?:una )?(?P<tipo>cita|reunion|turno"
                  r" medico|consulta)(?: con| de| en| para)? (?P<resto>.+)|(?:agenda(?:me)?|apunta en la agenda) (?P<resto2>.+)")
# Lupa 30/11: «búscame el documento de ayer», «¿dónde está el último PDF?», «las fotos de la semana pasada»
BUSCA_RECIENTE = re.compile(r"(?:busca|buscame|encuentra|encuentrame|donde esta|donde estan|cual es|cuales son|dame"
                            r"|muestrame|ensename|necesito|quiero ver|pasame|mira)(?:me)?"
                            r"(?P<resto> .+?)(?: por favor)?")   # el artículo se queda: «el último» es uno solo
_TIPO_ARCHIVO = re.compile(r"\b(?:documentos?|cartas?|pdfs?|archivos?|ficheros?|fotos?|imagen(?:es)?|capturas?"
                           r"|hojas? de calculo|excel|presentacion(?:es)?|words?)\b")
_FECHA_ARCHIVO = re.compile(r"\b(?:ayer|anteayer|antier|anoche|hoy|esta manana|esta tarde|semana pasada|esta semana"
                            r"|mes pasado|este mes|hace \w+ (?:dias?|semanas?)|ultim[oa]s?|mas recientes?|mas nuev[oa]s?"
                            r"|recien \w+|(?:el|del) (?:lunes|martes|miercoles|jueves|viernes|sabado|domingo))\b")
# Lupa 30/11: el aviso de una cita, como lo pide («y avísame media hora antes», «, recuérdamelo el día antes»)
AVISO_CITA = re.compile(r"[ ,.;]+(?:y )?(?:avisame|aviseme|recuerdamelo|recuerdame|me avisas|me lo recuerdas|con aviso)"
                        r"(?: con| desde)? (?P<aviso>(?:[\w]+ ){0,4}antes|la vispera|el dia antes)$")
# «cancela la cita del médico», «quita la reunión del lunes», «ya no tengo la cita del 20»
_CITA_TIPO = r"(?P<tipo>cita|citas|reunion|turno(?: medico)?|consulta)"
QUITAR_CITA = re.compile(r"(?:cancela|cancelame|quita|quitame|borra|borrame|elimina|eliminame|anula|anulame|ya no tengo"
                         r"|se cancelo|se me cancelo)(?: la| mi| esa| esta| una)? " + _CITA_TIPO +
                         r"(?: (?:del|de la|de|con el|con la|con|para el|para la|para|que tengo|que tenia|en)? ?"
                         r"(?P<que>.+?))?(?: de (?:la|mi) agenda)?(?: por favor)?")
# «mueve la cita del médico al jueves a las 4», «pasa la reunión a las 5», «cambia la cita del 20 al 22»
MOVER_CITA = re.compile(r"(?:mueve|mueveme|cambia|cambiame|pasa|pasame|aplaza|aplazame|corre|correme|reprograma"
                        r"|reprogramame|adelanta|adelantame|atrasa|atrasame)(?: la| mi| esa| esta)? " + _CITA_TIPO +
                        r"(?: (?:del|de la|de|con el|con la|con|que tengo)? ?(?P<que>.+?))?"
                        r" (?P<cuando>(?:para|al|a|hasta) .+?)(?: por favor)?")
# Lupa 30/11: «pon el tema oscuro» ponía «oscuro» en YouTube. El tema (como Preferencias → Apariencia)
TEMA = re.compile(r"(?:(?:pon|ponme|ponlo|cambia|cambiame|cambialo|activa|activame|usa|quiero|pasa|pasame|pasate|vuelve"
                  r"|cambiate|dame)(?: a| al| en)?(?: el| la)? )?(?:tema|modo|aspecto|apariencia|estilo)(?: de (?:color"
                  r"|colores|pantalla))?(?: (?:a|en|al))? (?P<m>oscur[oa]|negr[oa]|clar[oa]|blanc[oa]|noche|nocturno"
                  r"|de noche|de dia|dia|diurno)(?: por favor)?")
# Lupa 30/11: el temporizador se puede ver, preguntar y quitar
TEMPORIZADORES = re.compile(r"(?:cuanto|cuanto tiempo) (?:le )?(?:falta|faltan|queda|quedan)(?: (?:al|del|para el|en el)"
                            r" (?:temporizador|cronometro)| para que suene(?: el temporizador| la alarma)?)?"
                            r"|(?:que|cuales|cuantos|ver|ver los|dime|dime los|muestrame|muestrame los|mis|tengo|hay)"
                            r"(?: algun| algunos| los| mis)? (?:temporizadores?|cronometros?)(?: tengo| hay| puestos?)?"
                            r"|como va el (?:temporizador|cronometro)")
QUITAR_TEMPORIZADOR = re.compile(r"(?:quita|quitame|cancela|cancelame|borra|borrame|elimina|eliminame|apaga|apagame"
                                 r"|para|detén|deten|anula)(?: el| los| mi| mis| ese| todos los)? (?P<todos>todos )?"
                                 r"(?:temporizador(?:es)?|cronometro(?:s)?)(?: de (?P<que>.+?))?(?: por favor)?")
CITA_SUELTA = re.compile(r"(?:el (?:dia )?\d{1,2}|el (?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)|ma[nñ]ana"
                         r"|pasado ma[nñ]ana|\d{1,2} de \w+) a las? \d{1,2}.*")
AGENDA = re.compile(r"(?:que tengo|que hay|tengo algo|que citas tengo|mi agenda|como esta mi agenda|agenda de|que tengo"
                    r" en la agenda)(?: en (?:la|mi) agenda)?(?: para| de)? ?(?P<cuando>hoy|ma[nñ]ana|pasado ma[nñ]ana|esta"
                    r" semana|la semana|la proxima semana)?")
PENDIENTE = re.compile(r"(?:tengo que|hay que|debo|apunta(?: como)? pendiente:?|anota(?: como)? pendiente:?|pendiente:?)"
                       r" (?P<que>(?!(?:enviar|mandar|escribir)(?:le)? (?:un |el |una )?(?:correo|mensaje|email|mail"
                       r"|whatsapp)\b)(?:pagar|renovar|entregar|presentar|declarar|tramitar|sacar|llevar|enviar|mandar|"
                       r"llamar|comprar|devolver|firmar|hacer|recoger|cancelar)\b.+?)(?: (?:antes del?|para el|hasta el"
                       r"|a mas tardar el) (?P<plazo>.+))?")
HECHO = re.compile(r"(?:ya )?(?:pague|hice|entregue|renove|presente|tramite|saque|lleve|envie|mande|llame|compre"
                   r"|devolvi|firme|recogi|cancele|termine|listo|hecho)(?: lo de)? (?P<que>.+)")
PENDIENTES = re.compile(r"(?:que tengo pendiente|mis pendientes|que pendientes tengo|que me falta(?: por hacer)?"
                        r"|que tengo por hacer|que tengo por pagar|cuales son mis pendientes)")
_AGREGA = (r"(?:agrega|agregale|agregue|agreguele|a[nñ]ade|a[nñ]adele|a[nñ]ada|pon|ponle|ponga|pongale|mete|metele|apunta"
           r"|apuntale|anota|anotale|anote|incluye)")
LISTA_AGREGAR = re.compile(_AGREGA + r" (?P<cosas>.+?) (?:a|en) (?:la|mi) lista(?:(?: de(?:l)?| para(?: la| el)?)?"
                           r" (?P<lista>.+))?"
                           # «agrega a la lista (del mercado) leche y huevos»: el nombre de la lista es una palabra
                           r"|" + _AGREGA + r" (?:a|en) (?:la|mi) lista(?: (?:de(?:l)?|para(?: la| el)?)"
                           r" (?P<lista2>[\wñ]+))?:? (?P<cosas2>.+)")
# Asus 14/11: «déjame ver la lista» iba a la IA, que la daba por inexistente y ofrecía crearla
LISTA_VER = re.compile(r"(?:que hay|que tengo|que tiene|muestrame|ensename|dime|leeme|dejame ver|quiero ver|ver|abre"
                       r"|abreme|lee)(?: en)? (?:la|mi|mis|las) listas?(?:(?: de(?:l)?| para(?: la| el)?)? (?P<lista>.+))?"
                       r"|(?:mi|la) lista(?: de(?:l)?)? (?P<lista2>.+)|(?:mis|las) listas")
LISTA_QUITAR = re.compile(r"(?:quita|quitale|borra|borrale|saca|sacale|elimina|tacha) (?P<cosa>.+?) de (?:la|mi) lista"
                          r"(?:(?: de(?:l)?)? (?P<lista>.+))?"
                          r"|(?:borra|vacia|limpia) la lista(?: de(?:l)?)? (?P<lista2>.+)"
                          # Asus 14/11: «quita las repetidas y dame la lista completa»
                          r"|(?:quita|quitale|borra|saca|elimina|limpia)(?: las| los)? (?P<rep>repetid[ao]s|duplicad[ao]s)"
                          r"(?: de (?:la|mi) lista(?: de(?:l)? (?P<lista3>.+?))?)?"
                          r"(?: y (?:dame|muestrame|ensename|dejame ver|lee|leeme|mostrame) (?:la|mi) lista(?: completa| entera)?)?")
LISTA_RENOMBRAR = re.compile(r"(?:renombra|renombrame|cambia(?:le)? el nombre (?:de|a)|cambiale el nombre a|ponle (?:de )?nombre a)"
                             r" (?:la|mi) lista(?: de(?:l| la| los| las)?| para(?: la| el)?)? (?P<lista>.+?)"
                             r" (?:a|por|como|en) (?P<nuevo>[\wñ ]{1,40}?)(?: por favor)?")
# JC 01/12 (2912e): empezar unas cuentas nuevas (lo de antes queda guardado: secretaria.cuentas_nueva)
_CUENTAS_OBJ = (r"(?:(?:la|mi|esta|esa|las|mis|estas|esas|los|todos los|todas las|todo lo de|lo de|toda la) )?"
                r"(?:lista (?:de )?(?:gastos?|cuentas|ingresos)(?: e ingresos)?|libreta de (?:gastos|cuentas)"
                r"|cuentas|gastos(?: e ingresos)?|ingresos y gastos|finanzas)")
CUENTAS_NUEVA = re.compile(
    r"(?:(?:markai|oye|por favor|bueno|vale|ok)\W+)*(?:"
    rf"(?:olvida|olvidate de|borra|borrame|vacia|vaciame|limpia|limpiame|reinicia|reiniciame|resetea|archiva|cierra)"
    rf" {_CUENTAS_OBJ}"
    rf"|(?:empieza|empezamos|empecemos|empezar|arranca|arrancamos|comienza|comenzamos|vamos a empezar|quiero empezar)"
    rf"(?: de (?:cero|nuevo))? (?:con )?{_CUENTAS_OBJ}(?: (?:de cero|de nuevo|nuevas?|otra vez|desde cero))?"
    r"|(?:(?:crea|creame|crear|hazme|haz|abre|abreme|empieza|quiero|pon|ponme|arma|armame|necesito)(?: me)? )?"
    r"(?:una |unas |otra |otras )?(?:nueva lista de gastos|lista nueva de gastos|lista de gastos nueva"
    r"|nueva lista de cuentas|lista nueva de cuentas|cuentas nuevas|nuevas cuentas|nueva cuenta de gastos"
    r"|cuenta de gastos nueva))")
_RESTO_NUEVA = re.compile(r"(?:[ ,.;:!]+|\by\b|\be\b|de ahora en adelante|desde ahora|a partir de ahora|en adelante"
                          r"|\b(?:crea|creame|haz|hazme|empieza|empiezame|abre|arma|pon|ponme|una|unas|otra|otras|nueva"
                          r"|nuevas|lista|cuenta|cuentas|gastos|de cero|desde cero|de nuevo|todo|todos|las|los|lleva"
                          r"|llevalas|en|con|la moneda|moneda|pesos(?: colombianos)?|euros?|dolares|por favor|gracias"
                          r"|que|sea|sean|vaya|vayan|va|van|quiero|apunta|anota|ahora|esta|vez|otra vez)\b)*")
# «¿cuánto tenía en las cuentas de antes?», «mis cuentas anteriores», «muéstrame las cuentas archivadas»
CUENTAS_ANTES = re.compile(r"(?:(?:muestrame|ensename|dime|dame|ver|quiero ver|como (?:quedaron|iban|estaban)|cuanto"
                           r" (?:habia|tenia|gaste)(?: en)?|que (?:habia|tenia) en)(?: mis| las| los)? )?(?:las |mis |los )?"
                           r"(?:cuentas|gastos)(?: (?:de antes|anteriores|archivadas|viejas|guardadas|que guardaste))")


def cuentas_nueva(sin):
    """«olvida mis gastos», «lista nueva de gastos, todo en euros» → la acción (con la moneda si la dijo); None si no
    es eso o si detrás vienen datos (eso lo reparte varios(): primero las cuentas nuevas, luego cada gasto)."""
    m = CUENTAS_NUEVA.match(sin)
    if not m:
        return None
    resto = sin[m.end():]
    if not _RESTO_NUEVA.fullmatch(resto):
        return None
    return ("hacer", "secretaria", "cuentas_nueva", {"que": secretaria.moneda_dicha(resto) or ""})


def cuentas_nueva_y_datos(texto):
    """«olvida mis gastos y empieza de nuevo en euros: arriendo 1000, luz 80» → [cuentas nuevas, gasto, gasto]."""
    original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", SIN_MARKAI.sub("", str(texto), count=1))).strip(" ¿?¡!")
    sin = "".join(c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in original).lower()   # mismo largo
    m = CUENTAS_NUEVA.match(sin)
    if not m or _RESTO_NUEVA.fullmatch(sin[m.end():]):
        return None
    # la cabeza más larga que sea solo «y empieza de nuevo en euros» y, detrás, los datos («arriendo 1000, luz 80»)
    cortes = {m.end()} | {m.end() + x.start() for x in re.finditer(r"(?<=[\s,.:;])\S", sin[m.end():])}
    for p in sorted(cortes, reverse=True):
        cabeza, datos = sin[m.end():p], original[p:].strip(" :,.;")
        if not datos or not _RESTO_NUEVA.fullmatch(cabeza):
            continue
        gastos = gastos_en(cifras_en_palabras(datos))
        gastos = gastos if gastos and len(gastos) >= len(_sueltos(datos)) else (_sueltos(datos) or gastos)
        if gastos:
            return [("hacer", "secretaria", "cuentas_nueva", {"que": secretaria.moneda_dicha(cabeza) or ""}),
                    *[("hacer", "secretaria", "gasto", {"monto": monto, "que": que}) for monto, que in gastos[:12]]]
    return None


def _sueltos(datos):
    """«arriendo 1000 euros, luz 80 euros» (sin «gasté»): cada trozo «concepto cifra» o «cifra de concepto»."""
    salida = []
    for trozo in re.split(r"\s*(?:[,;]|\.(?:\s|$)|\by\b)\s*", datos):
        trozo = trozo.strip(" .")
        if not trozo:
            continue
        m = re.fullmatch(r"(?i)(?P<q>[a-zñáéíóúü ]{2,40}?) (?:de |por |: )?(?P<m>\d[\d.,]*(?: mil| millones?)?(?: (?:pesos|euros?|dolares))?)"
                         r"|(?P<m2>\d[\d.,]*(?: mil| millones?)?(?: (?:pesos|euros?|dolares))?) (?:de |en |del |para )?"
                         r"(?P<q2>[a-zñáéíóúü ]{2,40})", trozo)
        if not m:
            return []
        salida.append(((m.group("m") or m.group("m2")).strip(), (m.group("q") or m.group("q2")).strip()))
    return salida


TURNO = re.compile(r"(?P<entrar>empece|empiezo|inicio|arranco|arranque|comence)(?: (?:el|mi))? turno|(?P<entrar2>entre|llegue)"
                   r" (?:a trabajar|al trabajo)|(?P<salir>termine|acabe|cierro|cerre|finalice)(?: (?:el|mi))? turno"
                   r"|(?P<salir2>sali|me fui) del trabajo")
HORAS = re.compile(r"cuantas horas (?:llevo|he trabajado|trabaje|tengo)(?: trabajadas)?(?P<cuando> hoy| esta semana"
                   r"| este mes| en la semana| en el mes)?")


# ── el técnico del equipo (07/11): impresora, compartir carpetas, la red y el bluetooth ──
IMPRESORA = re.compile(r"(?:agrega|agregame|anade|instala|instalame|pon|ponme|configura|configurame|conecta|conectame"
                       r"|busca|buscame|reconoce)(?: la| una| mi| esta)? impresora(?: nueva| que (?:conecte|tengo))?"
                       r"(?: (?!nueva\b|que\b|de\b|por\b|para\b|en\b|y\b|e\b|luego\b|despues\b)(?P<nombre>[a-z][\w ]{1,30}))?")
# ── Fase 1 (16/11): escanear, la memoria USB, pantallas y proyector, bluetooth y por dónde suena ──
ESCANEAR = re.compile(r"(?:escanea|escaneame|escanealo|escaneala|escanear|escanee|scanea|digitaliza|digitalizame)"
                      r"(?: esto| eso| este documento| esta hoja| un documento| una hoja| la hoja| el documento"
                      r"| una pagina| la pagina| este papel| un papel)?(?: (?:en|a|como) pdf)?(?: por favor)?")
EXPULSAR = re.compile(r"(?:saca|sacame|expulsa|expulsame|retira|desmonta|extrae|quita|quitame)(?: la| mi)? (?:memoria"
                      r"(?: usb)?|usb|pendrive|llave(?: usb)?|disco externo)(?: con seguridad| de forma segura"
                      r"| sin peligro)?(?: por favor)?|(?:ya )?puedo sacar la (?:memoria|usb)")
_MEMORIA = r"(?:la |mi )?(?:memoria(?: usb)?|usb|pendrive|llave(?: usb)?)"
A_MEMORIA = re.compile(r"(?:copia|copiame|pasa|pasame|guarda|guardame|mete|metele|manda)(?: todas| todos| toda)?"
                       r"(?: las| los| mis| la| el| mi)? (?P<que>fotos|imagenes|documentos|musica|canciones|videos"
                       r"|descargas|escritorio)(?: a| en| para) " + _MEMORIA + r"(?: por favor)?")
_PROYECTOR = r"(?:el |la )?(?:proyector|video ?beam|tele|televisor|otra pantalla|monitor(?: externo)?|pantalla externa)"
PANTALLA = [
    (re.compile(r"(?:duplica|duplicame|clona|espeja|refleja)(?: la| mi)? pantalla(?: (?:en|a|al) " + _PROYECTOR + r")?"
                r"|(?:pon|ponme|conecta|activa|prende|usa)(?: el| la)? (?:proyector|video ?beam)"
                r"|(?:pon|muestra|ponme|mostrar)(?: lo mismo| la pantalla| mi pantalla)? en " + _PROYECTOR +
                r"|(?:que se vea|quiero ver|quiero que se vea)(?: lo mismo| la pantalla| mi pantalla)? en " + _PROYECTOR +
                r"|(?:la )?misma pantalla en " + _PROYECTOR), "duplicar"),
    (re.compile(r"(?:extiende|extiendeme|extender|amplia|ampliame)(?: la| mi)? pantalla(?: (?:al|a la|en el|en la|hacia"
                r" el|hacia la) (?:proyector|tele|televisor|otra pantalla|monitor(?: externo)?))?"
                r"|usa " + _PROYECTOR + r" como (?:segunda|otra) pantalla"), "extender"),
    (re.compile(r"(?:apaga|apagame|desactiva) la pantalla del (?:portatil|computador|equipo|laptop|pc)"
                r"|(?:solo|solamente) (?:en |por )?" + _PROYECTOR +
                r"|usa solo " + _PROYECTOR), "solo_externa"),
    (re.compile(r"(?:quita|quitame|desconecta|desactiva|deja de usar)(?: el| la)? (?:proyector|video ?beam|tele"
                r"|televisor|otra pantalla|monitor(?: externo)?|pantalla externa)"
                r"|(?:solo|solamente|vuelve a|usa solo) (?:en |a )?la pantalla del (?:portatil|computador|laptop)"), "solo_portatil"),
]
_AUDIO = r"(?:audifonos|auriculares|cascos|diadema|parlante|bafle|altavoz)"
BT_DESCONECTAR = re.compile(r"(?:desconecta|desconectame|desvincula)(?: mis| los| las| el| la| mi)? " + _AUDIO +
                            r"(?: (?P<nombre>[\w ]+?))?(?: del bluetooth)?|(?:desconecta|desvincula)(?: el| la| mi"
                            r"| los)? (?P<nombre2>.+?) del bluetooth")
BT_OLVIDAR = re.compile(r"(?:olvida|olvidate de|elimina|borra)(?: mis| los| las| el| la| mi)? " + _AUDIO +
                        r"(?: (?P<nombre>[\w ]+?))?(?: del bluetooth)?|(?:olvida|olvidate de|elimina|borra)(?: el| la"
                        r"| mi| los)? (?P<nombre2>.+?) del bluetooth")
SONIDO = re.compile(r"(?:que )?(?:suene|sonar|pon(?:me)? (?:el sonido|el audio)|pasa (?:el sonido|el audio)"
                    r"|cambia (?:el sonido|el audio)|saca (?:el sonido|el audio)|manda (?:el sonido|el audio))"
                    r" (?:por|en) (?:los |las |el |la |mis |mi )?(?P<donde>(?!(?:mas|menos|alto|bajo|duro|pasito"
                    r"|youtube|spotify|internet|whatsapp|whatsap|wasap|guasap|wpp|wsp|correo|email|mail|telegram"
                    r"|messenger|facebook|instagram|mensaje|chat)\b)"
                    r"[a-z][a-z ]{1,30})")
IMPRIMIR_PRUEBA = re.compile(r"(?:imprime|saca|sacame|manda)(?: una)? (?:pagina|hoja) de prueba")
COMPARTIR = re.compile(r"comparte(?:me)?(?: la carpeta(?: de)?| mi carpeta(?: de)?| mis)? (?P<carpeta>[\w ]+?)(?: con (?:el|los"
                       r"|la|las|otro|otros) (?:computador|computadora|equipo|pc|portatil)e?s?(?: de al lado)?| en la red"
                       r"| por la red)?")
NO_COMPARTIR = re.compile(r"(?:deja de compartir|ya no compartas|no compartas mas|quita(?: de)? compartir)(?: la carpeta"
                          r"(?: de)?| mis)? (?P<carpeta>[\w ]+)")
RED_LOCAL = re.compile(r"(?:que|cuales|cuantos) (?:otros )?(?:equipos|computadores|computadoras|aparatos|dispositivos"
                       r"|impresoras|pcs) (?:hay|estan|tengo|se ven|veo)(?: conectad[oa]s)? (?:en|a|conectados a) (?:mi|la)"
                       r" (?:red|wifi|casa|oficina)")
BLUETOOTH_ON = re.compile(r"(?:prende|enciende|activa|pon)(?:me)? el bluetooth")
BLUETOOTH = re.compile(r"(?:conecta|conectame|empareja|emparejame|vincula|vinculame|pon|ponme)(?: mis| los| las| el| la"
                       r"| mi| unos| unas)? (?P<que>audifonos|auriculares|cascos|diadema|parlante|bafle|altavoz|teclado"
                       r"|mouse|raton|control)(?: (?:por|con|del?) bluetooth)?|(?:conecta|conectame|empareja|vincula)"
                       r"(?: el| la| mi| los)? (?P<nombre>.+?) (?:por|con) bluetooth")
# «Organiza mis descargas», «ordena el escritorio por tipo» (14/11): con UNA confirmación que enseña el plan
ORGANIZAR = re.compile(r"(?:organiza|organizame|organizar|ordena|ordename|ordenar|arregla|arreglame|acomoda|acomodame"
                       r"|clasifica|clasificame|pon en orden|pon orden en|limpia y ordena)(?: un poco)?(?: toda)?"
                       r"(?: la carpeta de| la carpeta| mi carpeta de| mis| mi| la| el| los| las)? (?P<c>descargas"
                       r"|documentos|escritorio|imagenes|fotos|musica|videos)(?: por tipos?| por clases?"
                       r"| en carpetas)?(?: por favor)?")
CARPETAS = {"descargas": "Descargas", "documentos": "Documentos", "imagenes": "Imágenes", "fotos": "Imágenes",
            "musica": "Música", "videos": "Vídeos", "escritorio": "Escritorio", "publico": "Público",
            "publica": "Público"}


def del_tecnico(t):
    """Lo del técnico que se entiende sin IA (t: el texto ya normalizado, sin tildes)."""
    if IMPRIMIR_PRUEBA.fullmatch(t):
        return ("hacer", "equipo", "impresora", {"que": "prueba"})
    m = IMPRESORA.fullmatch(t)
    if m:
        nombre = (m.group("nombre") or "").strip()
        if re.search(r"\b(?:y|luego|despues)\b", nombre):   # «… la Epson y luego imprime»: dos cosas, la IA
            return None
        return ("hacer", "equipo", "impresora", {"que": "agregar", **({"nombre": nombre} if nombre else {})})
    if ESCANEAR.fullmatch(t):
        return ("hacer", "equipo", "escanear", {})
    if EXPULSAR.fullmatch(t):
        return ("hacer", "equipo", "expulsar", {})
    m = A_MEMORIA.fullmatch(t)
    if m:
        return ("hacer", "archivos", "copiar", {"origen": CARPETAS.get(m.group("que"), {"canciones": "Música"}.get(
            m.group("que"), "Imágenes")), "destino": "la memoria"})
    for patron, que in PANTALLA:
        if patron.fullmatch(t):
            return ("hacer", "equipo", "pantalla", {"que": que})
    for patron, que in ((BT_DESCONECTAR, "desconectar"), (BT_OLVIDAR, "olvidar")):
        m = patron.fullmatch(t)
        if m:
            nombre = (m.group("nombre") or m.group("nombre2") or "").strip()
            return ("hacer", "equipo", "bluetooth", {"que": que, **({"nombre": nombre} if nombre else {})})
    m = SONIDO.fullmatch(t)
    if m:
        return ("hacer", "equipo", "sonido", {"nombre": m.group("donde").strip()})
    for patron, que in ((NO_COMPARTIR, "dejar"), (COMPARTIR, "")):
        m = patron.fullmatch(t)
        if m:
            c = m.group("carpeta").strip()
            # Una carpeta de las de siempre, o dicha como carpeta / «con el computador»; «comparte este archivo con
            # Ana» no es compartir en la red (revisión 08/11)
            if not que and c.split()[-1] not in CARPETAS and not re.search(r"carpeta|computador|equipo|pc|portatil|red\b", t):
                return None
            carpeta = CARPETAS.get(c.split()[-1], "~/" + c.capitalize()) if c else "Público"
            return ("hacer", "equipo", "compartir", {"carpeta": carpeta, **({"que": que} if que else {})})
    m = ORGANIZAR.fullmatch(t)
    if m:
        return ("hacer", "archivos", "organizar", {"carpeta": CARPETAS[m.group("c")]})
    if RED_LOCAL.fullmatch(t):
        return ("hacer", "equipo", "red_local", {})
    if BLUETOOTH_ON.fullmatch(t):
        return ("hacer", "equipo", "bluetooth", {"que": "encender"})
    m = BLUETOOTH.fullmatch(t)
    if m:
        return ("hacer", "equipo", "bluetooth", {"nombre": m.group("nombre") or ""} if m.group("nombre") else {})
    return None


def _sin_cuando(texto):
    """Quita del texto las partes de fecha y hora («el 20 a las 10 médico» → «médico»)."""
    que = re.sub(r"\s+", " ", _CUANDO.sub(" ", texto)).strip(" ,.:;")
    return re.sub(r"^(?:con|de|en|para|al|a la|el|la)\s+", "", que).strip(" ,.:;")


def _parece_plata(monto):
    """Una cifra que es dinero sin dudas: con «mil», moneda, puntos de miles o de 1000 en adelante."""
    if not monto:
        return False
    if re.search(r"mil|millon|lucas|palos|\$|€|\.\d{3}|euro|dolar|peso|usd", monto) or secretaria.plata(monto) is not None:
        return True
    # VM 2912e (01/12): con sus cuentas en euros o dólares («todo en euros»), «agrega 500» son 500 € (en pesos sigue
    # siendo dudoso: ¿500 o 500 mil?)
    guardada = secretaria.moneda_guardada()
    return guardada in ("EUR", "USD") and secretaria.dinero(monto, guardada) is not None


# JC 22/11 (Asus, 11:03): dictó sus gastos de una vez («gasté 20 mil en el almuerzo, 15 mil en gasolina…», 169 letras)
# y fue a la IA del equipo, que contestó sin apuntar nada; tuvo que dictarlos otra vez. Las frases de gastos se
# entienden aquí, sin IA: una o varias cifras de dinero claras (con «mil», moneda, $ o puntos de miles) y lo de cada una.
_GASTA = re.compile(r"\b(?:gaste|gastamos|gastado|gasto|gastos|pague|pagamos|compre|compramos|se me fueron|inverti)\b")
_NO_ES_GASTO = re.compile(r"\b(?:cuanto|cuantos|cuales|me pagaron|me pago|recibi|cobre|gane|ingresos?|me entr\w+"
                          r"|me consignaron|tengo que|debo|voy a|vamos a|hay que|pagar|comprar|gastar|borra\w*|quita\w*"
                          r"|elimina\w*|cambia\w*|corrige|corregir)\b")
_CIFRA = re.compile(rf"(?<![\w.,$€]){_PLATA}")
_CORTE = re.compile(r"\s*(?:[,;]|\.(?:\s|$)|\s(?:y|e|luego|tambien|ademas)\s)\s*")
_ANTES = re.compile(r"^\s*(?:(?:y|e|tambien|ademas|luego|despues|hoy|ayer|anoche|esta manana|esta tarde|que|un|una|el gasto"
                    r"|gasto|gastos|mis gastos|(?:a|en) mis gastos|anota(?:me)?|apunta(?:me)?|registra(?:me)?|agrega(?:me)?"
                    r"|pon(?:me)?|mete(?:me)?|gaste|me gaste|pague|compre|se me fueron|se fueron|tuve|de|en|por|pa|para"
                    r"|estos|son|fueron|otro|otra)\b[\s:]*)+")
_DESPUES = re.compile(r"^\s*(?:pesos\s+)?(?:de|en|para|del|por|pa|con)\s+(?P<q>.+)")
_COLA = re.compile(r"\s*(?:\b(?:anotalo|anotalos|apuntalo|apuntalos|registralo|registralos|guardalo|guardalos|en mis gastos"
                   r"|a mis gastos|por favor|porfa|gracias|markai|hoy|ayer)\b.*|[:\s]+)$")


def gastos_en(texto):
    """«Gasté 20 mil en el almuerzo, 15 mil en gasolina y pagué la luz, 80 mil» → [(«20 mil», «el almuerzo»), …] con
    las tildes del original; None si no es una frase de gastos con cifras claras (o es una pregunta u otra orden)."""
    original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(texto))).strip(" ¿¡!.")
    sin = "".join(c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in original).lower()
    if len(sin) > 600 or "?" in sin or not _GASTA.search(sin) or _NO_ES_GASTO.search(sin) or ORDEN_DESPUES.search(sin):
        return None
    inicio = 0
    m = re.match(r"(?:oye\s+)?markai\b[\s,.:]*", sin)
    if m:
        inicio = m.end()
    dos = sin.find(":", inicio)
    if dos != -1 and _GASTA.search(sin[inicio:dos]) and not _CIFRA.search(sin[inicio:dos]):
        inicio = dos + 1   # «anota estos gastos: …»
    cifras = [c for c in _CIFRA.finditer(sin, inicio) if _parece_plata(c.group(0).strip())]
    if not cifras:
        return None
    # Revisión 23/11: «…, 15 mil en taxi y 3 en tinto» apuntaba dos y el «3» se perdía sin decirlo. Si queda un número
    # fuera de las cifras entendidas, la frase va entera a la IA (nunca la mitad)
    if any(not any(c.start() <= n.start() < c.end() for c in cifras) for n in re.compile(r"\d+").finditer(sin, inicio)
           if not re.match(r"\s*(?:a|am|pm|de la|hora|minuto|dia|de (?:enero|febrero|marzo|abril|mayo|junio|julio|"
                           r"agosto|septiembre|octubre|noviembre|diciembre))\b", sin[n.end():])):
        return None
    salida = []
    for i, c in enumerate(cifras):
        fin = cifras[i + 1].start() if i + 1 < len(cifras) else len(sin)
        tramo = _CORTE.split(sin[c.end():fin], maxsplit=1)[0]
        d = _DESPUES.match(tramo)
        if d:
            a, b = c.end() + d.start("q"), c.end() + d.end("q")
        else:   # «la luz, 80 mil»: lo que va justo antes de la cifra
            desde = cifras[i - 1].end() if i else inicio
            trozos = [t for t in re.finditer(r"[^,;.]+?(?=\s(?:y|e)\s|[,;.]|$)", sin[desde:c.start()].rstrip())
                      if t.group(0).strip(" ye")]
            if not trozos:
                a = b = c.start()
            else:
                t = trozos[-1]
                a, b = desde + t.start(), desde + t.end()
        tramo = sin[a:b]
        quitar = _ANTES.match(tramo)
        off = quitar.end() if quitar else 0
        resto = _COLA.sub("", tramo[off:])
        que = original[a + off:a + off + len(resto)].strip(" ,.:;")
        salida.append((original[c.start():c.end()].strip(" ,."), que))
    return salida


def de_secretaria(texto, ahora=None):
    """Lo que entiende la secretaria sin IA, sobre el texto tal cual (para guardar tildes y mayúsculas)."""
    original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", texto)).strip(" ¿?¡!.")
    sin = "".join(c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in original).lower()
    def trozo(m, g):  # lo que capturó el grupo, con las tildes del original
        return original[m.start(g):m.end(g)].strip(" ,.") if m.group(g) else ""
    falta = secretaria.completar(original)  # la respuesta a «¿cuánto fue?»
    if falta:
        return ("hacer", "secretaria", falta[0], {"monto": falta[1], "que": falta[2]})
    if ORDEN_DESPUES.search(sin):
        return None
    r = cuentas_nueva(sin)
    if r:   # JC 01/12 (2912e): «olvida mis gastos y empieza de cero, todo en euros» (sin datos detrás)
        return r
    m = CUENTAS_ANTES.fullmatch(sin)
    if m:
        return ("hacer", "secretaria", "cuentas", {"que": "anteriores"})
    m = MONEDA_PREFERIDA.fullmatch(sin)
    if m:   # JC 01/12: la moneda de sus cuentas, guardada (nunca a la IA, que no lo recordaba)
        return ("moneda", secretaria.moneda_dicha(next(g for g in m.group("m", "m2", "m3", "m4") if g)))
    m = SUMA.fullmatch(sin)
    if m and _parece_plata(m.group("monto")):
        return ("hacer", "secretaria", "ingreso", {"monto": m.group("monto"), "que": trozo(m, "que")})
    m = INGRESO.fullmatch(sin)
    g = ("monto" if m.group("monto") else "monto2") if m else None
    # «recibí 2 mensajes», «me llegó la factura de 80 mil»: no es plata que entra (revisión 10/11)
    if m and _parece_plata(m.group(g)) and not re.search(r"factura|recibo|cuenta de cobro|multa|mensaje|correo|llamada",
                                                         sin):
        return ("hacer", "secretaria", "ingreso", {"monto": m.group(g), "que": trozo(m, "que" if g == "monto" else "que2")})
    m = APUNTAR_SIN_CIFRA.fullmatch(sin)
    if m:
        return ("hacer", "secretaria", m.group("tipo"), {"monto": "", "que": ""})
    varios_gastos = gastos_en(original)
    if varios_gastos and len(varios_gastos) > 1:
        return None   # varios gastos en una frase: los apunta varios(), uno por uno
    if GASTO_SIN_CIFRA.fullmatch(sin):
        # JC 07/12 (beta 0512): «mete esto a gastos» fue a la IA, que entendió «crear un archivo» y pidió un «sí»
        return ("decir", "¿Cuánto y de qué?", None)
    m = GASTO.fullmatch(sin)
    # «20 de gasolina»: sin «mil» solo cuenta si lo de después suena a gasto (y la cifra dudosa se pregunta luego)
    if m and (m.group("monto") or _parece_plata(m.group("monto3") or "") or _parece_plata(m.group("monto2") or "")
              or (m.group("monto2") and secretaria.categoria(m.group("que2") or "") != "Otros")):
        g = "monto" if m.group("monto") else "monto3" if m.group("monto3") else "monto2"
        q = {"monto": "que", "monto2": "que2", "monto3": "que3"}[g]
        # «gasté 50 mil en gasolina, 10 mil en pan…»: varios gastos, que los corte varios()
        if re.search(rf"(?:^|[ ,]){_PLATA} (?:de|en|para|pa) ", m.group(q) or ""):
            return None
        if re.fullmatch(r"(?:un |el |como |de )?ingresos?", m.group(q) or ""):
            # JC 01/12: «apunta 1.000 euros de ingreso» se anotaba como un gasto llamado «ingreso»
            return ("hacer", "secretaria", "ingreso", {"monto": m.group(g), "que": ""})
        return ("hacer", "secretaria", "gasto", {"monto": m.group(g), "que": trozo(m, q)})
    if varios_gastos:   # «Markai, anota 20 mil pesos de almuerzo», «apunta en mis gastos 20 mil del taxi»
        return ("hacer", "secretaria", "gasto", {"monto": varios_gastos[0][0], "que": varios_gastos[0][1]})
    m = CUENTAS_EN.fullmatch(sin)
    if m:  # «en comida» filtra; «en total», «de gastos», «en noviembre» son las cuentas sin más; lo demás, a la IA
        cat = trozo(m, "cat")
        conceptos = " ".join(secretaria._sin_tildes(x.get("concepto", "")) for x in
                             secretaria.Libreta().leer().get("cuentas", []))
        if secretaria.categoria(cat) != "Otros":
            return ("hacer", "secretaria", "cuentas", {"que": cat})
        if re.search(r"gast|total|mes|hoy|semana|ano|" + "|".join(secretaria.MESES), secretaria._sin_tildes(cat)):
            return ("hacer", "secretaria", "cuentas", {})
        if len(cat) > 2 and secretaria._sin_tildes(cat) in conceptos:
            return ("hacer", "secretaria", "cuentas", {"que": cat})
        return None
    if SALDO.fullmatch(sin):
        return ("hacer", "secretaria", "cuentas", {"que": "saldo"})
    if CUENTAS.fullmatch(sin):
        return ("hacer", "secretaria", "cuentas", {})
    # Asus 13/11: «qué gastos tengo» fue a la IA, que miró las notas (no las cuentas) y dijo «no tienes registros»
    if (len(sin.split()) <= 8 and re.search(r"\b(?:gastos|ingresos?|registros?|movimientos)\b", sin)
            and re.match(r"(?:que|cuales|cuanto|cuantos|dame|dime|muestrame|ensename|ver|resumen|mis)\b", sin)
            and not re.search(r"\d|\b(?:anota|apunta|agrega|anade|registra|borra|elimina|quita|gaste|pague|compre|recibi"
                              r"|me pagaron|correo|conectad\w*|clave|que es|como|por que|hago|altos?|muchos?)\b", sin)):
        return ("hacer", "secretaria", "cuentas", {})
    if PENDIENTES.fullmatch(sin):
        return ("hacer", "secretaria", "pendientes", {})
    m = PENDIENTE.fullmatch(sin)
    if m:
        p = m.group("plazo") or ""
        p = "el " + p if re.fullmatch(r"\d{1,2}", p) else p  # «antes del 15»: el «el» se lo comió el «del»
        plazo = fechas.resolver(p, (ahora or datetime.datetime.now()).date()) if p else None
        return ("hacer", "secretaria", "pendiente", {"que": trozo(m, "que"), "plazo": plazo.isoformat() if plazo else ""})
    # lupa 30/11: «…, avísame media hora antes»: el aviso va aparte (la cita sin él; misma longitud en los dos textos)
    aviso = AVISO_CITA.search(sin)
    sin_aviso, original_aviso = (sin[:aviso.start()], original[:aviso.start()]) if aviso else (sin, original)
    m = CITA.fullmatch(sin_aviso) or (CITA_SUELTA.fullmatch(sin_aviso) and re.match(r"(?P<resto>.+)", sin_aviso))
    if m:
        g = "resto" if m.group("resto") else "resto2"
        cuando = fechas.momento(m.group(g), ahora)
        que = _sin_cuando(original_aviso[m.start(g):m.end(g)].strip(" ,.") if m.group(g) else "")
        if not que and g == "resto":  # «tengo reunión el lunes a las 9»: la reunión es el qué
            que = {"reunion": "Reunión", "turno medico": "Turno médico"}.get(m.group("tipo"), m.group("tipo").capitalize())
        if cuando and que and fechas.hora(m.group(g)):
            return ("hacer", "secretaria", "cita", {"cuando": cuando.strftime("%Y-%m-%d %H:%M"), "que": que[:200],
                                                    **({"aviso": aviso.group("aviso")} if aviso else {})})
    m = AGENDA.fullmatch(sin)
    if m and (m.group("cuando") or re.search(r"agenda|citas", sin)):  # «¿qué hay?» a secas no es la agenda
        return ("hacer", "secretaria", "agenda", {"cuando": (m.group("cuando") or "hoy").replace("ñ", "n")})
    m = LISTA_RENOMBRAR.fullmatch(sin)
    if m:
        return ("hacer", "secretaria", "lista_renombrar", {"lista": trozo(m, "lista"), "nombre": trozo(m, "nuevo")})
    m = LISTA_QUITAR.fullmatch(sin)
    if m:
        lista = trozo(m, "lista") or trozo(m, "lista2") or trozo(m, "lista3")
        cosas = "repetidas" if m.group("rep") else trozo(m, "cosa") or "todo"
        return ("hacer", "secretaria", "lista_quitar", {"lista": lista, "cosas": cosas})
    m = LISTA_AGREGAR.fullmatch(sin)
    if m:
        return ("hacer", "secretaria", "lista_agregar", {"lista": trozo(m, "lista") or trozo(m, "lista2"),
                                                         "cosas": trozo(m, "cosas") or trozo(m, "cosas2")})
    m = LISTA_VER.fullmatch(sin)
    if m:
        return ("hacer", "secretaria", "lista_ver", {"lista": trozo(m, "lista") or trozo(m, "lista2")})
    m = TURNO.fullmatch(sin)
    if m:
        return ("hacer", "secretaria", "turno_entrar" if (m.group("entrar") or m.group("entrar2")) else "turno_salir", {})
    m = HORAS.fullmatch(sin)
    if m:
        c = (m.group("cuando") or " esta semana").strip()
        return ("hacer", "secretaria", "horas", {"cuando": "hoy" if c == "hoy" else "mes" if "mes" in c else "semana"})
    m = HECHO.fullmatch(sin)
    if m and secretaria.Libreta().pendientes():
        return ("hacer", "secretaria", "hecho", {"que": trozo(m, "que")})
    return None


# «Dame un resumen cada mañana a las 8» / «quita el resumen de la mañana» (fase 6)
RESUMEN = re.compile(r"(?P<quitar>(?:quita|quitame|desactiva|apaga|cancela|ya no quiero) (?:el )?resumen(?: de la"
                     r" ma[nñ]ana| diario| de cada dia)?)|(?:dame|hazme|quiero|activa|pon|ponme|programa)(?: un| el)?"
                     r" resumen(?: diario| de la ma[nñ]ana)?(?: (?:cada|todas las|todos los) (?:ma[nñ]anas?|dias?))?"
                     r"(?P<clima1> (?:con|y) (?:el )?(?:clima|tiempo)(?: (?:de|en) [a-z ]{2,40}?)?)?"
                     r"(?: (?:cada|todas las|todos los) (?:ma[nñ]anas?|dias?))?"
                     r"(?P<cuando> a las? \d{1,2}(?:[:. ]\d{2})?(?: de la ma[nñ]ana| am)?)?"
                     # «… con el clima» / «… y el clima de Cali» (solo si lo pide: sale el nombre de su ciudad)
                     r"(?P<clima> (?:con|y|incluye|incluyendo) (?:el )?(?:clima|tiempo)(?: (?:de|en) [a-z ]{2,40}?)?)?")

# Programarlo es solo con «cada mañana / todos los días / a las 8 / diario» o «activa / programa / pon» (JC 25/11)
RESUMEN_PROGRAMA = re.compile(r"\b(?:cada|todas las|todos los|diario|diariamente|a las?)\b|^(?:activa|pon|ponme|programa)\b")
# JC 25/11: el resumen al momento, cuando lo pida: «dame el resumen de hoy», «el brief de hoy», «qué tengo hoy»
RESUMEN_YA = re.compile(r"(?:(?:dame|dime|hazme|leeme|lee|quiero|muestrame|ensename|me das|me dices|me haces|puedes darme"
                        r"|podrias darme)(?: el| un| mi)? )?(?:resumen|brief|briefing|resumen rapido)"
                        r"(?: de| del)?(?: hoy| dia| dia de hoy| mi dia| la manana| esta manana)?(?: por favor)?"
                        r"|(?:que|cual|que cosas) (?:tengo|hay)(?: pendiente)?(?: para)? hoy(?: por favor)?"
                        r"|(?:que|cual) es mi (?:agenda|plan) (?:de|para) hoy|como (?:viene|esta|pinta) mi dia"
                        r"|resumeme (?:el|mi) dia(?: de hoy)?")

# El correo (fase 5): conectarlo y leer los nuevos, sin IA
CONECTAR_CORREO = re.compile(r"(?:(?:quiero|necesito|puedes|podrias|me ayudas a|ayudame a|vamos a|hay que) )?"
                             r"(?:conecta|conectame|conecte|conectes|conectar|conectarme|configura|configurar|configure"
                             r"|activa|activar|anade|anadir|agrega|agregar|pon|poner|enlaza|enlazar|vincula|vincular)"
                             r"(?: mi| el| un| a mi)?(?: cuenta de)?"
                             r" (?:correo|email|e-mail|mail|gmail|outlook|hotmail)(?: electronico)?(?: por favor)?"
                             # «mi correo es muy lento» no es una dirección: tiene que tener forma de correo
                             r"|mi (?:correo|email|e-mail|mail)(?: electronico)? es (\S*(?:@|arroba|gmail|hotmail|outlook"
                             r"|yahoo|icloud|live)\S*(?: \S+){0,8}|(?:\S+ ){0,8}\S*(?:@|arroba|punto com|punto co|gmail"
                             r"|hotmail|outlook|yahoo|icloud)\S*(?: \S+){0,4})")
LEER_CORREO = re.compile(r"(?:tengo|hay|me llegaron|llegaron|me llego|llego) (?:algun |algunos |un |otro )?(?:correos?|emails?|mails?|mensajes"
                         r" de correo)(?: nuevos?| sin leer)?(?: hoy)?|(?:lee|leeme|revisa|revisame|mira|mirame|muestrame|ensename|dime|abre"
                         r" y lee) (?:mi |mis |el |los )?(?:correos?|emails?|mails?|mensajes(?: de correo)?|bandeja(?: de entrada)?)"
                         r"(?: nuevos?| sin leer)?(?: por favor)?|que correos (?:tengo|me llegaron|hay)(?: nuevos?)?")
# «Abre YouTube / Gmail / WhatsApp»: son webs, no programas. Solo las conocidas; otra web la piensa la IA.
SITIOS = {"youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com",
          "correo de google": "https://mail.google.com", "whatsapp": "https://web.whatsapp.com",
          "facebook": "https://www.facebook.com", "instagram": "https://www.instagram.com",
          "netflix": "https://www.netflix.com", "google maps": "https://www.google.com/maps",
          "mapas": "https://www.google.com/maps", "wikipedia": "https://es.wikipedia.org",
          "outlook": "https://outlook.live.com", "hotmail": "https://outlook.live.com",
          "spotify": "https://open.spotify.com", "drive": "https://drive.google.com",
          "google drive": "https://drive.google.com", "youtube music": "https://music.youtube.com",
          "chatgpt": "https://chatgpt.com", "claude": "https://claude.ai", "x": "https://x.com",
          "twitter": "https://x.com", "tiktok": "https://www.tiktok.com", "linkedin": "https://www.linkedin.com"}
ABRIR_SITIO = re.compile(r"(?:abre|abreme|entra a|entra en|entrar a|ve a|vete a|llevame a|ir a|metete a|metete en|pon|ponme)"
                         r" (?:el |la |mi )?(?:pagina de |web de |pagina |web )?(" + "|".join(sorted(map(re.escape, SITIOS),
                         key=len, reverse=True)) + r")(?: web)?(?: en el navegador| en internet)?")
# JC 24/11: «abre Cloud» (Claude): una web que ya abrió con ese nombre va directa; una que se parece claramente a una
# conocida, también (y se recuerda); solo si duda entre varias, las enseña para elegir. Ver webs.py
ABRIR_WEB = re.compile(r"(?:abre|abreme|abrir|entra a|entra en|entrar a|ve a|vete a|llevame a|ir a|metete a|metete en)"
                       r"(?: (?:el|la|mi))?(?: pagina de| web de| sitio de| pagina| web)? ([a-z0-9][a-z0-9 .\-]{1,29}?)"
                       r"(?: web)?(?: en el navegador| en internet)?(?: por favor)?")


def nombre_web(texto):
    """El nombre de «abre X» (para recordar la web que se abrió con él), o None."""
    m = ABRIR_WEB.fullmatch(rutas.normal(str(texto or "")).strip(" .!¡?¿"))
    return m.group(1).strip() if m and len(m.group(1).split()) <= 4 else None


PON_ALGO = re.compile(r"(?:pon|ponme|busca|buscame|reproduce|y pon) (?:ahi )?(.+?)(?: ahi)?")
EN_GOOGLE = re.compile(r"(?:busca|buscame|busque|googlea)(?: en google)? (.+?) en google|(?:busca|buscame) en google (.+)")
# «Abre YouTube, pon salsa y deja el volumen en 50»: varias órdenes cotidianas seguidas, sin IA. Solo si TODAS las
# partes se entienden; si una no, lo piensa la IA entera (no se hace la mitad).
SEPARA = re.compile(r"\s*(?:,\s*(?:y\s+)?(?:luego|despues|ademas)?\s*|\s+y\s+(?:luego\s+|despues\s+|ademas\s+|tambien\s+)?"
                    r"|\s+(?:luego|despues)\s+|\.\s+)")

# Herramienta de v2 (la de las rutas) → herramienta y acción de v3.
A_V3 = {
    "abrir_programa": ("apps", "abrir"), "cerrar_programa": ("apps", "cerrar"),
    "volumen": ("sistema", "volumen"), "brillo": ("sistema", "brillo"), "captura": ("sistema", "captura"),
    "temporizador": ("sistema", "temporizador"), "bateria": ("sistema", "estado"),
    "wifi_actual": ("red", "estado"), "encender_wifi": ("red", "encender"), "apagar_wifi": ("red", "apagar"),
    "conectar_wifi": ("red", "conectar"),
    "borrar": ("archivos", "a_papelera"), "buscar": ("archivos", "buscar"), "abrir_archivo": ("archivos", "abrir"),
    "escribir": ("archivos", "crear"), "anadir": ("archivos", "anadir"), "mover": ("archivos", "mover"),
    "copiar": ("archivos", "copiar"), "leer": ("archivos", "leer"), "listar": ("archivos", "listar"),
    "instalar_app": ("paquetes", "instalar"), "quitar_app": ("paquetes", "quitar"),
    "actualizar_sistema": ("paquetes", "actualizar"), "instalar_controladores": ("equipo", "controladores"),
    "mejorar_ia": ("equipo", "mejorar_ia"),
}


def medios(t):
    if TEMA.fullmatch(t):   # lupa 30/11: «pon el tema oscuro» es el tema del equipo, no una canción
        return None
    for patron, accion in MEDIOS:
        m = patron.fullmatch(t)
        if m:
            que = m.group(1).strip() if m.groups() else ""
            return ("hacer", "medios", accion, {"que": que} if que else {})
    return None


# JC 19/11: «las imágenes que están en Descargas, mételas todas en una carpeta que se llame Spider-Man y comprímela»
# → dijo que no podía y luego comprimió Descargas entera. Se hace sin la IA, en orden y exactamente lo pedido: carpeta
# nueva dentro de la de origen, los de ese tipo adentro y, si lo pide, el .zip de esa carpeta (no de la de origen).
_TIPO_GRUPO = r"(?P<tipo>imagenes|imagen|fotos|fotografias|documentos|pdfs?|videos|canciones|musica|audios|zips?)"
_DE_DONDE = re.compile(r"(?:de|del|en|desde|que (?:estan|hay|tengo) en)(?: (?:la carpeta(?: de)?|mis|mi|el|la|los))?"
                       r" (?P<de>descargas|escritorio|documentos|imagenes|fotos|musica|videos)\b")
_MUEVE = re.compile(r"\b(?:mete|metelas|metelos|meter|mueve|muevelas|muevelos|mover|pasa|pasalas|pasalos|pasar"
                    r"|guarda|guardalas|guardalos|junta|juntalas|juntalos|agrupa|agrupalas|agrupalos|pon|ponlas|ponlos"
                    r"|lleva|llevalas|llevalos)\b")
_CARPETA_NUEVA = re.compile(r"\bcarpeta(?: nueva)?(?: (?:que se llame|que se llama|llamada|llamado|con el nombre(?: de)?"
                            r"|de nombre|que diga|nombrada))? [\"«']?(?P<n>[a-z0-9][\w .\-]{0,40}?)[\"»']?"
                            r"(?= y | e |,|\.|;| en | dentro| para |$)")
_Y_COMPRIME = re.compile(r"\b(?:comprim\w*|zipea\w*|(?:hazle|haz|hazme|haces) un zip|(?:en|a) (?:un )?zip)\b")


def agrupar(texto):
    """[mover los de un tipo a una carpeta nueva, (comprimirla)] o None si la frase no es eso."""
    original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(texto))).strip(" ¿?¡!.")
    sin = "".join(unicodedata.normalize("NFD", c)[0] for c in original).lower()   # letra por letra: mismas posiciones
    if len(sin) > 300 or not _MUEVE.search(sin):
        return None
    m_tipo = re.search(r"\b" + _TIPO_GRUPO + r"\b", sin)
    m_de = None
    for m in _DE_DONDE.finditer(sin):
        if not m_tipo or m.start("de") != m_tipo.start("tipo"):
            m_de = m
            break
    m_n = _CARPETA_NUEVA.search(sin)
    if m_n and re.fullmatch(r"(?:de |del )?(?:" + "|".join(CARPETAS) + ")", m_n.group("n").strip(" .,-")):
        m_n = None   # «en la carpeta de Descargas»: una de siempre, no una nueva que se llame «de Descargas»
    if m_tipo and not m_n:
        return _a_otra_carpeta(sin, m_tipo)
    if not (m_tipo and m_de and m_n):
        return None
    nombre = original[m_n.start("n"):m_n.end("n")].strip(" .,-")
    if not nombre or rutas.normal(nombre) in CARPETAS or nombre.lower() in ("nueva", "aparte", "sola"):
        return None
    origen = CARPETAS[m_de.group("de")]
    destino = f"{origen}/{nombre}"
    pasos = [("hacer", "archivos", "agrupar", {"carpeta": origen, "patron": m_tipo.group("tipo"), "destino": destino})]
    if _Y_COMPRIME.search(sin[m_n.end():]) or _Y_COMPRIME.search(sin[:m_tipo.start()]):
        pasos.append(("hacer", "archivos", "comprimir", {"origen": destino}))
    return pasos


# JC 20/11: «mete todas las imágenes en la carpeta de Descargas» → «moví 4 archivos» y seguían en Imágenes (la IA no
# dijo de dónde y se tomó la carpeta personal). Los de un tipo a una carpeta de siempre: sin la IA; si no dice de
# dónde, archivos.agrupar los busca en la carpeta de ese tipo (las imágenes, en Imágenes).
_A_CARPETA = re.compile(r"\b(?P<prep>a|en|hacia|para|dentro de|que estan en|que hay en|que tengo en|de|del|desde)"
                        r"(?: (?:la carpeta(?: de)?|mis|mi|el|la|los))? (?P<c>descargas|escritorio|documentos|imagenes"
                        r"|fotos|musica|videos)\b")


def _a_otra_carpeta(sin, m_tipo):
    origen = destino = None
    for m in _A_CARPETA.finditer(sin):
        if m.start("c") == m_tipo.start("tipo"):
            continue   # «las imágenes» es el tipo, no una carpeta
        if m.group("prep") in ("a", "hacia", "para", "dentro de", "en"):
            destino = destino or CARPETAS[m.group("c")]
        else:
            origen = origen or CARPETAS[m.group("c")]
    if not destino or destino == origen:
        return None
    return [("hacer", "archivos", "agrupar", {"carpeta": origen or "", "patron": m_tipo.group("tipo"),
                                              "destino": destino})]


# ══════════ Varias cosas en una frase (JC 23/11) ══════════
# «Pon una alarma a las 7, anota pan en la lista y apunta 20 mil de taxi» / «Markai, me llamo Juan Carlos, tengo 42
# años y recuérdame llamar a mi mamá mañana»: antes la frase entera se tomaba como UNA orden (la lista se quedaba con
# «una alarma a las 7, anota pan» y lo demás se perdía) o iba a la IA. Ahora se parte en cláusulas por las comas, «y»,
# «también», «además», «luego»…, y se busca el corte en el que TODAS las partes son órdenes cotidianas que se
# entienden sin IA (el de más partes: así «arroz, papa y huevo a la lista» sigue siendo una sola, porque «papa» sola no
# es nada). Si alguna parte no se entiende, la frase entera va a la IA: nunca se hace la mitad.
SIN_MARKAI = re.compile(r"^\s*(?:oye\s+)?markai\b[\s,.:;!¡]*", re.I)
_CORTES = re.compile(r"\s*(?:(?<!\d),\s*(?:y\s+|e\s+)?(?:(?:luego|despues|ademas|tambien)\b\s*)?|,(?!\d)\s*"
                     r"|;\s*|\s+y\s+(?:luego\s+|despues\s+|ademas\s+|tambien\s+)?|\s+(?:luego|despues|ademas|tambien)\s+"
                     r"|\.\s+)")
_MAX_PARTES = 10

# Números dichos con palabras («veinte mil», «cuarenta y dos años»): solo junto a «mil», «millones» o una unidad de
# plata o de edad (así «una alarma» o «las siete» siguen tal cual)
_NUM = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
        "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16,
        "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiuno": 21, "veintiun": 21,
        "veintiuna": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26,
        "veintisiete": 27, "veintiocho": 28, "veintinueve": 29, "treinta": 30, "cuarenta": 40, "cincuenta": 50,
        "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100, "ciento": 100, "doscientos": 200,
        "doscientas": 200, "trescientos": 300, "trescientas": 300, "cuatrocientos": 400, "cuatrocientas": 400,
        "quinientos": 500, "quinientas": 500, "seiscientos": 600, "seiscientas": 600, "setecientos": 700,
        "setecientas": 700, "ochocientos": 800, "ochocientas": 800, "novecientos": 900, "novecientas": 900}
_GRANDES = ("mil", "millon", "millones")


def _sin_tilde(c):
    return c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0]


_PALABRA_NUM = r"(?:" + "|".join(sorted(map(re.escape, [*_NUM, *_GRANDES]), key=len, reverse=True)) + r")"
_SERIE = re.compile(rf"\b{_PALABRA_NUM}(?:\s+(?:y\s+)?{_PALABRA_NUM})*\b(?=(?P<tras>\s+\w+)?)")
_UNIDAD = re.compile(r"\s+(?:pesos|lucas|dolares|euros|anos|años|barras|palos)\b")


def cifras_en_palabras(texto):
    """«gasté veinte mil en taxi» → «gasté 20 mil en taxi»; «tengo cuarenta y dos años» → «tengo 42 años». El resto
    del texto queda igual, con sus tildes y mayúsculas."""
    texto = str(texto)
    sin = "".join(_sin_tilde(c) for c in texto).lower()   # letra por letra: mismas posiciones que el original
    if not re.search(rf"\b{_PALABRA_NUM}\b", sin):
        return texto
    salida, desde = [], 0
    for m in _SERIE.finditer(sin):
        palabras = [p for p in m.group(0).split() if p != "y"]
        grande = any(p in _GRANDES for p in palabras)
        unidad = _UNIDAD.match(sin, m.end())
        if re.search(r"\ba las? $", sin[max(0, m.start() - 6):m.start()]) and not grande \
                and 1 <= sum(_NUM[p] for p in palabras[:1]) <= 12:
            # «a las seis y media» → «a las 6 y media» (solo la hora: lo de después queda igual)
            salida.append(texto[desde:m.start()] + str(_NUM[palabras[0]]))
            desde = m.start() + len(m.group(0).split()[0])
            continue
        if not (grande or unidad) or (palabras == ["mil"] and not unidad) or palabras[0] in _GRANDES[1:] \
                or re.search(r"\d[\s.,]*$", sin[:m.start()]):   # «20 mil pesos»: el «mil» de una cifra ya escrita
            continue
        total = actual = 0
        for p in palabras:
            if p == "mil":
                total += (actual or 1) * 1000
                actual = 0
            elif p in ("millon", "millones"):
                total = (total + (actual or 1)) * 1_000_000
                actual = 0
            else:
                actual += _NUM[p]
        valor = total + actual
        if unidad and re.match(r"\s+(?:anos|años)", sin[m.end():]):
            cifra = str(valor)
        elif valor >= 1_000_000 and valor % 1_000_000 == 0:
            cifra = f"{valor // 1_000_000} {'millón' if valor == 1_000_000 else 'millones'}"
        elif valor >= 1000 and valor % 1000 == 0 and valor < 1_000_000:
            cifra = f"{valor // 1000} mil"
        else:
            cifra = f"{valor:,}".replace(",", ".")
        salida.append(texto[desde:m.start()] + cifra)
        desde = m.end()
    return "".join(salida) + texto[desde:] if salida else texto


def _partes(texto):
    """Los trozos de la frase entre cortes, con sus tildes y mayúsculas: [(inicio, fin), …]."""
    sin = "".join(_sin_tilde(c) for c in texto).lower()
    trozos, desde = [], 0
    for m in _CORTES.finditer(sin):
        if m.start() > desde:
            trozos.append((desde, m.start()))
        desde = m.end()
    if desde < len(texto):
        trozos.append((desde, len(texto)))
    return [(a, b) for a, b in trozos if texto[a:b].strip(" .,;")]


def _es_gasto(r):
    return bool(r) and r[0] == "hacer" and r[1:3] == ("secretaria", "gasto")


# Un trozo que empieza con una orden («…, agrega leche», «y apunta 20 mil») es otra cláusula: no se junta con la anterior
# (JC 23/11: «pon una alarma a las 7, anota pan en la lista…» entero se tomaba como agregar a la lista «una alarma…»)
_CLITICO = r"(?:me|le|lo|la|los|las|nos|melo|mela|selo|sela)?"
_EMPIEZA_ORDEN = re.compile(r"(?:oye )?(?:(?:pon|agrega|anade|anota|apunta|registra|mete|recuerda|acuerda|avisa"
                            r"|despierta|abre|cierra|sube|baja|busca|crea|envia|manda|escribe|programa|activa|apaga"
                            r"|prende|enciende|instala|quita|borra|llama|marca|escribe|dile|pide|reproduce)" + _CLITICO +
                            r"|gaste|pague|compre|me gaste|me llamo|mi nombre es|tengo \d+ anos|vivo en)\b")


# auditoría 03/12: «recuérdame el viernes que pague el arriendo y compre leche» se partía en «compre leche» (como si
# fuera un gasto). Dentro de un recordatorio, «pague / compre / gaste» son lo que hay que recordar, no otra orden
_RECORDATORIO = re.compile(r"(?:oye )?(?:recuerda|recuerdame|recuerdale|acuerdame|avisame|tengo que|dile que|dile a \w+ que)\b")
_GASTO_AL_EMPEZAR = re.compile(r"(?:gaste|pague|compre|me gaste)\b")


def _empieza_orden(trozo, primero=""):
    n = rutas.normal(trozo)
    if primero and _GASTO_AL_EMPEZAR.match(n) and _RECORDATORIO.match(rutas.normal(primero)):
        return False
    return bool(_EMPIEZA_ORDEN.match(n))


def mezcla(texto):
    """True si la frase junta varias órdenes (un trozo, que no es el primero, empieza con una): entonces lo que
    entienda una regla sobre la frase entera no vale (se la comería toda) y va a varios() o a la IA."""
    original = SIN_MARKAI.sub("", re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(texto))), count=1).strip(" ,.")
    original = cifras_en_palabras(original)
    trozos = _partes(original)
    return len(trozos) >= 2 and any(_empieza_orden(original[a:b], original[:trozos[0][1]]) for a, b in trozos[1:])


def _clausula(trozo, antes, ahora):
    """Una orden cotidiana para un trozo de la frase, o None. «antes»: la orden del trozo anterior («gasté 20 mil en
    almuerzo, 15 mil en taxi»: el segundo trozo sigue siendo un gasto)."""
    r = buscar(trozo, ahora)
    if r and r[0] == "hacer" and not (r[2] == "lista_agregar" and re.search(r",|\by\b", rutas.normal(
            str(r[3].get("lista", ""))))):   # «…en la lista y llama a mamá»: «y llama a mamá» no es el nombre de una lista
        return r
    m = PON_ALGO.fullmatch(rutas.normal(trozo))
    if m and antes and antes[1:3] == ("web", "abrir") and "youtube" in antes[3].get("url", ""):
        return ("hacer", "medios", "reproducir", {"que": m.group(1)})   # «abre YouTube y pon Despacito»
    if _es_gasto(antes):
        g = gastos_en("gasté " + cifras_en_palabras(trozo))
        if g and len(g) == 1 and g[0][1]:
            return ("hacer", "secretaria", "gasto", {"monto": g[0][0], "que": g[0][1]})
    return None


def clausulas(texto, ahora=None):
    """Las órdenes cotidianas de una frase con varias, en orden, o None si no son varias o alguna parte no se entiende
    sin IA. Se elige el corte con más partes en el que todas se entienden."""
    original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(texto))).strip(" ¿?¡!.")
    original = SIN_MARKAI.sub("", original, count=1).strip(" ,.")
    if len(original) > 400:
        return None
    original = cifras_en_palabras(original)   # antes de cortar: «cuarenta y dos años» no se parte por la «y»
    trozos = _partes(original)
    if not 2 <= len(trozos) <= _MAX_PARTES:
        return None
    n = len(trozos)
    cache = {}

    def orden(i, j, antes):
        clave = (i, j, _es_gasto(antes))
        if any(_empieza_orden(original[a:b], original[:trozos[0][1]]) for a, b in trozos[i + 1:j]):
            return None   # dentro de una cláusula no empieza otra orden
        if clave not in cache:
            cache[clave] = _clausula(original[trozos[i][0]:trozos[j - 1][1]], antes, ahora)
        return cache[clave]

    mejor = {0: []}   # hasta el trozo j (sin incluir) → la mejor lista de órdenes
    for j in range(1, n + 1):
        for i in range(j):
            if i not in mejor:
                continue
            previa = mejor[i][-1] if mejor[i] else None
            r = orden(i, j, previa)
            if r and (j not in mejor or len(mejor[i]) + 1 > len(mejor[j])):
                mejor[j] = mejor[i] + [r]
    hechos = mejor.get(n)
    return hechos if hechos and len(hechos) >= 2 else None


def ordenes(texto):
    """Lupa 2 (JC 30/11): la frase partida en sus órdenes (un trozo que empieza con una orden abre otra), con sus
    palabras. Una sola orden: [la frase]."""
    original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(texto))).strip(" ¿?¡!.")
    original = SIN_MARKAI.sub("", original, count=1).strip(" ,.")
    if len(original) > 400:
        return [original]
    original = cifras_en_palabras(original)
    grupos = []
    for a, b in _partes(original):
        if not grupos or _empieza_orden(original[a:b], original[:grupos[0][1]]):
            grupos.append([a, b])
        else:
            grupos[-1][1] = b
    salida = [re.sub(r"^(?:y|e)\s+(?:luego\s+|despues\s+|después\s+)?", "", original[a:b].strip(" ,.;"), flags=re.I)
              for a, b in grupos]
    return [t for t in salida if t] or [original]


def mixtas(texto, ahora=None):
    """Lupa 2 (JC 30/11: «pon una alarma de 1 minuto, agrega leche al mercado y anota un gasto de 20 mil en taxi»):
    [(trozo, orden o None), …] si la frase junta varias órdenes y las reglas entienden unas sí y otras no; None si no
    (todas: varios(); ninguna: la IA entera). El núcleo hace por código lo entendido y pasa el resto a la IA."""
    partes = ordenes(texto)
    if len(partes) < 2 or len(partes) > _MAX_PARTES:
        return None
    salida, antes = [], None
    for t in partes:
        sub = varios(t, ahora)
        if sub:
            salida += [(t, o) for o in sub]
            antes = sub[-1]
            continue
        o = _clausula(t, antes, ahora)
        salida.append((t, o))
        antes = o
    if not any(o for _, o in salida) or all(o for _, o in salida):
        return None
    return salida


def varios(texto, ahora=None):
    """Lista de («hacer», …) si el pedido son varias órdenes cotidianas seguidas; None si no."""
    nuevas = cuentas_nueva_y_datos(texto)
    if nuevas:   # JC 01/12 (2912e): primero las cuentas nuevas (y su moneda), luego cada dato, en orden
        return nuevas
    grupo = agrupar(texto)
    if grupo:
        return grupo
    gastos = gastos_en(cifras_en_palabras(SIN_MARKAI.sub("", str(texto), count=1)))
    hechos = clausulas(texto, ahora)
    if gastos and len(gastos) > 1 and (not hechos or all(_es_gasto(h) for h in hechos)):
        # JC 22/11: varios gastos dictados de una vez, uno por uno (gastos_en entiende también «pagué la luz, 80 mil»)
        return [("hacer", "secretaria", "gasto", {"monto": monto, "que": que}) for monto, que in gastos[:12]]
    if not hechos:
        return None
    # «me llamo Juan Carlos, tengo 42 años»: los datos seguidos de su ficha, de una vez (como perfil.entender_datos)
    salida = []
    for h in hechos:
        if h[1:3] == ("secretaria", "ficha_dato") and salida and salida[-1][1:3] in (
                ("secretaria", "ficha_dato"), ("secretaria", "ficha_datos")):
            antes = salida.pop()
            ya = antes[3]["texto"] if antes[2] == "ficha_datos" else f"{antes[3]['que']}: {antes[3]['texto']}"
            h = ("hacer", "secretaria", "ficha_datos", {"texto": f"{ya}; {h[3]['que']}: {h[3]['texto']}"})
        salida.append(h)
    if len(salida) < 2:
        return salida if len(salida) == 1 and salida[0][2] == "ficha_datos" and len(hechos) > 1 else None
    # «abre YouTube y pon X»: abrir el navegador sobra si luego se pone algo en YouTube
    if any(h[1:3] == ("medios", "reproducir") for h in salida):
        salida = [h for h in salida if not (h[1:3] == ("web", "abrir") and "youtube" in h[3]["url"]
                                            or h[1:3] == ("apps", "abrir") and re.search(
                                                r"firefox|navegador|internet|chrome", str(h[3].get("nombre", ""))))]
    return salida


# «revisa el micrófono»: una prueba de verdad (graba, enseña la barrita y dice lo que entendió). Asus 10/11: miraba
# la memoria y el disco y decía «está bien» sin oír nada
MICRO = re.compile(r"(?:revisa|revisar|revisame|prueba|probar|pruebame|comprueba|comprobar|chequea|chequear|mira|mirar"
                   r"|testea|verifica|verificar)(?: (?:el|mi|si funciona el|si"
                   r" anda el))? (?:microfono|micro|mic)|(?:funciona|anda|sirve) (?:el |mi )?(?:microfono|micro)"
                   r"|(?:me (?:escuchas|oyes|estas escuchando|estas oyendo))|(?:no me (?:escuchas|oyes))"
                   r"|(?:el |mi )?(?:microfono|micro) (?:no )?(?:funciona|anda|sirve)")


# «configura» / «¿qué tengo conectado?»: la lista de lo que funciona y lo que falta (JC, 10/11)
# JC 20/11: despertar diciendo «Markai» (JC 27/11: encendido de fábrica). «Actívate con tu nombre» / «deja de escuchar tu nombre»
_NOMBRE = r"(?:tu nombre|markai|la palabra markai|mi voz|que te llame|que te nombre)"
_LA_PALABRA = r"(?:la )?(?:palabra(?: de activacion| markai)?|escucha(?: de tu nombre| continua| siempre)?" \
              r"|activacion por voz|deteccion de tu nombre|despertar(?: por voz| con tu nombre| con markai)?)"
PALABRA_SI = re.compile(r"(?:oye )?(?:markai )?(?:"
                        r"(?:activate|despiertate|despierta|enciendete|prendete|reacciona|responde|contesta|atiende)"
                        r" (?:con|al oir|cuando (?:diga|digo|oigas|escuches|te diga|te llame|pronuncie)) " + _NOMBRE +
                        r"|(?:escucha|oye|atiende a) (?:siempre )?tu nombre"
                        r"|(?:activa|enciende|prende|pon|habilita) " + _LA_PALABRA +
                        r"|quiero (?:despertarte|llamarte|activarte) (?:diciendo|con|por) " + _NOMBRE +
                        r")(?: por favor)?(?: markai)?")
PALABRA_NO = re.compile(r"(?:oye )?(?:markai )?(?:ya )?(?:"
                        r"(?:deja de|no) (?:escuchar|escuches|oir|oigas|esperar|esperes) " + _NOMBRE +
                        r"|no te (?:despiertes|actives|enciendas) (?:con|al oir|cuando (?:diga|digo|oigas|escuches)) "
                        + _NOMBRE +
                        r"|(?:desactiva|apaga|quita|deshabilita) " + _LA_PALABRA +
                        r")(?: por favor)?(?: markai)?")
# Revisión 25/11 (privacidad): «dicta solo en el equipo» / «que mi voz no salga a internet» → el oído nunca manda audio
# a la nube (ajuste dictado_solo_equipo, lo lee v3/sistema/oido); «puedes usar internet para dictar» lo quita
_VOZ = r"(?:mi voz|el audio|lo que digo|lo que hablo|el dictado)"
DICTADO_LOCAL_SI = re.compile(r"(?:oye )?(?:markai )?(?:"
                              r"(?:dicta|escuchame|entiendeme|pasa mi voz a texto) solo (?:en|con) (?:el|este) "
                              r"(?:equipo|computador|ordenador|pc)"
                              r"|(?:que )?" + _VOZ + r" no (?:salga|vaya|se mande|se envie) (?:a|por) (?:internet|la nube)"
                              r"|no (?:mandes|envies|subas) " + _VOZ + r" (?:a|por) (?:internet|la nube)"
                              r"|(?:activa|pon|enciende) (?:el )?dictado (?:solo )?(?:sin internet|en el equipo|local)"
                              r")(?: por favor)?")
DICTADO_LOCAL_NO = re.compile(r"(?:oye )?(?:markai )?(?:"
                              r"(?:puedes )?usa(?:r)? (?:internet|la nube) (?:para dictar|para (?:entender|pasar) "
                              + _VOZ + r"(?: a texto)?)"
                              r"|(?:quita|apaga|desactiva) (?:el )?dictado solo (?:sin internet|en el equipo|local)"
                              r")(?: por favor)?")
# JC 26/11: la voz de Markai, por sus palabras (solo el camino rápido: capacidades.SOLO_RAPIDO). «No hables» la deja
# solo escrita hasta «vuelve a hablar»; «más despacio» / «más rápido» la mueven un paso (voz_equipo.VELOCIDADES)
_TU_VOZ = r"(?:tu|la) voz"
VOZ_CALLADA = re.compile(r"(?:oye )?(?:markai )?(?:"
                         r"no (?:me )?hables(?: mas)?(?: en voz alta)?|no (?:me )?digas nada en voz alta"
                         r"|(?:habla(?:me)?|contesta(?:me)?|responde(?:me)?) solo (?:por escrito|escribiendo|con texto)"
                         r"|(?:quita|apaga|desactiva|silencia) " + _TU_VOZ + r"|no (?:uses|quiero oir) " + _TU_VOZ +
                         r"|(?:ponte|pasa) en (?:modo )?silencio(?:so)?"
                         r")(?: por favor)?")
VOZ_HABLA = re.compile(r"(?:oye )?(?:markai )?(?:"
                       r"vuelve a hablar(?:me)?|(?:ya )?puedes (?:volver a )?hablar(?:me)?(?: otra vez| de nuevo)?"
                       r"|habla(?:me)? (?:otra vez|de nuevo|en voz alta)|(?:activa|enciende|prende|pon) " + _TU_VOZ +
                       r"|quiero (?:oirte|escucharte)(?: otra vez| de nuevo)?"
                       r")(?: por favor)?")
VOZ_LENTA = re.compile(r"(?:oye )?(?:markai )?(?:habla(?:me)?|ve|di(?:me|lo|melo)?) (?:un poco |mas |un poco mas )?"
                       r"(?:despacio|lento|lentamente|pausado)(?: por favor)?"
                       r"|(?:baja|reduce|disminuye) (?:la )?velocidad (?:de|a) " + _TU_VOZ + r"(?: por favor)?")
VOZ_RAPIDA = re.compile(r"(?:oye )?(?:markai )?(?:habla(?:me)?|ve|di(?:me|lo|melo)?) (?:un poco |mas |un poco mas )?"
                        r"(?:rapido|deprisa|ligero)(?: por favor)?"
                        r"|(?:sube|aumenta) (?:la )?velocidad (?:de|a) " + _TU_VOZ + r"(?: por favor)?")
VOZ_NORMAL = re.compile(r"(?:oye )?(?:markai )?(?:habla(?:me)? (?:a (?:la )?velocidad )?normal"
                        r"|(?:pon|deja) " + _TU_VOZ + r" (?:a velocidad |como estaba|normal)(?:normal)?"
                        r"|velocidad normal(?: de " + _TU_VOZ + r")?)(?: por favor)?")
# JC 26/11: las dos voces del equipo, por niveles (voz_local.py): «usa la voz más natural» / «usa la voz rápida» /
# «elige tú la voz» y «qué voz tienes». Van antes que «habla más rápido» (VOZ_RAPIDA es la velocidad, no la voz)
_LA_VOZ = r"(?:la |tu |una )?voz"
_USA = r"(?:usa(?:r)?|pon(?:me|te)?|cambia(?:te)? a|pasa(?:te)? a|quiero|prefiero|elige|escoge|activa|habla(?:me)? con)"
VOZ_NATURAL = re.compile(r"(?:oye )?(?:markai )?" + _USA + " " + _LA_VOZ +
                         r" (?:mas )?(?:natural|bonita|humana|real|realista|buena)(?: por favor)?")
VOZ_SENCILLA = re.compile(r"(?:oye )?(?:markai )?" + _USA + " " + _LA_VOZ +
                          r" (?:mas )?(?:rapida|ligera|sencilla|de antes|basica)(?: por favor)?")
VOZ_AUTO = re.compile(r"(?:oye )?(?:markai )?(?:elige tu (?:la )?voz|(?:usa|pon(?:me)?) (?:la )?voz automatica"
                      r"|(?:usa|pon(?:me)?) (?:la )?voz que (?:mejor )?(?:vaya|te vaya|funcione)(?: mejor)?(?: en este equipo)?)"
                      r"(?: por favor)?")
# JC 02/12: «¿qué modelo de voz usas?» llegó a la IA y dijo «ElevenLabs» tres veces (mentira). Toda pregunta por su
# propia voz la contesta el núcleo con la de verdad (_elegir_voz «cual»), nunca la IA.
_VOZ_QUE = r"(?:(?:modelo|motor|tipo|sistema|programa|servicio|clase) de )?voz"
_VOZ_USA = (r"(?:tienes|usas|utilizas|estas usando|estas utilizando|has usado|tienes puesta|tienes ahora|es esta|es esa"
            r"|es la tuya|es la que usas|hablas|me hablas|estas hablando)")
VOZ_CUAL = re.compile(r"(?:oye )?(?:markai )?(?:y )?(?:dime )?(?:(?:que|cual|con que|con cual) " + _VOZ_QUE
                      + r"(?: (?:es la que )?" + _VOZ_USA + r")?(?: ahora| ahorita| tu)?"
                      r"|(?:cual|que) es tu " + _VOZ_QUE +
                      r"|(?:tu voz es|usas|hablas con|tu voz viene de|eres) (?:de )?(?:eleven ?labs|once labs|11 labs|kokoro|piper|davefx)"
                      r"|de (?:donde|que) es tu voz|quien (?:te )?(?:hace|pone|da) (?:la|tu) voz)")
# JC 02/12 (otra vez «ElevenLabs»): una pregunta corta por SU voz, con cualquier verbo («está usando», «en este momento»,
# «me estás hablando»), también va al núcleo. Las órdenes de cambiarla (pon, cambia, usa la…) no.
VOZ_PREGUNTA = re.compile(
    r"\b(?:que|cual|con que|con cual|de donde|de que)\b(?: \w+){0,3} voz\b(?: \w+){0,3}? (?:tienes|usas|utilizas|estas"
    r"|esta usando|esta utilizando|hablas|me hablas|tuya|tienes puesta)\b"
    r"|\btu voz\b.*\b(?:es|viene|sale)\b|\b(?:tu|esta|esa) voz\b.*\beleven ?labs\b")
# revisión 02/12: lo que es una orden o un recado con «voz» dentro no es una pregunta por la suya
VOZ_ORDEN = re.compile(r"\b(?:pon|ponme|cambia|cambiame|usa|utiliza|activa|quita|baja|sube|habla|configura|conecta"
                       r"|desconecta|graba|lee|leeme|dicta|escribe|busca|abre|instala|mi|tal|grabada|grabadas|nota|notas"
                       r"|recuerda|recuerdame|anota|apunta|manda|mandale|envia|enviale|dile|mensaje|recordatorio"
                       r"|whatsapp|correo|agenda|lista)\b")
CONFIGURAR = re.compile(r"(?:configura(?:me)?(?: el equipo| markai| todo)?|configuracion|sigue con la configuracion"
                        r"|(?:que|cuales) (?:tengo|hay) conectad[oa]s?|que me falta(?: por conectar| conectar)"
                        r"|dejame (?:todo )?list[oa]|ponme a punto|como empiezo|por donde empiezo)")
# JC 22/11: los protectores de pantalla de diseño. «pon el protector Corona», «cambia el protector», «qué protectores
# hay» → ("protector", "corona" | None | "?"); el núcleo lo guarda con reposo.elegir (nombres en reposo.NOMBRES)
_PROT = r"(?:protector(?:es)?(?: de (?:pantalla|reposo))?|salva ?pantallas?|pantalla de reposo)"
_PROT_NOMBRE = r"(onde|ondas|onda|agua|corona|eclipse|risonanza|resonancia|anillos|esfera|bola)"
PROTECTOR = re.compile(
    r"(?:(?:pon(?:me)?|usa|elige|escoge|activa|quiero|cambia(?:me)?|cambiar|deja(?:me)?)(?: el| la)? " + _PROT +
    r"(?: (?:a|por|en|al|con|de))?(?: (?:el|la|las|los))? " + _PROT_NOMBRE.replace("(", "(?P<cual>", 1) +
    r"|(?:pon(?:me)?|usa|elige|escoge|quiero) (?:el |la |las |los )?" + _PROT_NOMBRE.replace("(", "(?P<cual2>", 1) + r" (?:como|de|en el|para el) " + _PROT +
    r"|(?P<otro>(?:cambia(?:me)?|cambiar)(?: el| la)? (?:otro )?" + _PROT + r"(?: por otro)?"
    r"|(?:pon(?:me)?|quiero|usa) otro " + _PROT + r"|otro " + _PROT + r"|siguiente " + _PROT + r")"
    r"|(?P<lista>(?:que|cuales) (?:" + _PROT + r") (?:hay|tienes|tengo|puedo poner)"
    r"|(?:ensename|dime|muestrame) (?:los|tus) " + _PROT + r"|(?:pon(?:me)?|quiero|usa|elige|escoge) (?:el |un )?" + _PROT + r")"
    r")(?: por favor)?(?: markai)?")
# JC 22/11 (Asus de 15,6"): «hazlo todo más pequeño», «la letra más grande», «tamaño normal» → ("tamano", "menos" |
# "mas" | "normal"); el núcleo lo guarda y lo aplica (tamano.py). Siempre con «todo», «la letra», «el texto» o «Markai»
# (o «tamaño normal» a secas): «hazla más pequeña» es de una foto y «la pantalla a tamaño normal» es quitar la lupa.
_TAM_QUE = (r"(?:todo|todito|todas las cosas|la letra|las letras|el texto|los textos|la interfaz|markai|el sistema"
            r"|la pantalla entera)")
_TAM_VERBO = r"(?:haz|hazlo|hazme|hazle|pon|ponlo|ponme|ponle|deja|dejalo|dejame|quiero|necesito|me gustaria)"
_TAM_POCO = r"(?: un poco| un poquito| un pelin| algo| bastante)?"
_TAM_CHICO = r"(?:peque[nñ][oa]s?|chic[oa]s?|chiquit[oa]s?|peque[nñ]it[oa]s?|menudit[oa]s?)"
_TAM_GRANDE = r"(?:grandes?|grandot[ea]s?|grandecit[oa]s?)"
TAMANO = re.compile(
    r"(?:oye )?(?:markai,? )?(?:"
    r"(?P<menos>" + _TAM_VERBO + " " + _TAM_QUE + _TAM_POCO + r" (?:mas )?" + _TAM_CHICO +
    r"|(?:achica|achicame|reduce|reduceme|encoge|encogeme|disminuye|disminuyeme) " + _TAM_QUE + _TAM_POCO +
    r"|" + _TAM_QUE + r" (?:se ve|esta|me queda|sale|quedo|se ven|estan) (?:muy |demasiado |super |como )?(?:grandes?|enormes?|gigantes?)"
    r"|(?:mas " + _TAM_CHICO + r"|un poco mas " + _TAM_CHICO + r") (?:todo|la letra)"
    r"|(?:mas )?" + _TAM_CHICO + r" todo)"
    r"|(?P<mas>" + _TAM_VERBO + " " + _TAM_QUE + _TAM_POCO + r" (?:mas )?" + _TAM_GRANDE +
    r"|(?:agranda|agrandame|aumenta|aumentame|amplia|ampliame) " + _TAM_QUE + _TAM_POCO +
    r"|" + _TAM_QUE + r" (?:se ve|esta|me queda|sale|quedo|se ven|estan) (?:muy |demasiado |super |como )?"
    r"(?:peque[nñ][oa]s?|chic[oa]s?|chiquit[oa]s?|diminut[oa]s?)"
    r"|(?:no (?:alcanzo a leer|leo|veo) (?:bien )?(?:la letra|el texto|nada))"
    r"|(?:mas " + _TAM_GRANDE + r"|un poco mas " + _TAM_GRANDE + r") (?:todo|la letra)"
    r"|(?:mas )?" + _TAM_GRANDE + r" todo)"
    r"|(?P<normal>(?:(?:pon|ponlo|ponme|deja|dejalo|vuelve|vuelvelo|devuelve|regresa|regresalo)(?: " + _TAM_QUE +
    r")? (?:a |al |en |con )?(?:el |su )?)?(?:tama[nñ]os?|letra) (?:normal|de siempre|original|por defecto|de serie)"
    r"|" + _TAM_QUE + r" (?:a|al|en|con) (?:su |el )?(?:tama[nñ]o|letra) (?:normal|de siempre|original|por defecto|de serie))"
    r")(?: por favor)?(?: markai)?")
CARPETA = re.compile(r"(?:abre|abreme|abrir|ensename|muestrame|ve a|llevame a|entra a|entra en|que hay en|que tengo en"
                     r"|donde estan|donde quedan|que hay dentro de)(?: la carpeta de| la carpeta| mi carpeta de| mis| mi"
                     r"| la| el| los| las)? (?P<c>documentos|descargas|escritorio|imagenes"
                     r"|fotos|musica|videos|carpeta personal|mi carpeta|mis archivos|archivos)"
                     # «abre carpeta» a secas (Asus 11/11: no lo entendía): la carpeta personal
                     r"|(?:abre|abreme|abrir|ensename|muestrame)(?: la| una| mi| mis)? (?P<sola>carpetas?)$")


# La papelera es básica (Asus 19/11: «abre la papelera» no funcionaba y «vacía la papelera» decía que no podía)
_PAPELERA = r"(?:la |mi |esa )?(?:papelera|caneca)(?: de reciclaje| de basura)?"
PAPELERA_ABRE = re.compile(r"(?:abre|abreme|abrir|muestrame|ensename|ver|ve a|llevame a|entra a|entra en|donde esta"
                           r"|que hay en|que tengo en|mira|mirame|quiero ver) " + _PAPELERA + r"(?: por favor)?")
PAPELERA_VACIA = re.compile(r"(?:vacia|vaciame|vaciar|vacie|limpia|limpiame|limpiar|desocupa|desocupame"
                            r"|(?:borra|borrame|elimina|eliminame|quita|quitame)(?: todo)? lo (?:que hay|que tengo)"
                            r" en) " + _PAPELERA + r"(?: por favor| ya| ahora)?")
# JC 30/11: «borra todo lo que esté en Descargas» decía «no puedo borrarlo todo de una». Todo lo de una carpeta de siempre
# a la papelera, con UNA confirmación que dice cuántos y cuáles (herramientas.vaciar_carpeta; la IA no lo ve)
_CARPETA_VACIABLE = (r"(?:la |mi |mis |el |los |las )?(?:carpeta (?:de |del )?(?:las |los |mis |el |la )?)?"
                     r"(?P<c>descargas|descarga|escritorio|documentos|imagenes|fotos|musica|videos|downloads|desktop)")
_TODO_LO = (r"(?:todo|todos|todas)(?: lo| los archivos| las cosas| los documentos| el contenido)?"
            r"(?: que (?:hay|tengo|este|esta|estan|esten|haya)| de| del)?(?: (?:en|dentro de))?")
VACIAR_CARPETA = [re.compile(p) for p in (
    r"(?:(?:me )?(?:puedes |podrias )?)?(?:borra|borrame|borrar|elimina|eliminame|eliminar|quita|quitame|limpia"
    r"|limpiame|vacia|vaciame|vaciar|desocupa|desocupame)(?: me)? " + _TODO_LO + r" ?"
    + _CARPETA_VACIABLE + r"(?: a la papelera)?(?: por favor| ya| ahora)?",
    r"(?:(?:me )?(?:puedes |podrias )?)?(?:manda|mandame|envia|enviame|tira|mueve|pasa|pasame|echa|lleva) " + _TODO_LO
    + r" ?" + _CARPETA_VACIABLE + r" (?:a|en) la (?:papelera|caneca|basura)(?: por favor| ya| ahora)?",
    r"(?:vacia|vaciame|vaciar|desocupa|desocupame) " + _CARPETA_VACIABLE
    + r"(?: entera| completa| toda)?(?: por favor| ya| ahora)?")]


def mirar(texto):
    """buscar() sin gastar la espera de la cifra (para preguntar «¿esto es una orden?» sin consecuencias)."""
    espera = secretaria.ESPERA
    try:
        return buscar(texto)
    finally:
        secretaria.ESPERA = espera


# JC 14/11: «cuando uno escribe mal o entiende mal debería ser más intuitivo». Si la frase no se entiende tal cual, se
# cambia la palabra mal escrita u oída por la conocida más parecida («ciera» → «cierra», «tierra» → «cierra»,
# «decargas» → «descargas») y se vuelve a probar. Solo vale si así sale una orden conocida; si no, no se adivina.
VOCABULARIO = sorted(set("""
abre abreme abrir cierra cierrame cerrar pon ponme sube subele baja bajale quita quitame apaga apagame enciende
prende activa desactiva busca buscame instala instalame desinstala reproduce pausa sigue siguiente anterior silencia
organiza ordena imprime escanea expulsa duplica extiende proyector desconecta olvida
muestra muestrame ensename conecta conectame configura recuerdame apunta anota borra mueve copia captura bloquea
suspende reinicia actualiza revisa dime
descargas documentos escritorio imagenes fotos musica videos carpeta carpetas archivos navegador firefox calculadora
volumen brillo wifi bluetooth pantalla correo youtube internet bateria memoria disco impresora microfono sonido
cancion musica gastos ingresos agenda recordatorio recordatorios temporizador alarma
computador portatil equipo whatsapp facebook instagram netflix spotify google gmail
""".split()))


# Palabras de verdad que se parecen a una orden y no lo son (frases reales 14/11: «pasa la canción» → «pausa»)
NO_CORREGIR = set("""
pasa pasala paga pague causa nueve nuestra nuestro aprende corre barra quito sabe caja pesca abra abro cierto
cierre baje bajo sube subo subi muestro prendo apago busco instalo copio borro mueva mueve copa ropa borre
silencio carpa disco discos fotito musico misica gasto gastos ingreso alarmas sonar sonido bota pausa
""".split())


# ── el clima y el modelo de IA (JC 19/11) ──
_CUANDO_CLIMA = r"(?: (?:hoy|ahora|ahorita|en este momento|ma[nñ]ana|para ma[nñ]ana|de hoy|de ma[nñ]ana|actual))*"
_LUGAR_CLIMA = r"(?: (?:en|de|para|por) (?P<l>[a-zñ][a-zñ .]{1,60}?))?"
CLIMA = [re.compile(p + _CUANDO_CLIMA) for p in (
    r"(?:(?:y |pero )?(?:cual es|como esta|como va|como sigue|como estara|que tal|dime|dame|quiero saber|me dices|sabes"
    r"|busca|buscame|mira|mirame|revisa|consulta|muestrame|ensename|ver)(?: el| la| como esta el| como esta la)? )?"
    r"(?:el |la |y el |y la )?(?:clima|temperatura|pronostico(?: del (?:tiempo|clima))?)" + _CUANDO_CLIMA + _LUGAR_CLIMA,
    r"(?:y )?(?:que|como|cual) (?:clima|tiempo|temperatura) (?:hace|hay|va a hacer|tenemos|esta haciendo|hara"
    r"|habra)" + _CUANDO_CLIMA + r"(?: (?:en|por) (?P<l>[a-zñ][a-zñ .]{1,60}?))?",
    r"(?:(?:cual es|como esta|como va|dime|dame|y)(?: el)? )?(?:el )?tiempo" + _CUANDO_CLIMA
    + r" (?:en|de|para) (?P<l>[a-zñ][a-zñ .]{1,60}?)",
    r"(?:va a llover|esta lloviendo|llueve|llovera|hace frio|hace calor|hara frio|hara calor)" + _CUANDO_CLIMA
    + r"(?: (?:en|por) (?P<l>[a-zñ][a-zñ .]{1,60}?))?",
)]
NO_ES_LUGAR = re.compile(r"(?:la |el |mi |tu )?(?:procesador|cpu|computador|computadora|equipo|portatil|pc|tarjeta"
                         r"|bateria|disco|grafica|gpu|placa|maquina|celular|horno|agua|nevera|cuerpo)\b")
# revisión 19/11: «el tiempo de respuesta», «el tiempo de espera» no son el clima. Con «tiempo» a secas, el lugar tiene
# que parecer un sitio (no una cosa: -ción, -miento, un verbo…)
TIEMPO_NO_LUGAR = re.compile(r"(?:la |el |los |las |mi |tu |su |un |una )?(?:[a-zñ]+(?:cion|sion|miento|aje|ar|er|ir)"
                             r"|respuesta|respuestas|espera|carga|descarga|entrega|uso|vida|juego|juegos|trabajo|pantalla"
                             r"|bateria|reaccion|duracion|sobra|calidad|antes|despues|ahora|nada|eso|esto|todo|clase"
                             r"|clases|pelicula|partido|video|cancion|musica|internet|red|wifi)\b")
# «en mi ciudad», «por aquí»: la ciudad de su ficha (clima.py la pone si el lugar va vacío)
AQUI = re.compile(r"(?:mi ciudad|mi pueblo|mi zona|mi barrio|mi casa|aqui|aca|donde vivo|donde estoy)")


def clima(t):
    """«cuál es el clima en Cali, Colombia» → ("hacer", "web", "clima", {"lugar": "cali colombia", "cuando": "hoy"})."""
    t = re.sub(r" (?:por |en )?(?:aqui|aca|donde vivo|donde estoy)$", "", t)   # «qué tiempo hace donde vivo»
    for i, patron in enumerate(CLIMA):
        m = patron.fullmatch(t)
        if m:
            lugar = re.sub(r"\b(?:hoy|ahora|ahorita|en este momento|para ma[nñ]ana|de ma[nñ]ana|ma[nñ]ana|de hoy|actual)\b",
                           " ", m.group("l") or "")
            lugar = re.sub(r"\s+", " ", lugar).strip(" .")
            if NO_ES_LUGAR.match(lugar):
                return None   # «la temperatura del procesador»: es el equipo, no el clima
            if AQUI.fullmatch(lugar):
                lugar = ""
            elif i == 2 and TIEMPO_NO_LUGAR.match(lugar):
                return None   # «el tiempo de respuesta»
            cuando = "mañana" if re.search(r"\bma[nñ]ana\b", t) and not re.search(r"\bpasado ma[nñ]ana\b", t) else "hoy"
            return ("hacer", "web", "clima", {"lugar": lugar, "cuando": cuando})
    return None


# Amigo de JC 27/11: «¿y ahora qué modelo tienes?» (tras bajar la IA nueva) no entraba aquí y la IA contestaba «la
# estándar, la normal». Más formas de preguntarlo; la respuesta la da el puente (el nombre de verdad), nunca la IA.
# JC 05/12: «cambia el fondo de escritorio» decía «no puedo». Sin decir cuál: se abren los fondos para elegir (con una
# imagen concreta, «pon esta foto de fondo», lo piensa la IA con fondo_escritorio y su archivo). «Quítale el fondo» a
# una foto es otra cosa (archivos.quitar_fondo): aquí solo el del escritorio o la pantalla, o «cambiar el fondo» solo
FONDO_ESCRITORIO = re.compile(
    r"(?:quiero |puedes |me puedes |podrias )?(?:cambia|cambiame|cambiar|cambies|pon|ponme|poner|elige|escoge)"
    r" (?:el |otro |un )?fondo(?: nuevo)?(?: (?:de|del) (?:escritorio|pantalla|la pantalla|computador|equipo))?"
    r"|(?:abre|abreme|muestrame|ensename) (?:los|mis) fondos(?: de (?:escritorio|pantalla))?")
# JC 05/12: «¿qué inteligencia usas?» iba a la IA, que le enseñó «cómo preguntarlo»
_MODELO = (r"(?:tu |el |la )?(?:modelo|version de (?:la )?ia|ia|inteligencia artificial|inteligencia|llm|cerebro|motor de ia)"
           r"(?: local| nuev[oa])?(?: de (?:ia|lenguaje|inteligencia artificial))?(?: local)?")
_MODELO_AHORA = (r"(?: (?:ahora|ahorita|ahora mismo|en este momento|instalad[oa]|puest[oa]|cargad[oa]|en este equipo"
                 r"|aqui|local|en local))*")
# JC 27/11 (la terminal con permiso): «¿qué comandos ejecutaste hoy?» → su registro (terminal.py), sin la IA
_ORDENES_T = r"(?:comandos|ordenes|instrucciones|cosas)(?: de (?:la )?terminal| en (?:la )?terminal)?"
TERMINAL_HOY = re.compile(
    r"(?:y )?(?:dime |sabes )?(?:que|cuales) " + _ORDENES_T +
    r" (?:ejecutaste|has ejecutado|corriste|has corrido|usaste|has usado|lanzaste|pusiste|hiciste|has hecho)"
    r"(?: (?:hoy|en la terminal|en el equipo|en mi equipo|en mi computador))*"
    r"|(?:ensename|muestrame|dame|ver|abre|quiero ver) (?:el )?(?:registro|historial) de (?:la )?terminal(?: de hoy)?"
    r"|(?:ensename|muestrame|dime) (?:los |las )?" + _ORDENES_T + r" (?:de hoy|que ejecutaste(?: hoy)?)"
    r"|(?:que|cuales) " + _ORDENES_T + r" (?:se ejecutaron|se han ejecutado) hoy")
MODELO_IA = re.compile(
    r"(?:y )?(?:ahora |entonces )?(?:(?:dime|sabes|me dices) )?(?:(?:que|cual|cual es|con que|en que|sobre que)(?: es)? )?"
    + _MODELO + r" (?:tienes|usas|eres|estas usando|utilizas|funcionas|corres|manejas|te mueve|estas corriendo"
    r"|estas trabajando|trabajas|esta usando markai|usa markai|tiene markai|usa este equipo|tiene este equipo|hay"
    r"|estas utilizando|es (?:el|la) que (?:tienes|usas|estas usando))" + _MODELO_AHORA +
    r"|(?:y )?(?:ahora )?(?:cual es )?tu (?:modelo|ia|cerebro)(?: de (?:ia|lenguaje))?(?: local)?"
    # amigo 02/12: el dictado oyó «¿qué día estás usando?» por «qué IA»: un día no se «usa» ni se «tiene» así
    r"|(?:y )?(?:ahora )?(?:que|cual) dia(?: local)? (?:estas usando|usas|tienes|utilizas|estas utilizando)"
    + _MODELO_AHORA +
    r"|(?:y )?(?:ahora )?(?:con|en|sobre) que (?:ia|modelo|inteligencia artificial) (?:funcionas|trabajas|corres"
    r"|estas hech[oa]|estas trabajando|estas funcionando)" + _MODELO_AHORA +
    r"|(?:tu )?eres (?:gemini|groq|chatgpt|gpt|claude|qwen|llama|deepseek)"
    r"|(?:y )?(?:ahora )?que (?:ia|modelo) (?:esta|estas) (?:usando|funcionando|corriendo)" + _MODELO_AHORA +
    r"|(?:y )?(?:dime |sabes )?(?:como se llama|cual es el nombre de|el nombre de) (?:tu|el|la) (?:modelo|ia"
    r"|inteligencia artificial)(?: que (?:tienes|usas|estas usando))?" + _MODELO_AHORA +
    r"|dime el nombre (?:del|de la|de tu) (?:modelo|ia|inteligencia artificial)" + _MODELO_AHORA +
    r"|(?:y )?(?:ya )?tienes (?:el|la) (?:modelo|ia) nuev[oa]")


def corregir(t):
    """«ciera las decargas» → «cierra las descargas» (None si no hay nada que cambiar)."""
    import difflib
    palabras, cambio = t.split(), False
    for i, p in enumerate(palabras):
        if len(p) < 4 or p in VOCABULARIO or p in NO_CORREGIR or not p.isalpha():
            continue
        cerca = difflib.get_close_matches(p, VOCABULARIO, n=1, cutoff=0.78)
        if cerca:
            palabras[i], cambio = cerca[0], True
    return " ".join(palabras) if cambio else None


# JC 20/11: «abre la imagen de Michael Jordan» (recién bajada a Imágenes) → la IA contestó «no puedo abrir archivos
# locales». Abrir lo suyo es básico: el nombre como lo dice; el núcleo busca el archivo parecido (archivo_parecido) en
# lo último que hizo o vio y en sus carpetas. Sin nombre («ábreme la foto que bajaste»): lo último que vio o hizo.
# Vídeos y canciones no: «abre el video de Shakira» es YouTube.
ABRE_ARCHIVO = re.compile(
    r"(?:y )?(?:abre|abreme|abrir|abrirme|muestrame|ensename|mostrar|mostrarme|dejame ver|quiero ver|pon en pantalla"
    r"|ponme en pantalla)(?: otra vez| de nuevo)?(?: (?:la|el|mi|esa|esta|ese|este|aquella|aquel))?"
    r" (?P<tipo>imagen|foto|fotografia|documento|archivo|fichero|pdf|carta|hoja de calculo|presentacion|dibujo)"
    r"(?: (?:que se llama|llamad[oa]|de nombre|con el nombre(?: de)?|del|de la|de los|de las|de|sobre|con))?"
    r"(?: (?P<n>.{2,60}?))?(?: por favor| ya)?")
_RECIEN = re.compile(r"(?:que )?(?:(?:me )?(?:acabas de |acabaste de )?(?:descargaste|bajaste|descargar|bajar|hiciste"
                     r"|hacer|creaste|crear|guardaste|guardar|escaneaste|escanear|trajiste|traer|editaste|editar)"
                     r"|(?:nueva|ultima|de ahora|de antes|recien \w+))(?: (?:de|del|en) .*)?")


IMPRESORA_NO_SALE = re.compile(
    r"(?:(?:oye|mira|ayuda|ayudame) )?(?:la|mi) impresora (?:no (?:imprime|sirve|funciona|saca nada|termina|responde)"
    r"|(?:esta|sigue|se quedo) (?:imprimiendo|pegada|atascada|trabada|bloqueada)(?: (?:pero|y) no (?:termina|sale nada"
    r"|imprime|saca nada))?|no me (?:imprime|saca nada)|dice que imprime pero no sale nada)"
    r"|(?:no (?:sale|salio) nada (?:de|por) la impresora|no imprime(?: nada)?|revisa la impresora"
    r"|que (?:le )?pasa (?:con|a) la impresora|por que no imprime(?: la impresora)?)")


CIERRA_VENTANAS = re.compile(
    r"(?:y )?(?:cierra|cierrame|cerrar|cierre|cierralas)(?: (?:ya|tambien))?"
    r" (?:(?:todas )?(?:las|mis) ventanas(?: (?:abiertas|que (?:tengo|hay)(?: abiertas)?))?(?: de (?P<de>.{2,40}?))?"
    r"|todas(?: las ventanas)?|todo(?: lo que (?:tengo|hay) abierto| lo abierto)?"
    r"|(?P<una>(?:esa|esta|la|la ultima) ventana(?: de (?:delante|adelante|enfrente|arriba))?|la de (?:delante|adelante)))"
    r"(?: por favor| ya)?")


def abrir_archivo(t):
    """«abre la imagen de Michael Jordan» → archivos.abrir con el nombre tal cual (o "" si es lo último)."""
    m = ABRE_ARCHIVO.fullmatch(t)
    if not m:
        return None
    nombre = (m.group("n") or "").strip()
    if nombre in CARPETAS or rutas.normal(nombre) in ("mis carpetas", "carpeta", "carpetas"):
        return None   # «abre el archivo de descargas»: eso es una carpeta (CARPETA)
    if not nombre or _RECIEN.fullmatch(nombre):
        nombre = ""
    return ("hacer", "archivos", "abrir", {"archivo": nombre, "tipo": m.group("tipo")})


# Amigo 02/12: lo mismo dicho con muletillas («y tú qué IA usas», «oye, qué hora es», «… tú?») no entraba por su
# ruta y la IA se lo inventaba. Solo se quitan muletillas que no cambian el sentido (nunca «no», «ya», «también»)
_MULETILLA_ANTES = re.compile(r"^(?:oye|bueno|a ver|dime una cosa|dime algo|una pregunta|una cosa|markai|por favor|porfa"
                              r"|y tu(?= (?:que|cual|cuales|como|cuanto|cuanta|cuantos|cuantas|donde|cuando|quien"
                              r"|sabes|puedes|tienes|usas|eres|me)\b))\s+")
_MULETILLA_DESPUES = re.compile(r"\s+(?:tu|por favor|porfa|ahora|markai|oye)$")


def sin_muletillas(texto):
    """«y tú qué IA usas tú?» → «que ia usas» (None si no había nada que quitar)."""
    t = rutas.normal(str(texto))
    antes = None
    while t != antes:
        antes = t
        t = _MULETILLA_ANTES.sub("", t).strip()
        t = _MULETILLA_DESPUES.sub("", t).strip()
    return t if t and t != rutas.normal(str(texto)) else None


def buscar(texto, ahora=None, _limpio=False):
    r = _buscar_todo(texto, ahora)
    if r is None and not _limpio:
        limpio = sin_muletillas(texto)   # solo si lo dicho tal cual no entró: nada de lo que ya funciona cambia
        if limpio:
            r = buscar(limpio, ahora, _limpio=True)
    return r


def _buscar_todo(texto, ahora=None):
    # «Markai, anota pan en la lista» escrito: el nombre delante no es parte de la orden (rutas.normal ya lo quitaba,
    # pero la secretaria y la ficha leen el texto tal cual y no lo entendían)
    sin_nombre = SIN_MARKAI.sub("", str(texto), count=1)
    texto = sin_nombre if sin_nombre.strip(" ,.;:!¡¿?") else texto
    con_cifras = cifras_en_palabras(texto)   # «gasté veinte mil en taxi», «tengo cuarenta y dos años», «a las seis»
    if con_cifras != texto:
        r = _buscar(con_cifras, ahora)
        if r is not None:
            return r
    r = _buscar(texto, ahora)
    if r is not None:
        return r
    arreglado = corregir(rutas.normal(texto))
    if arreglado:
        r = _buscar(arreglado, ahora)
        # solo órdenes (nada de apuntar gastos o contestar con una frase hecha por una palabra adivinada)
        # ni tocar archivos por una palabra adivinada (revisión 16/11: «pasa la foto a la memoria» copiaba Imágenes
        # entera; «pasa el documento a pdf» convertía «documentos»): con archivos, solo abrir, mirar o buscar
        if r is not None and r[0] in ("hacer", "parar", "configurar", "probar_micro", "conectar_ia", "conectar_correo") \
                and not (r[0] == "hacer" and r[1] == "secretaria") \
                and not (r[0] == "hacer" and r[1] == "archivos" and r[2] not in ("abrir", "listar", "buscar")):
            return r
    return None


def _respaldo(t):
    """JC 24/11: «haz una copia de mis cosas en la memoria», «empareja mi celular», «vuelve como estaba antes de
    instalar los controladores» (copias.py, celular.py, fotos_sistema.py)."""
    import celular
    import copias
    import equipos
    import fotos_sistema
    # JC 25/11: «conecta este computador con mi otro computador» (equipos.py, solo por aquí: la IA no lo ve)
    return copias.entender(t) or celular.entender(t) or fotos_sistema.entender(t) or equipos.entender(t)


def _buscar(texto, ahora=None):
    t = rutas.normal(texto)
    if not t:
        return None
    if TERMINAL_HOY.fullmatch(t):   # JC 27/11: lo que ejecutó hoy en la terminal (su registro, sin la IA)
        return ("terminal_hoy",)
    if PARAR.fullmatch(t):
        return ("parar",)
    if REPITE.fullmatch(t):   # JC 01/12 (2912e): lo último que dijo, otra vez
        return ("repetir_ultimo",)
    # JC 26/11 «Markai aprende»: rutinas que le enseña, nombres que le corrige y costumbres (aprende.py). Va pronto: el
    # nombre de una rutina no pisa ninguna frase del sistema (se comprueba al enseñarla), así que no le quita nada a nadie
    r = aprende.entender(texto)
    if r:
        return r
    if MICRO.fullmatch(t):
        return ("probar_micro",)
    g = bienvenida.entender(t)   # JC 26/11: «guía», «enséñame la bienvenida otra vez», «no más consejos» (bienvenida.py)
    if g:
        return ("guia", g)
    if DICTADO_LOCAL_SI.fullmatch(t):
        return ("dictado_local", True)
    if DICTADO_LOCAL_NO.fullmatch(t):
        return ("dictado_local", False)
    for patron, cual in ((VOZ_NATURAL, "natural"), (VOZ_SENCILLA, "voz_rapida"), (VOZ_AUTO, "auto"),
                         (VOZ_CUAL, "cual"), (VOZ_CALLADA, "callada"), (VOZ_HABLA, "habla"), (VOZ_LENTA, "lenta"),
                         (VOZ_RAPIDA, "rapida"), (VOZ_NORMAL, "normal")):
        if patron.fullmatch(t):
            return ("voz_ajuste", cual)
    if VOZ_PREGUNTA.search(t) and len(t.split()) <= 12 and not VOZ_ORDEN.search(t):   # JC 02/12: cualquier forma
        return ("voz_ajuste", "cual")
    if PALABRA_SI.fullmatch(t):
        return ("palabra", True)
    if PALABRA_NO.fullmatch(t):
        return ("palabra", False)
    if CONFIGURAR.fullmatch(t):
        return ("configurar",)
    m = PROTECTOR.fullmatch(t)
    if m:
        return ("protector", m.group("cual") or m.group("cual2") or ("?" if m.group("lista") else None))
    m = TAMANO.fullmatch(t)
    if m:   # JC 22/11: «hazlo todo más pequeño» (tamano.py)
        return ("tamano", "menos" if m.group("menos") else "mas" if m.group("mas") else "normal")
    if FONDO_ESCRITORIO.fullmatch(t):   # JC 05/12: «cambia el fondo de escritorio» → «no puedo»
        return ("hacer", "sistema", "fondo_escritorio", {})
    m = TEMA.fullmatch(t)
    if m:   # lupa 30/11: el tema, nunca «oscuro» en YouTube
        return ("hacer", "sistema", "tema",
                {"que": "claro" if re.match(r"clar|blanc|dia|de dia|diurno", m.group("m")) else "oscuro"})
    r = dock.entender(t)   # JC 27/11: «pon la calculadora en el dock», «quita Firefox del dock» (dock.py)
    if r:
        return r
    r = _respaldo(t)   # JC 24/11: copias de seguridad, el celular y la foto del sistema (sus módulos)
    if r:
        return r
    m = CARPETA.fullmatch(t)
    if m:  # Asus 10/11: «abre documentos» no encontraba nada
        c = m.group("c") or "mi carpeta"
        nombre = {"fotos": "imagenes", "mis archivos": ".", "archivos": ".", "carpeta personal": ".", "mi carpeta": "."}.get(c, c)
        return ("hacer", "archivos", "abrir", {"archivo": nombre})
    if PAPELERA_ABRE.fullmatch(t):
        return ("hacer", "archivos", "abrir", {"archivo": "papelera"})
    if PAPELERA_VACIA.fullmatch(t):
        return ("hacer", "archivos", "vaciar_papelera", {})
    m = next((x for x in (p.fullmatch(t) for p in VACIAR_CARPETA) if x), None)
    if m:
        return ("hacer", "archivos", "vaciar_carpeta", {"carpeta": m.group("c")})
    r = abrir_archivo(t)
    if r:
        return r
    m = BUSCA_RECIENTE.fullmatch(t) or re.fullmatch(r"(?P<resto>(?:el|la|los|las|mi|mis) (?:ultim[oa]s?|mas recientes?)"
                                                     r" .+?)(?: por favor)?", t)
    if m and _TIPO_ARCHIVO.search(m.group("resto")) and _FECHA_ARCHIVO.search(m.group("resto")):
        # lupa 30/11: «búscame el documento de ayer», «el último PDF»: con fecha y tipo (herramientas.buscar)
        return ("hacer", "archivos", "buscar", {"texto": m.group("resto").strip()})
    if IMPRESORA_NO_SALE.fullmatch(t):   # JC 20/11: diagnosticar la cola de verdad
        return ("hacer", "equipo", "impresora", {"que": "revisar"})
    m = CIERRA_VENTANAS.fullmatch(t)
    if m:   # JC 20/11: «cierra todas las ventanas» → «no tengo ninguna abierta»
        n = (m.group("de") or "").strip()
        return ("hacer", "apps", "cerrar_ventanas", {"nombre": n if n else "" if m.group("una") else "todas"})
    # lupa 30/11: el temporizador, «¿cuánto falta?» y quitarlo (antes «quita el temporizador» → «no tienes recordatorios»)
    if TEMPORIZADORES.fullmatch(t):
        return ("hacer", "sistema", "temporizadores", {})
    m = QUITAR_TEMPORIZADOR.fullmatch(t)
    if m:
        return ("hacer", "sistema", "quitar_temporizador",
                {"que": "todos" if re.search(r"\btodos\b", t) else (m.group("que") or "").strip()})
    # lupa 30/11: quitar o mover una cita (con sus avisos)
    m = MOVER_CITA.fullmatch(t)
    if m:
        return ("hacer", "secretaria", "mover_cita", {"que": f"{m.group('tipo')} {m.group('que') or ''}".strip(),
                                                      "cuando": m.group("cuando")})
    m = QUITAR_CITA.fullmatch(t)
    if m:
        return ("hacer", "secretaria", "quitar_cita", {"que": f"{m.group('tipo')} {m.group('que') or ''}".strip()})
    # Fase 1: «cada lunes a las 8 recuérdame…» antes que el recordatorio de una vez (que lo pondría solo una vez)
    r = repetir.entender(texto)
    if r:
        return r
    r = recordatorio(texto, ahora) or alarma(t, ahora)  # antes que NUNCA: «recuérdame comprar regalos» no es una compra
    if r:
        return r
    r = perfil.entender(texto) or de_la_fase1(texto)   # Fase 1: su ficha, WhatsApp, comprimidos, documentos y fotos
    if r:
        return r
    if RESUMEN_YA.fullmatch(t):   # JC 25/11: «dame el brief de hoy», «qué tengo hoy» → el resumen de la mañana, ya
        return ("hacer", "sistema", "resumen", {"hora": "ya"})
    r = de_secretaria(texto, ahora)  # también antes que NUNCA: «gasté 50 mil en compras» solo se apunta
    if r:
        return r
    r = cuenta.entender(t, texto)   # JC 29/11: «¿cómo creo una cuenta para un empleado?», «a José déjale instalar programas…»
    if r:
        if r[0] == "decir_cuenta":   # revisión 29/11: los pasos en pantalla; en voz, una frase
            return ("decir", frases.respuesta("cuenta_empleado"), None, "voz", frases.respuesta("cuenta_empleado_voz"))
        if r[0] == "decir_admin":    # «pon a José como administrador»: eso se hace en Preferencias del sistema
            return ("decir", frases.respuesta("cuenta_admin"), None)
        if r[0] == "decir_porque":   # una cuenta estándar: «¿por qué no puedo instalar…?»
            return ("decir", r[1], None)
        return r
    for patron, clave in NUNCA:
        if patron.search(t) and not (clave == "nunca_pagar" and NO_ES_PAGO.match(t)):
            return ("decir", frases.respuesta(clave), None)
    if CONTROLADORES.fullmatch(t) or CONTROLADOR_DE.fullmatch(t):
        return ("hacer", "equipo", "controladores", {})
    r = del_tecnico(t)
    if r:
        return r
    m = PROGRAMA.fullmatch(t)
    if m:
        return ("hacer", "paquetes", "buscar", {"nombre": m.group(1)})
    r = de_mirar_equipo(t)   # JC 02/12: antes que ESTADO («¿qué gasta tanta memoria?» no es cuánta queda)
    if r:
        return r
    m = ESTADO.fullmatch(t)
    if m:
        que = m.group(1) or m.group(2)
        return ("hacer", "sistema", "estado", {"que": "disco" if que in ("disco", "espacio") else "memoria"})
    for patron, que in HARDWARE:
        if patron.fullmatch(t) and PREGUNTA_HW.search(t) and not CONTROLADORES.fullmatch(t) \
                and not re.search(r"\binstala|\bdescarga|\bactualiza|\bpon\b|\bquita", t):
            return ("hacer", "sistema", "estado", {"que": que})
    for patron, accion in EQUIPO:
        if patron.fullmatch(t):
            return ("hacer", "sistema", accion, {})
    if MODELO_IA.fullmatch(t):   # JC 19/11: «¿qué modelo tienes?» → el de verdad (puente), no vaguedades
        return ("modelo_ia",)
    r = gasto.entender(t)   # «¿cuánto llevo gastado en la IA?», «ponle un tope de 20 dólares», «usa Sonnet…»
    if r:
        return r
    r = clima(t)   # JC 19/11: el clima, directo (nunca «¿lo hago?» ni lo que dice Wikipedia de la ciudad)
    if r:
        return r
    m = INSTALAR.fullmatch(t)
    if m and m.group(1) and m.group(1).startswith("instal") and catalogo.no_se_instala(m.group(3)):
        # JC 03/12 (Asus 2912g): «instala DaVinci Resolve», «instala Office»: lo que no se puede instalar, directo a
        # «instalar», que el núcleo contesta a la primera con su porqué y uno parecido (catalogo.NO_SE_INSTALA)
        return ("hacer", "paquetes", "instalar", {"nombre": m.group(3)})
    m2 = INSTALAR_PROGRAMA.fullmatch(t)
    if m2 and catalogo.no_se_instala(m2.group(1)):
        return ("hacer", "paquetes", "instalar", {"nombre": m2.group(1)})
    if m and m.group(1) and fuentes_oficiales.de_nombre(m.group(3)):
        # VM 2912c (30/11): «instala google chrome» iba a la IA (la del equipo tardaba minutos) antes de llegar a la
        # receta oficial; directo a «instalar», que el núcleo cambia por la fuente de su fabricante con su «sí»
        return ("hacer", "paquetes", "instalar", {"nombre": m.group(3)})
    oido = catalogo.oido(m.group(3)) if m else None   # JC 04/12: «quita BLC» / «uve ele ce» es VLC
    if oido:
        return ("hacer", "paquetes", "instalar" if m.group(1) else "quitar", {"nombre": catalogo.paquete_de(oido)})
    m = INSTALAR_PROGRAMA.fullmatch(t)
    if m and programa_pedido(m.group(1)):
        return ("hacer", "paquetes", "instalar", {"nombre": m.group(1)})
    m = DESINSTALAR_PROGRAMA.fullmatch(t)
    if m and programa_pedido(m.group(1)):
        return ("hacer", "paquetes", "quitar", {"nombre": m.group(1)})
    for patron, clave, grabada in YA_ESCRITAS:
        if patron.fullmatch(t):
            if clave in CON_GUIA:   # JC 26/11: además de la respuesta, la guía con ejemplos que se tocan
                return ("decir", frases.respuesta(clave), grabada, "guia")
            return ("decir", frases.respuesta(clave), grabada)
    m = RESUMEN.fullmatch(t)
    if m:
        if m.group("quitar"):
            return ("hacer", "sistema", "resumen", {"hora": "no"})
        if not RESUMEN_PROGRAMA.search(t):
            # JC 25/11: «dame un resumen» (sin «cada mañana», «todos los días» ni hora) lo da ya; no programa nada
            clima_dicho = (m.group("clima") or m.group("clima1") or "").strip()
            return ("hacer", "sistema", "resumen", {"hora": "ya", **({"que": clima_dicho} if clima_dicho else {})})
        # el resumen es de la mañana: «cada mañana a las 6» son las 6 a. m. (antes salían las 6 p. m.)
        h = fechas.hora(m.group("cuando") or "", madrugar=True) or (8, 0)
        clima_dicho = (m.group("clima") or m.group("clima1") or "").strip()
        return ("hacer", "sistema", "resumen", {"hora": f"{h[0]:02d}:{h[1]:02d}", **({"que": clima_dicho} if clima_dicho else {})})
    if re.fullmatch(r"(?:(?:que|cuales|tengo|hay)(?: son)?)?(?: ?mis| ?los)? ?recordatorios(?: tengo| hay| pendientes)?"
                    r"|(?:dime|muestrame|ensename|lee|leeme) (?:mis |los )?recordatorios(?: pendientes)?", t):
        return ("hacer", "sistema", "recordatorios", {})
    m = CONECTAR_CORREO.fullmatch(t)
    if m:
        return ("conectar_correo", m.group(1) or "")
    if LEER_CORREO.fullmatch(t):
        return ("hacer", "comunicar", "leer", {})
    # JC 13/11: su voz de ElevenLabs
    if re.fullmatch(r"(?:conecta|conectame|conectar|activa|pon|ponme|usa|usar|quiero usar|quiero conectar|configura)"
                    r"(?: mi| la| tu)?(?: voz| cuenta| clave| api| llave)?(?: de| del| con)? ?(?:eleven ?labs|11 ?labs)"
                    r"(?: por favor)?", t):
        return ("conectar_ia", "elevenlabs")
    # Asus 13/11: «vuelve a abrir Groq» no lo entendía (la página de la clave se había cerrado)
    if re.fullmatch(r"(?:(?:vuelve|vuelvas) a |otra vez |de nuevo )?(?:abre|abreme|abrir|abras|abra)(?: otra vez| de nuevo)?"
                    r"(?: la pagina| la web| el sitio| la clave)?(?: de| del)? (?:groq|grog|groc)(?: otra vez| de nuevo)?", t):
        return ("conectar_ia", "groq")
    m = CONECTAR_IA.fullmatch(t)
    if m:
        return ("conectar_ia", conectar.proveedor_de(m.group(1) or m.group(2) or ""))
    m = IA_NOMBRE.search(t)
    if m and len(t.split()) <= 9 and (IA_VERBO.search(t) or t == m.group(1)) and not IA_NO.search(t) \
            and not re.match(r"(que|como|cual|por que|quien)\b", t):  # «pon chatgpt», «borra la clave…»: no
        return ("conectar_ia", conectar.proveedor_de(m.group(1)))
    m = ABRIR_SITIO.fullmatch(t)
    if m and not frenos.programa_instalado(m.group(1)):  # Spotify instalado: el programa; si no, la web
        return ("hacer", "web", "abrir", {"url": SITIOS[m.group(1)]})
    m = ABRIR_WEB.fullmatch(t)
    if m and len(m.group(1).split()) <= 4 and not frenos.programa_instalado(m.group(1)):
        recordada = webs.recordada(m.group(1))
        if recordada:
            return ("hacer", "web", "abrir", {"url": recordada})
        varias = webs.candidatas(m.group(1))
        arreglado = corregir(t) if varias else None
        if varias and not (arreglado and ABRIR_SITIO.fullmatch(arreglado)):   # «abre youtbe»: es YouTube, sin dudar
            if len(varias) == 1:   # JC 24/11: la entiende → se abre directo y se recuerda (sin «¿abro…?»)
                return ("web_parecida", webs.normal(m.group(1)), varias[0][1], varias[0][0])
            return ("web_duda", webs.normal(m.group(1)), varias)   # duda de verdad: las enseña para elegir
    m = EN_GOOGLE.fullmatch(t)
    if m:
        return ("hacer", "web", "abrir", {"url": "https://www.google.com/search?q=" + urllib.parse.quote(m.group(1) or m.group(2))})
    r = medios(t)
    if r:
        return r
    ruta = rutas.buscar(texto, ahora)
    if ruta is None:
        return None
    if ruta[0] == "decir":
        return ("decir", ruta[1], None)
    _, herramienta, args, _ = ruta
    if herramienta == "deshacer":
        return ("deshacer",)
    if herramienta not in A_V3:
        return None
    args = dict(args)
    if herramienta == "bateria":
        args = {"que": "bateria"}
    if "accion" in args:  # en v2 «accion» era subir/bajar; en v3 ese campo es el verbo de la herramienta
        args["modo"] = args.pop("accion")
    return ("hacer", *A_V3[herramienta], dict(args))


# ══════════ Fase 1 (JC 16/11): WhatsApp, comprimidos, documentos y fotos, sin IA ══════════
_WA = r"(?:whatsapp|whatsap|wasap|wasa|guasap|wpp|wsp)"
_DI = r"(?:,|:)?(?: (?:que|diciendo(?:le)?(?: que)?|dile que|y dile que|:)\s*(?P<t>.+))?"
WHATSAPP = [re.compile(p) for p in (
    rf"(?:abre|abreme|abrir|muestrame)(?: el)? chat (?:de|con) (?P<p>.+?) (?:en|por|de|del) (?:el )?{_WA}",
    rf"(?:abre|abreme)(?: el)? {_WA} (?:de|con) (?P<p>.+?)",
    rf"(?:escribele|escribirle|escribe|mandale|manda|enviale|envia|dile)(?: un mensaje| un {_WA}| el mensaje)?"
    rf" (?:a |al )(?P<p>.+?) (?:por|en|al|de|del) {_WA}{_DI}",
    rf"(?:escribele|mandale|manda|enviale|envia)(?:le)? (?:un )?{_WA} (?:a|al) (?P<p>.+?){_DI}",
    rf"(?:por|en) {_WA},? (?:escribele|mandale|dile) (?:a|al) (?P<p>.+?)(?:,|:)? (?:que )?(?P<t>.+)",
)]
_NOMBRE_ZIP = r"(?P<a>[^ ].{0,80}?)"
COMPRIME = re.compile(r"(?:comprime|comprimeme|comprimir|zipea|pon en un zip|mete en un zip|hazme un zip (?:de|con)"
                      r"|haz un zip (?:de|con))(?: la carpeta| el archivo| mi carpeta| mis| mi| la| el| los| las)?"
                      r"(?: de)? (?P<c>.+?)(?: en (?:un )?zip)?(?: por favor)?")
DESCOMPRIME_ULTIMO = re.compile(r"(?:descomprime|descomprimeme|descomprimir|extrae|extraeme|abre y descomprime|unzip)"
                                r"(?: el| ese| este| lo del)? (?:zip|comprimido|archivo comprimido|archivo zip)"
                                r"(?: que (?:descargue|baje|me llego))?(?: de (?:descargas|internet))?(?: por favor)?")
DESCOMPRIME = re.compile(r"(?P<v>descomprime|descomprimeme|descomprimir|extrae|extraeme|unzip)(?: el archivo| el zip| el"
                         r" comprimido| la carpeta comprimida)?(?: de)? " + _NOMBRE_ZIP + r"(?: por favor)?")
CONVIERTE = re.compile(r"(?:pasa|pasame|convierte|convierteme|exporta|exportame|guarda)(?: el archivo| el documento"
                       r"| la foto| la imagen| la hoja)? (?P<a>.+?) (?:a|en|como) (?:un |una )?(?:archivo )?"
                       r"(?P<f>pdf|word|docx|odt|jpg|jpeg|png)(?: por favor)?")
FOTO_REDUCE = re.compile(r"(?:achica|achicame|reduce|reduceme|comprime|comprimeme|baja el tamano de|bajale el tamano a"
                         r"|hazme mas pequena|haz mas pequena|disminuye el tamano de)(?: la| esta| esa| mi)?"
                         r" (?:foto|imagen|fotico|fotografia)(?: de| llamada)?(?: (?P<a>.+?))?"
                         r"(?: (?:a|para) (?P<px>\d{3,4})(?: pixeles| px)?)?(?: por favor)?")
FOTO_GIRA = re.compile(r"(?:gira|girame|rota|rotame|voltea|volteame|endereza)(?: la| esta| esa| mi)?"
                       r" (?:foto|imagen|fotico|fotografia)(?: de| llamada)?(?: (?P<a>.+?))?"
                       r"(?: (?:a la|hacia la) (?P<d>derecha|izquierda)| (?P<d2>180|media vuelta|al reves))?(?: por favor)?")
# JC 19/11: «busca y descarga una imagen de Michael Jordan» traía información. Bajar (descarga, bájame, consígueme)
# vale con cualquier artículo; buscar o pedir («busca una imagen de…», «dame una foto de…») solo con «una» o «de
# internet»: «busca la foto de la playa» o «mis fotos de…» son archivos suyos
_BAJA = r"(?:descarga|descargame|descargar|baja|bajame|bajar|consigue|consigueme|consiguele|trae|traeme)"
_PIDE = r"(?:busca|buscame|buscar|encuentra|encuentrame|quiero|necesito|dame|muestrame|ensename)"
IMAGEN_WEB = re.compile(rf"(?P<v1>{_PIDE}|{_BAJA})(?: y (?P<v2>{_PIDE}|{_BAJA}))?(?:me)?(?: de internet)?"
                        r" (?P<art>una |un |la |alguna |unas |algunas )?(?:imagen|imagenes|foto|fotos|fotografia|fotico)"
                        r" (?:de |del |sobre |con )(?P<q>.+?)(?P<i> (?:de|en) internet)?(?: por favor)?")
FONDO = re.compile(r"(?:quita|quitale|quitar|quitarle|borra|borrale|elimina|eliminale|saca|sacale)(?: el)? fondo"
                   r" (?:a|de|del) (?:la |esta |esa |mi )?(?:foto |imagen |archivo )?(?P<a>.+?)(?: por favor)?")
_SOLO_PRONOMBRE = re.compile(r"(?:esta|esa|este|ese|eso|esto|lo|la|el)?(?: carpeta| archivo| documento| foto| imagen)?")


def _con_tildes(original, m, g):
    return original[m.start(g):m.end(g)].strip(" ,.:;«»\"'") if m.group(g) else ""


def _archivo_dicho(nombre, sufijos=()):
    """«fotos.zip», «la factura» → la ruta dentro de su carpeta (mira en la casa, Descargas, Escritorio, Documentos e
    Imágenes, sin mayúsculas ni tildes; sin extensión vale si solo hay uno). Si no lo encuentra, tal cual: la
    herramienta dirá que no está y qué hay."""
    import herramientas
    casa = herramientas.TRABAJO.resolve()
    buscado = re.sub(r"^(?:el|la|los|las|mi|mis)\s+", "", nombre.strip(), flags=re.I)
    if "/" in buscado or not buscado:
        return buscado
    for clave in (None, "DOWNLOAD", "DESKTOP", "DOCUMENTS", "PICTURES"):
        sitio = herramientas._carpeta_xdg(casa, clave) if clave else "."
        if sitio is None:
            continue
        carpeta = casa / sitio
        try:
            hijos = [p for p in carpeta.iterdir() if p.is_file() and not p.name.startswith(".")]
        except OSError:
            continue
        iguales = [p for p in hijos if herramientas._simple(p.name) == herramientas._simple(buscado)]
        if not iguales:
            iguales = [p for p in hijos if herramientas._simple(p.stem) == herramientas._simple(buscado)
                       and (not sufijos or p.suffix.lower() in sufijos)]
        if len(iguales) == 1:
            return str(iguales[0].relative_to(casa))
    return buscado


def _ultimo_zip():
    """El .zip más nuevo de Descargas («descomprime el zip que bajé»)."""
    import herramientas
    casa = herramientas.TRABAJO.resolve()
    sitio = herramientas._carpeta_xdg(casa, "DOWNLOAD")
    if not sitio:
        return None
    try:
        zips = [p for p in (casa / sitio).iterdir() if p.suffix.lower() == ".zip" and p.is_file()]
    except OSError:
        return None
    return str(max(zips, key=lambda p: p.stat().st_mtime).relative_to(casa)) if zips else None


def de_la_fase1(texto):
    original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(texto))).strip(" ¿?¡!.")
    # sin tildes y con la ñ como n (revisión 16/11: «pequeña», «tamaño» no casaban): una letra por letra, así los
    # trozos se sacan del original con sus tildes
    sin = "".join(unicodedata.normalize("NFD", c)[0] for c in original).lower()
    if len(sin) > 400:
        return None
    for patron in WHATSAPP:
        m = patron.fullmatch(sin)
        if m:
            para = _con_tildes(original, m, "p")
            mensaje = _con_tildes(original, m, "t") if "t" in m.groupdict() else ""
            if not para or len(para.split()) > 5:
                return None
            args = {"para": para}
            if mensaje:
                args["texto"] = mensaje[:1].upper() + mensaje[1:]
            return ("hacer", "comunicar", "whatsapp", args)
    m = IMAGEN_WEB.fullmatch(sin)
    if m and (re.fullmatch(_BAJA, m.group("v1")) or (m.group("v2") and re.fullmatch(_BAJA, m.group("v2")))
              or (m.group("art") or "").strip() in ("una", "un", "alguna", "unas", "algunas") or m.group("i")) \
            and not re.match(r"(?:mi|mis|tu|tus|su|sus)\b", m.group("q")):
        que = _con_tildes(original, m, "q")
        # JC 07/12: «…de Spider-Man y ponla de fondo»: lo de buscar es «Spider-Man»; ponerla de fondo lo hace el núcleo
        # al bajarla (nucleo.PIDE_DE_FONDO), con el texto entero
        que = re.sub(r",?\s+y\s+(?:p[oó]n|col[oó]c|[uú]s|d[eé]j|establ|camb)\w*\b.*\b(?:fondo|(?:de|como) (?:escritorio|pantalla))\b.*$", "",
                     que or "", flags=re.I).strip()
        if que and len(que.split()) <= 8:
            return ("hacer", "web", "imagen", {"consulta": que})
    if re.fullmatch(r"(?:quitale|quitarle|quita|borrale|eliminale|sacale)(?: el)? fondo(?: a (?:la|esta|esa) (?:foto|imagen))?"
                    r"(?: por favor)?", sin):
        return ("hacer", "archivos", "quitar_fondo", {})   # sin foto delante (núcleo._contexto_fase1): «¿a cuál?»
    m = FONDO.fullmatch(sin)
    # revisión 19/11: «quita el fondo de pantalla» es el del escritorio, no recortar una foto
    if m and not _SOLO_PRONOMBRE.fullmatch(m.group("a")) \
            and not re.fullmatch(r"(?:la |el |mi )?(?:pantalla|escritorio)(?: .*)?", m.group("a")):
        return ("hacer", "archivos", "quitar_fondo",
                {"archivo": _archivo_dicho(_con_tildes(original, m, "a"), (".jpg", ".jpeg", ".png", ".webp", ".heic"))})
    m = FOTO_REDUCE.fullmatch(sin)
    if m and m.group("a") and not _SOLO_PRONOMBRE.fullmatch(m.group("a")):
        args = {"archivo": _archivo_dicho(_con_tildes(original, m, "a"), (".jpg", ".jpeg", ".png", ".webp", ".heic"))}
        if m.group("px"):
            args["texto"] = m.group("px")
        return ("hacer", "archivos", "reducir_foto", args)
    m = FOTO_GIRA.fullmatch(sin)
    if m and m.group("a") and not _SOLO_PRONOMBRE.fullmatch(m.group("a")):
        args = {"archivo": _archivo_dicho(_con_tildes(original, m, "a"), (".jpg", ".jpeg", ".png", ".webp", ".heic"))}
        sentido = m.group("d") or m.group("d2") or "derecha"
        args["grados"] = {"derecha": "90", "izquierda": "-90"}.get(sentido, "180")
        return ("hacer", "archivos", "girar_foto", args)
    if DESCOMPRIME_ULTIMO.fullmatch(sin):
        ultimo = _ultimo_zip()
        return ("hacer", "archivos", "descomprimir", {"archivo": ultimo}) if ultimo else None
    m = DESCOMPRIME.fullmatch(sin)
    if m and m.group("v").startswith("extrae") and (not re.search(r"\bzip\b|\.zip\b|comprimid", sin)
                                                    or re.search(r"\b(?:memoria|usb|pendrive|llave|disco)\b", sin)):
        m = None   # «extrae la memoria» es sacarla; «extrae el texto de la factura» no es un .zip (revisión 16/11)
    if m and not _SOLO_PRONOMBRE.fullmatch(m.group("a")):
        return ("hacer", "archivos", "descomprimir", {"archivo": _archivo_dicho(_con_tildes(original, m, "a"), (".zip",))})
    m = COMPRIME.fullmatch(sin)
    if m and not _SOLO_PRONOMBRE.fullmatch(m.group("c")) and not re.match(r"(?:la |las |esta |esa )?(?:foto|imagen)", m.group("c")):
        c = m.group("c").strip()
        origen = CARPETAS.get(c.split()[-1]) if len(c.split()) <= 2 and c.split()[-1] in CARPETAS else \
            _archivo_dicho(_con_tildes(original, m, "c"))
        return ("hacer", "archivos", "comprimir", {"origen": origen})
    m = CONVIERTE.fullmatch(sin)
    if m and not _SOLO_PRONOMBRE.fullmatch(m.group("a")):
        formato = {"word": "docx", "jpeg": "jpg"}.get(m.group("f"), m.group("f"))
        return ("hacer", "archivos", "convertir", {"archivo": _archivo_dicho(_con_tildes(original, m, "a")),
                                                    "formato": formato})
    return None
