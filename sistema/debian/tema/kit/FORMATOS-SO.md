# Formatos que pide la sesión «SO agentico» (29/10/2026)

Pantalla base: 1366×768 (Asus) hasta 4K. Todo vectorial o a 4K para que escale.
1. **Logo:** SVG maestro claro y oscuro; solo el símbolo (cuadrado) y el logo completo. PNG para iconos: 16, 24, 32, 48, 64, 128, 256 y 512.
2. **Esfera (lo más importante):** componente QML para Qt 6.8 / Plasma 6.
   - Estados: reposo, escucho, pienso, hablo, permiso.
   - Entradas: `nivel` (volumen de voz, 0–1) y `agudo` (0–1).
   - Modo ligero: sin shaders, solo gradientes, transform y opacity.
   - Modo completo: puede usar ShaderEffect (fuente GLSL 4.40; lo compila él con qsb).
   - En reposo, nada se anima solo salvo una respiración suave (lección de CPU del 27/10).
3. **Arranque (Plymouth):** logo PNG 1x y 2x; animación como secuencia de PNG transparentes a 30 fps, bucle de 2–3 s, a ~256 y 512 px; el fondo como color.
4. **Menú de arranque (GRUB):** fondo PNG 1920×1080 y logo PNG.
5. **Login (SDDM):** tema QML si se puede; si no, fondo 3840×2160 y logo SVG.
6. **Fondos:** 6, a 3840×2160 y 2560×1600, en PNG o JPG de alta calidad.
7. **Instalador (Calamares):** logo PNG 256, imagen de bienvenida de ~1280×720 y diapositivas de ~800×450 (o QML).
8. **Tokens** (colores, radios, duraciones, easings) en JSON, y las fuentes TTF/OTF con su licencia (OFL).
9. **Transiciones:** los vídeos son la referencia. En KIT.md, para cada una: duración, easing, qué se mueve y de dónde a dónde.
