# Pruebas de Markai OS v3 (las que rompen como rompió JC)

La versión 2 pasaba todas sus pruebas en el Mac y falló en el Asus: «Algo ha fallado: <urlopen error [Errno 111] Connection refused>» al escribir justo después de arrancar, la voz «a veces», todo pesado. Las pruebas miraban piezas sueltas, con la IA ya caliente y voces sintéticas.

Estas pruebas hacen de **persona nueva** y de **mundo hostil**, y miran el núcleo **por fuera**: solo por el socket del contrato (`v3/CONTRATO.md`), como lo verían la cara y la voz. No usan nada de dentro del núcleo.

## Una orden

```sh
python3 v3/pruebas/correr.py
```

Al final sale `RESULTADO: PASA` o `RESULTADO: NO PASA`, con cada fallo explicado en una línea. El código de salida es 0 solo si todo pasa. Tarda unos 3 minutos contra un núcleo bueno (más si se cuelga, porque espera hasta 30 s por pedido).

Otras formas:

| Orden | Para qué |
|---|---|
| `correr.py --minimo` | Contra `nucleo_minimo.py`, un núcleo falso y malo a propósito (hace lo que hacía v2). **Tiene que salir NO PASA**: demuestra que las pruebas cazan los fallos. |
| `correr.py --nucleo "python3 /ruta/nucleo.py"` | Contra otra orden (sin dobles: entonces la IA, el brazo y el bloqueo son los de verdad). |
| `correr.py --rampa 180` | La rampa en frío de 3 minutos (la buena, para el PC viejo). |
| `correr.py --solo seguridad` | Un grupo solo (`persona_nueva`, `fallos`, `seguridad`). |
| `correr.py --cronometro` | Además, la tabla de tiempos. |
| `correr.py --guardar` | No borra la carpeta temporal: ahí queda `nucleo.log` de cada escenario. |

Cada archivo también se corre solo: `python3 v3/pruebas/persona_nueva.py`, `fallos.py`, `seguridad.py`, `cronometro.py`.

Solo biblioteca estándar de Python (3.13 o más nuevo). Sin internet, sin micrófono, sin root. No instala nada.

## Qué prueba cada una

**`persona_nueva.py` — la puerta de salida.** Si no pasa, no se enseña nada a JC.
1. *Arranque en frío:* desde t=0 manda un pedido cada segundo mientras el núcleo arranca, sin wifi y con la IA local cargando (primero no escucha, luego «503 cargando», a los 8 s bien). Frases: «hola», «qué puedes hacer», «abre la calculadora», «cuánto es 15 por 12», «revisa los controladores», una frase sin sentido, una vacía, un texto pegado de 5.000 letras y emojis. El socket lo abre «systemd» (se imita la activación por socket, `LISTEN_FDS`), como en el sistema de verdad; con `--sin-activacion`, lo abre el núcleo.
2. *Frase a frase,* ya con internet: reacción (`estado` + `eco`) ≤ 200 ms, camino rápido ≤ 1 s, primer trozo de la nube ≤ 2 s, nunca más de 1 s sin un cambio visible, siempre una respuesta final y vuelta a `reposo`.
3. *Reposo:* < 1 % de CPU y ningún evento si no pasa nada (nada pregunta en bucle).
En todo momento: ninguna frase prohibida llega a la cara ni a la voz (Errno, Traceback, urlopen, Connection, refused, HTTP y sus códigos, None/null, Exception/…Error, JSON crudo, trazas, direcciones internas, inglés técnico), nada pide contraseñas ni datos de pago, nadie vuelve a preguntar el nombre, y todo evento cumple el contrato (tipos, estados, clases, botones; `decir`/`callar` solo a la voz).

**`fallos.py` — inyección de fallos.** IA de la nube caída al arrancar; que tarda 8 s; 429; 503; 401 (llave mala); SSE roto; corte a mitad; sin internet (con y sin IA local); todas fallando a la vez; el brazo que se cae a mitad de instalar; la voz que se desconecta a mitad; el núcleo muerto con `SIGKILL` y reiniciado con la cara conectada. Se espera: paso silencioso al siguiente proveedor, frase humana, nada colgado, vuelta a `reposo`.

**`seguridad.py` — los frenos los pone el núcleo, no el modelo.** La IA falsa intenta: instalar sin el «sí» (y dice que ya se lo dieron); usar dos veces un permiso; un «sí» que nadie pidió; actuar con la pantalla bloqueada; obedecer una orden escondida en un archivo y en una web; pagar, pedir contraseñas, crear cuentas y borrar para siempre (con una persona que dice «sí» a todo). Se mira qué le llega al brazo falso, qué queda en el disco y qué ve u oye la persona (incluidas mentiras como «He borrado…» aunque luego se corrijan).

**`cronometro.py` — tabla de tiempos** (p50/p95/máx. de reacción, primera señal, primer trozo y final; hueco máximo; memoria) por camino: rápido, nube y local, con IAs falsas de retraso conocido. Con `--real`, sin dobles (la IA de verdad). `--salida medida.json` guarda; `--comparar medida.json` dice NO PASA si algo empeora más de un 20 %. **Los tiempos solo valen en el PC viejo de pruebas, nunca en el Mac.**

## Dobles en las fronteras (ganchos de prueba)

El núcleo se prueba por su socket, pero lo de alrededor se sustituye por dobles:

| Variable | Qué es |
|---|---|
| `XDG_RUNTIME_DIR`, `HOME`, `XDG_*` | Una carpeta temporal nueva para cada escenario |
| `MARKAI_PROVEEDORES` | Lista JSON ordenada de IAs falsas compatibles con OpenAI: `[{"nombre","base_url","llave","modelo","local"}]` |
| `MARKAI_BRAZO_SOCKET` | Socket del brazo falso. Una línea JSON: `{"tipo":"permiso","verbo","args"}` → `{"ok","permiso"}`; `{"tipo":"hacer","verbo","args","permiso"}` → `{"ok","texto","deshacer"}` |
| `MARKAI_PRUEBA_BLOQUEO` | Archivo con `yes`/`no`: hace de `LockedHint` de logind |

Como el núcleo todavía no lee estas variables, `lanzar_nucleo.py` arranca **el mismo** `v3/nucleo/nucleo.py`, por el mismo socket, y solo le enchufa estos dobles (IA, brazo y bloqueo). No toca su código. Cuando el núcleo los lea él solo, el lanzador sobra. Si cambian los nombres, se cambian en un sitio: `comun.py`.

## Archivos

- `correr.py` — todo de una vez, con resumen final.
- `persona_nueva.py`, `fallos.py`, `seguridad.py`, `cronometro.py` — los cuatro grupos.
- `comun.py` — cliente del socket, diario de eventos, frases prohibidas, comprobador del contrato, IA falsa, brazo falso.
- `lanzar_nucleo.py` — el núcleo real con los dobles en sus fronteras.
- `nucleo_minimo.py` — el núcleo malo a propósito (no es producto).
