// Continuous splash droplets, fully on the GPU: every particle is a deterministic function of time,
// re-randomised each life cycle (no CPU work, endless, never desynchronised).
uniform float uTime;
uniform float uGravity;
uniform float uScale;
attribute vec3 aEmitter;      // impact centre
attribute vec3 aSpread;       // half extents of the impact zone
attribute vec4 aParams;       // life (s), launch speed, size (m), phase 0..1
attribute float aSeed;
varying float vAlpha;
varying float vSpark;

void main() {
  float life = aParams.x;
  float tt = uTime + aParams.w * life;
  float cycle = floor(tt / life);
  float age = tt - cycle * life;
  vec3 r = hash31(aSeed * 13.1 + cycle * 7.7);
  vec3 r2 = hash31(aSeed * 5.3 + cycle * 3.1 + 11.0);
  vec3 start = aEmitter + (r * 2.0 - 1.0) * aSpread;
  vec3 vel = vec3((r2.x - 0.5) * 2.4, 0.5 + r2.y * 1.1, 0.2 + r2.z * 1.3) * aParams.y;
  vec3 pos = start + vel * age + 0.5 * vec3(0.0, -uGravity, 0.0) * age * age;
  vec4 mv = modelViewMatrix * vec4(pos, 1.0);
  float a = age / life;
  gl_PointSize = aParams.z * uScale / -mv.z * (1.0 - 0.45 * a);
  vAlpha = smoothstep(0.0, 0.06, a) * (1.0 - smoothstep(0.5, 1.0, a));
  vSpark = r.z;
  gl_Position = projectionMatrix * mv;
}
