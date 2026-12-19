import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useMemo } from "react";
import * as THREE from "three";
import { useScene } from "../hooks/useSceneTimeline";
import { live } from "../lib/live";

/**
 * "Adarsh Singh" from Blender: Name_Text (all letters, the i without its dot) and Name_IDot
 * (the dot as its own sphere). The dot stays hidden until the character has become it.
 */
export function Typography() {
  const { scene } = useGLTF("/models/typography.glb");
  const { layout } = useScene();

  const { dot } = useMemo(() => {
    let dot: THREE.Object3D | undefined;
    scene.traverse((o) => {
      const m = o as THREE.Mesh;
      if (!m.isMesh) return;
      m.castShadow = true;
      m.receiveShadow = false;
      const mat = m.material as THREE.MeshStandardMaterial;
      mat.envMapIntensity = 1.0;
      mat.fog = false;
      if (o.name === "Name_IDot") dot = o;
    });
    return { dot };
  }, [scene]);

  useFrame(() => {
    if (dot) dot.visible = live.dotVisible;
  });

  // p' = (p - pivot) * s + pivot + offset  ==  p * s + (pivot * (1 - s) + offset)
  const position = layout.pivot.clone().multiplyScalar(1 - layout.scale).add(layout.offset);
  return (
    <group position={position} scale={layout.scale}>
      <primitive object={scene} />
    </group>
  );
}

useGLTF.preload("/models/typography.glb");
