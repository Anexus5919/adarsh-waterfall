import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import * as THREE from "three";
import { useCharacterAnimation } from "../hooks/useCharacterAnimation";
import { live } from "../lib/live";

/**
 * outer  (position = body centre on the trajectory, scale = landing squash in world axes)
 *  inner (rotation + uniform scale about the centre)
 *   offset (moves the model so its hips sit at the origin)
 *    glTF scene (armature + skinned mesh from Blender)
 */
export function Character() {
  const gltf = useGLTF("/models/character.glb");
  const outer = useRef<THREE.Group>(null);
  const inner = useRef<THREE.Group>(null);
  const { hipsRest } = useCharacterAnimation(gltf.scene, gltf.animations);

  useFrame(() => {
    const f = live.frame;
    const o = outer.current, i = inner.current;
    if (!o || !i) return;
    o.visible = live.visible;
    o.position.copy(f.position);
    o.scale.copy(f.squash);
    i.quaternion.copy(f.quaternion);
    i.scale.setScalar(f.scale);
  }, -1);

  return (
    <group ref={outer}>
      <group ref={inner}>
        <group position={[-hipsRest.x, -hipsRest.y, -hipsRest.z]}>
          <primitive object={gltf.scene} />
        </group>
      </group>
    </group>
  );
}

useGLTF.preload("/models/character.glb");
