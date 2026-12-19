// Event-driven droplets (character spray, impact bursts): simulated on the CPU, drawn here.
uniform float uScale;
attribute float aAlpha;
attribute float aSize;
varying float vAlpha;
varying float vSpark;

void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_PointSize = aSize * uScale / -mv.z;
  vAlpha = aAlpha;
  vSpark = fract(aSize * 97.0);
  gl_Position = projectionMatrix * mv;
}
