import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { clocks } from "../lib/timeline";

/**
 * Gulls and barn swallows (blender/scripts/05_birds.py) flying around the lake.
 * Paths are closed curves evaluated in closed form from the water clock, so they are deterministic
 * and never stop. Each bird banks along its lift vector (acceleration plus gravity), flaps when it
 * climbs and in bursts, and glides otherwise. The wing beat is articulated in the vertex shader:
 * the arm swings about the shoulder, the hand lags it about the wrist, folds back on the upstroke
 * and twists on the downstroke.
 */

type V3 = [number, number, number];
type Species = "gull" | "swallow";
// one sinusoid: axis (0 x, 1 y, 2 z), amplitude, angular rate, phase
type Term = [number, number, number, number];

interface Bird {
  species: Species;
  centre: V3;
  terms: Term[];
  freq: number;           // wing beats per second
  seed: number;
  scale: number;
  pass?: { period: number; offset: number; x0: number; speed: number; dur: number };
}

const G = 9.81;

/** A closed loop (ellipse plus an epicycle) with vertical undulation. */
function loop(rx: number, rz: number, w: number, ph: number, epi: number, k: number, ay: number, wy: number): Term[] {
  return [
    [0, rx, w, ph + Math.PI / 2], [2, rz, w, ph],
    [0, epi, k * w, ph * 1.7 + Math.PI / 2], [2, epi, k * w, ph * 1.7],
    [1, ay, wy, ph * 2.3], [1, ay * 0.4, wy * 2.3, ph],
  ];
}

function makeBirds(): Bird[] {
  const out: Bird[] = [];
  // gulls wheeling over the lake, left of the forested high ground behind the back cliff
  for (let i = 0; i < 3; i++)
    out.push({ species: "gull", centre: [-21, 19 + i * 0.9, -36], terms: loop(19 + i * 1.5, 13 - i, 0.33, i * 0.45, 2.2, 3, 2.2, 0.21),
      freq: 2.7 + i * 0.17, seed: i * 1.37, scale: 1.0 });
  // two gulls soaring high over the far hills
  for (let i = 0; i < 2; i++)
    out.push({ species: "gull", centre: [-36, 36 + i * 2, -110], terms: loop(36, 18, -0.2, 2 + i * 0.6, 3, 2, 2.5, 0.15),
      freq: 2.5 + i * 0.2, seed: 7 + i, scale: 1.0 });
  // one gull passing close in front of the cliffs every 41 s, high above the name
  out.push({ species: "gull", centre: [0, 13.6, 14], terms: [[1, 1.1, 0.55, 0.4], [2, 2.6, 0.33, 1.1], [1, 0.4, 1.3, 2.0]],
    freq: 2.8, seed: 11, scale: 1.0, pass: { period: 41, offset: 17, x0: 30, speed: 7.2, dur: 10 } });
  // barn swallows hawking insects over the water: fast, swooping, short wing-beat bursts.
  // Their bands project 130+ px above the name at every layout, stay 6+ m behind the character's
  // flight arc (z 2.7 to 4.5), and keep left of the back cliff and its high ground.
  for (let i = 0; i < 3; i++)
    out.push({ species: "swallow", centre: [-14, 6, -9], terms: loop(9 + i, 3.5 + i * 0.3, 0.75, i * 0.9, 2, 3, 0.9, 1.2),
      freq: 6.6 + i * 0.5, seed: 20 + i * 2.1, scale: 1.35 });
  for (let i = 0; i < 3; i++)
    out.push({ species: "swallow", centre: [-12, 3.2, -27], terms: loop(8 + i, 4.5 + i * 0.3, -0.55, 1 + i * 1.1, 2.5, 2, 0.9, 0.9),
      freq: 7.2 - i * 0.4, seed: 31 + i * 1.7, scale: 1.35 });
  return out;
}

const SPECIES: Record<Species, { beat: number[]; beat2: number[]; glide: number[]; feathers: number }> = {
  // beat: arm amp, hand amp, upstroke fold, hand twist; beat2: arm mean, hand lag;
  // glide: arm, hand, sweep, body bob
  gull: { beat: [0.48, 0.4, 0.7, 0.25], beat2: [0.1, 0.75], glide: [0.1, -0.2, 0.1, 0.02], feathers: 24 },
  swallow: { beat: [0.6, 0.4, 0.85, 0.3], beat2: [0.1, 0.6], glide: [0.06, -0.06, 0.5, 0.004], feathers: 18 },
};

