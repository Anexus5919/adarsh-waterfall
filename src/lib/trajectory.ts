import * as THREE from "three";
import type { V3 } from "./sceneData";

/**
 * The character's whole journey as a pure function of time.
 *
 * 1. Drop: free fall from above the frame onto the top river.
 * 2. Slide: 1-D dynamics integrated along the Blender path (arc length s):
 *      a = g sin(theta) - mu g cos(theta) - c_d v|v| + k (v_current - v)
 *    gravity along the slope, Coulomb friction, quadratic drag, and the river current
 *    dragging the body towards the water speed. Landing on the ledge costs speed (splash).
 * 3. Take-off: on the kicker rock the legs extend for a short push. The body enters the push with
 *    exactly the velocity the slide produced and leaves it with the flight velocity, under a
 *    constant contact force, so position and velocity are continuous (no jump in speed or heading).
 *    The push must point within the friction cone around the rock's surface normal.
 * 4. Flight: a projectile from the end of the push to the dot of the "i". Among all flight times,
 *    the solver picks the one that needs the smallest push while the body (whose size shrinks as it
 *    curls up) clears every letter it passes over. The end point is exactly the dot centre.
 * 5. Spin: the push gives the body angular momentum; while it tucks, L = I w is conserved, so the
 *    somersault speeds up as the moment of inertia drops. Rotation starts from the sliding pose.
 * 6. Transform + settle: the body curls into a ball, shrinks to the dot radius and settles.
 *
 * Everything is precomputed once, so evaluate(t) is deterministic: replay is identical every time.
 */

export const GRAVITY = 9.81;
const MU = 0.045;        // body on wet rock / water film
const DRAG = 0.009;      // quadratic air/water drag per metre
const INTRO = 1.6;       // seconds of waterfall alone before the character appears
const SETTLE = 0.85;     // seconds for the ball to settle on the i
const PUSH = 0.14;       // take-off push duration (crouch -> extension)
const CONE = THREE.MathUtils.degToRad(38);   // push direction limit around the surface normal
const TURNS = 1.25;      // somersault turns from take-off to landing
const DT = 1 / 240;

export type Phase =
  | "intro" | "enter" | "slide" | "accelerate" | "chute" | "launch" | "airborne" | "transform" | "landed";

export interface PoseWeights { Enter: number; Slide: number; Crouch: number; Launch: number; Tuck: number }

export interface CharacterFrame {
  position: THREE.Vector3;      // centre of the body (hips), world space
  quaternion: THREE.Quaternion;
  scale: number;
  squash: THREE.Vector3;
  morph: number;                // 0 = body, 1 = perfect sphere
  gold: number;                 // 0 = clothing, 1 = typography gold
  weights: PoseWeights;
  waterInfluence: number;       // how strongly the body disturbs the water
  onWater: boolean;
  velocity: THREE.Vector3;
  speed: number;
  phase: Phase;
}

export interface TrajectoryEvent { time: number; kind: "touchdown" | "lip" | "ledge" | "launch" | "land"; position: THREE.Vector3; speed: number }

/** A letter the arc has to pass over: x range and top height (world space, after layout). */
export interface Obstacle { minX: number; maxX: number; top: number }

export interface TrajectoryOptions {
  path: V3[];
  markers: { touchdown: number; lip: number; ledge: number; launch: number };
  target: THREE.Vector3;        // dot centre (world)
  obstacles: Obstacle[];        // letters to clear (the i itself excluded)
  baseScale: number;            // character scale while sliding
  ballRadius: number;           // sphere radius in character space at morph = 1
  dotRadius: number;
}

export interface FlightInfo {
  T: number;                    // airborne time (after the push)
  launchSpeed: number;          // speed coming off the chute
  requiredSpeed: number;        // speed at the end of the push
  boost: number;                // |delta v| delivered by the push
  pushAngle: number;            // degrees between the push and the rock normal
  v0: THREE.Vector3;
  apex: number;
}

