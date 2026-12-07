# Kit de diseño · Markai OS

Para la sesión que construye el sistema en el M4. Todo lo que el usuario ve sale de aquí; si algo no está en el kit, se pregunta antes de improvisar.
Página visual del kit: `index.html` (logos, esfera viva, fondos y vídeos). Responde punto por punto a `FORMATOS-SO.md` (lo que pidió la sesión del SO); el índice está en la sección 8.

## 0. La regla de oro

**Markai OS es un agente con un sistema detrás.** El protagonista es la esfera: es el agente, es el punto de la i del logo y es la única cosa viva y azul de la pantalla.

1. **Debian, KDE y cualquier marca de terceros no se ven nunca** en una pantalla que vea el usuario: ni en el arranque, ni en el instalador, ni en el login, ni en el selector de fondos, ni en «Acerca del sistema», ni en un diálogo de error. Debian es la base técnica y no tiene que notarse.
2. **La esfera SUSTITUYE al punto de la i**, en su sitio exacto. La i de «markai» va siempre sin punto (ı) y la esfera ocupa el centro y el diámetro exterior del anillo del SVG (`logo/esfera-posicion.json`). Nunca dos puntos ni la esfera al lado. Para montarla sobre un logo en pantalla: `MarkaiEsfera.montaLogo(svg, esfera)`.
3. **Una sola esfera viva por pantalla: el agente.** Puede haber satélites (esferas pequeñas que salen de ella y vuelven), pero nada más se mueve como ella. En los fondos la esfera es paisaje: está quieta, a otra escala, y no compite con la del dock.
4. **El azul es solo de la esfera y de su energía** (anillos, ondas, la línea de señal). Botones, enlaces y focos van en blanco o negro.
5. **La esfera es la del líquido** (el shader de la web y de Mia, en `esfera/markai-esfera.js`), no un círculo plano. El anillo plano del SVG solo vale en impresión, tamaños de menos de 24 px o donde no haya forma de dibujar la esfera.
6. **Nada aparece de la nada:** cada elemento nace de la esfera o del anterior y vuelve a ella (técnica de la skill `animacion-markai`). Las ventanas, avisos y tarjetas salen de la esfera; lo que se cierra, se lo traga.

### Qué hay que quitar de Debian y KDE (lista de control)
El fallo anterior: «cambiabas el fondo de escritorio y todo era de Debian». Puntos por donde se cuela la marca de terceros:
- **`desktop-base`** (el paquete de marca de Debian: fondos, tema de GRUB, Plymouth, login). Sustituirlo por un paquete propio (p. ej. `markai-desktop-base`) que registre nuestras imágenes en sus alternativas (`desktop-background`, `desktop-grub`, `desktop-theme`, `desktop-login-background`…; comprobar los nombres en la versión de Debian usada) y quitar los fondos de Debian y de KDE (`plasma-workspace-wallpapers` y similares) para que **el selector de fondos solo enseñe los de `fondos/`**.
- **GRUB:** oculto (timeout 0, menú solo con Shift). Si se ve, fondo negro y nada más.
- **Plymouth:** tema propio (punto 1 de la sección 3). `quiet splash` para que no salgan mensajes con «Debian».
- **SDDM (login), KSplash, look-and-feel de Plasma:** paquete de look-and-feel propio (`org.markai.os`) con el panel, el dock, el splash y los colores de este kit como valores por defecto.
- **`/etc/os-release`, `/etc/issue`, `lsb-release`, nombre del equipo:** «Markai OS». «Acerca del sistema» (kinfocenter, `kcm-about-distrorc`): logo `logo/png/icono-oscuro-256.png`, nombre y web markaistudio.com.
- **Calamares (instalador):** branding propio (sección 3.2). Las diapositivas hablan del agente, no de Debian.
- **Iconos del menú, cursores, sonidos de inicio, página de inicio del navegador, diálogos de fallo (DrKonqi):** revisar uno a uno; nada con logo de terceros.

## 1. Logo (ronda 2, variante A «pegado»)
Se usa la **A · pegado** de `identidad/os-marca/` (la recomendada en la ronda 2: «markai» en Schibsted 700 con la ı sin punto, «os» en 500 al 42 % pegado, como «markaistudio»). En ESTADO y CORRECCIONES no consta que JC eligiera otra; si la cambia, se regenera con `herramientas/kit-os/logos.mjs`.

