import * as THREE from "three";
import { newFrame, type TrajectoryEvent } from "./trajectory";

/**
 * Per-frame shared state. Written once per frame by AnimationController (priority -2), read by the
 * water, particles, character and typography in their own frame callbacks. Plain mutable objects:
 * no React state changes, so nothing re-renders per frame.
 */
export const live = {
  frame: newFrame(),
  storyTime: 0,
  visible: false,         // character mesh visible
  dotVisible: false,      // permanent dot on the i visible
  charPos: new THREE.Vector3(0, -100, 0),
  charInfluence: 0,
  bursts: [] as TrajectoryEvent[],
};
