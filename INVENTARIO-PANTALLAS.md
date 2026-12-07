# Inventario de pantallas y estados · Markai OS (25/10/2026)

Base del diseño. Todo lo que ve una persona, desde la ISO hasta el uso diario. Para cada estado: qué se ve hoy, dónde aparece «Ubuntu» y qué hay que tocar para cambiarlo.

Fuentes: la máquina de pruebas (Ubuntu 26.04.1 + capa Markai), dos instalaciones solas desde la ISO de hoy y la ISO oficial. Lo marcado **(por ver)** no lo he visto en pantalla: sale de los archivos y hay que confirmarlo con una captura.

Dificultad: **F** fácil (un archivo o un ajuste nuestro) · **M** media (un paquete o tema propio) · **D** difícil (rehacer un programa de Canonical o firmar el arranque).

## 0 · Lo legal primero: la marca de Canonical

Fuente: [Política de propiedad intelectual de Canonical](https://canonical.com/legal/intellectual-property-policy), apartado 3 «Your use of Ubuntu». Fechada el 15/07/2015 y vigente hoy (ubuntu.com/legal redirige ahí).

- Se puede redistribuir Ubuntu **solo sin modificar**. Markai OS lo modifica, así que hay dos caminos: que Canonical lo apruebe, certifique o proporcione (con un acuerdo de licencia que puede ser de pago), o seguir la frase literal: *«Otherwise you must remove and replace the Trademarks and will need to recompile the source code to create your own binaries.»*
- Lo mismo dicho de otra forma: **quitar y sustituir todas sus marcas** (nombre y logos), y además **recompilar desde el código fuente para tener binarios propios**.
- La misma frase añade: *«This does not affect your rights under any open source licence applicable to any of the components of Ubuntu.»* Las licencias libres de cada programa siguen valiendo, pero la política pide binarios propios para la recopilación de Canonical.
- **«Basado en Ubuntu»:** la política no lo menciona. Solo permite referirse a Ubuntu en textos y en software «para usarse con o sobre Ubuntu», siempre que no parezca respaldado por Canonical. No se puede usar la marca en nombres de software. **Pendiente:** que lo revise un abogado antes de poner «basado en Ubuntu» en el producto.
- **Consecuencia práctica (opinión honesta):** quitar logos y textos es trabajo de diseño y de empaquetado, y es asumible. Lo de recompilar todos los binarios es otra liga: o se firma un acuerdo con Canonical (como hizo Linux Mint en 2015) o se recompila (infraestructura propia de compilación), o se cambia la base a **Debian**, cuya política de marca no pide recompilar. Es decisión de JC, con consejo legal, antes de publicar (hito 8). Para pruebas privadas no cambia nada.
- **Arranque seguro (Secure Boot):** el cargador firmado que usamos (shim + GRUB) es de Canonical y busca la carpeta `EFI/ubuntu`. Una carpeta o firma propias exigen un shim firmado por Microsoft para nosotros (**D**). Con Debian pasa lo mismo, pero con la firma de Debian.

## 1 · Antes de instalar (la ISO)

| Estado | Qué se ve hoy | Dónde aparece «Ubuntu» | Qué tocar | Dif. |
|---|---|---|---|---|
| Menú del ordenador al elegir USB | Nombre del volumen | Ya pone «Markai OS» (`-V` en `hacer-iso.sh`) | Nada | — |
| GRUB de la ISO | Lista en texto blanco sobre negro, 30 s. «Instalar Markai OS (basado en Ubuntu)» + «Boot from next volume» + «UEFI Firmware Settings» (en inglés) | En el texto de nuestra entrada (frase de hecho, pendiente de lo legal) | Tema de GRUB propio (fondo, letra, colores) y textos en español en el `grub.cfg` que reescribe `hacer-iso.sh`. Bajar el tiempo de espera | F |
| Arranque en vivo (Plymouth) | Tema `bgrt`: logo del fabricante (en máquina virtual, ninguno) + rueda que gira + marca de agua abajo | **Marca de agua `watermark.png` del tema spinner = logo Ubuntu** (por ver en la ISO; en el sistema instalado está). Letra «Ubuntu Light» en los textos | Tema Plymouth propio dentro del squashfs de la ISO (livefs-edit puede tocarlo) | M |
| Escritorio de la sesión en vivo | GNOME con el instalador abierto, fondo y dock de Ubuntu | **Icono «Install Ubuntu»**, fondo Ubuntu, usuario en vivo «ubuntu», equipo «ubuntu» (por ver) | Fondo, nombres y lanzador en la sesión en vivo (squashfs) | M |
| Instalador: idioma, accesibilidad, teclado, red, «probar o instalar», tipo de instalación, apps y actualizaciones, disco, cuenta (nombre, equipo, usuario, contraseña), zona horaria, resumen, instalando (diapositivas), terminado | El instalador oficial (`ubuntu-desktop-bootstrap`, hecho con Flutter). Nuestra configuración deja todos los pasos a la persona | **Título «Install Ubuntu», logo, diapositivas de Ubuntu, textos con «Ubuntu»** (por ver paso a paso) | El instalador admite «sabores» (lo usan otras variantes oficiales) con su propia marca, pero hay que **recompilarlo** con los nuestros. Alternativa: instalador propio más simple (autoinstall + pantallas nuestras) | D |
| Fin de la instalación | «Quita el medio de instalación y pulsa Intro» | — | Texto propio (Plymouth/casper) | F |

## 2 · Primer arranque

| Estado | Qué se ve hoy | Dónde aparece «Ubuntu» | Qué tocar | Dif. |
|---|---|---|---|---|
| Menú de arranque del ordenador | Entrada «ubuntu» | **Nombre de la entrada EFI y carpeta `EFI/ubuntu`** | Nombre propio = shim firmado propio (ver Secure Boot) | D |
| GRUB del sistema | Oculto (`GRUB_TIMEOUT_STYLE=hidden`). Sale si falla un arranque o se pulsa Esc | **«Ubuntu», «Opciones avanzadas para Ubuntu»**: el nombre sale de `NAME` en `/etc/os-release` | Cambiar `os-release` (ver «Acerca de») y añadir un tema de GRUB | F/M |
| Plymouth al arrancar | Tema `bgrt`: logo del fabricante + rueda + marca de agua | **`watermark.png` = logo Ubuntu**. Letra «Ubuntu Light». Textos en inglés («Installing Updates…», «Do not turn off your computer») | Tema Plymouth propio (es el «arranque» que hace el agente de diseño) | M |
| Consola de texto (si algo falla) | «Ubuntu 26.04.1 LTS» | **`/etc/issue`, `/etc/issue.net`** | Archivos propios (vienen del paquete base-files: usar dpkg-divert) | F |
| Inicio de sesión (GDM) | Lista de personas, contraseña. Logo abajo | **Logo `/usr/share/pixmaps/ubuntu-logo-text-dark.svg`** (ajuste `org.gnome.login-screen logo`) | Ajuste dconf de GDM con nuestro logo | F |
| Bienvenida de GNOME (primera entrada) | Asistente de primera vez (privacidad, cuentas en línea…) | **Páginas de Ubuntu: Ubuntu Pro, «Ayuda a mejorar Ubuntu» (`ubuntu-insights`)**, textos con el nombre (por ver) | `/usr/share/gnome-initial-setup/vendor.conf` permite saltar páginas. Decidir si la bienvenida la hace Markai (voz) y quitar la de GNOME | F/M |
| Saludo de Markai | Voz (Supertonic F1), notificación y ventana del agente | — | Texto y voz provisionales. Nombre «Markai OS» pendiente (¿«Mia OS»?) | F |

## 3 · Uso diario

| Estado | Qué se ve hoy | Dónde aparece «Ubuntu» | Qué tocar | Dif. |
|---|---|---|---|---|
| Escritorio | GNOME con barra superior, dock a la izquierda (`ubuntu-dock`), tema Yaru (acento naranja) | **Fondo Ubuntu** (paquete `ubuntu-wallpapers`; en la máquina de pruebas está el de GNOME), **dock e iconos Yaru de Ubuntu**, extensiones `*@ubuntu.com` | Fondo, acento y tema propios (dconf). Decidir si sobra el dock (principio 1: la interfaz es el agente) | F/M |
| Cuadrícula de aplicaciones | Todas las apps | **«App Center» (Ubuntu), «Security Center», «Software y actualizaciones», «Ayuda» (guía de Ubuntu), «Informe de problemas»** | Ocultar o sustituir: la tienda y las actualizaciones las hace el agente | F/M |
| Ventana del agente | Página web en el navegador con «Markai OS» | — (sí se ve el marco de Firefox) | Ventana propia sin marco de navegador (modo app o ventana GTK) | M |
| Escuchando | Velo oscuro + círculo azul que respira + «Te escucho…» | — | Piel del agente de diseño (`/usr/lib/markai/piel`) | F |
| Pensando o trabajando | Mismo velo + «Pensando…» + lo que pidió | — | **Falta:** progreso en tareas largas (instalar, actualizar). Diseñar el estado «trabajando» | M |
| Hablando | Velo + respuesta en grande mientras la dice | — | Piel | F |
| Pide permiso (✅) | El velo se aparta, se abre la ventana del agente con ✅/❌ y dice «Para esto necesito tu permiso» | — | Diseñar el ✅ como estado propio (hoy es la web) | M |
| Bloqueado / se niega | Lo explica en voz y en la ventana | — | Texto claro y amable. Diseño | F |
| Error del agente | «Algo ha fallado: …» en la ventana | — | Mensajes humanos y propios | F |
| Error de un programa | Ventana de fallo de Ubuntu | **Apport/Whoopsie: «Ubuntu ha sufrido un error interno»** | Quitar apport y whoopsie (o desactivarlos). El agente avisa a su manera | F |
| Sin micrófono | Nada: la escucha espera en silencio | — | **Falta:** decirlo («No encuentro micrófono») y mostrarlo | F |
| Sin red | El agente sigue funcionando (IA local). Icono de red de GNOME | — | **Falta:** un estado «sin internet» en el agente (no puede buscar ni instalar) | F |
| Actualizando | `markai-actualizar` en silencio. Pero también salen los avisos de Ubuntu | **«Software Updater», «Ubuntu 26.10 ya está disponible» (`Prompt=lts` en `/etc/update-manager/release-upgrades`), anuncios de Ubuntu Pro/ESM en apt y en el motd** | Quitar `update-notifier` y `update-manager`, `Prompt=never`, desactivar las noticias de apt (`pro config set apt_news=false`) o quitar `ubuntu-pro-client`. Las actualizaciones las anuncia el agente | F/M |
| Ajustes › Acerca de | Nombre y logo del sistema | **«Ubuntu 26.04.1 LTS» y el logo (`NAME`, `PRETTY_NAME`, `LOGO=ubuntu-logo` en `/etc/os-release`)** | os-release propio: `NAME="Markai OS"`, `ID=markai`, `ID_LIKE="ubuntu debian"`, logo y URLs nuestras. Lo pisa cada actualización de base-files: dpkg-divert o un paquete propio | M |
| Otros textos | `/etc/lsb-release` (DISTRIB_ID=Ubuntu), motd de la consola (`/etc/update-motd.d/` con ayuda de Ubuntu), letra «Ubuntu» (`fonts-ubuntu`, su licencia permite usarla) | **lsb-release, motd** | Archivos propios (dpkg-divert) y quitar los motd de Ubuntu | F |
| Apagando o reiniciando | Diálogo de GNOME + Plymouth al apagar | Marca de agua de Plymouth | El mismo tema Plymouth propio | M |
| Nombre del equipo | Lo elige la persona en el instalador | — | — | — |

## 4 · Lo que falta diseñar (no existe todavía)

- **Abrir y cerrar cada cosa** (ventanas, menú de inicio, avisos, la superficie) con animaciones propias de Markai: el círculo y el líquido, sin temas de terceros. Dos niveles según el equipo: «guau» en uno bueno y ligera, con la misma estética, en uno básico (JC, 28/10).
- **Estado «trabajando»** con progreso (instalar una app, actualizar, buscar).
- **Sin micrófono** y **sin internet**, dichos y mostrados.
- **✅ propio** (hoy es una página web).
- **Bienvenida de Markai** completa: hoy es voz + notificación + ventana. Falta la primera conversación (para qué sirve, cómo hablarle, privacidad del oído).
- **Apagar la escucha** («Markai, deja de escucharme») e indicador permanente de que oye. GNOME ya enseña el icono del micrófono en la barra cuando se graba.
- **Varias personas en el mismo equipo**: hoy comparten la carpeta «Markai OS» y la escucha arranca en cada sesión.

## 5 · Resumen de «Ubuntu» por dificultad

- **F (nuestros archivos):** grub.cfg de la ISO, issue, lsb-release, motd, logo de GDM, vendor.conf de la bienvenida, avisos de actualización, apport/whoopsie, apps de la cuadrícula, fondo y acento.
- **M (temas o paquetes propios):** Plymouth (ISO y sistema), os-release con dpkg-divert, sesión en vivo, dock y tema.
- **D (programas o firmas de Canonical):** instalador `ubuntu-desktop-bootstrap` (recompilarlo como «sabor» o hacer uno propio), entrada EFI «ubuntu» y Secure Boot, y la exigencia legal de recompilar los binarios.