| Archivo | Uso |
|---|---|
| `logo/markai-os-esfera-oscuro.svg` · `-claro` | **Principal en pantalla.** Esfera rellena con la luz del líquido en el punto de la i. Oscuro = sobre negro; claro = sobre blanco. |
| `logo/markai-os-oscuro.svg` · `-claro` | El anillo oficial (impresión, menos de 24 px). Su `<circle data-esfera>` marca dónde va la esfera viva. |
| `logo/markai-os-*-negro` · `-bianco` | Monocromo (un solo color). |
| `logo/simbolo-i-*.svg` | La i con la esfera: el símbolo del sistema. La casa madre tiene la M; el sistema, la i. La M nunca va junto al nombre. |
| `logo/icono-oscuro.svg` · `icono-claro.svg` · `favicon.svg` | Icono de app (baldosa con esquinas al 22 %). PNG de 16 a 1024 en `logo/png/`. |
| `logo/esfera-posicion.json` | Centro y radio de la esfera en cada logo (unidades del viewBox y relativos). |

**Posición de la esfera en el logo horizontal** (viewBox `-4 -87.24 435.29 115.24`): centro (311.30, −72.27), radio exterior 10.455 → relativo: x 72,43 % del ancho, y 12,99 % del alto, diámetro 4,80 % del ancho.
Aire mínimo alrededor del logo: la altura de la «m». Tamaño mínimo: 96 px de ancho (por debajo, el símbolo i).

## 2. Sistema visual

### Paleta
| Token | Valor | Uso |
|---|---|---|
| `--mos-nero` | #000000 | Fondo principal, barra superior |
| `--mos-bianco` | #FFFFFF | Texto sobre negro, tarjetas, instalador |
| `--mos-cielo` | #7FB0E8 | Esfera y su energía **sobre negro** |
| `--mos-blu` | #2D6BD6 | Esfera y su energía **sobre blanco** |
| `--mos-sabbia` | #D8C3A0 | Apoyo (fondo «sabbia») y **estado de error** de la esfera |
| `--mos-nebbia` | #8FA1B3 | Apoyo, texto terciario sobre negro |
| `--mos-gris` | #6A6A6A | Etiquetas mono sobre blanco |
| `--mos-linea` | #E5E5E5 / rgba(255,255,255,.28) | Líneas sobre blanco / sobre negro |
| `--mos-cristal` | rgba(18,18,20,.86) + blur 24 px | Dock y paneles (en ligero, sin blur y opacidad .96) |

Negro y blanco totales, en bandas (nunca todo negro sin respiro: el instalador es blanco con banda negra, las tarjetas son blancas). Nada de degradados morados, brillos de neón ni robots.

### Tipografía
- **Schibsted Grotesk** (700 / 500 / 400) para todo. **JetBrains Mono** 500 solo para datos: hora, contadores, nombres de archivo, etiquetas en mayúsculas.
- Licencia: ambas **SIL Open Font License 1.1** (`tipografia/OFL.txt`): se pueden incluir, modificar y redistribuir en el sistema, también comercialmente; no se venden sueltas y el nombre reservado no se usa en versiones modificadas. Archivos en `tipografia/` (woff2; para el sistema, instalar los TTF de las mismas familias desde sus repositorios oficiales) y `tipografia/fuentes.css` (incrustadas, para HTML).
- Fuente del sistema por defecto (kdeglobals): Schibsted Grotesk 10 pt; monoespaciada: JetBrains Mono 10 pt.

| Nivel (a 1920×1080) | Tamaño / peso | Ejemplo |
|---|---|---|
| Display | 132 px / 500, −0,03 em | Reloj del login |
| Título | 64–66 px / 700, −0,02 em | «Ciao. Sono il tuo agente.» |
| Voz del agente | 34–46 px / 500 | Lo que dices / lo que responde |
| Cuerpo | 22 px / 400–500 | Textos del instalador |
| Interfaz | 18–19 px / 500 | Filas de tarjeta, botones |
| Pequeño | 14–15 px / 500 | Barra superior |
| Etiqueta mono | 13 px / 500, +0,1 em, mayúsculas | `STANOTTE · 3 AGENTI` |

Radios: tarjetas 16 px, campos y botones en píldora, dock 22 px, iconos 22 %. Sombra de tarjeta: `0 24px 60px rgba(0,0,0,.35)`.

