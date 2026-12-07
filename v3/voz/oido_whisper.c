// SPDX-License-Identifier: GPL-3.0-or-later
/* oido_whisper.c · puente mínimo entre el oído de Markai (Python) y whisper.cpp.
 *
 * Por qué existe: en la v2 cada frase lanzaba `whisper-cli`, que volvía a cargar el modelo desde el disco.
 * Aquí el modelo se carga UNA vez (markai_cargar) y se reutiliza en cada frase (markai_oir), dentro del
 * mismo proceso. Python lo llama con ctypes; las estructuras de whisper.cpp se quedan en C, así un cambio
 * de versión de whisper.cpp no rompe Python.
 * El audio nunca se escribe a disco: llega como memoria (float32, 16 kHz, mono) y se olvida al volver.
 */
#include <string.h>
#include "whisper.h"

#define PUBLICA __attribute__((visibility("default")))

static void callado(enum ggml_log_level nivel, const char *texto, void *datos) {
    (void) nivel; (void) texto; (void) datos;  /* el registro de whisper no sirve a nadie: fuera */
}

PUBLICA void *markai_cargar(const char *modelo, int hilos) {
    (void) hilos;
    whisper_log_set(callado, NULL);
    struct whisper_context_params cparams = whisper_context_default_params();
    cparams.use_gpu = false;
    return whisper_init_from_file_with_params(modelo, cparams);
}

/* Devuelve la longitud del texto (0 si nada) o -1 si falla. `audio_ctx` = 0 mira 30 s; menos es más rápido. */
PUBLICA int markai_oir(void *ctx, const float *pcm, int n, const char *idioma, const char *pista, int audio_ctx,
               int hilos, int sin_reintentos, char *salida, int tam) {
    if (!ctx || !salida || tam < 2) return -1;
    salida[0] = 0;
    struct whisper_full_params p = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    p.n_threads = hilos > 0 ? hilos : 2;
    p.language = idioma;
    p.translate = false;
    p.no_context = true;
    p.no_timestamps = true;
    p.single_segment = false;
    p.print_special = false;
    p.print_progress = false;
    p.print_realtime = false;
    p.print_timestamps = false;
    p.suppress_blank = true;
    p.suppress_nst = true;
    p.initial_prompt = (pista && pista[0]) ? pista : NULL;
    p.audio_ctx = audio_ctx;
    /* Una orden cabe de sobra en 128 piezas; así un bucle de repeticiones de Whisper no dura segundos
     * (medido el 01/11 en la VM: una frase tardó 9,8 s). Reintentos con más temperatura: como mucho 2 más. */
    p.max_tokens = 128;
    p.temperature_inc = sin_reintentos ? 0.0f : 0.4f;  /* los vistazos parciales: rápidos, sin segundas pasadas */
    if (whisper_full((struct whisper_context *) ctx, p, pcm, n) != 0) return -1;
    int usado = 0;
    int segmentos = whisper_full_n_segments((struct whisper_context *) ctx);
    for (int i = 0; i < segmentos; i++) {
        const char *t = whisper_full_get_segment_text((struct whisper_context *) ctx, i);
        int largo = (int) strlen(t);
        if (usado + largo + 1 >= tam) largo = tam - usado - 1;
        if (largo <= 0) break;
        memcpy(salida + usado, t, largo);
        usado += largo;
    }
    salida[usado] = 0;
    return usado;
}

PUBLICA void markai_soltar(void *ctx) {
    if (ctx) whisper_free((struct whisper_context *) ctx);
}
