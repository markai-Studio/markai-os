#version 440
// Markai OS · Onde — acqua nera: la sfera sfiora la superficie e lascia una scia di anelli.
// Porting di escenas.html (S.onde): stessi anelli analitici, ma i tocchi arrivano da QML
// (24 tocchi in 6 mat4: colonna = x, y, istante di emissione, ampiezza; unità di disegno = 1080 di alto).
// Compilare: qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o onde.frag.qsb onde.frag
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 res;
    float tempo;
    float fase;
    vec2 sfera;
    mat4 m0; mat4 m1; mat4 m2; mat4 m3; mat4 m4; mat4 m5;
};
#define TAU 6.28318530718
const float VITA = 2.9;
float PX;

vec4 tocco(int i) {
    int j = i / 4, c = i - j * 4;
    mat4 m = j == 0 ? m0 : j == 1 ? m1 : j == 2 ? m2 : j == 3 ? m3 : j == 4 ? m4 : m5;
    return m[c];
}
float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*f*(f*(f*6.-15.)+10.);return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float s=0.,a=.5;mat2 m=mat2(1.6,1.2,-1.2,1.6);for(int i=0;i<5;i++){s+=a*vn(p);p=m*p;a*=.5;}return s;}
vec3 lq(float f){vec3 a=vec3(.043,.118,.29),b=vec3(.176,.42,.84),c=vec3(.61,.76,.93),d=vec3(.93,.96,1.);
 return f<.45?mix(a,b,f/.45):f<.78?mix(b,c,(f-.45)/.33):mix(c,d,(f-.78)/.22);}
vec4 orb(vec2 U,vec2 c,float r,float ph,float seed){
 vec2 q=(U-c)/r;float d=length(q);float px=PX/r;float a=smoothstep(1.,1.-1.6*px,d);if(a<=0.)return vec4(0);
 float z=sqrt(max(1.-d*d,0.));vec3 n=vec3(q.x,-q.y,z);vec2 s=q/(.55+.45*z);vec2 cs=vec2(cos(ph),sin(ph));
 vec2 w1=vec2(fbm(s*1.25+seed+cs*.7),fbm(s*1.25+seed+7.+cs.yx*.7));
 float f=smoothstep(.18,.88,fbm(s*1.05+w1*1.7+seed*1.7));
 vec3 col=lq(f);vec3 L=normalize(vec3(-.5,.6,.65));float dif=clamp(dot(n,L),0.,1.);
 col*=.5+.62*dif;col+=pow(1.-z,2.6)*vec3(.45,.66,1.)*.6;
 col+=pow(clamp(dot(n,normalize(L+vec3(0,0,1))),0.,1.),110.)*.85;
 return vec4(col,a);}

void main() {
    PX = 1080. / res.y;
    float W = res.x * PX;
    vec2 U = qt_TexCoord0 * res * PX;            // y verso il basso, come nel disegno
    vec2 gr = vec2(0);
    for (int k = 0; k < 24; k++) {
        vec4 e4 = tocco(k);
        float a = tempo - e4.z;
        if (e4.w <= 0. || a < 0. || a > VITA) continue;
        vec2 dv = U - e4.xy; float r = length(dv) + 1e-3;
        float x = r - 235. * a; float sg = 10. + 46. * a;
        float g = exp(-x * x / (2. * sg * sg)); float kw = TAU / (30. + 18. * a);
        float e = e4.w * exp(-1.25 * a) / sqrt(1. + r / 70.) * smoothstep(VITA, VITA - .5, a);
        float dh = e * g * (cos(x * kw) * kw - sin(x * kw) * x / (sg * sg));
        gr += dh * dv / r;
    }
    vec3 n = normalize(vec3(-gr * 7., 1.));
    vec3 Rv = vec3(2. * n.z * n.x, 2. * n.z * n.y, 2. * n.z * n.z - 1.);
    vec3 Ld = normalize(vec3(.42, -.36, .83));
    float soft = pow(max(dot(Rv, Ld), 0.), 26.);
    float wide = pow(max(dot(Rv, normalize(vec3(-.3, .5, .81))), 0.), 6.);
    vec3 col = vec3(.006, .008, .012) + vec3(.012, .016, .024) * (1. - length(U / vec2(W, 1080.) - .5));
    col += vec3(.86, .9, .97) * soft * 1.5 + vec3(.05, .06, .08) * wide;
    float gl0 = length(U + gr * 2600. - sfera);
    col += vec3(.30, .52, .95) * (.42 * exp(-gl0 / 70.) + .10 * exp(-gl0 / 260.));
    col += vec3(.5, .7, 1.) * soft * .6 * exp(-gl0 / 300.);
    vec4 o = orb(U, sfera, 30., fase * 3., 5.); col = mix(col, o.rgb, o.a);
    vec2 v = U / vec2(W, 1080.) - .5; col *= 1. - .45 * dot(v, v);
    col += (h21(gl_FragCoord.xy * .7137 + fract(tempo * 7.31)) - .5) * (2.2 / 255.);   // grana: niente bande
    fragColor = vec4(clamp(col, 0., 1.), 1.) * qt_Opacity;
}