### Movimiento: duraciones y curvas
| Token | Curva | Para |
|---|---|---|
| `--mos-settle` | `cubic-bezier(0.16, 1, 0.3, 1)` | Todo lo que **llega**: rápido y frena largo, sin rebote |
| `--mos-viaje` | `cubic-bezier(0.45, 0, 0.55, 1)` | La esfera **viaja** de un punto a otro |
| `--mos-traga` | `cubic-bezier(0.32, 0, 0.67, 0)` | Lo que **la esfera se traga** o se va |
| `--mos-expo` | `cubic-bezier(0.19, 1, 0.22, 1)` | Aparición de luz (punto que se enciende) |

| Duración | Uso |
|---|---|
| 120 ms | Pulsar, hover |
| 240 ms | Cambios pequeños de interfaz |
| 400–500 ms | Cambio de estado de la esfera (el componente suaviza solo) |
| 600 ms | Abrir overlay, panel o aviso desde la esfera |
| 800–900 ms | Viaje de la esfera |
| 1.200 ms | Cambio de escala extremo (la esfera llena la pantalla) |
| 6–7 s | Arranque completo; apagado 2,5 s |

Ritmo («Densidad y pulido», skill `animacion-markai`): en una transición larga pasa algo nuevo cada 0,5–1 s; nunca una esfera sola y quieta con texto.

## 3. Pantalla por pantalla
Cada pantalla: qué se ve · qué hace la esfera · cómo pasa a la siguiente. Los vídeos de `movimiento/` son la referencia exacta de tiempos (30 fps, 1920×1080, encadenados: cada uno empieza donde acaba el anterior).

### 3.1 Arranque (GRUB oculto + Plymouth) → login · `movimiento/markai-os_arranque-login.mp4` (7 s)
- **Se ve:** negro. Nada más que la esfera y el logo.
- **Esfera:** 0–0,5 s un punto de luz se enciende en el centro (expo). 0,5–1,3 s se abre en la esfera viva (150 px, settle). Mientras carga, **piensa**: el líquido corre y tres satélites orbitan (si el arranque tarda, este tramo va en bucle). 2,6–3,3 s se encoge y viaja al punto de la i (viaje). 3,1–3,6 s **el palo de la i cae de la esfera**; 3,5–4,4 s las letras nacen de la i hacia los dos lados; «os» al 42 %.
- **Transición:** 4,8–5,1 s el logo sube y se apaga; 5,05–6,3 s la esfera baja, crece y **se vuelve el horizonte** del login (cruza la pantalla entera: es el momento «wow»). 5,75–7 s el login sube elemento a elemento (120 ms de escalonado).
- Plymouth no tiene WebGL: `so/plymouth/esfera-256/` y `esfera-192/` (14/11, el «amanecer»: 92 PNG transparentes cada una a 20 fps, 32 de un punto de luz que se abre en la esfera y 60 de reposo en bucle sin costura, más un `resplandor` amplio y quieto detrás; la esfera mide ≈ 25 % del alto, 192 px en pantallas de menos de 1000 px de alto y 256 en las demás, y nunca se encoge; se regeneran con `node sistema/debian/tema/plymouth/hacer-cuadros.mjs`, que usa el mismo shader de la esfera), `logo.png` y `logo@2x.png`; fondo `#000000`. Orden en un tema script: esfera en bucle en el centro mientras carga; al terminar, el logo con la esfera en el punto de la i. Imagen fija: `fondos/pantallas/splash_*.png`.

### 3.2 Instalador (Calamares) · `fondos/pantallas/installer_*.jpg`, maqueta `fondos/maquetas/installer.jpg`
- **Se ve:** blanco con banda negra a la izquierda (640 px): logo arriba, los pasos sobre una línea vertical (Lingua, Tastiera, Rete, Disco, Account, Installazione), número en mono. A la derecha, título de 64 px, una frase y las opciones; botón negro en píldora «Avanti».
- **Esfera:** pequeña (26 px) sobre la línea, en el paso actual; la línea ya recorrida se enciende en Cielo. Al pulsar «Avanti» **viaja** al paso siguiente (900 ms, viaje) y el contenido de la derecha entra desde abajo (settle, 600 ms). Durante la copia de archivos, la esfera crece a la derecha (200 px) y **piensa**; las diapositivas son frases cortas de lo que hará el agente. Al terminar: estado **hecho** (✓) y «Riavvia».
- **Transición:** el reinicio enlaza con 3.1.

