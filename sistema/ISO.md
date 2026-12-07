# Cómo se hace la ISO de Markai (borrador · 25/10)

Partimos de la ISO oficial de Ubuntu 26.04.1 y le añadimos lo nuestro, sin rehacer Ubuntu desde cero.

## Herramienta
**livefs-edit** (de un desarrollador de Canonical, mwhudson/livefs-editor en GitHub). Abre la ISO, añade archivos, paquetes y la configuración de instalación, y la vuelve a cerrar. Va por terminal, así que se puede repetir con un script. Cubic es la alternativa con ventanas, pero su guía es antigua y no está confirmada para 26.04.
- Se instala dentro de «Markai pruebas»: `apt install xorriso squashfs-tools gpg python3-debian liblz4-tool` y `pip install` desde su repositorio. Está aprobada como «herramienta para la ISO».
- Validador de la configuración: `scripts/validate-autoinstall-user-data.py`. Si la configuración tiene un error, el instalador pasa a modo manual sin avisar.

## Qué lleva la ISO
1. Carpeta `/markai` en la ISO: el agente, `sistema/` y la voz (Supertonic 3, preparada con `instalar-voz.sh`).
2. Ollama y la IA básica (qwen3.5:4b, unos 4 GB) en el «pool» de la ISO: se instalan sin internet.
3. Configuración de instalación (`autoinstall`) con:
   - Pasos que sigue eligiendo la persona: idioma, teclado, red, disco y su cuenta (nombre y contraseña). Así se cumple «instalador con contraseña normal».
   - `late-commands`: `curtin in-target -- /cdrom/markai/sistema/montar-sistema.sh`, más copiar la IA y la voz. Es el mismo script que se prueba en la máquina de pruebas.
4. Marca: nombre, logo, fondo y pantalla de arranque (Plymouth). Los diseños los decide JC.

## Hito visible (el 3)
Arrancar la ISO → instalar → al entrar, el **primer saludo** (`sistema/saludo`) habla con la voz de Markai OS (`decir`) y abre la ventana del agente. Si falla, usa la voz de reserva de Ubuntu (más robótica).

## Lo que aún no sé (se confirma en la máquina de pruebas)
- Si el instalador de escritorio de 26.04 deja dejar la cuenta como paso interactivo dentro de `autoinstall`. Algunos usuarios dicen que entonces la cuenta se crea después, en el asistente de primer arranque de GNOME, que además pisa el fondo y el nombre del equipo. Si es así, la marca se pone por otro camino (paquete de tema por defecto).
- Archivos de más de 4 GB en una ISO: la IA básica ronda ese límite. Lo compruebo.
- **Arranque seguro (Secure Boot):** una ISO modificada no va firmada por Canonical. En PCs con Secure Boot activado habrá que desactivarlo o firmarla nosotros. Para la versión pública hay que resolverlo.
- **Marca registrada de Ubuntu:** Canonical no deja distribuir una versión modificada con su nombre ni su logo. Markai debe llevar su propia marca y quitar la de Ubuntu de lo visible. Se puede decir «basado en Ubuntu». Antes de publicar hay que leer su política de marca.
- ~~pkexec~~ → resuelto con servicios markai-instalar@APP y una regla de polkit (probado en «Markai pruebas»).
- Que las personas que se creen después de instalar entren en el grupo `markai`.
- `abrir_programa` aún usa la orden del Mac; en Linux hay que cambiarla.

Fuentes: punkto.org/blog/ubuntu_26_autobuilding · discourse.ubuntu.com/t/autoinstall-yaml-for-ubuntu-26-04/73083 · help.ubuntu.com/community/LiveCDCustomization
