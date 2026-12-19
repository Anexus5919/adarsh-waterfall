import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { useScene } from "../hooks/useSceneTimeline";
import { makeMistSprite } from "../lib/textures";
import { clocks } from "../lib/timeline";
import noise from "../shaders/noise.glsl?raw";
import mistVert from "../shaders/mist.vert?raw";
import mistFrag from "../shaders/mist.frag?raw";

interface PuffLayer {
  emitters: { centre: THREE.Vector3; spread: number }[];
  count: number;
  life: [number, number];
  size: [number, number];
  wind: THREE.Vector3;
  rise: number;
  opacity: number;
  color: THREE.Color;
  order: number;
}

function makePuffs(layer: PuffLayer, sprite: THREE.Texture) {
  const n = layer.count;
  const emit = new Float32Array(n * 3), params = new Float32Array(n * 4), seed = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const e = layer.emitters[i % layer.emitters.length];
    e.centre.toArray(emit, i * 3);
    params.set([
      layer.life[0] + Math.random() * (layer.life[1] - layer.life[0]),
      layer.size[0] + Math.random() * (layer.size[1] - layer.size[0]),
      Math.random(),
      e.spread,
    ], i * 4);
    seed[i] = Math.random() * 500;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(emit.slice(), 3));
  g.setAttribute("aEmitter", new THREE.BufferAttribute(emit, 3));
  g.setAttribute("aParams", new THREE.BufferAttribute(params, 4));
  g.setAttribute("aSeed", new THREE.BufferAttribute(seed, 1));
  const m = new THREE.ShaderMaterial({
    vertexShader: noise + mistVert,
    fragmentShader: mistFrag,
    uniforms: {
      uTime: { value: 0 },
      uScale: { value: 1 },
      uWind: { value: layer.wind },
      uRise: { value: layer.rise },
      uMap: { value: sprite },
      uColor: { value: layer.color },
      uOpacity: { value: layer.opacity },
    },
    transparent: true,
    depthWrite: false,
  });
  const p = new THREE.Points(g, m);
  p.frustumCulled = false;
  p.renderOrder = layer.order;
  return p;
}

/**
 * Two layers of soft billboards instead of expensive volumetrics:
 *  - impact spray: dense, short-lived white puffs boiling up where each stream lands, which also
 *    hides the foot of the water sheets the way real spray does
 *  - drift mist: large faint puffs that rise and roll left on a light breeze, as in the reference
 */
export function Mist() {
  const { data, quality } = useScene();
  const size = useThree((s) => s.size);
  const dpr = useThree((s) => s.viewport.dpr);
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;

  const { layers, sprite } = useMemo(() => {
    const sprite = makeMistSprite();
    const impacts = data.scene.streams.map((s) => ({
      centre: new THREE.Vector3(...s.impact).add(new THREE.Vector3(0, -0.1, 0.25)),
      spread: s.width * 0.9 + 0.3,
    }));
    const drift = data.scene.mistEmitters.map((e) => ({ centre: new THREE.Vector3(...e), spread: 2.6 }));
    const pool = new THREE.Vector3(...data.scene.pool.centre);
    drift.push({ centre: pool.clone().add(new THREE.Vector3(-2.6, 0.2, 1.2)), spread: 2.2 });
    const layers = [
      makePuffs({
        emitters: impacts, count: Math.round(quality.mistParticles * 1.1), life: [1.1, 2.3], size: [0.55, 1.35],
        wind: new THREE.Vector3(-0.12, 0, 0.18), rise: 0.75, opacity: 0.3,
        color: new THREE.Color(0.86, 0.9, 0.93), order: 7,
      }, sprite),
      makePuffs({
        emitters: drift, count: quality.mistParticles, life: [5, 10], size: [1.3, 3.2],
        wind: new THREE.Vector3(-0.22, 0, 0.12), rise: 0.32, opacity: 0.085,
        color: new THREE.Color(0.78, 0.83, 0.86), order: 8,
      }, sprite),
    ];
    return { layers, sprite };
  }, [data, quality]);

  useEffect(() => {
    const s = (size.height * dpr) / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2));
    for (const p of layers) (p.material as THREE.ShaderMaterial).uniforms.uScale.value = s;
  }, [layers, size.height, dpr, camera.fov]);

  useEffect(() => () => {
    for (const p of layers) {
      p.geometry.dispose();
      (p.material as THREE.Material).dispose();
    }
    sprite.dispose();
  }, [layers, sprite]);

  useFrame(() => {
    for (const p of layers) (p.material as THREE.ShaderMaterial).uniforms.uTime.value = clocks.water;
  });

  return (
    <>
      {layers.map((p, i) => (
        <primitive key={i} object={p} />
      ))}
    </>
  );
}
