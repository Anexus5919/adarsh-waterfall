uniform float uTime;
uniform float uSeed;
attribute vec2 aFlow;         // x = 0 centre .. 1 rim
varying vec2 vNorm;
varying vec3 vWorldPos;

void main() {
  vec3 p = position;
  vec4 wp0 = modelMatrix * vec4(p, 1.0);
  // churning: the foam heaves more at the centre of the impact
  float heave = fbm(wp0.xz * 1.7 + vec2(uTime * 0.9, -uTime * 1.3) + uSeed) * 0.09 * (1.0 - aFlow.x);
  p.y += heave;
  vec4 wp = modelMatrix * vec4(p, 1.0);
  vNorm = aFlow;
  vWorldPos = wp.xyz;
  gl_Position = projectionMatrix * viewMatrix * wp;
}
