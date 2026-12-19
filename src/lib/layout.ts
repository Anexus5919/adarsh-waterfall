import * as THREE from "three";
import type { SceneData, V3 } from "./sceneData";

/**
 * Responsive composition. Instead of shrinking the whole scene, the name is re-placed for the
 * viewport shape and the camera distance is solved so the waterfall, the name and the whole flight
 * fit the frame. The character's landing target moves with the name, so the dot always lines up.
 *
 *  wide     name on the left, waterfall on the right (the primary composition)
 *  medium   same arrangement, name slightly smaller and further left so it never touches the rocks
 *  stacked  narrow screens: waterfall on top, name below and in front of it. The name is shifted so
 *           the i still lies to the left of the launch point and the flight keeps its leftward arc.
 */
export type LayoutKind = "wide" | "medium" | "stacked";

export interface TextLayout {
  kind: LayoutKind;
  pivot: THREE.Vector3;
  scale: number;
  offset: THREE.Vector3;
}

/** Visible front extent of the rock formation (the back wall reaches further but is never seen). */
export const FRONT_MIN_X = -1.2;
export const FRONT_MAX_X = 14.8;
/** On narrow screens the decorative right rock tower may be cropped; the water itself stays in frame. */
export const FRONT_MAX_X_STACKED = 12.2;

const v = (a: V3) => new THREE.Vector3(...a);

export function layoutKind(aspect: number): LayoutKind {
  if (aspect >= 1.45) return "wide";
  if (aspect >= 1.1) return "medium";
  return "stacked";
}

export function textLayout(kind: LayoutKind, data: SceneData): TextLayout {
  const b = data.type.textBounds;
  const min = v(b.min), max = v(b.max);
  const lo = min.clone().min(max), hi = min.clone().max(max);
  const pivot = lo.clone().add(hi).multiplyScalar(0.5);
  const size = hi.clone().sub(lo);
  const dotRel = data.type.dotCentre[0] - pivot.x;   // the i's x relative to the name's centre

  if (kind === "wide") return { kind, pivot, scale: 1, offset: new THREE.Vector3() };
  if (kind === "medium") {
    const s = 0.85;
    const rightEdge = hi.x;                      // same gap to the rocks as the wide layout
    const centre = new THREE.Vector3(rightEdge - (size.x * s) / 2, pivot.y + 0.2, pivot.z);
    return { kind, pivot, scale: s, offset: centre.sub(pivot) };
  }
  // stacked
  const s = 0.72;
  const launch = data.scene.path[data.scene.path.length - 1];
  const dotX = launch[0] - 4.6;            // far enough left that the chute's leftward speed carries the flight
  const bottom = (data.scene.lake?.level ?? 0.5) + 0.15;   // descenders just clear the lake surface
  const centre = new THREE.Vector3(dotX - dotRel * s, bottom + (size.y * s) / 2, 8.5);
  return { kind, pivot, scale: s, offset: centre.sub(pivot) };
}

export function applyText(p: THREE.Vector3, tl: TextLayout, out = new THREE.Vector3()) {
  return out.copy(p).sub(tl.pivot).multiplyScalar(tl.scale).add(tl.pivot).add(tl.offset);
}

/** Box that must stay in frame: the visible waterfall, the placed name and the top of the flight arc. */
export function contentBox(data: SceneData, tl: TextLayout, apexY: number) {
  const box = new THREE.Box3(v(data.scene.waterfallBounds.min), v(data.scene.waterfallBounds.max));
  box.min.x = FRONT_MIN_X;
  box.max.x = tl.kind === "stacked" ? FRONT_MAX_X_STACKED : FRONT_MAX_X;
  box.min.y = (data.scene.lake?.level ?? 0.5) - 0.6;   // just below the waterline: nothing shows under the lake
  box.max.y = Math.max(15.9, apexY + 0.8);   // keep the notch of the upper fall in frame
  const tb = data.type.textBounds;
  box.expandByPoint(applyText(v(tb.min), tl)).expandByPoint(applyText(v(tb.max), tl));
  return box;
}

/** Camera position/target for a fixed viewing direction so that `box` fits a vfov/aspect frame. */
export function fitCamera(box: THREE.Box3, dir: THREE.Vector3, vfovDeg: number, aspect: number, margin = 1.06) {
  const target = box.getCenter(new THREE.Vector3());
  const f = dir.clone().normalize();
  const r = new THREE.Vector3().crossVectors(f, new THREE.Vector3(0, 1, 0)).normalize();
  const u = new THREE.Vector3().crossVectors(r, f).normalize();
  const tanV = Math.tan(THREE.MathUtils.degToRad(vfovDeg) / 2);
  const tanH = tanV * aspect;
  let d = 0;
  const c = new THREE.Vector3();
  for (let i = 0; i < 8; i++) {
    c.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(target);
    const x = Math.abs(c.dot(r)) * margin, y = Math.abs(c.dot(u)) * margin, z = c.dot(f);
    d = Math.max(d, x / tanH - z, y / tanV - z);
  }
  return { position: target.clone().addScaledVector(f, -d), target, distance: d };
}
