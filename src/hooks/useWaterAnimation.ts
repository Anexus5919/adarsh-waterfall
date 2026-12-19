import { useFrame, useLoader } from "@react-three/fiber";
import { useMemo } from "react";
import * as THREE from "three";
import { HDRLoader } from "three/examples/jsm/loaders/HDRLoader.js";
import { clocks } from "../lib/timeline";
import { live } from "../lib/live";
import { fadeUniform } from "../lib/heightFog";

export const KEY_LIGHT_DIR = new THREE.Vector3(-0.55, 0.75, 0.45).normalize();
export const KEY_LIGHT_COLOR = new THREE.Color(1.0, 0.95, 0.86).multiplyScalar(1.6);
export const AMBIENT = new THREE.Color(0.16, 0.19, 0.21);

/**
 * Uniforms shared by every water material. The water clock is independent of the story clock,
 * so the falls keep flowing when the character animation is paused, replayed or finished.
 */
export function useWaterAnimation() {
  const env = useLoader(HDRLoader, "/hdri/forest_slope_2k.hdr");
  const shared = useMemo(() => {
    env.mapping = THREE.EquirectangularReflectionMapping;
    return {
      uTime: { value: 0 },
      uGravity: { value: 9.81 },
      uCharPos: { value: new THREE.Vector3(0, -100, 0) },
      uCharInfluence: { value: 0 },
      uLightDir: { value: KEY_LIGHT_DIR },
      uLightColor: { value: KEY_LIGHT_COLOR },
      uAmbient: { value: AMBIENT },
      uEnv: { value: env as THREE.Texture },
      uEnvIntensity: { value: 0.32 },
      uFade: fadeUniform(),
    };
  }, [env]);

  useFrame(() => {
    shared.uTime.value = clocks.water;
    shared.uCharPos.value.copy(live.charPos);
    shared.uCharInfluence.value = live.charInfluence;
  });
  return shared;
}
