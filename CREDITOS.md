# Créditos y licencias de Markai OS

Markai OS es obra de **Markai Studio**. Esta lista dice qué va dentro de la ISO y de las
actualizaciones, quién lo hizo y con qué licencia. Lo marcado **[por confirmar]** falta por comprobar.

Copia en el sistema instalado: `/usr/share/doc/markai/` (con `LICENSE`, `LICENSE-ARTE` y `MARCA.md`).

## 1. Lo de Markai Studio

| Qué | Autor | Licencia |
|---|---|---|
| El código: el agente (`v3/`: núcleo, brazo, barra o «cara», dock, voz, oído, sistema, la bienvenida y la guía), `sistema/`, `agente/`, el instalador y los guiones de la ISO y de las actualizaciones | Markai Studio | GPL-3.0-or-later ([`LICENSE`](LICENSE)) |
| Los temas para KDE (aspecto, entrada SDDM, esfera, fondo en movimiento) y los shaders GLSL propios | Markai Studio | GPL-3.0-or-later |
| Fondos de pantalla (alba, campo, contraluz, duna, eclipse, monolito, obsidiana, pulso y trazo; fijos y bucles «_vivo») y protectores de pantalla (Pianeta, Onde, Corona, Magnete y Risonanza) | Markai Studio, generados por código | CC BY-SA 4.0 ([`LICENSE-ARTE`](LICENSE-ARTE)) |
| Tema de escritorio, colores, el vidrio de las ventanas (tema de Kvantum «Markai» y «MarkaiLigero»), iconos propios, animación de arranque, imágenes del instalador y de la entrada | Markai Studio, creado por sus agentes de IA, a mano y por código | CC BY-SA 4.0 |
| Frases grabadas de la voz (`v3/voz/grabadas/`, hechas con Kokoro, ver abajo) | Markai Studio | CC BY-SA 4.0 |
| Clasificador de la palabra «Markai» (`markai.npz`) | Markai Studio | CC BY-SA 4.0 (sus atribuciones en `v3/sistema/modelos/LICENCIA-openwakeword.txt`) |
| El nombre «Markai», «Markai OS» y el logo | Markai Studio | Marca: no los cubre ninguna licencia ([`MARCA.md`](MARCA.md)) |

Sobre el arte: los fondos y los protectores se hicieron entre el 5 y el 6/11 y el 20/11/2026 con
un agente de Claude Code, todo por código (degradados, grano y formas con un render propio, shaders
GLSL propios y vídeo con ffmpeg; vídeos H.265 sin audio). No llevan fotos, vídeos, música ni modelos de
imagen o vídeo de fuera; las referencias (macOS Sonoma, Material 3, Shadertoy, Codrops, KDE) solo se
estudiaron. El resto del arte propio también es obra de Markai Studio, hecho por sus agentes (Claude Code) sin
material de fuera: el logo y el símbolo, en SVG escritos a mano; la esfera, con un shader propio; el tema, el arranque
(Plymouth, GRUB), el instalador y las animaciones de entrada y apagado, generados por código; y los dibujos de línea
de los iconos (`sistema/debian/tema/iconos/color/linea/`), trazos SVG escritos a mano el 06/11/2026 (commit 65efddb).

## 2. La IA local (dentro de la ISO)

| Qué | Autor | Licencia | Enlace |
|---|---|---|---|
| Qwen3.5-2B (la IA básica, archivo `Qwen3.5-2B-Q4_K_M.gguf`) | Equipo Qwen (Alibaba Cloud); conversión GGUF de Unsloth | Apache-2.0 | https://huggingface.co/Qwen/Qwen3.5-2B · https://huggingface.co/unsloth/Qwen3.5-2B-GGUF |
| llama.cpp (versión b11606), con ggml dentro | Georgi Gerganov y colaboradores (ggml-org) | MIT | https://github.com/ggml-org/llama.cpp |

Se compila dentro de la fábrica de la ISO; el instalado lleva `llama-server` y sus librerías.

## 3. Modelos pequeños (dentro de la ISO)

| Qué | Autor | Licencia | Enlace |
|---|---|---|---|
| openWakeWord v0.5.1: `oww-melspectrogram.onnx` y `oww-embedding.onnx` (este último reimplementa «speech_embedding» de Google) | David Scripka; Google | Apache-2.0 | https://github.com/dscripka/openWakeWord · https://tfhub.dev/google/speech_embedding/1 |
| Silero VAD (`silero_vad.onnx`, detector de voz) | Silero Team | MIT | https://github.com/snakers4/silero-vad |
| U²-Net pequeño (`u2netp.onnx`, quitar el fondo de una foto), en el archivo que publica rembg | Xuebin Qin y otros; Daniel Gatis (rembg) | Apache-2.0 (modelo); MIT (rembg) | https://github.com/xuebinqin/U-2-Net · https://github.com/danielgatis/rembg |

