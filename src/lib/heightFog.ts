import * as THREE from "three";

/**
 * Aerial perspective: three's linear fog chunks are repurposed as distance haze that thins with
 * altitude, so the far shore, the hills and the mountain ranges fade into the sky's horizon colour
 * (the sky dome uses the same colour at the horizon). The near cliffs, at 35 to 60 m, stay crisp.
 * Materials that must stay crisp regardless (the name, the character) set `fog = false`.
 */
export const HAZE_COLOR = "#cfdde6";
export const FOG_NEAR = 60;      // metres: no haze closer than this (the far shore stays crisp)
export const FOG_FAR = 1100;     // metres: about 90 % haze here (distant ranges fade to blue-grey)

// legacy names still imported by App.tsx
export const FOG_COLOR = HAZE_COLOR;
export const FOG_TOP = FOG_NEAR;
export const FOG_BOTTOM = FOG_FAR;

// The distance is measured per pixel from the interpolated world position: per-vertex distances
// break on big polygons (the lake is a single 1.6 km quad).
THREE.ShaderChunk.fog_pars_vertex = /* glsl */ `
#ifdef USE_FOG
  varying vec3 vFogWorld;
#endif`;

THREE.ShaderChunk.fog_vertex = /* glsl */ `
#ifdef USE_FOG
  vFogWorld = (inverse(viewMatrix) * mvPosition).xyz;
#endif`;

THREE.ShaderChunk.fog_pars_fragment = /* glsl */ `
#ifdef USE_FOG
  uniform vec3 fogColor;
  uniform float fogNear;
  uniform float fogFar;
  varying vec3 vFogWorld;
#endif`;

THREE.ShaderChunk.fog_fragment = /* glsl */ `
#ifdef USE_FOG
  float fogDist = length(vFogWorld - cameraPosition);   // not distance(): Water.js shadows it with a local
  float fogFactor = pow(smoothstep(fogNear, fogFar, fogDist), 0.75) * 0.93;
  fogFactor *= mix(1.0, 0.7, smoothstep(12.0, 70.0, vFogWorld.y));   // thinner haze up high
  gl_FragColor.rgb = mix(gl_FragColor.rgb, fogColor, fogFactor);
#endif`;

/** The custom water shaders used to fade out towards the ground; with the lake in place they never fade. */
export const fadeUniform = () => ({ value: new THREE.Vector2(-1000, -999) });
