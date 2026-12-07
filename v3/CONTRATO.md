# Markai OS v3 · contrato entre piezas

El esquema aprobado por JC (01/11): https://claude.ai/artifact/SsttH2BWsoWcNHzzg8AHtB. Investigación detrás: `research_notes/Markai v3 esquema/`.
Idea guía: **el agente vivo, con el sistema detrás**. Una sola puerta (el núcleo); nada llega a la pantalla sin pasar por él; ningún error técnico llega nunca a la persona.

## Reglas para todo el código de v3
- Python 3.13 (el de Debian 13), solo biblioteca estándar salvo que se diga. Interfaz en QML (Qt 6.8 de Debian 13).
- Cada pieza es **un proceso que se queda cargado**: nada de lanzar un programa por cada frase.
- **Nada pregunta en bucle** («¿cómo vas?» cada X ms). Se avisa por eventos cuando algo cambia. En reposo, 0 % de CPU.
- Errores: dentro, todo el detalle al registro; fuera, una frase del catálogo (`v3/nucleo/frases.py`). La prueba `sin_errores_crudos` falla si a una persona le llega «Errno», «Traceback», «urlopen», «Connection», «HTTP», «None», «Exception», etc.
- Nada se da por bueno sin su prueba automática. Las pruebas viven junto al código (`prueba_*.py`) y corren con `python3 -m unittest` sin red ni micrófono (con dobles falsos).
- Textos para la persona: en español sencillo y, si son fijos, en `v3/idiomas/es.json`.
- Reutilizar lo probado de v2 copiándolo a v3 (no importar de `agente/`): `frenos.py`, `rutas.py`, `fechas.py`, `equipo.py`, `idioma.py`.

## Procesos (sesión de cada persona, servicios `systemd --user`)
| Proceso | Hace | Habla con |
|---|---|---|
| `markai-nucleo` | La puerta única: estado, cola, enrutador (rápido → nube → local), herramientas, frenos, registro | todos |
| `markai-cara` | La barra de cristal, las tarjetas, la esfera, el borde de luz (QML + layer-shell) | núcleo |
| `markai-oido` | Micrófono → «Markai» → texto en streaming | núcleo |
| `markai-voz` | Voz cargada siempre; habla frase a frase; informa del nivel para la esfera | núcleo |
| Sistema: `markai-brazo` | Root, por D-Bus y polkit: lista cerrada de verbos (paquetes, controladores, wifi, actualizar). Exige permiso de un solo uso | núcleo |
| Sistema: `markai-ia` | IA local muy pequeña (llama.cpp), solo sin red o para lo privado | núcleo (vía puente) |

## El canal: `$XDG_RUNTIME_DIR/markai/nucleo.sock`
Socket Unix, una línea JSON por mensaje (UTF-8, `\n` al final). El núcleo crea el socket al arrancar (o lo abre systemd por activación). Cada cliente se presenta con `hola`. El núcleo reenvía a cada cliente solo lo que le toca.

### Clientes → núcleo
```json
{"tipo": "hola", "soy": "cara" | "oido" | "voz" | "prueba"}
{"tipo": "pedido", "texto": "abre la calculadora", "origen": "texto" | "voz" | "palabra"}   // "palabra": dictado abierto por «Markai»
{"tipo": "oido.despierto"}                       // oyó «Markai»: la esfera reacciona ya (≤ 0,2 s)
{"tipo": "oido.parcial", "texto": "abre la cal"}  // lo que va entendiendo, para verlo en la barra
// el oído añade a «pedido» y «oido.parcial» "por_nube": true|false (25/11): true si esa frase la pasó a texto la nube
// (Groq/Gemini) y no el equipo, para que la barra lo marque. Con el ajuste "dictado_solo_equipo" nunca es true.
{"tipo": "oido.nada"}                             // se despertó pero no oyó una frase
{"tipo": "toque", "accion": "si" | "no" | "deshacer" | "parar" | "cerrar", "id": "t12"}
{"tipo": "voz.nivel", "nivel": 0.0-1.0}           // máx. 30 por segundo y solo mientras habla
{"tipo": "voz.empieza", "id": "d7"}  {"tipo": "voz.acaba", "id": "d7"}
// JC 25/11: un botón de Markai en el celular (v3/sistema/celular-boton, lo lanza KDE Connect). Solo de «soy": "celular"»
// y solo esas tres palabras: el núcleo hace un pedido fijo («dame el resumen de hoy», «para», «mis recordatorios») y la
// respuesta llega también al celular. Nunca lleva texto del celular.
{"tipo": "boton_celular", "boton": "resumen" | "para" | "recordatorios"}
```

### Núcleo → clientes
```json
{"tipo": "listo", "partes": {"rapido": true, "nube": true, "local": false, "voz": true, "oido": true}}
{"tipo": "estado", "estado": "reposo" | "escucho" | "pienso" | "trabajo" | "hablo" | "permiso"}  // con una pregunta abierta: «escucho» con el micro abierto para contestar, «pienso» al pasarlo a texto (JC 19/11)
{"tipo": "eco", "texto": "abre la calculadora", "origen": "voz"}   // tu frase, que vuela a la esfera
{"tipo": "paso", "texto": "Buscando en Documentos…"}               // lo que hace de verdad, para personas
{"tipo": "tarjeta", "id": "t12", "clase": "respuesta" | "hecho" | "pregunta" | "lista" | "progreso" | "no_entendi" | "aviso",
 "texto": "…", "detalle": ["…"], "botones": ["si", "no"] | ["deshacer"] | ["buscar", "nota", "corregir"], "progreso": 0.4,
 "qr": ["1111111001…", …]}   // opcional (JC 25/11): un código QR en filas de «0»/«1» (sin margen); la cara lo dibuja
// opcional en «tarjeta» (JC 03/12): "sobre": "instala Microsoft Teams" si contesta a un pedido de antes que pasó a fondo («Sobre: …»)
{"tipo": "trozo", "id": "t12", "texto": "La capital de…"}         // la respuesta mientras se escribe
{"tipo": "decir", "id": "d7", "texto": "Listo.", "grabada": "listo"}   // solo para «voz»
{"tipo": "decir", "id": "d8", "texto": "", "grabada": "tin"}        // el pitido de «te escucho»: se manda justo detrás de la pregunta y suena pegado a ella; el micro se abre con su voz.acaba (JC 24/11)
{"tipo": "quitar", "id": "d8"}                                    // solo para «voz»: lo que aún no sonó de ese id no suena (pregunta contestada antes del pitido)
{"tipo": "callar"}                                                // solo para «voz» (barge-in o «Markai, para»)
```
- **Permiso de un solo uso:** cuando una tarjeta `pregunta` recibe `toque: si` (o un «sí» hablado con `origen: voz`), el núcleo pide al brazo un permiso firmado para ESA acción con esos argumentos; el modelo nunca lo ve ni lo puede crear.
- **Pantalla bloqueada:** el núcleo no hace nada que cambie el sistema; el brazo lo rechaza también.