Los textos completos van al lado de cada modelo: `/usr/lib/markai/v3/sistema/modelos/LICENCIA-*.txt`.
De openWakeWord solo van los «rasgos» (Apache-2.0); sus palabras ya entrenadas (licencia no comercial)
no se usan ni van dentro.

## 4. Voz y dictado

| Qué | ¿Va dentro? | Autor | Licencia | Enlace |
|---|---|---|---|---|
| Voz Piper «es_ES-davefx-medium», la reentrenada del 09/11/2026 (la voz sin internet «rápida», elegida por JC el 26/11), leída con los fonemas del español de Latinoamérica | Sí, solo en x86-64: `/usr/lib/markai/voz/piper` (en la ISO, o bajada con su huella tras actualizar). Para sherpa-onnx se le añaden sus metadatos y `tokens.txt` (ver la licencia) | Rhasspy / Michael Hansen y la Open Home Foundation; datos de Nabu Casa; base «rdh» de r-dh | MIT (repositorio de voces); datos CC0; base rdh CC0 (cadena entera CC0). Fuentes, revisión fijada y huellas: `v3/sistema/modelos/LICENCIA-piper-es_ES-davefx.txt` | https://huggingface.co/rhasspy/piper-voices · https://github.com/OHF-Voice/voice-datasets · https://github.com/r-dh/dutch-vl-tts |
| Voz Piper «en_US-kristin-medium» (la voz sin internet «rápida» en inglés, elegida por JC el 15/12), leída con los fonemas «en» de espeak-ng | Sí, solo en x86-64: `/usr/lib/markai/voz/piper-en` (en la ISO). Solo se usa con el sistema en inglés. Para sherpa-onnx se le añaden sus metadatos y `tokens.txt` | Rhasspy / Michael Hansen y la Open Home Foundation; voz y datos de Bryce Beattie (audiolibros de LibriVox) | MIT (repositorio de voces); datos de dominio público (LibriVox); entrenada desde cero. Fuentes, revisión fijada y huellas: `v3/sistema/modelos/LICENCIA-piper-en_US-kristin.txt` | https://huggingface.co/rhasspy/piper-voices · https://librivox.org · https://brycebeattie.com/files/tts/ |
| Voz Piper «it_IT-serena-medium» (la voz sin internet «rápida» en italiano, elegida por JC el 15/12), leída con los fonemas «it» de espeak-ng | Sí, solo en x86-64: `/usr/lib/markai/voz/piper-it` (en la ISO). Solo se usa con el sistema en italiano | Rhasspy / Michael Hansen y la Open Home Foundation; datos «serena-synthetic-it-27h» de Marco Baccarani; frases de Tatoeba | MIT (repositorio de voces); datos CC-BY-4.0 (atribución: «serena-synthetic-it-27h» by Marco Baccarani); frases Tatoeba CC BY 2.0 FR. Fuentes, revisión fijada y huellas: `v3/sistema/modelos/LICENCIA-piper-it_IT-serena.txt` | https://huggingface.co/rhasspy/piper-voices · https://huggingface.co/datasets/committa/serena-synthetic-it-27h · https://tatoeba.org |
| Kokoro-82M v1.0 (voz «ef_dora»): la voz sin internet «natural» y las frases grabadas (`v3/voz/grabadas/`) | Las frases grabadas, sí. El modelo (132 MB, int8 de sherpa-onnx) **no va en la ISO**: se baja solo, una vez, con wifi y su huella, en los equipos modernos (procesador con AVX2 y 4 núcleos o más) | hexgrad (arquitectura StyleTTS 2, de yl4579); conversión de sherpa-onnx | Apache-2.0. En su entrenamiento, con atribución: Koniwa `tnc` (CC BY 3.0) y SIWIS (CC BY 4.0). Ver `v3/sistema/modelos/LICENCIA-kokoro.txt` | https://huggingface.co/hexgrad/Kokoro-82M |
| eSpeak NG (datos del español, `espeak-ng-data`, para las dos voces sin internet) | Sí, junto a cada voz (solo los 6 archivos del español de Latinoamérica) | Reece H. Dunn, Jonathan Duddington y colaboradores | GPL-3.0-or-later (`LICENCIA-espeak-ng.txt`) | https://github.com/espeak-ng/espeak-ng |
| Canary-180M-Flash (NVIDIA, int8 de sherpa-onnx): el dictado sin internet, desde 381729a | Sí, solo en x86-64: `/usr/lib/markai/dictado/canary` (en la ISO, o bajado con su huella tras actualizar) | © NVIDIA Corporation (Markai Studio no está vinculado a NVIDIA ni cuenta con su respaldo) | CC-BY-4.0, con atribución (`v3/sistema/modelos/LICENCIA-canary.txt`) | https://huggingface.co/nvidia/canary-180m-flash |
| sherpa-onnx 1.13.8 (motor del dictado y de las voces sin internet), con su onnxruntime | Sí, solo en x86-64: `/usr/lib/markai/dictado/lib` | Xiaomi / k2-fsa; Microsoft (onnxruntime) | Apache-2.0; MIT (onnxruntime) | https://github.com/k2-fsa/sherpa-onnx |
| Parakeet (NVIDIA) | No va (solo se midió en el banco de voz) | NVIDIA | CC-BY-4.0 | — |
| whisper.cpp | No: el dictado sin internet usa Canary con sherpa-onnx. El puente `v3/voz/oido_whisper.c` es nuestro | Georgi Gerganov y colaboradores (ggml-org) | MIT | https://github.com/ggml-org/whisper.cpp |
| Supertonic | No (voz de reserva del código de voz; no va en Markai OS 1) | Supertone | **[por confirmar: OpenRAIL-M para el modelo]** | https://huggingface.co/Supertone/supertonic |
| Otras voces Piper | No: solo se usaron para fabricar los datos de entrenamiento de `markai.npz` (lista en `LICENCIA-openwakeword.txt`) | Rhasspy / Michael Hansen y autores de cada voz | MIT (programa); cada voz con la suya | https://github.com/rhasspy/piper |

