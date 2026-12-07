// Markai OS · el aura del agente: luz que fluye alrededor de la barra mientras piensa o trabaja (JC, 06/11:
// «que se sienta vivo», referencia Siri). Un anillo fino brillante en el borde y un resplandor suave fuera,
// con los colores de la marca girando despacio. Solo corre mientras se ve (fuerza > 0).
// Compilar: qsb --glsl "100 es,120,150" -o aura.frag.qsb aura.frag
#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float t; float w; float h; float m; float r; float fuerza; };

// distancia con signo a la píldora (rectángulo redondeado) centrada en 0
float pildora(vec2 p, vec2 b, float rad) {
    vec2 q = abs(p) - b + rad;
    return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - rad;
}

void main() {
    vec2 px = qt_TexCoord0 * vec2(w, h) - vec2(w, h) * .5;          // píxeles desde el centro
    vec2 medio = vec2(w, h) * .5 - m;                                 // media barra
    float d = pildora(px, medio, r);
    // ángulo «a lo largo» del contorno, estirado para que el color recorra la píldora y no solo sus puntas
    float a = atan(px.y * (medio.x / max(medio.y, 1.)), px.x) / 6.2831853 + .5;
    float s = a + t * .07;
    vec3 navy = vec3(.10, .25, .80), blu = vec3(.16, .45, 1.), cie = vec3(.40, .78, 1.),
         lila = vec3(.62, .42, 1.), wh = vec3(.93, .96, 1.);
    float o1 = sin(s * 6.2831853 * 2. + t * .9) * .5 + .5;
    float o2 = sin(s * 6.2831853 * 3. - t * 1.3 + 1.7) * .5 + .5;
    vec3 c = mix(blu, cie, o1);
    c = mix(c, lila, smoothstep(.55, 1., o2) * .8);
    c = mix(c, navy, smoothstep(.75, 1., 1. - o1) * .5);
    float pulso = .85 + .15 * sin(t * 2.1);
    // anillo: 2 px nítidos justo en el borde (con suavizado de 1 px: nada de dientes)
    float anillo = 1. - smoothstep(.5, 2.2, abs(d + .6));
    // resplandor de fuera: cae en ~m px, más fuerte donde el color «brilla»
    float fuera = d > 0. ? exp(-d / (m * .28)) * (.6 + .4 * o1) * (1. - smoothstep(m * .55, m * .98, d)) : 0.;  // llega a 0 antes del borde
    float alfa = min(1., anillo * .95 + fuera * 1.1 * pulso) * fuerza;
    vec3 col = mix(c, wh, anillo * .35 * o2);
    fragColor = vec4(col * alfa, alfa) * qt_Opacity;
}
