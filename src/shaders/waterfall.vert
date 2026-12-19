// Falling water sheet. aMeters = (across, along) in metres from Blender, aFlow = normalised (across, along).
// The pattern is advected in "flow time" tau = time for a water parcel to reach this point, so it
// stretches exactly as real falling water does:  s = v0 tau + g tau^2 / 2  =>  tau = (sqrt(v0^2 + 2 g s) - v0) / g
uniform float uTime;
uniform float uMode;          // 0 = free fall, 1 = constant speed (rivers, chutes)
uniform float uV0;
uniform float uGravity;
uniform float uSeed;
uniform float uBulge;
uniform vec3 uCharPos;
uniform float uCharInfluence;

attribute vec2 aMeters;
attribute vec2 aFlow;

varying vec2 vFlow;           // x = across metres, y = flow time
varying vec2 vNorm;
varying vec3 vWorldPos;
varying vec3 vWorldNormal;
varying float vCharFoam;

float flowTime(float s) {
  if (uMode < 0.5) return (sqrt(uV0 * uV0 + 2.0 * uGravity * s) - uV0) / uGravity;
  return s / uV0;
}

void main() {
  float tau = flowTime(aMeters.y);
  vec3 p = position;
  float ramp = smoothstep(0.0, 0.2, aFlow.y);
  float n = fbm(vec2(aMeters.x * 0.8 + uSeed, (tau - uTime) * 2.4));
  float arch = sin(aFlow.x * 3.14159);
  p += normal * (n * 0.09 + arch * uBulge) * ramp;

  vec4 wp = modelMatrix * vec4(p, 1.0);
  vec3 wn = normalize(mat3(modelMatrix) * normal);
  // the sliding body pushes the sheet out and churns it white
  float dc = distance(wp.xyz, uCharPos);
  float push = exp(-dc * dc / 0.7) * uCharInfluence;
  wp.xyz += wn * push * 0.22;
  vCharFoam = push;

  vFlow = vec2(aMeters.x, tau);
  vNorm = aFlow;
  vWorldPos = wp.xyz;
  vWorldNormal = wn;
  gl_Position = projectionMatrix * viewMatrix * wp;
}