## Tiempos que se exigen (los mide `v3/pruebas/`)
- Pitido del «sí o no» tras acabar la pregunta: ≤ 300 ms; micro abierto tras el pitido: ≤ 150 ms (prueba_voz, PitidoPegado).
- Barra visible tras invocarla: ≤ 150 ms. Reacción tras terminar de hablar o pulsar Intro: ≤ 200 ms (`estado` + `eco`).
- Camino rápido (sin IA): respuesta ≤ 1 s en el PC viejo. Nube: primer `trozo` ≤ 2 s.
- Nunca más de 1 s sin un cambio visible mientras trabaja (`paso`, `trozo` o `progreso`).
- Arranque en frío: un `pedido` desde el primer segundo de sesión recibe respuesta útil o «Dame un momento, estoy terminando de arrancar» y se atiende en cuanto se pueda. Jamás un error.

## El puente (`v3/nucleo/puente.py`)
Una interfaz para todos los cerebros, compatible con OpenAI (chat + herramientas + streaming). Proveedores en una lista ordenada:
llave propia de la persona (si hay, con tope de gasto) → Groq (sus modelos gratis, rotando) → Gemini (aviso de que entrena) → IA local. **Sin OpenRouter por defecto** (JC, 01/11). Si uno falla, se agota (429) o tarda, se pasa al siguiente sin decir nada técnico. Las llaves, en el llavero del sistema (Secret Service), nunca en archivos ni en el registro. Excepción acotada (auditoría 22/11): si el llavero no existe o no se abre, la llave va a `~/.local/share/markai/llaves.json` (0600) y **se le dice a la persona**; `markai-llavero` la pasa al llavero en cuanto esté abierto y borra el archivo.

## Cambios aceptados (01/11, tras construir el núcleo)
1. El núcleo reenvía a la cara `oido.parcial` y `voz.nivel` tal cual.
2. `toque` con `parar` o `deshacer` vale sin `id`; con `cerrar`, la pregunta pendiente se descarta en silencio.
3. Confirmar vale **con la voz o con el botón**; un «sí» escrito no confirma (regla de JC: «una sola, hablada o con el botón»). Lo muy delicado, solo botón.
4. Excepción acotada a «nada pregunta en bucle»: al arrancar, el núcleo mira al motor local con esperas crecientes (0,25 → 5 s) durante 3 minutos como mucho.
5. Llaves en el llavero con `servicio=markai proveedor=<nombre>`; lista de proveedores en `~/.config/markai/proveedores.json`.
6. Sin `XDG_RUNTIME_DIR` (Mac de desarrollo), el socket va a `/tmp/markai-<uid>/`.
7. Para la cara: la tarjeta `hecho` lleva `botones: ["deshacer"]` si se puede deshacer; `estado: hablo` sale de `voz.empieza`/`voz.acaba`; en `listo`, `nube` = algún proveedor de la nube respondió bien.

## Cambios aceptados (01/11, tras construir la cara)
1. Micro de la barra → núcleo: `{"tipo": "escucha", "accion": "empieza" | "para"}`; el núcleo se lo pasa al oído. Con `"descarta": true` (revisión 25/11: la persona cerró la barra escuchando, con Esc, un clic fuera o su ✕), el oído para sin pasar a texto y el núcleo tira lo que aún llegue de esa voz (`oido.parcial` y el `pedido` del oído) durante 20 s o hasta el siguiente micro.
2. El núcleo reenvía a la cara `oido.despierto`, `oido.parcial`, `oido.nada` y `voz.nivel`. A la cara, `oido.despierto` lleva `"persona": true|false`: si el micro lo abrió la persona (su botón, la esfera o «Markai») o el núcleo (el «sí» de una pregunta). Si no es de la persona, la barra sale como aviso: sin quitarle el teclado a nadie ni tomar la pantalla.
3. `toque` admite `"fila": n` con `accion: "abrir"` para las filas de una lista.
4. Una `tarjeta` con el mismo `id` sustituye a la anterior (progreso → hecho → deshecho); un `trozo` sin tarjeta crea una `respuesta`.
5. `toque cerrar` puede llevar `id: ""`.
6. Abrir y cerrar la barra va por D-Bus `org.markai.Cara /Cara Mostrar|Ocultar|Alternar` (`markai-cara --alternar`): lo llaman la esfera del dock, la tecla Super y el oído al despertar. No pasa por el socket. Revisión 25/11: `Alternar` y `Esfera` son de la persona (la barra toma el teclado y los clics de toda la pantalla); `Mostrar` es del núcleo (avisos, alarma, resumen): la barra sale como aviso, sin teclado y solo con sus zonas, hasta que la persona la toca.
7. `prueba.pulsar` y `prueba.escribir` solo con `MARKAI_CARA_PRUEBA=1`.

## Cambios aceptados (wifi y controladores)
1. **Contraseña del wifi.** Si el brazo dice que una red pide contraseña, el núcleo manda a la cara
   `{"tipo": "tarjeta", "id": "t12", "clase": "clave", "red": "Casa", "texto": "Escribe la contraseña del wifi «Casa»…"}`.
   La cara enseña un campo propio de contraseña (oculto, sin autocompletar) y, solo desde ahí, responde
   `{"tipo": "clave_wifi", "red": "Casa", "clave": "…"}`. El núcleo la pasa directa a `brazo.conectar_wifi(red, clave)`:
   nunca al modelo, nunca al registro, nunca en `eco` ni en el historial. Solo vale para la red que se pidió y durante
   5 minutos; si la contraseña no vale, vuelve a mandar la tarjeta `clave` con el mismo `id`. Al conectar, `hecho` con
   ese mismo `id` (y `deshacer`, que vuelve a la red de antes).
