uniform float uTime;
uniform float uSeed;
uniform float uOpacity;
uniform float uFoamBias;
uniform float uStreakScale;
uniform vec3 uDeep;
uniform vec3 uFoam;
uniform vec3 uLightDir;
uniform vec3 uLightColor;
uniform vec3 uAmbient;
uniform sampler2D uEnv;
uniform float uEnvIntensity;
uniform vec2 uFade;

varying vec2 vFlow;           // x = across metres, y = flow time
varying vec2 vNorm;           // normalised (across, along)
varying vec3 vWorldPos;
varying vec3 vWorldNormal;
varying float vCharFoam;

void main() {
  float along = vNorm.y;
  float x = vFlow.x * uStreakScale;
  float y = vFlow.y - uTime;

  // streak field: long ribbons (low frequency across, stretched along the flow by the flow-time
  // mapping) plus finer threads moving at slightly different speeds, so the sheet never looks like
  // one texture scrolling
  float ribbons = fbm(vec2(x * 1.7 + uSeed, y * 3.2));
  float threads = fbm(vec2(x * 6.5 - uSeed * 1.7, (vFlow.y - uTime * 1.18) * 7.5));
  float spit = snoise(vec2(x * 15.0 + uSeed, (vFlow.y - uTime * 1.35) * 16.0));
  float streak = ribbons * 0.55 + threads * 0.33 + spit * 0.12;            // about -1..1
  float s01 = streak * 0.5 + 0.5;

  // aeration: glassy at the lip, breaking into white water as it falls and speeds up
  float aer = smoothstep(0.0, 0.75, along);
  float lo = mix(0.62, 0.34, aer) - uFoamBias;
  float foam = smoothstep(lo, lo + 0.26, s01);
  foam *= mix(0.55, 1.0, aer);
  foam = max(foam, smoothstep(0.84, 1.0, along) * (0.65 + 0.35 * s01));    // churn at the impact
  foam = clamp(foam + vCharFoam * 0.9, 0.0, 1.0);

  // ragged side edges that open up as the sheet falls: the outer ribbons peel away into threads
  float edgeNoise = fbm(vec2(vFlow.y * 1.4 - uTime * 0.8, uSeed + vNorm.x * 3.0));
  float w = 0.05 + 0.16 * aer;
  float side = min(vNorm.x, 1.0 - vNorm.x) + edgeNoise * 0.05 * (0.4 + aer);
  float edge = smoothstep(0.0, w, side);
  edge *= mix(1.0, smoothstep(0.25, 0.6, s01 + side * 2.5), aer * smoothstep(w * 2.5, 0.0, side));
  float top = smoothstep(0.0, 0.04, along);
  // the foot of the sheet dissolves into the impact spray instead of ending in a straight line
  float foot = 1.0 - smoothstep(0.86 + edgeNoise * 0.05, 1.0, along + (1.0 - s01) * 0.06);

  // lighting
  vec3 V = normalize(cameraPosition - vWorldPos);
  vec3 N = normalize(vWorldNormal + vec3(threads * 0.3, ribbons * 0.12, spit * 0.15));
  if (dot(N, V) < 0.0) N = -N;
  float ndl = max(dot(N, uLightDir), 0.0);
  float fres = 0.04 + 0.96 * pow(1.0 - max(dot(N, V), 0.0), 5.0);
  vec3 env = sampleEquirect(uEnv, reflect(-V, N)) * uEnvIntensity;
  vec3 H = normalize(uLightDir + V);
  float glint = pow(max(dot(N, H), 0.0), 120.0) * (1.0 - foam * 0.8);

  vec3 water = uDeep * (uAmbient * 1.4 + ndl * uLightColor * 0.5);
  // foam is thick where the streak field peaks and thinner in between: keep some tonal range
  float thick = mix(0.62, 1.0, smoothstep(0.35, 0.95, s01));
  vec3 foamLit = uFoam * (uAmbient * 1.5 + ndl * uLightColor * 0.62 + 0.1) * thick;
  vec3 col = mix(water, foamLit, foam);
  col += env * fres * (1.0 - foam * 0.7) + uLightColor * glint * 1.8;

  float fade = smoothstep(uFade.x, uFade.y, vWorldPos.y);
  float alpha = mix(uOpacity, 0.93, foam) * edge * top * foot * fade;
  gl_FragColor = vec4(col, alpha);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}
