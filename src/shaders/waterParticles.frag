uniform vec3 uColor;
uniform float uOpacity;
varying float vAlpha;
varying float vSpark;

void main() {
  vec2 c = gl_PointCoord * 2.0 - 1.0;
  float r2 = dot(c, c);
  if (r2 > 1.0) discard;
  float body = 1.0 - smoothstep(0.25, 1.0, r2);
  float highlight = smoothstep(0.55, 0.0, length(c - vec2(-0.3, 0.35)));
  vec3 col = uColor * (0.7 + 0.55 * highlight + vSpark * 0.15);
  gl_FragColor = vec4(col, body * vAlpha * uOpacity);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}
