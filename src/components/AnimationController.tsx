import { useFrame, useThree } from "@react-three/fiber";
import type * as THREE from "three";
import { useEffect, useRef } from "react";
import { useScene } from "../hooks/useSceneTimeline";
import { waterAudio } from "../lib/audio";
import { live } from "../lib/live";
import { clocks, debug, useUi } from "../lib/timeline";
import { smooth } from "../lib/trajectory";

declare global {
  interface Window {
    __adarsh?: {
      setTime: (t: number) => void;
      setWaterTime: (t: number) => void;
      state: () => Record<string, unknown>;
      scene: () => THREE.Scene;
      camera: () => THREE.Camera;
    };
  }
}

/**
 * The single master timeline. Every frame (before anything else) it advances the story clock and
 * the independent water clock, evaluates the precomputed trajectory, fires story events once
 * (splash bursts, sound), and publishes the result in `live` for the other components.
 */
export function AnimationController() {
  const { trajectory, dotCentre } = useScene();
  const setPhase = useUi((s) => s.setPhase);
  const setDuration = useUi((s) => s.setDuration);
  const sound = useUi((s) => s.sound);
  const last = useRef(clocks.story);
  const scene = useThree((s) => s.scene);
  const camera = useThree((s) => s.camera);

  useEffect(() => setDuration(trajectory.duration), [trajectory, setDuration]);
  useEffect(() => waterAudio.setEnabled(sound), [sound]);

  useEffect(() => {
    window.__adarsh = {
      setTime: (t) => { clocks.story = t; last.current = t; },
      setWaterTime: (t) => { clocks.water = t; },
      scene: () => scene,
      camera: () => camera,
      state: () => ({
        story: clocks.story,
        water: clocks.water,
        phase: live.frame.phase,
        position: live.frame.position.toArray(),
        morph: live.frame.morph,
        weights: { ...live.frame.weights },
        scale: live.frame.scale,
        dotCentre: dotCentre.toArray(),
        dotVisible: live.dotVisible,
        characterVisible: live.visible,
        times: trajectory.times,
        flight: { ...trajectory.flight, v0: trajectory.flight.v0.toArray() },
      }),
    };
  }, [trajectory, dotCentre, scene, camera]);

  useFrame((_, delta) => {
    const dt = Math.min(delta, 1 / 20);
    if (!debug.freeze) clocks.water += dt;

    const tm = trajectory.times;
    const T = trajectory.flight.T;
    // gentle slow motion while the body becomes the dot, eased in and out so speed never steps
    const sa = tm.takeoff + 0.3 * T, sb = tm.land;
    const slow = 1 - 0.3 * smooth(sa, sa + 0.4, clocks.story) * (1 - smooth(sb, sb + 0.35, clocks.story));
    if (useUi.getState().playing && !debug.freeze) clocks.story = Math.min(clocks.story + dt * slow, tm.end + 0.25);
    const t = clocks.story;

    for (const e of trajectory.events) {
      if (last.current < e.time && t >= e.time) {
        live.bursts.push(e);
        if (e.kind === "land") waterAudio.chime();
        else if (e.kind !== "lip") waterAudio.splash(e.kind === "ledge" ? 1 : 0.6);
      }
    }
    last.current = t;

    trajectory.evaluate(t, live.frame);
    live.storyTime = t;
    live.visible = t >= tm.start - 0.05 && t < tm.end;
    live.dotVisible = t >= tm.end;
    live.charPos.copy(live.frame.position);
    live.charInfluence = live.visible ? live.frame.waterInfluence : 0;
    setPhase(live.frame.phase);
  }, -2);

  return null;
}