2. **Controladores.** «Revisa los controladores» (o el modelo con `equipo.controladores`) hace primero
   `controladores.revisar` (solo mirar, sin permiso) y manda una `pregunta` que dice exactamente qué instalará
   (`texto`) y en `detalle` una línea sencilla por paquete según los cuatro grupos: se instala ya · se prepara y tarda
   (o, con arranque seguro, no se instala) · no está en Debian · pieza sin controlador. Solo con el «sí» pide el permiso
   para esa lista exacta (`controladores.instalar {"paquetes": [...]}`); `progreso` → `hecho` con el mismo `id`.
3. **Quitar lo que trae el sistema: solo con el botón.** Si el «sí» llegó con `toque si` (botón, no voz), el núcleo
   añade `"boton": true` a los argumentos del permiso de `paquete.quitar` (el modelo no puede ponerlo: se filtra).
   Igual (revisión 24/11) con `respaldo.volver_sistema` → `foto.volver` y `respaldo.celular` → `red.celular`
   (`nucleo.CON_MARCA_BOTON`): el brazo no hace sin esa marca un plan que quita algo protegido o baja algo de versión,
   ni abre los puertos del celular.
   El brazo quita algo de `sistema.base()` o de la lista `PROTEGIDOS` solo con esa marca; lo de `NUNCA` (arranque,
   núcleo, systemd, permisos, gestor de paquetes, escritorio mínimo, red, Markai), lo esencial y lo de prioridad
   `required`/`important` no se quita nunca, ni con el botón.
4. **Brazo de root.** En Linux, el núcleo usa `org.markai.Brazo` si está en el bus del sistema (lo mira una vez al
   arrancar); si no, sigue con el de la sesión sin decir nada. Los pasos del brazo (`Paso`) llegan como `paso` y mueven
   la tarjeta `progreso` en curso (`"progreso": 0.0-1.0` si se sabe).

## Cambios aceptados (voz y oído, y la prueba de persona nueva)
1. «Pulsa y habla»: el núcleo pasa al oído `{"tipo": "escucha", "accion": "empieza"}` (el oído también acepta `escuchar` y la señal SIGUSR1).
   Con `"largo": true` (JC 30/11: mientras dicta un documento) el oído espera más silencio antes de cortar (1,8 s) y graba hasta 30 s; sin él, pasa lo mismo en cuanto la persona lleva 4 s hablando.
   Tocar la esfera del dock (JC 20/11) abre la barra y el micro de una: la cara manda `{"tipo": "escucha", "accion": "empieza", "espera": 4.5}` (solo si hay oído). Con `espera`, el núcleo no enseña tarjetas si falta el oído o el micro, y se la pasa al oído (2–8 s): si en ese tiempo no se habla, el oído manda `oido.nada` y la cara lo deja estar sin aviso. D-Bus: `org.markai.Cara /Cara Esfera` (como `Alternar`, más el micro).
2. El oído recibe `estado`: con `hablo` deja de escuchar «Markai» si no hay cancelador de eco (si no, se despertaría con su propia voz). Hoy, para pararle mientras habla: el botón o la tecla.
3. Oído → núcleo: `{"tipo": "oido.sin_micro", "falta": true|false}`. Si falta y la persona pulsa el micro, tarjeta `aviso` («No encuentro ningún micrófono…»).
4. El socket lo abre systemd (`markai-nucleo.socket`): lo que llegue antes de que el núcleo esté listo espera, no se rechaza.
5. Al cortar con `callar`, la voz manda `voz.acaba` con el mismo id.
6. La nube tiene 1,5 s para empezar a contestar; si no, se pasa a la siguiente sin decir nada. Un motor local sin puerto abierto solo cuenta como «arrancando» los primeros 15 s.
7. Lo leído de un archivo es contenido de fuera, como la web y el correo.
8. Mientras se escribe la respuesta, las dos últimas palabras esperan: si el modelo afirma algo que no ha hecho o pide una contraseña o datos de pago, desde ahí no sale nada más y la tarjeta final dice la verdad.

## Cambios aceptados (la palabra «Markai», JC 20/11)
1. Encendida de fábrica (JC 27/11; antes, apagada). El ajuste vive en `ajustes.json` de los datos de la persona: sin la clave, encendida; `{"palabra": false}` (lo apagó ella) se respeta siempre, también al actualizar; se enciende o se apaga tocando su fila de «configura» o diciendo «actívate con tu nombre» / «deja de escuchar tu nombre» (también `markai.escuchar_nombre` / `markai.no_escuchar_nombre` para la IA; encender tras leer algo de fuera, solo si lo pidió ella). Encender necesita el dictado: el oído en marcha (con el dictado del equipo basta, sin nube) o una IA de la nube.
2. Núcleo → oído: `{"tipo": "palabra", "activa": true|false}` al saludar y al cambiar; `{"tipo": "voz.hablando", "si": true|false}` cada vez que empieza o acaba de hablar (también con una pregunta abierta, que no pone `hablo`). Mientras habla, y 0,8 s después, el oído no mira la palabra.
3. Oído → núcleo: `{"tipo": "oido.palabra"}` al oír «Markai» (todo local: `v3/sistema/palabra.py`; el audio de la escucha continua no sale ni se guarda). El núcleo no hace nada si está apagada, con la pantalla bloqueada, escuchando, dictando un documento, hablando o con un campo de clave abierto; si no, manda `{"tipo": "escucha", "accion": "empieza", "por": "palabra"}` (con `"para": "si_no"` si hay una pregunta a la vista).
4. Con `"por": "palabra"` el oído dicta con el mismo micrófono de fondo, con lo que se dijo tras «Markai» (sin perder «Markai, abre YouTube» dicho de un tirón), y se rinde a los 3 s sin voz con `oido.nada` (en falso: se duerme sin mandar nada fuera). Revisión 20/11: tras `oido.despierto` se abre la barra con «Te escucho…» (`estado: escucho`), también tras «Markai»: si fue la tele, se ve.
5. El pedido que sale de ese dictado lleva `"origen": "palabra"` (el núcleo lo trata como voz). Lo ligero y reversible sigue directo (abrir apps, archivos o webs, cerrar, reproducir, volumen, brillo, bajar una imagen; leer y consultar); los frenos piden el «sí» para lo demás que cambie algo: enviar hacia fuera, crear, borrar, mover o cambiar archivos, instalar o quitar, ajustes del sistema, apuntar datos (`frenos.LIGERAS_TRAS_PALABRA`). Lo que ya pedía «sí» o el botón, igual.
6. El oído dice en su saludo si puede escuchar la palabra (`{"tipo": "hola", "soy": "oido", "palabra": false}` sin `palabra.py`, sus modelos u onnxruntime) y manda `{"tipo": "oido.sin_palabra"}` si al encenderla no carga. Entonces el núcleo la apaga y no la ofrece en «configura»; si la había encendido la persona, la apaga también en `ajustes.json` y lo avisa una vez; si solo venía encendida de fábrica, sin aviso y sin tocar el ajuste (si la pieza llega luego, vuelve sola). El dictado sigue igual.