const VERT_HEAD = /* glsl */ `
attribute vec2 aWing;   // signed span (0 on the body), chord
attribute vec2 aFlap;   // beat phase (rad), flapping amount 0..1
uniform vec3 uShoulder;
uniform vec3 uWrist;
uniform float uWristS;
uniform vec4 uBeat;
uniform vec2 uBeat2;
uniform vec4 uGlide;
varying vec2 vWing;
mat3 bRotX(float a) { float c = cos(a), s = sin(a); return mat3(1.0, 0.0, 0.0, 0.0, c, s, 0.0, -s, c); }
mat3 bRotY(float a) { float c = cos(a), s = sin(a); return mat3(c, 0.0, -s, 0.0, 1.0, 0.0, s, 0.0, c); }
mat3 bRotZ(float a) { float c = cos(a), s = sin(a); return mat3(c, s, 0.0, -s, c, 0.0, 0.0, 0.0, 1.0); }
`;

const VERT_NORMAL = /* glsl */ `
#include <beginnormal_vertex>
vWing = aWing;
float bSide = aWing.x < 0.0 ? -1.0 : 1.0;
float bS = abs(aWing.x);
float bM = aFlap.y;
float bUp = cos(aFlap.x);          // 1 = wings at the top of the stroke
float bDown = sin(aFlap.x);        // > 0 on the downstroke
float bE = mix(uGlide.x + 0.04 * sin(aFlap.x * 0.07), uBeat2.x + uBeat.x * bUp, bM);   // glide: slow gust trim
float bH = mix(uGlide.y, uBeat.y * cos(aFlap.x - uBeat2.y), bM);
float bF = mix(uGlide.z, uBeat.z * max(0.0, -bDown), bM);
float bT = uBeat.w * bDown * bM;
float bHw = smoothstep(uWristS - 0.07, uWristS + 0.07, bS);
float bAw = smoothstep(0.0, 0.09, bS);
mat3 bRh = bRotZ(bH) * bRotY(bF) * bRotX(bT);
mat3 bRa = bRotZ(bE) * bRotY(bF * 0.35);
vec3 bN = objectNormal;
bN.x *= bSide;
bN = normalize(mix(bN, bRh * bN, bHw));
bN = normalize(mix(bN, bRa * bN, bAw));
bN.x *= bSide;
objectNormal = bN;
`;

const VERT_POS = /* glsl */ `
#include <begin_vertex>
vec3 bP = transformed;
bP.x *= bSide;
bP = mix(bP, uWrist + bRh * (bP - uWrist), bHw);
bP = mix(bP, uShoulder + bRa * (bP - uShoulder), bAw);
bP.x *= bSide;
bP.y -= uGlide.w * bUp * bM;      // the body rises on the downstroke
transformed = bP;
`;

const FRAG = /* glsl */ `
#include <color_fragment>
{
  float fs = abs(vWing.x);
  if (fs > 0.03) {                 // faint feather edges running back from the leading edge
    float fl = fract(fs * uFeathers);
    diffuseColor.rgb *= 1.0 - 0.09 * smoothstep(0.8, 1.0, fl) * smoothstep(0.3, 0.85, vWing.y);
  }
}
`;

function birdMaterial(species: Species, joints: Record<string, unknown>) {
  const sp = SPECIES[species];
  // swallows have a glossy steel-blue back, gull plumage is matte
  const m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: species === "swallow" ? 0.62 : 0.82,
    metalness: 0, envMapIntensity: 0.7 });
  const v3 = (a: unknown) => new THREE.Vector3(...(a as V3));
  const uniforms = {
    uShoulder: { value: v3(joints.shoulder) },
    uWrist: { value: v3(joints.wrist) },
    uWristS: { value: joints.wristS as number },
    uBeat: { value: new THREE.Vector4(...sp.beat) },
    uBeat2: { value: new THREE.Vector2(...sp.beat2) },
    uGlide: { value: new THREE.Vector4(...sp.glide) },
    uFeathers: { value: sp.feathers },
  };
  m.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", `#include <common>\n${VERT_HEAD}`)
      .replace("#include <beginnormal_vertex>", VERT_NORMAL)
      .replace("#include <begin_vertex>", VERT_POS);
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying vec2 vWing;\nuniform float uFeathers;")
      .replace("#include <color_fragment>", FRAG);
  };
  m.customProgramCacheKey = () => "bird";
  return m;
}

const tmp = { p: new THREE.Vector3(), v: new THREE.Vector3(), a: new THREE.Vector3() };

