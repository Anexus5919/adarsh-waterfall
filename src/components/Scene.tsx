import { Preload } from "@react-three/drei";
import { useThree } from "@react-three/fiber";
import { Bloom, EffectComposer, ToneMapping, Vignette } from "@react-three/postprocessing";
import { ToneMappingMode } from "postprocessing";
import { useEffect } from "react";
import { SceneContext, useSceneTimeline } from "../hooks/useSceneTimeline";
import type { Quality } from "../lib/quality";
import { useSceneData } from "../lib/sceneData";
import { useUi } from "../lib/timeline";
import { AdaptiveResolution } from "./AdaptiveResolution";
import { AnimationController } from "./AnimationController";
import { CameraController } from "./CameraController";
import { Character } from "./Character";
import { EnvironmentModel } from "./Environment";
import { Lighting } from "./Lighting";
import { Mist } from "./Mist";
import { Typography } from "./Typography";
import { Birds } from "./Birds";
import { Lake } from "./Lake";
import { Landscape } from "./Landscape";
import { Sky } from "./Sky";
import { WaterParticles } from "./WaterParticles";
import { Waterfall } from "./Waterfall";

export function Scene({ quality }: { quality: Quality }) {
  const data = useSceneData();
  const size = useThree((s) => s.size);
  const timeline = useSceneTimeline(data, size.width / Math.max(1, size.height));
  const setReady = useUi((s) => s.setReady);
  useEffect(() => setReady(), [setReady]);

  return (
    <SceneContext.Provider value={{ data, quality, ...timeline }}>
      <AdaptiveResolution quality={quality} />
      <AnimationController />
      <CameraController />
      <Lighting />
      <Sky />
      <Landscape />
      <Lake />
      <EnvironmentModel />
      <Waterfall />
      <WaterParticles />
      <Mist />
      <Typography />
      <Character />
      <Birds />
      {quality.postFx && (
        <EffectComposer multisampling={4}>
          <Bloom mipmapBlur intensity={0.25} luminanceThreshold={0.92} luminanceSmoothing={0.2} />
          <Vignette offset={0.35} darkness={0.35} />
          <ToneMapping mode={ToneMappingMode.ACES_FILMIC} />
        </EffectComposer>
      )}
      <Preload all />
    </SceneContext.Provider>
  );
}
