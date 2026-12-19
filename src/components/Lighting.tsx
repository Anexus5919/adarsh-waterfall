import { Environment } from "@react-three/drei";
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { useScene } from "../hooks/useSceneTimeline";
import { KEY_LIGHT_DIR } from "../hooks/useWaterAnimation";

/** Afternoon sun from the upper left (matches the water shader's light), sky fill, cool rim, HDRI reflections. */
export function Lighting() {
  const { quality } = useScene();
  const key = useRef<THREE.DirectionalLight>(null);
  const target = useRef<THREE.Object3D>(null);

  useEffect(() => {
    if (key.current && target.current) key.current.target = target.current;
  }, []);

  const focus = new THREE.Vector3(4, 5, 0.5);
  const keyPos = focus.clone().addScaledVector(KEY_LIGHT_DIR, 32);

  return (
    <>
      <object3D ref={target} position={focus} />
      <hemisphereLight args={["#d4e4f2", "#77705a", 0.95]} />
      <directionalLight
        ref={key}
        position={keyPos}
        intensity={3.4}
        color="#fff0d8"
        castShadow={quality.shadows}
        shadow-mapSize={[quality.shadowMapSize, quality.shadowMapSize]}
        shadow-camera-left={-15}
        shadow-camera-right={15}
        shadow-camera-top={13}
        shadow-camera-bottom={-11}
        shadow-camera-near={5}
        shadow-camera-far={70}
        shadow-bias={-0.0003}
        shadow-normalBias={0.04}
      />
      <directionalLight position={[22, 14, -16]} intensity={0.8} color="#bcd4ea" />
      <Environment files="/hdri/forest_slope_2k.hdr" environmentIntensity={0.85} />
    </>
  );
}