### 3.3 Login (SDDM) → escritorio · `movimiento/markai-os_login-scrivania.mp4` (6 s), fondo `fondos/pantallas/login_*.jpg`
- **Se ve:** negro; la esfera asoma 150 px por abajo como un horizonte (su líquido se mueve despacio). Reloj grande, fecha en mono, avatar, nombre, campo en píldora, «Invio per entrare». Ningún logo: el horizonte es la marca.
- **Esfera:** al escribir, **escucha** (ticks que vibran en su borde). Contraseña mal: estado **error** (sacudida corta y tinte Sabbia) y el campo tiembla una vez. Contraseña bien: los puntos del campo **caen dentro de la esfera** (traga, escalonados 35 ms) y destella (**hecho**).
- **Transición:** 1,9–2,4 s el login baja y se apaga; 2,1–2,9 s la esfera sube y llena el centro de la pantalla; 2,85–3,65 s **se recoge en el dock**. El escritorio aparece detrás, la barra baja, el dock se abre desde la esfera hacia los lados, los iconos aparecen del centro hacia fuera y la tarjeta «Stanotte» entra con sus filas.

### 3.4 Primer arranque / bienvenida · maqueta `fondos/maquetas/benvenuto.jpg`
- **Se ve:** negro. Esfera de 260 px arriba del centro, «Ciao. Sono il tuo agente.» (66/700) y debajo «Parliamo un minuto e preparo il sistema per te.» Abajo, en mono: «Tieni premuto Spazio e parla · oppure scrivi».
- **Esfera:** **habla** mientras la frase se escribe palabra a palabra; luego **escucha**. Cada respuesta del usuario (nombre, empresa, idioma, cuentas) se escribe y **vuela dentro de la esfera**; la siguiente pregunta nace de ella.
- **Transición:** al terminar, igual que login → escritorio (la esfera llena la pantalla y se recoge en el dock).

### 3.5 Escritorio · maqueta `fondos/maquetas/scrivania.jpg`, fondo por defecto `traccia`
- **Se ve:** fondo `traccia` (la huella luminosa que deja la esfera al irse al dock). Barra superior negra de 32 px: espacio de trabajo a la izquierda, fecha y hora en mono en el centro, red y batería a la derecha; **sin logo** (la marca es la esfera). Dock flotante de cristal oscuro abajo, con seis iconos de línea blancos y la esfera de 50 px en el centro, un poco elevada. Tarjeta blanca «Stanotte · 3 agenti» con lo que se hizo de noche.
- **Esfera:** reposo (respira ±3 % cada 3,2 s). Si hay algo que decidir, un satélite queda orbitando despacio a su alrededor.
- Ventanas: se abren saliendo de su icono con escala 0,96 → 1 (settle, 400 ms) y **al minimizar se las traga la esfera** (efecto de KWin propio, traga, 500 ms).

### 3.6 Panel / lanzador
- **Se ve:** al pulsar Super, un panel de cristal oscuro se abre **desde la esfera del dock** (máscara circular que crece desde su centro, 600 ms settle) con un solo campo: «Chiedi o cerca». Debajo, apps y archivos recientes en dos columnas.
- **Esfera:** sube 12 px y **escucha**. El lanzador es el agente: si lo escrito es una app o un archivo, se abre; si es una petición, pasa a 3.7 sin cambiar de pantalla.
- **Transición:** Esc → el panel se recoge en la esfera (traga, 400 ms).

### 3.7 El agente: escuchando · pensando · hablando · haciendo
`movimiento/markai-os_invoca.mp4` (6 s) y `movimiento/markai-os_compito.mp4` (8 s).
- **Invocar** (Super + Espacio o el atajo de voz): 0,5–0,8 s la esfera late en el dock; 0,8–1,7 s sale del dock al centro y crece a 230 px; el escritorio se va atrás (desenfoque 14 px, brillo −60 %, escala 0,97).
- **Escuchando:** ticks alrededor que vibran con la voz real (`el.level`) y ondas que llegan a la esfera. Lo que dices se escribe debajo palabra a palabra (46/500, cada palabra sube y se enciende).
- **Pensando:** el líquido corre, tres satélites orbitan con profundidad (detrás pequeños y tenues, delante nítidos). **La esfera se traga la frase**: las palabras vuelan dentro de ella.
- **Haciendo:** la esfera se encoge (96 px) y va a trabajar junto a lo que toca. Por cada acción sale un satélite que toca el elemento (la fila se ilumina en Cielo al 22 %) y el elemento viaja en arco a su destino; los contadores cambian en mono. Las tarjetas de resultado se arman fila a fila.
- **Hablando:** la esfera late con la voz y suelta ondas; la respuesta se escribe debajo (34/500).
- **Hecho:** traga y suelta, destello, un anillo que se abre una vez y el ✓ blanco se dibuja. Vuelve al dock (900 ms) y el escritorio recupera la luz.

