uniform float uTime;
uniform float uSeed;
uniform float uStrength;
uniform vec3 uFoam;
uniform vec3 uLightColor;
uniform vec3 uAmbient;
uniform vec3 uCharPos;
uniform float uCharInfluence;
uniform vec2 uFade;
varying vec2 vNorm;
varying vec3 vWorldPos;

void main() {
  vec2 p = vWorldPos.xz;
  float r = vNorm.x;
  // foam rolls outward from the impact: radial advection + two noise layers
  float n1 = fbm(p * 2.3 + vec2(uTime * 0.55, -uTime * 0.85) + uSeed);
  float n2 = fbm(p * 6.1 - vec2(uTime * 1.25, uTime * 0.35) + n1 * 1.5);
  float cells = smoothstep(0.15, 0.6, abs(snoise(p * 13.0 + uTime * 0.6)));   // bubble lace
  float density = 1.0 - smoothstep(0.25, 1.0, r);
  float foam = smoothstep(0.18, 0.75, density * 0.95 + n1 * 0.45 + n2 * 0.25);
  foam *= mix(0.75, 1.0, cells);
  float d = distance(vWorldPos, uCharPos);
  foam = clamp(foam + exp(-d * d / 0.8) * uCharInfluence, 0.0, 1.0);
  vec3 col = uFoam * (uAmbient * 1.7 + uLightColor * 0.7 + 0.12);
  float alpha = foam * uStrength * (1.0 - smoothstep(0.78, 1.0, r)) * smoothstep(uFade.x, uFade.y, vWorldPos.y);
  gl_FragColor = vec4(col, alpha);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}