Nunca van (26/11, comprobado por su huella en la fábrica, en la bajada y en la ISO: `voz_local.VETADAS`): la voz Piper
«es_MX-ald-medium» que publica sherpa-onnx (se afinó sobre «lessac», con licencia de investigación) y la ald reentrenada
(se come la primera palabra). En los equipos que ya tenían la de sherpa, la actualización la quita y pone davefx.

## 5. Letras

| Qué | Autor | Licencia | Enlace |
|---|---|---|---|
| Schibsted Grotesk | The Schibsted Grotesk Project Authors | OFL-1.1 | https://github.com/schibsted/schibsted-grotesk |
| JetBrains Mono | The JetBrains Mono Project Authors | OFL-1.1 | https://github.com/JetBrains/JetBrainsMono |
| Carlito (paquete `fonts-crosextra-carlito`, para cartas y cuentas) | Łukasz Dziedzic (tyPoland) / Google | OFL-1.1 | https://github.com/googlefonts/carlito |
| DejaVu Sans (convertida para el menú de arranque) y Unifont (GRUB) | Proyecto DejaVu; Roman Czyborra y GNU Unifont | Licencia de DejaVu (libre); GPL-2.0-or-later con excepción de letras / OFL-1.1 (Unifont) | https://dejavu-fonts.github.io · https://unifoundry.com/unifont/ |

El texto de la OFL va con las letras: `/usr/share/fonts/truetype/markai/OFL.txt`.

## 6. El sistema base y los programas (paquetes de Ubuntu y de Mozilla)

Markai OS está **basado en Ubuntu** (26.04 LTS). Ubuntu es una marca de Canonical Ltd.; Markai OS no
está hecho ni respaldado por Canonical.

Todo lo que viene como paquete se baja sin cambios de los repositorios de Ubuntu (o de Mozilla, para
Firefox). La licencia exacta de cada paquete está en el propio sistema:
`/usr/share/doc/<paquete>/copyright`. La lista con la versión de cada paquete que lleva la ISO queda en
`/usr/share/doc/markai/paquetes.txt`. Los más visibles:

| Qué | Autor | Licencia principal |
|---|---|---|
| Linux (el núcleo) | Linus Torvalds y colaboradores | GPL-2.0-only |
| linux-firmware | Varios fabricantes | Varias; parte no es libre pero se puede repartir |
| KDE Plasma 6, Dolphin, Konsole, Kate, Ark, Gwenview, Okular, KCalc, Spectacle, Skanpage, KDE Connect | KDE | GPL-2.0-or-later y LGPL-2.1-or-later, sobre todo |
| Qt 6 (la usan la barra y el dock) | The Qt Company y colaboradores | LGPL-3.0 (o GPL) |
| SDDM (pantalla de entrada) | Proyecto SDDM | GPL-2.0-or-later |
| Calamares (el instalador) | Calamares team | GPL-3.0-or-later |
| Ajustes de Calamares de Debian (`calamares-settings-debian`, con nuestra marca encima) | Debian | La de su `copyright` **[por confirmar]** |
| Firefox (de packages.mozilla.org) | Mozilla | MPL-2.0 |
| LibreOffice (Writer y Calc) | The Document Foundation | MPL-2.0 |
| CUPS, HPLIP y controladores de impresión, SANE | OpenPrinting, HP y otros | Apache-2.0 / GPL, según cada uno |
| PipeWire, WirePlumber, NetworkManager, systemd, GRUB, Plymouth | Sus proyectos | GPL / LGPL / MIT, según cada uno |
| ONNX Runtime (`python3-onnxruntime`), Python 3, NumPy | Microsoft; PSF; NumPy | MIT; PSF-2.0; BSD-3-Clause |
| Syncthing («mis cosas en todos mis equipos», paquete `syncthing` de Ubuntu) | The Syncthing Authors | MPL-2.0 |
| Kvantum (el motor que pinta el vidrio de Markai en las ventanas, paquetes `qt6-style-kvantum` y `qt5-style-kvantum` de Ubuntu; el tema «Markai» es propio, dibujado por `sistema/debian/tema/kvantum/generar.py`) | Pedram Pourang (Tsu Jan) | GPL-3.0-or-later |
| Breeze para GTK y la sincronización de colores de KDE con GTK (`breeze-gtk-theme`, `kde-config-gtk-style`: Firefox con los colores del sistema) | KDE | LGPL-2.1-or-later; GPL-2.0-only o GPL-3.0-only |
| Flatpak, Samba, rsync, OpenSSL y demás herramientas | Sus proyectos | Las de cada paquete |

Programas que Markai **ofrece descargar** solo con tu sí (no van en la ISO): las IA más potentes
(Qwen3.5-4B, Qwen3.5-9B, Qwen3.5-35B-A3B y Qwen3.6-35B-A3B, de Alibaba, Apache-2.0, en GGUF de
Unsloth), los controladores de NVIDIA (no libres) y el complemento de HP (no libre: se avisa de su
licencia antes de aceptarla). Lo que se baja solo, una vez, con wifi (nunca con datos del celular) y con
su huella, sin coste: el dictado y la voz sin internet en un equipo actualizado por USB que no los trae, y la voz
natural (Kokoro) en los equipos modernos (sección 4). Los servicios de la nube (por ejemplo, para el dictado) son
opcionales, con la cuenta de cada persona, y no van dentro.

## 7. Código fuente (oferta que exige la GPL)

La ISO de Markai OS reparte programas compilados con licencia GPL. Sus fuentes se consiguen así:

- **Lo de Markai Studio** (la barra `markai-cara` y el dock `markai-dock`, compilados en la fábrica de
  la ISO, y todo lo demás de Markai): el código fuente completo de cada versión publicada, con los
  guiones para compilarlo (`v3/cara/construir.sh`, `v3/dock/construir.sh`,
  `sistema/ubuntu/hacer-iso-ubuntu.sh`), en el repositorio público del proyecto:
  enlazado junto a la descarga de cada versión (mismo sitio, sin pedirlo a nadie). La mayor parte del agente es Python y QML y ya va
  en la ISO tal cual, en `/usr/lib/markai/`.
- **llama.cpp**: la versión exacta (b11606) en https://github.com/ggml-org/llama.cpp/releases/tag/b11606
  (MIT; se compila sin cambios).
- **Los paquetes de Ubuntu**: sin cambios, con sus fuentes en los repositorios de Ubuntu. Con el sistema
  instalado: `apt-get source <paquete>`; en la web: `https://launchpad.net/ubuntu/+source/<paquete>`.
  La versión exacta de cada uno está en `/usr/share/doc/markai/paquetes.txt`.
- **Firefox**: https://ftp.mozilla.org/pub/firefox/releases/ (MPL-2.0).

Por si alguna fuente de terceros dejara de estar en esos sitios (los paquetes con GPL-2.0 piden que quien
reparte el binario pueda dar su fuente): durante al menos tres años desde que se publique cada versión de la
ISO, Markai Studio dará a quien la pida una copia de las fuentes de lo que esa ISO lleva con licencia GPL, por
no más de lo que cueste enviarlas. Contacto: info@markaistudio.com · https://markaistudio.com