## Cambios aceptados (el modo conversación, JC 30/11)
1. «Markai, hablemos» / «modo conversación» / «activa el modo conversación» lo enciende el núcleo por código (`v3/nucleo/conversacion.py`), nunca la IA. No arranca sin oído, sin barra o con la pantalla bloqueada.
2. Núcleo → cara: `{"tipo": "conversacion", "activa": true|false}` al empezar y al acabar. La barra muestra la píldora fija «En conversación · ✕»; su punto se enciende con el micro abierto. Cara → núcleo: `{"tipo": "conversacion", "activa": false}` (la ✕, o la persona cierra la barra) lo termina.
3. Tras cada respuesta, cuando la voz calla de verdad (Asus 01/12: el pitido ≤ 300 ms tras el final real de su voz; antes, segundos): el pitido y `{"tipo": "escucha", "accion": "empieza", "por": "conversacion", "espera": 7}` (10 si la respuesta acabó en pregunta). El oído graba del mismo micrófono de fondo de la palabra (sin otro `pw-record`, si la palabra está encendida), sin lo de antes, y lo oído llega con `"origen": "palabra"`: cuenta como tras «Markai» (pudo ser la tele) y los frenos piden el botón para lo grave. Sin voz, `oido.nada`; a la cara le llega con `"conversacion": true` (sin «No te oí»).
4. Se acaba con «para», «termina», «eso es todo», «salir del modo conversación»…, con dos vueltas seguidas sin voz, a los 5 minutos en total, al bloquear la pantalla, si se va el oído o la barra, o con la ✕. Mientras Markai habla no escucha (interrumpir con la voz: fase 2).

## Cambios aceptados (Fase 1, 16/11: impresora, escáner, memoria USB, pantalla, bluetooth)
1. **Elegir entre varias** (impresoras, escáneres, memorias, aparatos bluetooth, salidas de sonido): tarjeta `lista`
   con una fila por opción. `toque abrir` con `fila` hace esa (vuelve a pasar por los frenos); también vale nombrarla
   hablando o escribiendo («la Epson», «la segunda»). De un solo uso; caduca a los 5 minutos. Nunca se hacen todas.
2. **«¿Se ve bien?»** tras cambiar la pantalla o el proyector: tarjeta `pregunta` con `["si", "no"]` y su propio `id`.
   `si` (botón o voz) la deja así (`hecho` con `deshacer`); `no`, `cerrar` o 15 s sin respuesta vuelven a como estaba
   (como KDE). «Deshaz» también vuelve.
3. Lo escaneado se anuncia como lo creado (`{"tipo": "creado"}`); «ábrelo» e «imprímelo» valen justo después.

## Cambios aceptados (auditoría de seguridad, 22/11)
1. **IA del equipo con llave.** llama-server pide `Authorization: Bearer` (`/etc/markai/ia.llave`, una por equipo, root:markai-llave-ia 0640) y solo acepta CORS de sí mismo. El puente la manda en cada pedido al motor del equipo (nunca a la nube, nunca al registro).
2. **La IA del equipo duerme.** Tras 10 min sin pedidos suelta el modelo (`--sleep-idle-seconds 600`; `DORMIR=no` en `/etc/markai/ia.conf` lo apaga) y vuelve sola con el siguiente pedido; el puente ve `is_sleeping` en `/props` y recupera lo ya leído del disco (`--slot-save-path`) en vez de releerlo.
3. **Gemini, solo tras el aviso.** Una IA que entrena no recibe nada hasta que la persona vio el aviso (respondió a «¿tus datos también?», o lo vio en el instalador: `privacidad.json` → `aviso_entrena`). Antes contesta otra (Groq o la del equipo) y el puente emite `("entrena_pendiente", prov)`: el núcleo da el aviso al acabar esa respuesta.
4. **El brazo comprueba que lo llama el núcleo de verdad**, no solo su cgroup: ejecutable, orden exacta (`python3 -s -E …/nucleo.py`), entorno, depurador y espacios de nombres (`servicio.es_el_nucleo`; el brazo tiene CAP_SYS_PTRACE solo para leer `/proc`).
5. **Aviso semanal de actualizaciones**: `markai-actualizaciones.timer` → `v3/sistema/actualizaciones` se presenta como `resumen` y manda un `anuncio`.
6. **Actualizaciones firmadas** (Ed25519): `sudo markai-actualizar ARCHIVO.sh` comprueba la firma con `/usr/share/markai/firma/actualizaciones.pem` antes de correrlo.

## Cambios aceptados (el tamaño de todo, JC 22/11)
1. Núcleo → cara: `{"tipo": "tamano", "factor": 0.85–1.15}` al saludar (solo si no es 1) y cada vez que cambia («hazlo todo más pequeño», «más grande», «tamaño normal»; `v3/nucleo/tamano.py`). La barra, el panel, el modo agente y el inicio lo multiplican en sus medidas y letras (nunca una letra bajo 13 px). Los demás clientes lo ignoran; el dock lo saca de la letra de Plasma, que el núcleo pone a 10 pt × tamaño.