/** Position, velocity and acceleration of a bird at time t; false while it is off stage. */
function evalBird(b: Bird, t: number): boolean {
  const { p, v, a } = tmp;
  p.set(...b.centre);
  v.set(0, 0, 0);
  a.set(0, 0, 0);
  if (b.pass) {
    const tau = (((t + b.pass.offset) % b.pass.period) + b.pass.period) % b.pass.period;
    if (tau > b.pass.dur) return false;
    p.x = b.pass.x0 - b.pass.speed * tau;
    v.x = -b.pass.speed;
    t = tau;
  }
  for (const [axis, amp, w, ph] of b.terms) {
    const s = Math.sin(w * t + ph), c = Math.cos(w * t + ph);
    p.setComponent(axis, p.getComponent(axis) + amp * s);
    v.setComponent(axis, v.getComponent(axis) + amp * w * c);
    a.setComponent(axis, a.getComponent(axis) - amp * w * w * s);
  }
  return true;
}

function flapAmount(b: Bird, t: number, climb: number) {
  if (b.species === "gull") {
    const n = 0.55 * Math.sin(0.29 * t + b.seed) + 0.45 * Math.sin(0.71 * t + b.seed * 2.3) + 1.6 * climb;
    return THREE.MathUtils.smoothstep(n, 0.05, 0.45);
  }
  const n = Math.sin(1.9 * t + b.seed) + 0.7 * Math.sin(3.3 * t + b.seed * 1.9) + 3 * climb;
  return THREE.MathUtils.smoothstep(n, -0.15, 0.2);
}

export function Birds() {
  const gltf = useGLTF("/models/birds.glb", "/draco/");
  const birds = useMemo(makeBirds, []);
  const groups = useMemo(() => {
    return (["gull", "swallow"] as Species[]).map((species) => {
      const src = gltf.nodes["Bird_" + species[0].toUpperCase() + species.slice(1)] as THREE.Mesh;
      const members = birds.filter((b) => b.species === species);
      const geometry = src.geometry.clone();
      geometry.setAttribute("aWing", geometry.getAttribute("uv"));
      const flap = new THREE.InstancedBufferAttribute(new Float32Array(members.length * 2), 2);
      flap.setUsage(THREE.DynamicDrawUsage);
      geometry.setAttribute("aFlap", flap);
      const material = birdMaterial(species, src.userData);
      return { species, members, geometry, material, flap };
    });
  }, [gltf, birds]);

  useEffect(() => () => groups.forEach((g) => { g.geometry.dispose(); g.material.dispose(); }), [groups]);

  const refs = useRef<(THREE.InstancedMesh | null)[]>([]);
  const m4 = useMemo(() => new THREE.Matrix4(), []);
  const X = useMemo(() => new THREE.Vector3(), []);
  const Y = useMemo(() => new THREE.Vector3(), []);
  const Z = useMemo(() => new THREE.Vector3(), []);
  const S = useMemo(() => new THREE.Vector3(), []);

  useFrame(() => {
    const t = clocks.water;
    groups.forEach((g, gi) => {
      const mesh = refs.current[gi];
      if (!mesh) return;
      g.members.forEach((b, i) => {
        if (!evalBird(b, t)) {
          m4.makeScale(0, 0, 0);
          mesh.setMatrixAt(i, m4);
          return;
        }
        const speed = Math.max(tmp.v.length(), 0.5);
        Z.copy(tmp.v).divideScalar(speed);
        // coordinated flight: the wings' lift points along acceleration plus gravity
        Y.copy(tmp.a).setY(tmp.a.y + G);
        Y.addScaledVector(Z, -Y.dot(Z)).normalize();
        X.crossVectors(Y, Z).normalize();
        Y.crossVectors(Z, X);
        m4.makeBasis(X, Y, Z);
        m4.scale(S.setScalar(b.scale));
        m4.setPosition(tmp.p);
        mesh.setMatrixAt(i, m4);
        const climb = tmp.v.y / speed;
        g.flap.setXY(i, 2 * Math.PI * b.freq * t + b.seed * 5.1, flapAmount(b, t, climb));
      });
      mesh.instanceMatrix.needsUpdate = true;
      g.flap.needsUpdate = true;
    });
  });

  return (
    <>
      {groups.map((g, gi) => (
        <instancedMesh key={g.species} ref={(m) => { refs.current[gi] = m; }} args={[g.geometry, g.material, g.members.length]}
          frustumCulled={false} castShadow={false} receiveShadow={false} />
      ))}
    </>
  );
}

useGLTF.preload("/models/birds.glb", "/draco/");
