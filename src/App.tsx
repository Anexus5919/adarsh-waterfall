import { Canvas } from "@react-three/fiber";
import { Suspense, useMemo } from "react";
import * as THREE from "three";
import { Controls } from "./components/Controls";
import { Loader } from "./components/Loader";
import { Scene } from "./components/Scene";
import { detectQuality } from "./lib/quality";
import { FOG_FAR, FOG_NEAR, HAZE_COLOR } from "./lib/heightFog";
import { debug } from "./lib/timeline";

export default function App() {
  const quality = useMemo(detectQuality, []);
  return (
    <main className="stage">
      <Canvas
        shadows={quality.shadows ? "percentage" : false}
        dpr={quality.dpr}
        gl={{ antialias: !quality.postFx, powerPreference: "high-performance", preserveDrawingBuffer: debug.freeze }}
        camera={{ fov: 30, near: 0.5, far: 3200, position: [-2.2, 7.4, 39] }}
        onCreated={({ gl }) => {
          gl.toneMapping = THREE.AgXToneMapping;
          gl.toneMappingExposure = 1.0;
        }}
      >
        <color attach="background" args={[HAZE_COLOR]} />
        <fog attach="fog" args={[HAZE_COLOR, FOG_NEAR, FOG_FAR]} />
        <Suspense fallback={null}>
          <Scene quality={quality} />
        </Suspense>
      </Canvas>
      <Loader />
      {!debug.hideUi && <Controls />}
      <h1 className="sr-only">Adarsh Singh</h1>
    </main>
  );
}