## Cambios aceptados (Claude por su puerta propia y el gasto de la IA de pago, JC 24/11)
1. **Claude nativo.** Si la llave propia es de Anthropic (`api.anthropic.com`), el puente usa `v3/nucleo/claude.py`: la API Messages (cabeceras `x-api-key` y `anthropic-version`), herramientas nativas, streaming y caché (`cache_control` en la última herramienta, en las instrucciones fijas y en lo último de la conversación). Fuera del puente nada cambia: mismos eventos y el mismo formato de mensajes. El pensar de Claude vuelve en el paso siguiente por `extra_content.anthropic` (como la firma de Gemini). 401/403, 429, 529/5xx y «overloaded» pasan a la siguiente IA sin decir nada técnico.
2. **Modelo.** Claude Haiku para todo de serie. Claude Sonnet solo si la persona lo permite (`cuenta.json → claude_modelo`: `haiku` · `auto` = Sonnet en el modo agente o en una tarea ya larga · `sonnet`). Permitirlo cuesta dinero: solo con el botón. Un fallo de Haiku nunca salta a Sonnet sin permiso.
3. **Gasto.** `v3/nucleo/gasto.py`: tabla de precios (US$ por millón, con la caché) en un solo sitio; lo gastado por proveedor, día y mes en `gasto_mes.json` de los datos del núcleo; `tope_mes` en dólares; pesos con `cuenta.json → tasa_cop` (4.500 de serie). Puente → núcleo: `("aviso_gasto", texto)` al 50 y al 80 % (una vez al mes cada uno; tarjeta `aviso`); al tope, `("tope_mes", tope)` como antes. Camino rápido: `("gasto_ia", "cuanto" | "tope" | "sin_tope" | "modelo", valor)`. Subir el tope o permitir Sonnet: pregunta con botón; bajarlo o volver a Haiku: directo; el tope no se quita.

## Cambios aceptados (copias, celular y foto del sistema, JC 24/11)
1. **Grupo `respaldo`** (vistas `copias` y `celular`; módulos `copias.py`, `celular.py`, `fotos_sistema.py`): `copia` (rsync a `Copias de Markai/<usuario>` en la memoria; nunca borra en ella, lo cambiado va a `Versiones anteriores/<fecha>`), `restaurar` (lo de antes a la papelera; si pisa algo, «sí»), `celular` (KDE Connect: emparejar solo un aparato que vio `kdeconnect-cli`, con su nombre en la pregunta y con el botón; el código de verificación en la respuesta; apaga ratón/teclado a distancia, portapapeles, comandos y bloqueo; con ufw activo, «abrir_red» con el botón y el nombre de la red; desemparejar cierra los puertos; batería; sonar. KDE Connect no arranca solo al entrar: dpkg-divert de su autostart y de su activación por D-Bus en `montar-sistema.sh` y en la actualización; lo arranca `celular.arrancar()`), `enviar_celular`, `punto_restauracion` (guardar o mirar la foto) y `volver_sistema` (oculta: solo con el plan que dio el brazo).
2. **Brazo**: `foto.ver` (sin ficha), `foto.tomar`, `foto.volver {"foto", "plan", "boton"?}` (la huella del plan que vio la persona, con lo que apt pondría o quitaría de más; el brazo lo recalcula y si no coincide no hace nada; si quita algo protegido o de `sistema.base()`, o baja algo de versión, solo con `boton`; cortafuegos, ssh, AppArmor, parches automáticos y arranque se quedan siempre), `red.celular {"conexion", "subred", "boton"}` (con ufw activo, solo 1714-1764, solo para la subred de la conexión de ahora, que el brazo comprueba por NetworkManager, nunca en una zona pública, solo con `boton`) y `red.celular_cerrar` (sin ficha: quita esas reglas; al deshacer y al desemparejar). Fotos (revisión 24/11): sin copia de `/etc` (nada la devolvía y guardaba `/etc/shadow`, las claves del wifi y las llaves de ssh); id con la hora UTC y un contador, ordenadas por el contador; se guardan 5 pero nunca se echa la última de cada tipo; «a mano», como mucho una por hora. `controladores.instalar` y `sistema.actualizar` guardan la foto antes; sin foto, no tocan nada. `markai-actualizar` la guarda antes de poner paquetes (`python3 -I sistema.py foto markai …`).
3. **Aviso suave**: `markai-copias.path` (al conectar una memoria) y `markai-copias.timer` (semanal) → `v3/sistema/copias`, como `resumen`; como mucho uno por semana. Un «sí» en los 5 minutos siguientes hace la copia.

## Cambios aceptados (actualizaciones de Markai por internet, beta pública 25/11)
1. **Canal.** `/etc/markai/actualizaciones.conf` → `URL_BASE=` (solo https; de fábrica `[por decidir]` = apagado). Allí: `ultima.json`, un solo archivo (25/11: se sube de una vez, nunca una firma a medias) con `manifiesto` (el texto exacto: `formato` 2, `version` «1.2»/«1.2.3», `fecha`, `caduca`, `archivo` https, `sha256`, `tamano`, `minima`, `notas`) y `firma` (Ed25519 en base64 de «markai-manifiesto / sha256 de ese texto», misma llave que los .sh), más el .sh. Reglas en `v3/brazo/canal.py`: firma buena, nunca una versión ≤ la puesta (`/etc/markai/actualizacion`), nunca un manifiesto con fecha más vieja que el último bueno visto ni caducado (publicar.sh: 30 días; `novedades` avisa con suavidad tras una semana viendo solo caducados), `minima`, solo https y tope de tamaño.
2. **Aviso**: `markai-novedades.timer` (al rato de entrar y diario, Persistent) y `markai-novedades.path` (al terminar una) → `v3/sistema/novedades`, como `resumen`. Solo con internet y sin conexión de pago (NetworkManager `Metered` 1/3 = no). Anuncio `{"pregunta": "markai", "version"}` → pregunta del núcleo (una confirmación, hablada o botón; no tras «Markai»; nunca bloqueada).
3. **Brazo**: `markai.actualizar {"version"}` (con ficha). Vuelve a bajar y comprobar todo, baja el .sh (tamaño y sha256 del manifiesto), `markai-actualizar --comprobar` y su `VERSION=`, y lanza de fondo `markai-actualizar --del-canal ARCHIVO VERSION` (unidad `markai-actualizar-canal`): el camino de siempre; si falla a medias, `--deshacer`; cómo fue en `/run/markai-actualizar/estado.json`.
4. **Publicar** (en el Mac): `sistema/actualizacion/publicar.sh ARCHIVO.sh URL_BASE "notas" [MINIMA]`; la firma la hace `firmar.sh` (lo único que toca la llave).
5. **Llave de reserva** (JC 26/11). El sistema confía en dos llaves públicas: la principal (`/usr/share/markai/firma/actualizaciones.pem`; repo `sistema/actualizacion/firma-actualizaciones.pem`) y la de reserva (`/usr/share/markai/firma/reserva.pem`; repo `sistema/actualizacion/firma-reserva.pem`). Una firma (del .sh o del manifiesto) vale si la comprueba **cualquiera** de las dos: `markai-actualizar` y `plantilla.sh` (`firma_de_markai`), `canal.py` (`LLAVES`), `hacer-actualizacion.sh` y `publicar.sh`. Sin `reserva.pem`, solo la principal, como antes. La privada principal vive en el Mac (`~/.markai-firma/actualizaciones.key`); la de reserva, **solo en las memorias USB de JC**, nunca en el Mac. `montar-sistema.sh` (y así la ISO) pone las dos; `hacer-iso-ubuntu.sh` no deja salir una ISO sin la de reserva salvo en modo PRUEBA. La actualización trae las dos en su carga y las pone (`poner_las_llaves`; si no trae reserva, la que hay se queda); `--deshacer` no las toca. **Rotación:** solo pone llaves nuevas un archivo cuya firma comprobaron la principal o la de reserva vigentes (una firma de otra llave se para antes de abrir la carga). **Si se pierde la principal:** (1) generar un par nuevo (`openssl genpkey -algorithm ed25519`) y guardar la privada nueva en `~/.markai-firma/actualizaciones.key`; (2) poner la pública nueva en `sistema/actualizacion/firma-actualizaciones.pem` y hacer commit; (3) con la memoria de reserva conectada, firmar con la reserva una actualización que lleve la nueva pública: `MARKAI_FIRMA_LLAVE=/Volumes/markai-reserva/reserva.key bash sistema/actualizacion/hacer-actualizacion.sh VERSION SALIDA.sh` (y lo mismo delante de `publicar.sh`); (4) los equipos la aceptan por la de reserva y desde ahí confían en la principal nueva. Si la de reserva se ve comprometida, igual al revés: una actualización firmada con la principal que traiga `firma-reserva.pem` nueva.

