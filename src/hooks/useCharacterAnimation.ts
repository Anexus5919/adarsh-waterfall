import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { live } from "../lib/live";
import type { PoseWeights } from "../lib/trajectory";
import { BALL_RADIUS, useScene } from "./useSceneTimeline";

const CLIPS: (keyof PoseWeights)[] = ["Enter", "Slide", "Crouch", "Launch", "Tuck"];
export const GOLD = new THREE.Color(0.84, 0.7, 0.47);

/**
 * Drives the Blender Actions from the master timeline. The mixer never advances on its own:
 * every frame each action gets an explicit time and weight and the mixer is evaluated at dt = 0,
 * so the poses are a pure function of story time (no drift between Blender clips and browser code).
 *
 * Also installs the morph shader: after skinning, each vertex is pulled towards a sphere around the
 * hips, so the body itself (not a swapped object) curls into the ball that becomes the dot.
 * And the materials get wet as he drops into the falls: fabric darkens and turns glossy, hair
 * slicks, skin takes a wet sheen; skin also gets a little warm light in its shadows (scattering).
 */
export function useCharacterAnimation(root: THREE.Object3D, clips: THREE.AnimationClip[]) {
  const { trajectory } = useScene();
  const mixer = useMemo(() => new THREE.AnimationMixer(root), [root]);
  const actions = useMemo(() => {
    const map: Partial<Record<keyof PoseWeights, THREE.AnimationAction>> = {};
    for (const name of CLIPS) {
      const clip = clips.find((c) => c.name === name);
      if (!clip) continue;
      const a = mixer.clipAction(clip);
      a.enabled = true;
      a.setEffectiveTimeScale(0);
      a.setEffectiveWeight(0);
      map[name] = a;
    }
    return map;
  }, [mixer, clips]);

  const uniforms = useMemo(
    () => ({
      uMorph: { value: 0 },
      uCenter: { value: new THREE.Vector3() },
      uRadius: { value: BALL_RADIUS },
      uGold: { value: 0 },
      uGoldColor: { value: GOLD.clone() },
      uWet: { value: 0 },
    }),
    [],
  );

  const parts = useMemo(() => {
    const meshes: THREE.SkinnedMesh[] = [];
    root.traverse((o) => {
      const m = o as THREE.SkinnedMesh;
      if (!m.isSkinnedMesh) return;
      meshes.push(m);
      m.frustumCulled = false;
      m.castShadow = true;
      const mats = Array.isArray(m.material) ? m.material : [m.material];
      for (const mat of mats) patchMaterial(mat as THREE.MeshStandardMaterial, uniforms);
    });
    const hips = root.getObjectByName("hips");
    const hipsRest = new THREE.Vector3();
    root.updateMatrixWorld(true);
    if (hips) {
      hips.getWorldPosition(hipsRest);
      root.worldToLocal(hipsRest);
    }
    return { meshes, hips, hipsRest };
  }, [root, uniforms]);

  // play in an effect (not in useMemo) so StrictMode's mount/unmount/mount cycle re-activates them
  useEffect(() => {
    for (const a of Object.values(actions)) a?.play();
    return () => void mixer.stopAllAction();
  }, [mixer, actions]);

  const tmp = useMemo(() => new THREE.Vector3(), []);
  useFrame(() => {
    const f = live.frame;
    const t = live.storyTime;
    for (const name of CLIPS) {
      const a = actions[name];
      if (!a) continue;
      a.setEffectiveWeight(f.weights[name]);
      const d = a.getClip().duration;
      a.time = name === "Slide" || name === "Enter" ? t % Math.max(d, 1e-3) : 0;
    }
    mixer.update(0);
    uniforms.uMorph.value = f.morph;
    const tm = trajectory.times;   // dry while dropping in, soaked by the time he lands in the river
    uniforms.uWet.value = THREE.MathUtils.smoothstep(t, tm.start + 0.25, tm.touchdown + 0.3);
    uniforms.uGold.value = f.gold;
    if (parts.hips && parts.meshes[0]) {
      parts.hips.getWorldPosition(tmp);
      parts.meshes[0].worldToLocal(tmp);
      uniforms.uCenter.value.copy(tmp);
    }
  });

  return { hipsRest: parts.hipsRest, uniforms };
}

// How each surface responds to water: [albedo factor when soaked, roughness when soaked, warm scatter]
const WET: Record<string, [number, number, number]> = {
  Shirt: [0.6, 0.45, 0], Pants: [0.5, 0.45, 0], Shoes: [0.8, 0.4, 0],
  Hair: [0.72, 0.3, 0], Brows: [0.8, 0.4, 0], Skin: [0.93, 0.3, 1],
};

function patchMaterial(mat: THREE.MeshStandardMaterial, u: Record<string, THREE.IUniform>) {
  mat.fog = false;
  const [wetAlbedo, wetRough, scatter] = WET[mat.name] ?? [1, 1, 0];
  const f = (x: number) => x.toFixed(3);
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, u);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nuniform float uMorph;\nuniform vec3 uCenter;\nuniform float uRadius;")
      .replace(
        "#include <skinning_vertex>",
        `#include <skinning_vertex>
        {
          vec3 toC = transformed - uCenter;
          float len = max(length(toC), 1e-4);
          vec3 dirC = toC / len;
          // curl first (pull the extremities in), then round off to a true sphere
          float curl = smoothstep(0.0, 0.6, uMorph);
          vec3 tucked = uCenter + dirC * mix(len, min(len, uRadius * 1.25), curl);
          transformed = mix(tucked, uCenter + dirC * uRadius, smoothstep(0.35, 1.0, uMorph));
          #ifndef FLAT_SHADED
          vNormal = normalize(mix(vNormal, normalize(normalMatrix * dirC), smoothstep(0.3, 1.0, uMorph)));
          #endif
        }`,
      );
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nuniform float uGold;\nuniform vec3 uGoldColor;\nuniform float uWet;")
      .replace(
        "#include <color_fragment>",
        `#include <color_fragment>
        diffuseColor.rgb *= mix(1.0, ${f(wetAlbedo)}, uWet);   // soaked fabric and hair darken
        diffuseColor.rgb = mix(diffuseColor.rgb, uGoldColor, uGold);`,
      )
      .replace(
        "#include <roughnessmap_fragment>",
        `#include <roughnessmap_fragment>
        roughnessFactor = mix(roughnessFactor, min(roughnessFactor, ${f(wetRough)}), uWet);
        roughnessFactor = mix(roughnessFactor, 0.27, uGold);`,
      )
      .replace(
        "#include <lights_fragment_end>",
        `#include <lights_fragment_end>
        // light scattered under the skin: shadowed skin stays warm instead of turning grey
        reflectedLight.indirectDiffuse += diffuseColor.rgb * vec3(0.32, 0.1, 0.06) * ${f(scatter)} * (1.0 - uGold);`,
      )
      .replace("#include <metalnessmap_fragment>", "#include <metalnessmap_fragment>\nmetalnessFactor = mix(metalnessFactor, 1.0, uGold);");
  };
  mat.customProgramCacheKey = () => `character-morph-${mat.name}`;
  mat.needsUpdate = true;
}
