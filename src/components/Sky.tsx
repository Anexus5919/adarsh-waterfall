import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { KEY_LIGHT_DIR } from "../hooks/useWaterAnimation";
import { HAZE_COLOR } from "../lib/heightFog";
import { clocks } from "../lib/timeline";
import noise from "../shaders/noise.glsl?raw";

/**
 * Daytime sky dome that follows the camera: a hazy horizon (the same colour as the aerial haze,
 * so distant hills melt into it), a deeper blue zenith, a warm glow towards the sun, and a layer
 * of slowly drifting fair-weather cumulus: billowy cells, lit by a short march towards the sun
 * (bright tops, blue-grey bases, silver linings near the sun) and fading into the horizon haze.
 */
const vert = /* glsl */ `
varying vec3 vDir;
void main() {
  vDir = normalize(position);
  vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  gl_Position = p.xyww;            // always on the far plane
}`;

const frag = /* glsl */ `
uniform vec3 uHorizon;
uniform vec3 uZenith;
uniform vec3 uSun;
uniform vec3 uSunColor;
uniform float uTime;
varying vec3 vDir;

// Cumulus density on a flat layer: domain-warped cells (billows) plus finer cauliflower detail,
// thresholded so clear sky shows between the clouds.
vec2 warpOf(vec2 p) { return vec2(fbm(p * 0.6 + 3.1), fbm(p * 0.6 + 8.7)); }
float shapeOf(vec2 p, vec2 w) { return fbm(p + w * 0.6); }
float density(vec2 p, vec2 w) {
  float d = shapeOf(p, w) * 0.82 + fbm(p * 3.2 + w * 1.4 + 21.0) * 0.26;
  return smoothstep(0.06, 0.42, d);
}

void main() {
  vec3 d = normalize(vDir);
  float e = d.y;
  float up = clamp(e, 0.0, 1.0);
  vec3 sky = mix(uHorizon, uZenith, pow(up, 0.32));
  sky = mix(sky, uHorizon * 0.92, smoothstep(0.0, -0.08, e));          // below the horizon: haze
  float s = max(dot(d, uSun), 0.0);
  sky += uSunColor * (pow(s, 6.0) * 0.2 + pow(s, 64.0) * 0.3);

  vec3 shade = mix(vec3(0.5, 0.56, 0.66), uZenith * 1.35, 0.25);   // skylit cloud undersides
  vec3 lit = vec3(1.04, 1.0, 0.95);

  if (e > 0.0) {
    // high layer: thin fair-weather patches on a flat plane, overhead
    vec2 uv = d.xz / (e + 0.08);
    vec2 drift = vec2(uTime * 0.005, uTime * 0.0012);
    vec2 p = uv * 0.3 + drift;
    vec2 w = warpOf(p);
    float dens = density(p, w) * 0.75;
    if (dens > 0.001) {
      vec2 toSun = normalize(uSun.xz + 1e-4) * 0.06;
      float od = 0.0;
      for (int i = 1; i <= 3; i++) od += smoothstep(0.02, 0.4, shapeOf(p + toSun * float(i), w));
      float sunT = exp(-od * 0.75);
      vec3 col = mix(shade, lit, clamp(sunT * 0.9 + (1.0 - dens) * 0.25, 0.0, 1.0));
      col += uSunColor * pow(s, 10.0) * (1.0 - dens) * 0.7;
      sky = mix(sky, col, dens * smoothstep(0.1, 0.3, e));
    }

    // horizon band: heaped cumulus seen from the side, in (azimuth, elevation) space so they
    // keep their height instead of flattening into streaks. Flat bases, billowing sunlit tops.
    float az = atan(d.x, -d.z);
    vec2 q = vec2(az * 4.0 + uTime * 0.0035, e * 12.0);
    vec2 qw = warpOf(q * 0.7);
    float n = fbm(q * vec2(0.9, 1.25) + qw * 0.55) * 0.78 + fbm(q * 3.1 + qw * 1.2 + 21.0) * 0.24;
    float baseH = 0.8 + 0.3 * (fbm(vec2(q.x * 0.3, 4.0)) + 0.5);
    float h = q.y - baseH;
    float body = n + 0.24 - max(h, 0.0) * 0.36;
    float heap = smoothstep(0.0, 0.2, body) * smoothstep(-0.04, 0.1, h);
    if (heap > 0.001) {
      vec2 toSunQ = normalize(vec2(uSun.x * 0.6, 1.0)) * 0.12;          // the sun is high: light from above
      float od = 0.0;
      for (int i = 1; i <= 3; i++) {
        vec2 qs = q + toSunQ * float(i);
        float hs = qs.y - baseH;
        od += smoothstep(0.0, 0.2, fbm(qs * vec2(0.9, 1.25) + qw * 0.55) * 0.78 + 0.24 - max(hs, 0.0) * 0.36);
      }
      float sunT = exp(-od * 0.6);
      float topLit = smoothstep(0.0, 1.4, h);                                    // bases in their own shadow
      vec3 col = mix(shade, lit, clamp(sunT * 0.75 + topLit * 0.35, 0.0, 1.0));
      col += uSunColor * pow(s, 10.0) * (1.0 - heap) * 0.6;
      col = mix(uHorizon * 1.02, col, smoothstep(0.0, 0.09, e));                  // distance haze at the horizon
      sky = mix(sky, col, heap * smoothstep(0.004, 0.03, e));
    }
  }
  gl_FragColor = vec4(sky, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;

export function Sky() {
  const camera = useThree((s) => s.camera);
  const mesh = useRef<THREE.Mesh>(null);
  const material = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: vert,
        fragmentShader: noise + frag,
        uniforms: {
          uHorizon: { value: new THREE.Color(HAZE_COLOR) },
          uZenith: { value: new THREE.Color("#2a66b0") },
          uSun: { value: KEY_LIGHT_DIR.clone().normalize() },
          uSunColor: { value: new THREE.Color("#ffd9a8") },
          uTime: { value: 0 },
        },
        side: THREE.BackSide,
        depthWrite: false,          // drawn after the opaque scene, so hidden sky pixels are skipped
        fog: false,
      }),
    [],
  );
  const geometry = useMemo(() => new THREE.SphereGeometry(1500, 48, 24), []);
  useEffect(() => () => { material.dispose(); geometry.dispose(); }, [material, geometry]);

  useFrame(() => {
    material.uniforms.uTime.value = clocks.water;
    mesh.current?.position.copy(camera.position);
  });

  return <mesh ref={mesh} geometry={geometry} material={material} renderOrder={1000} frustumCulled={false} />;
}