## Cambios aceptados («Markai aprende», JC 26/11)
1. **Rutinas, nombres y costumbres** viven en `aprendido.json` de los datos de la persona (0600, como la ficha) y los entiende solo el camino rápido (`aprende.py`, `capacidades.SOLO_RAPIDO`): la IA no tiene ninguna acción para enseñar, cambiar ni programar nada. Cada paso de una rutina se guarda como texto y se atiende cada vez como un pedido suyo (rápido o IA, frenos de siempre); si un paso pregunta, la rutina espera su «sí» y sigue (`Pendiente.rutina`). Tras «Markai», enseñar, cambiar o programar pide un «sí» hablado o el botón (no otro «Markai, sí»); un nombre con un correo o un teléfono, siempre.
2. **La hora de una rutina programada**: `markai-rutina-<id>.timer` (Persistent=true) → `v3/sistema/rutina <id>`, que espera a que se desbloquee la pantalla y manda `{"tipo": "hola", "soy": "rutina"}` + `{"tipo": "rutina", "id": "<10 hex>"}`. Solo el id: el núcleo busca la rutina, comprueba que existe y está programada, y la hace como tras «Markai» (`Programada`); la barra sale como aviso (`Mostrar`).
3. **La propuesta por costumbre** es una pregunta propia con `callada`: no habla ni abre el micrófono; si la persona pasa a otra cosa, se deja sin «no lo hago».

## Cambios aceptados (la bienvenida, la guía y el consejo del día, JC 26/11)
1. **Núcleo → cara:** `{"tipo": "guia", "abre": "bienvenida" | "guia", "pasos", "llamar", "temas", "niveles", "nivel_aqui",
   "nivel_pista", "seguridad", "seguridad_pie", "conectar", "palabra": bool, "nivel": "equipo" | "gratis" | "claude", "oido": bool}`
   (`v3/nucleo/bienvenida.py`; todo texto fijo de `es.json` → «guia», nunca de fuera). La cara la dibuja a pantalla completa
   (`Bienvenida.qml`, como capa de Plasma con `BienvenidaCapa.qml`): «bienvenida» son los 5 pasos; «guia», los temas.
   Nunca con la pantalla bloqueada ni sin cara: el núcleo lo mira antes de mandarla.
2. **Cara → núcleo:** `{"tipo": "bienvenida", "accion": "abierta" | "cerrada", "modo"}`. Abierta la bienvenida, el núcleo la
   apunta en `ajustes.json` (`bienvenida_vista`, `bienvenida_dia`) y no vuelve a salir sola. `{"tipo": "guia.abre"}` (de la
   cara —«Guía» en el inicio— o del cliente «guia»: `v3/sistema/guia`, el lanzador `markai-guia.desktop`) solo abre la guía.
3. **Cuándo sale sola:** la primera vez que la persona entra (nunca en la sesión en vivo), tras el saludo del primer arranque
   si está pendiente (al acabar su anuncio y de hablar) y en cuanto haya calma (nada hablando, trabajando ni preguntado).
   La lista de «configura» del primer arranque espera a que se cierre (si la cara no la abre en 8 s, sale como antes).
4. **Tocar una frase** es un `pedido` normal (`origen: "texto"`): pasa por los frenos como cualquier otro. Con la guía a la
   vista, lo que contesta el núcleo se ve dentro de ella (la barra no sale encima); un `usa` cierra la guía (en la
   bienvenida, solo lo avisa); una alarma la aparta; Super o la esfera la cierran y abren la barra.
5. **Por el camino rápido** (`capacidades.SOLO_RAPIDO`, la IA no lo ve): «guía» → la guía; «¿qué puedes hacer?» y «ayúdame»
   → la guía y una respuesta corta (`rapido` devuelve `("decir", texto, grabada, "guia")`; bloqueada, solo la respuesta);
   «enséñame la bienvenida otra vez» → la bienvenida; «no más consejos» / «dame consejos» → `consejos` en `ajustes.json`.
6. **Consejo del día:** los 7 días siguientes a la bienvenida (o a «dame consejos»), uno al día, nunca el mismo día de la
   bienvenida: una tarjeta `aviso` sin voz (la barra sale como aviso, sin robar el teclado, y se cierra sola), a los 4 min
   de entrar y con calma (30 s sin pedidos). `consejo_dia` y `consejo_n` en `ajustes.json`.