### 3.8 Avisos (notificaciones) y deshacer · `movimiento/markai-os_annulla.mp4` (5,5 s)
- **Aviso:** tarjeta blanca abajo a la derecha, junto al dock. **Nace de la esfera**: un satélite sale del dock, viaja y se convierte en la tarjeta (punto → píldora → tarjeta, 600 ms). Siempre que el agente haya hecho algo, el aviso lleva «Annulla».
- **Deshacer:** la esfera sube del dock, **el líquido gira al revés** (`el.verso = -1`) y todo vuelve por el mismo camino por el que llegó (la tarjeta se pliega dentro de la esfera, los archivos vuelven de la carpeta a su fila, en orden inverso). Luego **hecho** y el aviso cambia a «Annullato. Tutto com'era.»
- El agente solo pregunta lo que importa de verdad (dinero, lo que sale en tu nombre); lo demás lo hace y deja el «Annulla».

### 3.9 Apagado · `movimiento/markai-os_apagado.mp4` (2,5 s)
- El arranque al revés: las ventanas se recogen en la esfera, las letras vuelven a la i, el palo sube dentro de la esfera, la esfera se encoge a un punto de luz y se apaga.

## 4. La esfera (componente)
`esfera/markai-esfera.js` (sin dependencias) · demo `esfera/demo.html` · PNG de respaldo `esfera/esfera-viva-1080.png`.

| Estado | Qué hace |
|---|---|
| `riposo` | Respira ±3 % cada 3,2 s; el líquido gira despacio |
| `ascolta` | Crece al 110 %, ticks que vibran con la voz, ondas que entran |
| `pensa` | El líquido corre (×3,2), tres satélites en órbita con profundidad |
| `parla` | Late con la voz (`el.level` o envolvente simulada), ondas que salen |
| `fatto` | Traga y suelta, destello, anillo que se abre, ✓ blanco |
| `permesso` | Pide permiso: anillo quieto a su alrededor que late despacio (1,3 s); respira como en reposo |
| `errore` | Sacudida corta, tinte Sabbia, anillo roto que gira; el líquido casi se para |

Entradas: `nivel` (volumen de voz 0–1: ticks al escuchar, latido y ondas al hablar) y `agudo` (tono 0–1: ondas más rápidas y más luz al hablar). En JS: `el.level` y `el.agudo`.

**Reposo sin gasto (regla del SO, lección de CPU del 27/10):** en el sistema, en reposo y en permiso solo hay respiración (escala en el hilo de render); el líquido se queda quieto y no corre ningún reloj. El componente QML ya lo hace. En la web y en los vídeos el líquido gira despacio en reposo; en el SO, no.

**QML (Qt 6.8 / Plasma 6):** `esfera/qml/MarkaiEsfera.qml` + `esfera/qml/esfera.frag` (GLSL 440; se compila con `qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o esfera.frag.qsb esfera.frag`). Propiedades: `estado`, `nivel`, `agudo`, `ligero` (sin shader: degradado radial, solo transform y opacity), `chiaro`. **No está probado en Qt** (aquí no hay Qt): es la base fiel al diseño; la sesión del SO lo compila y lo ajusta.

Uniforms del shader (iguales en JS y QML): `t` tiempo del líquido, `a` remolino, `w` tinte de error, `g` destello, `e` suavizado del borde, `k` densidad. Donde no hay shader (Plymouth, GRUB): la secuencia PNG de `so/plymouth/` o la imagen fija.

