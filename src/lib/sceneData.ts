// Scene anchors written by the Blender build (blender/scripts/01_environment.py, 02_typography.py).
// Already converted to Three.js axes (y up).

export type V3 = [number, number, number];

export interface StreamInfo {
  name: string;
  length: number;
  width: number;
  tier: "upper" | "lower";
  impact: V3;
}

export interface SceneJson {
  path: V3[];
  pathMarkers: { touchdown: number; lip: number; ledge: number; launch: number };
  streams: StreamInfo[];
  pool: { centre: V3; level: number };
  mistEmitters: V3[];
  lip: V3;
  camera: { position: V3; target: V3; vfov: number };
  waterfallBounds: { min: V3; max: V3 };
  lake?: { level: number };
}

export interface TypographyJson {
  dotCentre: V3;
  dotRadius: number;
  stemTop: V3;
  textBounds: { min: V3; max: V3 };
  glyphs: [number, number, number][];   // per letter: min x, max x, top y (layout-free world space)
}

export interface SceneData {
  scene: SceneJson;
  type: TypographyJson;
}

let cache: Promise<SceneData> | null = null;
let resolved: SceneData | null = null;

async function load(): Promise<SceneData> {
  const [scene, type] = await Promise.all([
    fetch("/models/scene.json").then((r) => r.json() as Promise<SceneJson>),
    fetch("/models/typography.json").then((r) => r.json() as Promise<TypographyJson>),
  ]);
  resolved = { scene, type };
  return resolved;
}

/** Suspense-friendly accessor: throws the pending promise until the JSON has arrived. */
export function useSceneData(): SceneData {
  if (resolved) return resolved;
  if (!cache) cache = load();
  throw cache;
}