export interface Trajectory {
  times: { start: number; touchdown: number; lip: number; ledge: number; launch: number; takeoff: number; land: number; end: number };
  flight: FlightInfo;
  events: TrajectoryEvent[];
  duration: number;
  evaluate(t: number, out: CharacterFrame): CharacterFrame;
  samplePath(n: number): THREE.Vector3[];
}

export const smooth = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

export function newFrame(): CharacterFrame {
  return {
    position: new THREE.Vector3(), quaternion: new THREE.Quaternion(), scale: 1, squash: new THREE.Vector3(1, 1, 1),
    morph: 0, gold: 0, weights: { Enter: 1, Slide: 0, Crouch: 0, Launch: 0, Tuck: 0 }, waterInfluence: 0,
    onWater: false, velocity: new THREE.Vector3(), speed: 0, phase: "intro",
  };
}

// flight schedules as fractions of the airborne time
const tuckF = (f: number) => smooth(0.06, 0.42, f);
const morphF = (f: number) => smooth(0.45, 0.94, f);
const goldF = (f: number) => smooth(0.58, 0.99, f);
const shrinkF = (f: number) => smooth(0.32, 0.97, f);

export function buildTrajectory(o: TrajectoryOptions): Trajectory {
  const pts = o.path.map((p) => new THREE.Vector3(...p));
  const touch = pts[o.markers.touchdown];
  const entryTop = pts[0].clone().add(new THREE.Vector3(0, 4.5, 0));

  // ---------------------------------------------------------------- slide curve
  const curve = new THREE.CatmullRomCurve3(pts.slice(o.markers.touchdown, o.markers.launch + 1), false, "centripetal", 0.5);
  curve.arcLengthDivisions = 3000;
  const L = curve.getLength();
  const arcOf = (p: THREE.Vector3) => {
    let best = 0, bd = Infinity;
    const q = new THREE.Vector3();
    for (let i = 0; i <= 1500; i++) {
      curve.getPointAt(i / 1500, q);
      const d = q.distanceToSquared(p);
      if (d < bd) { bd = d; best = i / 1500; }
    }
    return best * L;
  };
  const sLip = arcOf(pts[o.markers.lip]);
  const sLedge = arcOf(pts[o.markers.ledge]);

  // ---------------------------------------------------------------- drop
  const dropH = entryTop.y - touch.y;
  const tDrop = Math.sqrt((2 * dropH) / GRAVITY);
  const tStart = INTRO;
  const tTouch = INTRO + tDrop;

  // ---------------------------------------------------------------- slide integration
  const tan = new THREE.Vector3();
  const slideT: number[] = [0], slideS: number[] = [0], slideV: number[] = [];
  let s = 0, v = 2.2, t = 0, tLipRel = -1, tLedgeRel = -1, hitLedge = false, falling = false;
  slideV.push(v);
  while (s < L && t < 30) {
    curve.getTangentAt(Math.min(s / L, 1), tan);
    const sin = -tan.y;
    const cos = Math.sqrt(Math.max(0, 1 - sin * sin));
    let vc = 0, k = 0;
    if (s < sLip) { vc = 3.6; k = 1.2; }           // river current carries the body to the lip
    else if (s >= sLedge) { vc = 9.0; k = 0.9; }    // fast chute water along the ledge
    if (sin > 0.75) {
      // inside a falling sheet the water falls with the body: no current drag, close to free fall
      k = 0;
      falling = true;
    } else if (falling && sin < 0.35) {
      falling = false;
      if (s < sLip) v *= 0.55;                      // plunging into the river below the upper fall costs speed
    }
    const a = GRAVITY * sin - MU * GRAVITY * cos - DRAG * v * Math.abs(v) + k * (vc - v);
    v = Math.max(0.6, v + a * DT);
    s += v * DT;
    t += DT;
    if (tLipRel < 0 && s >= sLip) tLipRel = t;
    if (!hitLedge && s >= sLedge) { hitLedge = true; v *= 0.88; tLedgeRel = t; }
    slideT.push(t); slideS.push(Math.min(s, L)); slideV.push(v);
  }
  const tSlide = t;
  const tLip = tTouch + tLipRel;
  const tLedge = tTouch + tLedgeRel;
  const tLaunch = tTouch + tSlide;
  const vLaunch = slideV[slideV.length - 1];

  // ---------------------------------------------------------------- orientation frame along the path
  const up = new THREE.Vector3(0, 1, 0);
  const tmpX = new THREE.Vector3(), tmpY = new THREE.Vector3(), tmpZ = new THREE.Vector3();
  const basis = new THREE.Matrix4();
  /** body frame on the path: +Z along the motion, +Y the surface normal, +X the lateral axis */
  const pathFrame = (u: number) => {
    curve.getTangentAt(u, tmpZ);
    tmpX.crossVectors(up, tmpZ);
    if (tmpX.lengthSq() < 1e-6) tmpX.set(1, 0, 0);
    tmpX.normalize();
    tmpY.crossVectors(tmpZ, tmpX).normalize();
    tmpX.crossVectors(tmpY, tmpZ).normalize();
  };
  const slideQuat = (u: number, out: THREE.Quaternion) => {
    pathFrame(u);
    basis.makeBasis(tmpX, tmpY, tmpZ);
    return out.setFromRotationMatrix(basis);
  };

  // ---------------------------------------------------------------- take-off + flight solve
  const Ps = curve.getPointAt(1);
  pathFrame(1);
  const vs = tmpZ.clone().multiplyScalar(vLaunch);       // velocity entering the push
  const normal = tmpY.clone();                           // kicker surface normal
  const lateral = tmpX.clone();                          // somersault axis (forward flip)
  const qTakeoff = slideQuat(1, new THREE.Quaternion());
  const g = new THREE.Vector3(0, -GRAVITY, 0);
  const endScale = o.dotRadius / o.ballRadius;
  const scaleAtF = (f: number) => o.baseScale + (endScale - o.baseScale) * shrinkF(f);
  // rough body extent (model units) as it goes from stretched dive to tucked to sphere
  const extentAtF = (f: number) => {
    const tucked = 0.85 + (0.5 - 0.85) * tuckF(f);
    return tucked + (o.ballRadius - tucked) * morphF(f);
  };

  // v0 such that  Ps + (vs + v0) PUSH/2 + v0 T + g T^2 / 2 = target
  const D = o.target.clone().sub(Ps).addScaledVector(vs, -PUSH / 2);
  let best: { T: number; v0: THREE.Vector3; cost: number; angle: number } | null = null;
  const p = new THREE.Vector3();
  const P1 = new THREE.Vector3();
  for (let T = 0.45; T <= 3.0; T += 0.004) {
    const v0 = D.clone().addScaledVector(g, -0.5 * T * T).divideScalar(PUSH / 2 + T);
    const dv = v0.clone().sub(vs);
    const angle = dv.lengthSq() > 1e-8 ? dv.angleTo(normal) : 0;
    P1.copy(Ps).addScaledVector(vs, PUSH / 2).addScaledVector(v0, PUSH / 2);
    let ok = true;
    let minGap = Infinity;
    for (let k = 1; k <= 80; k++) {
      const f = k / 80;
      const tau = T * f;
      p.copy(P1).addScaledVector(v0, tau).addScaledVector(g, 0.5 * tau * tau);
      const r = extentAtF(f) * scaleAtF(f);
      for (const ob of o.obstacles) {
        if (p.x + r < ob.minX || p.x - r > ob.maxX) continue;
        const gap = p.y - r - ob.top;
        minGap = Math.min(minGap, gap);
        if (gap < 0.12) { ok = false; break; }
      }
      if (!ok) break;
    }
    if (!ok) continue;
    const cost = dv.length() + 6 * Math.max(0, angle - CONE) + 0.6 * Math.max(0, 0.45 - minGap) + 0.05 * Math.abs(T - 1.3);
    if (!best || cost < best.cost) best = { T, v0, cost, angle };
  }
  if (!best) { // fall back to a high arc
    const T = 2.0;
    const v0 = D.clone().addScaledVector(g, -0.5 * T * T).divideScalar(PUSH / 2 + T);
    best = { T, v0, cost: 0, angle: v0.clone().sub(vs).angleTo(normal) };
  }
  const T = best.T;
  const v0 = best.v0;
  const aPush = v0.clone().sub(vs).divideScalar(PUSH);   // net acceleration during the push
  P1.copy(Ps).addScaledVector(vs, PUSH / 2).addScaledVector(v0, PUSH / 2);
  const apex = P1.y + (v0.y > 0 ? (v0.y * v0.y) / (2 * GRAVITY) : 0);
  const tTakeoff = tLaunch + PUSH;
  const tLand = tTakeoff + T;
  const tEnd = tLand + SETTLE;

  // ---------------------------------------------------------------- spin (angular momentum)
  // During the push the spin builds linearly (constant torque); airborne, w = w0 / I(t) with
  // I dropping as the body tucks. w0 is set so the body turns TURNS times before landing.
  const N = 400;
  const invI = (f: number) => 1 / (1 - 0.62 * tuckF(f));
  const thetaTable = new Float32Array(N + 1);
  let integ = 0;
  for (let i = 1; i <= N; i++) integ += 0.5 * (invI(i / N) + invI((i - 1) / N)) * (T / N);
  const omega0 = (2 * Math.PI * TURNS) / (PUSH / 2 + integ);
  const thetaPushEnd = (omega0 * PUSH) / 2;
  let acc = thetaPushEnd;
  thetaTable[0] = acc;
  for (let i = 1; i <= N; i++) {
    acc += 0.5 * (invI(i / N) + invI((i - 1) / N)) * (T / N) * omega0;
    thetaTable[i] = acc;
  }
  const omegaEnd = omega0 * invI(1);
  const thetaAir = (tau: number) => {
    const x = Math.min(N, Math.max(0, (tau / T) * N));
    const i = Math.floor(x);
    const fr = x - i;
    return i >= N ? thetaTable[N] : thetaTable[i] * (1 - fr) + thetaTable[i + 1] * fr;
  };
  const qSpin = new THREE.Quaternion();
  const spinTo = (theta: number, out: THREE.Quaternion) => {
    qSpin.setFromAxisAngle(lateral, theta);
    return out.multiplyQuaternions(qSpin, qTakeoff);
  };

  const slideIndex = (tr: number) => {
    let lo = 0, hi = slideT.length - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (slideT[mid] <= tr) lo = mid; else hi = mid; }
    const f = (tr - slideT[lo]) / Math.max(1e-6, slideT[hi] - slideT[lo]);
    return { s: slideS[lo] + (slideS[hi] - slideS[lo]) * f, v: slideV[lo] + (slideV[hi] - slideV[lo]) * f };
  };

  const evaluate = (time: number, out: CharacterFrame): CharacterFrame => {
    const w = out.weights;
    w.Enter = w.Slide = w.Crouch = w.Launch = w.Tuck = 0;
    out.morph = 0; out.gold = 0; out.squash.set(1, 1, 1); out.scale = o.baseScale;
    out.waterInfluence = 0; out.onWater = false;

    if (time < tTouch) {
      // free fall onto the river
      const tau = Math.max(0, time - tStart);
      const f = Math.min(1, (0.5 * GRAVITY * tau * tau) / dropH);
      out.position.lerpVectors(entryTop, touch, f);
      out.velocity.set(0, -GRAVITY * tau, 0);
      out.quaternion.identity();
      w.Enter = 1;
      out.phase = time < tStart ? "intro" : "enter";
    } else if (time < tLaunch) {
      const { s: ss, v: vv } = slideIndex(time - tTouch);
      const u = ss / L;
      curve.getPointAt(u, out.position);
      curve.getTangentAt(u, out.velocity).multiplyScalar(vv);
      slideQuat(u, out.quaternion);
      out.onWater = true;
      out.waterInfluence = Math.min(1, vv / 6) * 0.6 + 0.4;
      if (time < tLip) {
        const f = smooth(tTouch, tTouch + 0.35, time);
        w.Enter = 1 - f; w.Slide = f; out.phase = "slide";
      } else if (time < tLedge) {
        const f = smooth(tLip, tLip + 0.55, time) * 0.8;
        w.Slide = 1 - f; w.Crouch = f; out.phase = "accelerate";
      } else {
        const f = 0.8 + 0.2 * smooth(tLedge, tLedge + 0.2, time);
        w.Slide = 1 - f; w.Crouch = f; out.phase = "chute";
      }
    } else if (time < tTakeoff) {
      // push: constant net acceleration from the slide velocity to the flight velocity
      const tp = time - tLaunch;
      out.position.copy(Ps).addScaledVector(vs, tp).addScaledVector(aPush, 0.5 * tp * tp);
      out.velocity.copy(vs).addScaledVector(aPush, tp);
      spinTo((omega0 * tp * tp) / (2 * PUSH), out.quaternion);
      const e = smooth(0, PUSH, tp);
      w.Crouch = 1 - e; w.Launch = e;                  // legs extend while pushing
      out.waterInfluence = 0.8 * (1 - e);
      out.phase = "launch";
    } else if (time < tLand) {
      const tau = time - tTakeoff;
      const f = tau / T;
      out.position.copy(P1).addScaledVector(v0, tau).addScaledVector(g, 0.5 * tau * tau);
      out.velocity.copy(v0).addScaledVector(g, tau);
      spinTo(thetaAir(tau), out.quaternion);
      const b = tuckF(f);
      w.Launch = 1 - b; w.Tuck = b;
      out.morph = morphF(f);
      out.gold = goldF(f);
      out.scale = scaleAtF(f);
      out.phase = f < 0.45 ? "airborne" : "transform";
    } else {
      const tau = time - tLand;
      out.position.copy(o.target);
      out.velocity.set(0, 0, 0);
      spinTo(thetaTable[N] + (omegaEnd * (1 - Math.exp(-6 * tau))) / 6, out.quaternion);
      w.Tuck = 1;
      out.morph = 1; out.gold = 1; out.scale = endScale;
      const e = Math.exp(-7 * tau) * Math.cos(17 * tau);
      out.squash.set(1 + 0.12 * e, 1 - 0.22 * e, 1 + 0.12 * e);
      out.phase = "landed";
    }
    out.speed = out.velocity.length();
    return out;
  };

  const events: TrajectoryEvent[] = [
    { time: tTouch, kind: "touchdown", position: touch.clone(), speed: GRAVITY * tDrop },
    { time: tLip, kind: "lip", position: curve.getPointAt(sLip / L), speed: slideIndex(tLipRel).v },
    { time: tLedge, kind: "ledge", position: curve.getPointAt(sLedge / L), speed: slideIndex(tLedgeRel).v },
    { time: tLaunch, kind: "launch", position: Ps.clone(), speed: vLaunch },
    { time: tLand, kind: "land", position: o.target.clone(), speed: v0.clone().addScaledVector(g, T).length() },
  ];

  return {
    times: { start: tStart, touchdown: tTouch, lip: tLip, ledge: tLedge, launch: tLaunch, takeoff: tTakeoff, land: tLand, end: tEnd },
    flight: {
      T, launchSpeed: vLaunch, requiredSpeed: v0.length(), boost: v0.clone().sub(vs).length(),
      pushAngle: THREE.MathUtils.radToDeg(best.angle), v0, apex,
    },
    events,
    duration: tEnd,
    evaluate,
    samplePath(n: number) {
      const f = newFrame();
      const out: THREE.Vector3[] = [];
      for (let i = 0; i <= n; i++) out.push(evaluate(tStart + ((tEnd - tStart) * i) / n, f).position.clone());
      return out;
    },
  };
}