## 5. Versión «wow» y versión ligera
El sistema decide al arrancar y se puede cambiar en Ajustes («Effetti: completi / leggeri»).
- **Wow** (GPU real, ≥ 8 GB de RAM, ≥ 4 núcleos; el renderer no es `llvmpipe` ni software): esfera WebGL a 60 fps, desenfoque detrás del dock y de los overlays, cambios de escala extremos (la esfera llena la pantalla), satélites, fondo vivo (`fondos/markai-os_orizzonte_vivo_1920x1080.mp4` o la esfera en vivo), ventanas que se las traga la esfera.
- **Ligero pero bonito** (equipos básicos, o «reducir movimiento» activo): la esfera en CSS (atributo `lite`: degradado con la misma luz, un brillo que gira, 30 fps, 24 ticks y un solo satélite), **sin desenfoque** (solo oscurecer), los cambios de escala extremos se sustituyen por un fundido de 300 ms con la esfera creciendo solo al doble, duraciones ×0,6, fondos fijos en JPG. Lo que no cambia: la esfera en el punto de la i, los estados, las curvas, la tipografía y que todo nazca de la esfera.
- Con «reducir movimiento»: la esfera quieta (con su luz) y cambios de estado por fundido.

## 6. Fondos
`fondos/markai-os_<nombre>_3840x2160.jpg` y `_1920x1080.jpg`:
| Nombre | Tono | Uso |
|---|---|---|
| `traccia` | oscuro | **Escritorio por defecto** (la huella de la esfera, sin esfera: no compite con la del dock) |
| `orizzonte` | oscuro | Login y bloqueo (la esfera es el horizonte). Versión viva en bucle: `markai-os_orizzonte_vivo_1920x1080.mp4` (12 s) |
| `orbe-scuro` | oscuro | La esfera grande saliendo por la esquina con su corona de ticks |
| `macro` | oscuro | El líquido de cerca, llena media pantalla |
| `orbite` | oscuro | La esfera con sus satélites y órbitas |
| `la-i` | oscuro | La i de markai a escala de cartel, con la esfera en su punto |
| `banda` | negro + blanco | La línea de señal llega a la esfera sobre el corte de las dos bandas |
| `orbe-chiaro` | claro | Esfera Blu sobre blanco con órbitas grises |
| `sabbia` | claro | Esfera sobre Sabbia |

Pantallas: `fondos/pantallas/` (splash, login, instalador) y maquetas con la interfaz en `fondos/maquetas/`.

## 7. Cómo se regenera
`identidad/herramientas/kit-os/`: `logos.mjs` (logos y PNG), `escenas.html` (todas las escenas, `?f=<nombre>`), `build.mjs` (`node build.mjs todo`), `formatos.mjs` (carpeta `so/` y fondos 16:10) y `paginas.mjs` (index y demo). Motor: Puppeteer, sharp y ffmpeg (los mismos de los reels).

## 8. Lo que pidió la sesión del SO (`FORMATOS-SO.md`) → dónde está
| Pedido | Archivo |
|---|---|
| 1. Logo SVG claro/oscuro, símbolo cuadrado, PNG 16–512 | `logo/*.svg` · `logo/icono-*.svg` · `logo/png/icono-oscuro-{16,24,32,48,64,128,256,512,1024}.png` |
| 2. Esfera QML (reposo, escucho, pienso, hablo, permiso; `nivel`, `agudo`; ligero y completo) | `esfera/qml/MarkaiEsfera.qml` + `esfera/qml/esfera.frag` (estados: `riposo`, `ascolta`, `pensa`, `parla`, `permesso`, más `fatto` y `errore`) |
| 3. Plymouth: logo 1x/2x, secuencia PNG transparente 30 fps en bucle, 256 y 512 | `so/plymouth/` |
| 4. GRUB: fondo 1920×1080 y logo | `so/grub/` |
| 5. SDDM: fondo 3840×2160 y logo SVG | `fondos/pantallas/login_3840x2160.jpg` · `logo/markai-os-esfera-oscuro.svg` · maqueta `fondos/maquetas/login.jpg` (el tema QML lo monta el SO con la esfera QML) |
| 6. Fondos a 3840×2160 y 2560×1600 | `fondos/markai-os_*_3840x2160.jpg` · `_2560x1600.jpg` (9 fondos; también 1920×1080) |
| 7. Calamares: logo 256, bienvenida 1280×720, diapositivas 800×450 | `so/calamares/` |
| 8. Tokens en JSON y fuentes TTF con licencia | `tokens.json` · `tipografia/*.ttf` · `tipografia/OFL.txt` |
| 9. Transiciones: duración, easing, qué se mueve y de dónde a dónde | sección 3 de este archivo + `movimiento/*.mp4` |

Pantalla de 1366×768: todo está pensado a 1920×1080; a 1366×768 se escala ×0,71 (tamaños de `tokens.json`) y la esfera del dock no baja de 40 px.
