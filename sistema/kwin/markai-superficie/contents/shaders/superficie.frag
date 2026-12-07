#version 440
// La superficie: el escritorio real (fuente) retrocede, pierde luz y color y se ve a través de un agua cuyas
// ondas nacen solo del borde de la esfera al moverse (anillos a0..a7: momento en que salió y su fuerza).
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 tam;      // tamaño de la pantalla en píxeles
    float p;       // 0 escritorio normal … 1 superficie
    float radio;   // radio de la esfera (en alturas de pantalla)
    float abre;    // 0…1: la esfera «se abre» al escuchar
    float t;       // segundos
    vec4 a0; vec4 a1; vec4 a2; vec4 a3; vec4 a4; vec4 a5; vec4 a6; vec4 a7;
} ubuf;
layout(binding = 1) uniform sampler2D fuente;

const vec2 CENTRO = vec2(0.5, 0.42);
const float VEL = 0.22;   // velocidad de las ondas (alturas de pantalla por segundo)

// Pendiente de un anillo a distancia d del centro (derivada de una onda gaussiana)
float pendiente(vec4 a, float d) {
    if (a.y == 0.0) return 0.0;
    float edad = ubuf.t - a.x;
    if (edad < 0.0 || edad > 6.0) return 0.0;
    float x = d - (ubuf.radio + VEL * edad);
    float w = 0.012 + 0.01 * edad;
    float k = 140.0;
    float amp = a.y * exp(-edad * 0.9);
    return amp * exp(-(x * x) / (w * w)) * (-2.0 * x / (w * w) * cos(k * x) - k * sin(k * x));
}

vec3 ver(vec2 q, float r) {
    vec3 c = texture(fuente, q).rgb * 0.4;
    c += (texture(fuente, q + vec2(r, 0.0)).rgb + texture(fuente, q - vec2(r, 0.0)).rgb
        + texture(fuente, q + vec2(0.0, r)).rgb + texture(fuente, q - vec2(0.0, r)).rgb) * 0.15;
    return c;
}

void main() {
    vec2 uv = qt_TexCoord0;
    float asp = ubuf.tam.x / ubuf.tam.y;
    vec2 a = (uv - CENTRO) * vec2(asp, 1.0);
    float d = length(a);
    vec2 dir = d > 0.0001 ? a / d : vec2(0.0);
    float s = pendiente(ubuf.a0, d) + pendiente(ubuf.a1, d) + pendiente(ubuf.a2, d) + pendiente(ubuf.a3, d)
            + pendiente(ubuf.a4, d) + pendiente(ubuf.a5, d) + pendiente(ubuf.a6, d) + pendiente(ubuf.a7, d);
    vec3 n = normalize(vec3(-dir * s * 0.0009, 1.0));
    vec2 q = (uv - 0.5) * (1.0 + 0.06 * ubuf.p) + 0.5;            // retrocede
    vec2 off = n.xy * vec2(1.0 / asp, 1.0) * 0.55 * ubuf.p;         // refracción (suave: que no parezca de feria)
    float r = 0.0035 * ubuf.p;                                      // desenfoque de profundidad
    vec3 c = vec3(ver(q + off, r).r, ver(q + off * 1.05, r).g, ver(q + off * 1.1, r).b);
    c = mix(c, vec3(dot(c, vec3(0.3, 0.59, 0.11))), 0.35 * ubuf.p);  // pierde color
    c *= mix(1.0, 0.24, ubuf.p);                                     // la luz del sistema baja
    vec3 L = normalize(vec3(-0.45, 0.55, 1.0));
    c += vec3(0.85, 0.9, 1.0) * pow(max(dot(reflect(-L, n), vec3(0.0, 0.0, 1.0)), 0.0), 90.0) * 0.55 * ubuf.p;
    // la esfera: el anillo de la marca, con volumen
    vec3 cielo = vec3(0.498, 0.69, 0.91);
    float ri = ubuf.radio * mix(0.42, 0.58, ubuf.abre);
    float dentro = smoothstep(ubuf.radio + 0.0015, ubuf.radio - 0.0015, d) * smoothstep(ri - 0.0015, ri + 0.0015, d);
    float lado = dot(dir, vec2(-0.6, -0.6));
    vec3 anillo = cielo * (0.82 + 0.25 * lado) + vec3(1.0) * pow(max(lado, 0.0), 8.0) * 0.25;
    c += cielo * exp(-max(d - ubuf.radio, 0.0) * 38.0) * 0.18 * ubuf.p;
    c = mix(c, anillo, dentro * ubuf.p);
    fragColor = vec4(c, 1.0) * ubuf.qt_Opacity;
}