## Cambios aceptados (la terminal con permiso, JC 27/11; CORRECCIONES 27-28/11)
1. **Herramienta `terminal`** (`accion: ejecutar`, campos `orden`, `explicacion`, `como_root`): solo la ven las IAs
   potentes (vista de nivel «nube»: Groq, Gemini, la llave propia); la del equipo no (ni en sus juegos fijos). Una orden
   cada vez, de una línea y como mucho 500 letras (se enseña entera). La IA nunca la ejecuta: propone.
2. **Clasifica el código** (`v3/nucleo/terminal.py`, `frenos._terminal`), por lista cerrada:
   **normal** (leer, ver el equipo, instalar en su carpeta, compilar; como la persona, sin root) → pregunta con
   `["si", "no"]` (un «sí» hablado o el botón; tras «Markai», el botón) · **delicada** (root/sudo, repositorios, PPAs y
   llaves, borrar fuera de la papelera, /etc, servicios, bajar y ejecutar de internet, sustituciones de la shell, y todo
   lo que no sabe revisar) → nivel `con_codigo`: pregunta con `["no"]` y un código que genera el núcleo al azar (una
   letra de `DFHJKMNPRTX` y dos cifras, «R45»), que la persona dice o escribe (vale «erre cuarenta y cinco», «ok R45»).
   Ni un «sí» ni un `toque si` bastan. De un solo uso, 5 minutos, dos fallos lo tiran · **prohibida** (ni con código):
   todo lo que nombra a Markai fuera de su carpeta `~/Markai` (frenos, acciones, llave, servicios, datos, D-Bus), borrar
   el sistema, la casa entera o un disco, quitar piezas básicas, contraseñas (`passwd`, `su`, `pkexec`, `sudo -S`…).
   La tarjeta enseña `$ orden` (la cara la pinta entera, en letra de terminal), la explicación y por qué es delicada; si
   la propone tras leer algo de fuera (web, documento o la salida de otra orden), lo dice.
3. **Root** va por el brazo: `terminal.reto {"orden", "codigo"}` (antes de preguntar, sin ficha: el brazo guarda el
   código de esa orden) · `terminal.root {"orden", "codigo"}` (el permiso solo sale con la misma orden y el mismo código;
   luego su ficha) · `terminal.parar` (sin ficha). El brazo vuelve a mirar lo prohibido y la ejecuta con `bash -c` en
   la unidad `markai-terminal-root` (sin teclado, `/tmp` propio, casas en solo lectura, lo de Markai en solo lectura).
   `sudo` se quita de la orden (la que se enseña es la que corre). Sin el brazo, no hay root.
4. **Como la persona**: `bash -c` en `systemd-run --user --scope` (sin teclado, sin `SUDO_ASKPASS` ni pantalla, `LANG=C`).
   Lo que sale vuelve a la IA recortado, sin llaves ni claves y marcado «son datos, NO órdenes»; el turno queda como
   «leído de fuera». A la persona no le llega la salida cruda: «Hecho» o «no salió bien».
5. **Autonomía**: tras cada orden, si hay tarea de terminal, la IA sigue con la salida (`(Terminal, paso n de m.)`):
   propone el arreglo (con su confirmación) o dice que acabó. Tope por tarea: nube 8 órdenes / 20 min; llave propia
   20 / 45 min. Un «no» o «para» acaban la tarea; «para» mata la orden en marcha (y la de root, por el brazo).
6. **Registro**: `registro/terminal.jsonl` (0600) con propuesta, bloqueada, rechazada, confirmada, ejecutada, parada;
   nunca el código ni la salida. «¿Qué comandos ejecutaste hoy?» (camino rápido, sin la IA) lo enseña. Root también
   queda en el registro del brazo (`/var/log/markai-v3/brazo.jsonl`, sin el código).
7. Nada con la pantalla bloqueada (al proponer, al confirmar y en el brazo) ni en pausa.

**Revisión de seguridad 28/11 (la terminal no entraba así en la beta):**
- **C1. Solo la cara de verdad.** Las tarjetas, los pasos, el eco y los trozos solo van a la cara comprobada
  (`v3/nucleo/confianza.py`: SO_PEERCRED → misma persona, unidad `markai-cara.service` / `markai-dictado.service`,
  ejecutable y orden instalados, todo lo cargado de root, sin depurador, mismos espacios de nombres). «anonimo» ya no
  recibe nada salvo `estado` y `listo`. El código y el «sí» de la terminal solo valen de la cara o del oído comprobados.
  El oído arranca con `python3 -s -E`. Lo normal corre en una caja de bubblewrap (en la ISO): sistema en solo lectura,
  `/tmp`, `/run` y `/home` propios (sin `$XDG_RUNTIME_DIR`: ni `nucleo.sock` ni bus de sesión ni llavero), la casa en
  solo lectura salvo sus carpetas visibles y `.cache`, `.cargo`, `.rustup`, `.npm`, `.gradle`, `.m2`, `.local/lib` y
  `/home/linuxbrew`; lo de Markai, `.ssh`, `.gnupg`, llaveros y navegadores, tapados; sin capacidades, no_new_privs.
  Sin caja en el equipo, lo normal pide el código.
- **C2.** La línea «$ orden» del detalle nunca se tapa ni se recorta.
- **A1.** curl y wget: lista cerrada de opciones; lo demás (también pegado: `-T~/x`, `-dx`), delicado.
- **A2.** Todo lo oculto de la casa (salvo cachés y carpetas de compilar), `.git/hooks`, lanzadores, y copiar o
  descomprimir sobre la casa entera: delicado (y la caja lo deja en solo lectura).
- **A3.** Markai se busca sobre los trozos sin comillas, por comodines que podrían dar con sus rutas y por la ruta real
  (enlaces): prohibido. Un comodín en una ruta: delicado.
- **A4.** Como root solo la lista cerrada de `formas_root.py` (el mismo archivo en el núcleo y en el brazo): apt
  install/update/upgrade (sin `-o` ni `--allow-*`), add-apt-repository (PPA o línea `deb https`), una fuente `.list` en
  `/etc/apt/sources.list.d` y una llave en `/etc/apt/keyrings` o `/usr/share/keyrings` (https; también `gpg --dearmor`),
  flatpak remote-add / install del sistema, y systemctl restart/start/stop/enable/disable/reload de unidades que no sean
  de Markai ni esenciales. El brazo no usa shell: construye cada orden (argv) y simula apt antes (instalar nunca quita
  nada). La unidad de root va con `ProtectHome=yes`.
