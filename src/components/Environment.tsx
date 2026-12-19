import { useGLTF, useTexture } from "@react-three/drei";
import { useMemo } from "react";
import * as THREE from "three";
import noise from "../shaders/noise.glsl?raw";
import { useScene } from "../hooks/useSceneTimeline";
import { styleTreeCard } from "../lib/treeCards";

/**
 * Rocks and vegetation (Poly Haven CC0 scans, placed and decimated in Blender).
 * The scans come from different shoots, so one shader pass unifies them into the reference look:
 * granite grading, triplanar moss on up-facing surfaces, and darker, glossier wet rock near the water.
 */
export function EnvironmentModel() {
  const { scene } = useGLTF("/models/environment.glb", "/draco/");
  const { data, quality } = useScene();
  const [mossMap, mossNormal] = useTexture(["/textures/mossy_rock_diff_2k.jpg", "/textures/mossy_rock_nor_gl_2k.jpg"]);

  useMemo(() => {
    mossMap.colorSpace = THREE.SRGBColorSpace;
    for (const t of [mossMap, mossNormal]) {
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.anisotropy = 16;
    }
    const lip = new THREE.Vector3(...data.scene.lip);
    const pool = new THREE.Vector3(...data.scene.pool.centre);
    const rockUniforms = {
      uMoss: { value: mossMap },
      uWetCentre: { value: new THREE.Vector3(lip.x, 5.5, lip.z + 0.3) },
      uWetHalf: { value: new THREE.Vector3(3.6, 6.0, 2.6) },
      uPoolCentre: { value: pool },
    };
    const patched = new Set<THREE.Material>();
    scene.traverse((o) => {
      const m = o as THREE.Mesh;
      if (!m.isMesh) return;
      const mat = m.material as THREE.MeshStandardMaterial;
      const card = o.name.startsWith("tree_");          // impostor cards of the forest canopy
      const plant = card || /^(fern|shrub|sorrel)/.test(o.name);
      m.castShadow = quality.shadows && !card;
      m.receiveShadow = quality.shadows;
      if (patched.has(mat)) return;
      patched.add(mat);
      for (const t of [mat.map, mat.normalMap, mat.roughnessMap, mat.aoMap]) if (t) t.anisotropy = 16;
      if (card) {
        styleTreeCard(mat, new THREE.Color(0.74, 0.86, 0.68));
      } else if (plant) {
        mat.alphaTest = 0.45;
        mat.alphaToCoverage = true;
        mat.transparent = false;
        mat.depthWrite = true;
        mat.side = THREE.DoubleSide;
        mat.color.multiply(new THREE.Color(0.82, 1.05, 0.78));
        mat.envMapIntensity = 0.5;
      } else {
        // the rock base under the falls has the cliff's strata at a finer pitch, so many more ledges face up:
        // half the moss keeps it reading as the same rock as the cliff above
        patchRock(mat, rockUniforms, mat.name === "CliffBase" ? 0.5 : 1);
      }
    });
  }, [scene, mossMap, mossNormal, data, quality]);

  return <primitive object={scene} />;
}

function patchRock(mat: THREE.MeshStandardMaterial, u: Record<string, THREE.IUniform>, mossAmount = 1) {
  mat.envMapIntensity = 0.55;
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, u, { uMossAmount: { value: mossAmount } });
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vRockPos;\nvarying vec3 vRockNrm;")
      .replace(
        "#include <begin_vertex>",
        "#include <begin_vertex>\nvRockPos = (modelMatrix * vec4(transformed, 1.0)).xyz;\nvRockNrm = normalize(mat3(modelMatrix) * objectNormal);",
      );
    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        varying vec3 vRockPos;
        varying vec3 vRockNrm;
        uniform sampler2D uMoss;
        uniform vec3 uWetCentre;
        uniform vec3 uWetHalf;
        uniform vec3 uPoolCentre;
        uniform float uMossAmount;
        ${noise}
        vec3 triplanar(sampler2D t, vec3 p, vec3 n) {
          vec3 w = pow(abs(n), vec3(4.0)); w /= (w.x + w.y + w.z);
          return texture2D(t, p.zy).rgb * w.x + texture2D(t, p.xz).rgb * w.y + texture2D(t, p.xy).rgb * w.z;
        }
        float sdBox(vec3 p, vec3 b) { vec3 q = abs(p) - b; return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0); }`,
      )
      .replace(
        "#include <map_fragment>",
        `#include <map_fragment>
        vec3 rockN = normalize(vRockNrm);
        float lum = dot(diffuseColor.rgb, vec3(0.299, 0.587, 0.114));
        vec3 granite = mix(vec3(lum), diffuseColor.rgb, 0.35) * vec3(0.93, 0.97, 1.02) * 1.08;
        float mossN = fbm(vRockPos.xz * 0.42 + vRockPos.y * 0.15) * 0.5 + 0.5;
        float mossMask = smoothstep(0.42, 0.82, rockN.y) * smoothstep(0.38, 0.62, mossN);
        mossMask = max(mossMask, smoothstep(0.62, 0.78, mossN) * smoothstep(-0.1, 0.4, rockN.y) * 0.55) * uMossAmount;
        vec3 moss = triplanar(uMoss, vRockPos * 0.55, rockN) * vec3(0.78, 1.08, 0.62);
        vec3 rockCol = mix(granite, moss, mossMask);
        float wet = 1.0 - smoothstep(0.0, 1.6, sdBox(vRockPos - uWetCentre, uWetHalf));
        float poolWet = 1.0 - smoothstep(0.0, 1.2, abs(vRockPos.y - uPoolCentre.y) + max(0.0, length(vRockPos.xz - uPoolCentre.xz) - 5.0));
        wet = max(wet, poolWet * 0.8);
        rockCol *= mix(1.0, 0.5, wet);
        diffuseColor.rgb = rockCol;`,
      )
      .replace(
        "#include <roughnessmap_fragment>",
        "#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 0.95, mossMask);\nroughnessFactor = mix(roughnessFactor, 0.18, wet);",
      );
  };
  mat.customProgramCacheKey = () => "rock-moss";
  mat.needsUpdate = true;
}

useGLTF.preload("/models/environment.glb", "/draco/");
