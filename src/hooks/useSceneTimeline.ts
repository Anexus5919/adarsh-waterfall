import { createContext, useContext, useMemo } from "react";
import * as THREE from "three";
import { applyText, layoutKind, textLayout, type TextLayout } from "../lib/layout";
import type { SceneData } from "../lib/sceneData";
import { buildTrajectory, type Trajectory } from "../lib/trajectory";
import type { Quality } from "../lib/quality";

export const CHARACTER_SCALE = 1.6;    // character size relative to the Blender model while sliding
export const BALL_RADIUS = 0.32;       // sphere radius (model space) the body collapses into

export interface SceneCtx {
  data: SceneData;
  quality: Quality;
  layout: TextLayout;
  trajectory: Trajectory;
  dotCentre: THREE.Vector3;
  dotRadius: number;
}

export const SceneContext = createContext<SceneCtx | null>(null);

export function useScene(): SceneCtx {
  const ctx = useContext(SceneContext);
  if (!ctx) throw new Error("useScene outside SceneContext");
  return ctx;
}

/**
 * Builds the deterministic master timeline for the current viewport shape. The name is placed for
 * the layout first; the flight is then solved to land exactly on the placed dot.
 */
export function useSceneTimeline(data: SceneData, aspect: number) {
  const kind = layoutKind(aspect);
  return useMemo(() => {
    const layout = textLayout(kind, data);
    const t = data.type;
    const dotCentre = applyText(new THREE.Vector3(...t.dotCentre), layout);
    const dotRadius = t.dotRadius * layout.scale;
    // every letter except the i is an obstacle the arc has to pass over
    const s = layout.scale;
    const obstacles = t.glyphs
      .map(([x0, x1, top]) => {
        const a = applyText(new THREE.Vector3(x0, top, 0), layout), b = applyText(new THREE.Vector3(x1, top, 0), layout);
        return { minX: Math.min(a.x, b.x), maxX: Math.max(a.x, b.x), top: a.y };
      })
      .filter((g) => !(g.minX - 0.05 * s <= dotCentre.x && dotCentre.x <= g.maxX + 0.05 * s));
    const trajectory = buildTrajectory({
      path: data.scene.path,
      markers: data.scene.pathMarkers,
      target: dotCentre,
      obstacles,
      baseScale: CHARACTER_SCALE,
      ballRadius: BALL_RADIUS,
      dotRadius,
    });
    if (import.meta.env.DEV) {
      const f = trajectory.flight;
      console.info(
        `[timeline] layout=${kind} chute ${f.launchSpeed.toFixed(2)} m/s -> take-off ${f.requiredSpeed.toFixed(2)} m/s ` +
          `(push dv ${f.boost.toFixed(2)} m/s at ${f.pushAngle.toFixed(0)} deg from the rock normal), flight ${f.T.toFixed(2)} s, apex y=${f.apex.toFixed(2)}`,
        trajectory.times,
      );
    }
    return { layout, trajectory, dotCentre, dotRadius };
  }, [kind, data]);
}
