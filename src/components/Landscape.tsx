import { useGLTF } from "@react-three/drei";
import { useMemo } from "react";
import * as THREE from "three";
import { styleTreeCard } from "../lib/treeCards";

/**
 * The valley around the falls (blender/scripts/04_landscape.py): lake bed, shores and hills tinted
 * by vertex colour over a grass and rock texture, two distant ranges, and the forest as tree cards.
 * Everything here is far from the camera, so it skips shadows and leans on the aerial haze.
 */
export function Landscape() {
  const { scene } = useGLTF("/models/landscape.glb", "/draco/");

  useMemo(() => {
    const done = new Set<THREE.Material>();
    scene.traverse((o) => {
      const m = o as THREE.Mesh;
      if (!m.isMesh) return;
      m.castShadow = false;
      m.receiveShadow = false;
      const mat = m.material as THREE.MeshStandardMaterial;
      if (done.has(mat)) return;
      done.add(mat);
      if (o.name.startsWith("tree_")) {
        styleTreeCard(mat, new THREE.Color(0.78, 0.9, 0.7));
      } else {
        mat.roughness = 1;
        mat.metalness = 0;
        mat.envMapIntensity = 0.35;
        for (const t of [mat.map, mat.normalMap, mat.roughnessMap]) if (t) t.anisotropy = 16;
      }
    });
  }, [scene]);

  return <primitive object={scene} />;
}

useGLTF.preload("/models/landscape.glb", "/draco/");
