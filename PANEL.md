# Panel de 4 revisores · Markai OS (25/10/2026)

Cuatro revisores independientes. Ninguno vio las conclusiones de los otros. Leyeron PLAN.md, INVENTARIO-PANTALLAS.md, ESTADO.md y el código. Ninguno probó el sistema en marcha.

1. Dueño de una pyme en Italia (4 equipos, 5 empleados).
2. Seguridad y administración de sistemas.
3. Diseño de producto y UX.
4. Persona nada técnica de 50 años, que usa el móvil.

Las decisiones las toma JC. Este documento no cambia nada del código.

## Veredictos en una línea

- **Pyme:** «Hoy es un juguete bien hecho.» No lo pondría en sus equipos: faltan copias de seguridad, correo de verdad, trabajo en equipo y versión para PC. Pagaría 10–15 €/mes por equipo por un plan empresa con todo eso y soporte en italiano.
- **Seguridad:** el diseño está por encima de la media (usuario sin privilegios, encierro de systemd, polkit estrecho, frenos en código). Para una persona con conocimientos en beta, sí; para cualquiera, todavía no. Para una oficina, no.
- **Diseño:** cumple «la interfaz es el agente» solo a medias. El velo con el círculo es la idea buena, pero el primer uso, el ✅ y lo que se ve entre pedidos siguen siendo «Ubuntu con un chat».
- **Persona no técnica:** entiende la idea y le gusta («como una secretaria dentro»). No lo instalaría sola: los discos le dan pánico y sale «Install Ubuntu». Lo usaría si alguien se lo deja puesto y le explican que no graba nada.

## Dónde coinciden

1. **La escucha siempre activa preocupa a los cuatro.**
   - Seguridad: obedece a cualquier voz (la tele, una visita) y cambia el sistema sin ✅.
   - Pyme: en una oficina abierta, ¿a quién obedece?
   - Persona no técnica: ¿quién más lo oye? ¿Cómo se apaga?
   - Diseño: falta «deja de escucharme» y un indicador siempre visible.
2. **La espera de 17 s sin señales.** A los 5 s parece colgado. Falta un «vale, voy» inmediato y un estado «trabajando» con progreso.
3. **El primer contacto sigue siendo de Ubuntu.** El instalador dice «Install Ubuntu», los pasos de discos están en inglés, sale la bienvenida de GNOME y una web de 4 pasos con órdenes de terminal.
4. **No hay copias de seguridad.** Para la pyme es lo único que de verdad la hunde.
5. **Varias personas en un mismo equipo no funcionan.** Comparten carpeta, código de acceso, registro y agente.
6. **Lo que más gusta (a tres de los cuatro):**
   - Que nunca pague ni pida contraseñas.
   - Que pida permiso antes de borrar.
   - Que sea gratis y funcione sin internet en un portátil viejo.
   - Que salude y hable.

## Hechos que señalan (a confirmar)

- `enviar_correo` hoy solo lo apunta («enviado (simulado)»): el correo real no existe todavía.
- `brazo` no repite el filtro de terminales (solo está en `frenos.py`).
- Todo el grupo `markai` lee el código de acceso y puede escribir la configuración, el registro y los encargos.
- Las apps de Flathub entran sin ✅. Son de terceros, sin revisar, y pueden pedir acceso a toda la carpeta personal.
- El nombre de una red wifi cercana no cuenta como contenido de fuera, aunque lo pone cualquiera. Conectarse a una red abierta no pide ✅.
- Ollama y SearXNG no se ponen al día con «actualizar».
- Si el agente no responde, la escucha puede caerse sin avisar, y dice «Hecho» aunque no haya hecho nada.
- El velo no sale hasta terminar las dos pasadas de Whisper: mientras hablas, la pantalla no reacciona.

## Para quién es (propuesta)

**Primero: el ordenador de casa que se maneja hablando.** Una persona por equipo y portátiles viejos que vuelven a servir. Lo instala alguien de confianza o viene preinstalado. Es donde ya brilla (voz, gratis, sin internet, nunca paga) y donde la seguridad es más fácil.

**Después, de pago: Markai para oficinas pequeñas.** Incluiría copias, correo real, carpeta compartida, un agente por persona, gestión a distancia, soporte y versión para PC. El sistema sigue gratis; se paga el servicio, unos 10–15 € al mes por equipo según la pyme.

Descartado como foco: juguete o demostración técnica.

## Cambios por prioridad

**P0 · Seguridad, antes de probarlo con nadie**
1. Pedir ✅ en pantalla para los cambios del sistema pedidos por voz, hasta que sepa quién habla. Choca con el principio 1c, así que lo decide JC. Mínimo: ✅ para Flathub y para redes abiertas.
2. `brazo` con filtro propio de terminales, y que solo acepte encargos de su agente.
3. Modo «una persona por equipo» por defecto. Para varias personas: un agente por persona.
4. Registro que no se pueda borrar ni cambiar.

**P1 · Experiencia**
1. «Escucho» al instante: un «tin» y el velo en cuanto oye algo parecido a «Markai».
2. Estado «trabajando» con pasos y progreso. A los 6 s: «esto tarda un poco, te aviso».
3. El ✅ dentro del velo, sin abrir otra ventana.
4. La primera conversación por voz en el velo, en lugar de la bienvenida de GNOME y la web de 4 pasos.
5. Errores dichos y vistos: sin micrófono, sin internet, agente caído.
6. «Markai, para», «deja de escucharme» y un punto siempre visible que indique si escucha.
7. Una sola identidad (nombre y género) en voz, web y pantalla.

**P1 · Producto**
1. Quitar «Ubuntu» de lo visible.
2. Un instalador sencillo en español («usar todo el disco» o «junto a Windows»), o venderlo preinstalado.
3. ISO para PC (amd64).
4. Respuesta inmediata en menos de 1 s y tareas simples terminadas en 5–8 s.

**P2 · Valor**
1. Copias automáticas y recuperar pidiéndolo.
2. Correo real (hito 5).
3. Tareas que ahorran tiempo de verdad: facturas a Excel, ordenar PDF.
4. Mantenimiento: actualizaciones de seguridad, cortafuegos y cifrado de disco.
5. Decisión legal sobre la base.

**P3 · Fase oficina:** carpeta compartida, un usuario por empleado, gestión a distancia, registros centrales, pausa global y soporte.

## Decisiones que necesita JC

1. **Base: Ubuntu o Debian.** La política de Canonical exige, para redistribuir un Ubuntu modificado, su aprobación (con licencia, quizá de pago) o quitar sus marcas **y recompilar todos los binarios**. Debian no pide recompilar. Hay que decidirlo antes de publicar, con consejo legal. Para las pruebas privadas no cambia nada.
2. **Para quién es:** casa primero (propuesta) u oficina.
3. **✅ por voz:** si los cambios del sistema pedidos hablando necesitan ✅ en pantalla (más seguro) o siguen sin preguntar (principio 1c).
4. **Nombre e identidad:** «Markai OS» o «Mia OS», y el género del agente.