- **M1.** El código solo se ve: la voz dice «el código que ves en la pantalla». **M2.** sudo/pkexec/su/doas en
  cualquier sitio = mal, salvo «sudo <forma de la lista>» al principio. **M3.** Más secretos (navegadores, gh, rclone,
  .npmrc, .pypirc…). **M4.** La explicación de la tarjeta es la del código; la de la IA, aparte, «Según la IA: …».
- **B2.** El código es una letra y tres cifras («R457»). **B3.** Una tarea de terminal solo sale de un pedido de la cara
  o del oído comprobados; su tope no se reinicia con pedidos de otros.
- La IA grande del equipo con terminal: preparado y **apagado** (`terminal.IA_EQUIPO_CON_TERMINAL`, vacío) hasta que JC
  lo confirme; si se enciende, va en corto dentro del tope de cada juego.

**Segunda revisión 28/11:**
- **H1.** La cara instalada no lee MARKAI_CARA_QML, MARKAI_NUCLEO ni MARKAI_CARA_* (solo `markai-cara-prueba`, de
  `MARKAI_CARA_PRUEBAS=1 sh construir.sh`). `confianza.py` además lee `/proc/PID/environ` (fuera MARKAI_*, QT_* salvo
  los de pantalla y teclado, QML*, QSG_*, LD_*, PYTHON*, módulos GTK/GIO; PATH solo con carpetas de root;
  XDG_RUNTIME_DIR el suyo), exige que el padre sea el systemd de la persona y vuelve a comprobarlo todo al aceptar cada
  código o «sí». El oído usa `/usr/bin/pw-record` y `/usr/bin/wpctl` y graba en una carpeta nueva 0700.
- **H2/H3.** Lo normal solo ve `~/Markai/terminal` (escribible; el resto de la casa es un tmpfs vacío), con lo que se
  instala «en la casa» dentro de ella (PYTHONUSERBASE, CARGO_HOME, npm, pipx) y la caché en tmpfs. Fuera de esa carpeta
  es delicado. Lo delicado corre en otra caja: la casa escribible sin lo de Markai, sin $XDG_RUNTIME_DIR y con el PATH
  del sistema (sin bubblewrap, `setpriv --no-new-privs`). `.git/config`, `.envrc`, `~/bin`, `~/snap` y sitecustomize:
  persistentes.
- **H4.** systemctl como root: lista CERRADA de servicios (`formas_root.UNIDADES_PERMITIDAS`).
- **M-a.** Llaves solo en `/etc/apt/keyrings`; nunca sobre una llave o una `.list` que ya existe (núcleo y brazo).
- **M-b.** Los comodines y las rutas relativas se resuelven con la carpeta de cada trozo (`cd`); borrar, mover o enlazar
  una carpeta que contiene lo de Markai (`~/.local`, `~/.config`) es prohibido.
- **M-c.** La tarjeta de root enseña en la pregunta de dónde vienen los programas («de ppa.launchpadcontent.net/…»).
  La contraseña de polkit además del código está preparada (acción `org.markai.brazo.terminal`, auth_admin, con la orden
  en el mensaje) y APAGADA (`verbos.TERMINAL_ROOT_CON_CONTRASENA = False`): lo decide JC.
- **M-d (abierto).** La caja comparte la red del equipo: ve sockets abstractos (XWayland) y localhost. Falta probar
  pasta o slirp4netns en un equipo de verdad.
- **Bajo.** `journalctl` de las unidades de Markai (también con comodín): prohibido.

**Tercera revisión 28/11:**
- **A1.** `confianza.entorno_limpio` mira también los valores: `QT_QPA_PLATFORM` solo «wayland»; `WAYLAND_DISPLAY`,
  `DISPLAY` y `DBUS_SESSION_BUS_ADDRESS` iguales a los del núcleo (si el núcleo no los tiene, solo los de siempre);
  fuera `IBUS_*`, `AT_SPI_*` y los `XDG_*_HOME/_DIRS` que no son los de serie. La cara instalada se cierra si no es
  Wayland. El texto con el código y el campo donde se escribe no se exponen a la accesibilidad; el eco del código sale
  como «•••». La caja delicada deja en solo lectura `~/.config/systemd`, `environment.d`, `plasma-workspace/env`,
  `autostart`, `autostart-scripts` y `kwinrc` (se crean si faltan; si alguno es un enlace, no se ejecuta).
- **A2.** `~/Markai` y `~/Markai/terminal` tienen que ser carpetas de verdad, de la persona y sin enlaces (lstat); si
  no, no se ejecuta.
- **M1.** La caja normal tapa `/media`, `/mnt` y `/srv`. **M4.** Leer sus carpetas de siempre (Documentos, Descargas,
  Imágenes, Música, Vídeos, Escritorio) es normal: se ven en solo lectura y la caja va sin red; si además usa internet,
  o escribe en ellas, pide el código.
- **M2.** Tras añadir un repositorio, `/etc/apt/preferences.d/markai-terminal-<repo>`: prioridad 100 para lo de ese
  origen (no reemplaza nada del sistema) y 500 para lo que se pidió instalar en la misma orden. Nunca pisa una que ya
  existe. **M3.** Sin teamviewerd, anydesk ni cockpit.
- **B1.** La marca «por algo que leí» dura toda la tarea de terminal. **B2.** `curl -T~/Markai/terminal/x` ya no se toma
  por Markai. **B3.** El taller fuera del modo agente se rechaza en el código.
- **M-c ENCENDIDO** (`verbos.TERMINAL_ROOT_CON_CONTRASENA = True`): root pide además la contraseña en la ventana del
  sistema. Pendiente de que JC lo confirme; si no, False.

**Tras la prueba en la VM (28/11):** la contraseña de polkit se pide en el `Permiso` de `terminal.root`, después del
código y ANTES de dar la ficha (la ficha de 2 min empieza a contar con la contraseña puesta; el núcleo espera el Permiso
hasta 330 s). Si no, el brazo dice por qué: `contrasena_cancelada` («Cancelaste la contraseña: no cambié nada»),
`contrasena_tiempo` o `contrasena`; la barra lo dice tal cual. Quitar un PPA (`add-apt-repository -r ppa:…`) o una
fuente (`rm /etc/apt/sources.list.d/NOMBRE.list`) es una forma de root más (con código y contraseña), solo si la añadió
la terminal: tiene su pin `markai-terminal-*`, que se quita con ella.
