// Spray mist: large soft puffs that rise, drift and grow, recycled deterministically.
uniform float uTime;
uniform float uScale;
uniform vec3 uWind;
uniform float uRise;
attribute vec3 aEmitter;
attribute vec4 aParams;       // life, size, phase, spread
attribute float aSeed;
varying float vAlpha;
varying float vRot;

void main() {
  float life = aParams.x;
  float tt = uTime + aParams.z * life;
  float cycle = floor(tt / life);
  float age = tt - cycle * life;
  float a = age / life;
  vec3 r = hash31(aSeed * 3.7 + cycle * 1.9);
  vec3 start = aEmitter + vec3((r.x - 0.5) * aParams.w, r.y * 0.6, (r.z - 0.3) * aParams.w * 0.6);
  vec3 pos = start + uWind * age + vec3(0.0, uRise * age, 0.0);
  vec4 mv = modelViewMatrix * vec4(pos, 1.0);
  gl_PointSize = aParams.y * (0.55 + 0.9 * a) * uScale / -mv.z;
  vAlpha = sin(3.14159 * a) * (0.6 + 0.4 * r.y);
  vRot = r.x * 6.2831 + age * (r.z - 0.5) * 0.4;
  gl_Position = projectionMatrix * mv;
}
