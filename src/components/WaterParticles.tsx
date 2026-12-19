import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { useScene } from "../hooks/useSceneTimeline";
import { live } from "../lib/live";
import { clocks } from "../lib/timeline";
import noise from "../shaders/noise.glsl?raw";
import splashVert from "../shaders/splash.vert?raw";
import sprayVert from "../shaders/spray.vert?raw";
import dropFrag from "../shaders/waterParticles.frag?raw";

/**
 * Two droplet systems:
 *  - Splash: endless spray at every impact zone, computed entirely on the GPU from the water clock.
 *  - Spray: event-driven droplets on the CPU: the wake of the sliding character and bursts when it
 *    lands on the river, hits the ledge and launches.
 */
export function WaterParticles() {
  const { data, quality } = useScene();
  const size = useThree((s) => s.size);
  const dpr = useThree((s) => s.viewport.dpr);
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;

  const pixelScale = useMemo(
    () => ({ value: (size.height * dpr) / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2)) }),
    [size.height, dpr, camera.fov],
  );

  // ------------------------------------------------------------------ GPU splash
  const splash = useMemo(() => {
    const zones = data.scene.streams.map((s) => ({
      centre: new THREE.Vector3(...s.impact),
      spread: new THREE.Vector3(s.width * 0.55, 0.08, 0.45),
      speed: s.tier === "lower" ? 2.4 : 1.7,
      weight: s.width * (s.tier === "lower" ? 1.3 : 1.0),
    }));
    const total = zones.reduce((a, z) => a + z.weight, 0);
    const n = quality.splashParticles;
    const emitter = new Float32Array(n * 3), spread = new Float32Array(n * 3), params = new Float32Array(n * 4), seed = new Float32Array(n);
    let i = 0;
    for (const z of zones) {
      const count = Math.round((z.weight / total) * n);
      for (let k = 0; k < count && i < n; k++, i++) {
        z.centre.toArray(emitter, i * 3);
        z.spread.toArray(spread, i * 3);
        params.set([0.55 + Math.random() * 0.8, z.speed * (0.6 + Math.random() * 0.8), 0.035 + Math.random() * 0.07, Math.random()], i * 4);
        seed[i] = Math.random() * 1000;
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(emitter.slice(0, i * 3), 3));
    g.setAttribute("aEmitter", new THREE.BufferAttribute(emitter.slice(0, i * 3), 3));
    g.setAttribute("aSpread", new THREE.BufferAttribute(spread.slice(0, i * 3), 3));
    g.setAttribute("aParams", new THREE.BufferAttribute(params.slice(0, i * 4), 4));
    g.setAttribute("aSeed", new THREE.BufferAttribute(seed.slice(0, i), 1));
    const m = new THREE.ShaderMaterial({
      vertexShader: noise + splashVert,
      fragmentShader: dropFrag,
      uniforms: {
        uTime: { value: 0 },
        uGravity: { value: 9.81 },
        uScale: pixelScale,
        uColor: { value: new THREE.Color(0.86, 0.91, 0.94) },
        uOpacity: { value: 0.75 },
      },
      transparent: true,
      depthWrite: false,
    });
    const pts = new THREE.Points(g, m);
    pts.frustumCulled = false;
    pts.renderOrder = 6;
    return pts;
  }, [data, quality, pixelScale]);

  // ------------------------------------------------------------------ CPU spray
  const spray = useMemo(() => {
    const n = quality.sprayParticles;
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute("aAlpha", new THREE.BufferAttribute(new Float32Array(n), 1).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute("aSize", new THREE.BufferAttribute(new Float32Array(n), 1).setUsage(THREE.DynamicDrawUsage));
    const m = new THREE.ShaderMaterial({
      vertexShader: sprayVert,
      fragmentShader: dropFrag,
      uniforms: { uScale: pixelScale, uColor: { value: new THREE.Color(0.88, 0.93, 0.96) }, uOpacity: { value: 0.85 } },
      transparent: true,
      depthWrite: false,
    });
    const pts = new THREE.Points(g, m);
    pts.frustumCulled = false;
    pts.renderOrder = 7;
    const sim = {
      pos: new Float32Array(n * 3), vel: new Float32Array(n * 3), age: new Float32Array(n).fill(99),
      life: new Float32Array(n).fill(1), size: new Float32Array(n), next: 0, carry: 0,
    };
    return { pts, sim, n };
  }, [quality, pixelScale]);

  useEffect(() => () => {
    splash.geometry.dispose(); (splash.material as THREE.Material).dispose();
    spray.pts.geometry.dispose(); (spray.pts.material as THREE.Material).dispose();
  }, [splash, spray]);

  const emit = (p: THREE.Vector3, v: THREE.Vector3, jitter: number, size: number, life: number) => {
    const s = spray.sim;
    const i = s.next;
    s.next = (s.next + 1) % spray.n;
    s.pos[i * 3] = p.x + (Math.random() - 0.5) * 0.4;
    s.pos[i * 3 + 1] = p.y + (Math.random() - 0.5) * 0.2;
    s.pos[i * 3 + 2] = p.z + (Math.random() - 0.5) * 0.4;
    s.vel[i * 3] = v.x + (Math.random() - 0.5) * jitter;
    s.vel[i * 3 + 1] = v.y + Math.random() * jitter;
    s.vel[i * 3 + 2] = v.z + (Math.random() - 0.3) * jitter;
    s.age[i] = 0;
    s.life[i] = life * (0.6 + Math.random() * 0.8);
    s.size[i] = size * (0.6 + Math.random() * 0.9);
  };

  const tmpV = useMemo(() => new THREE.Vector3(), []);
  useFrame((_, delta) => {
    (splash.material as THREE.ShaderMaterial).uniforms.uTime.value = clocks.water;
    const dt = Math.min(delta, 1 / 30);
    const f = live.frame;

    // bursts from story events
    while (live.bursts.length) {
      const e = live.bursts.shift()!;
      const count = e.kind === "ledge" ? 140 : e.kind === "touchdown" ? 70 : e.kind === "launch" ? 90 : 0;
      for (let k = 0; k < count; k++) {
        tmpV.set((Math.random() - 0.5) * 4, 2 + Math.random() * 4, 1 + Math.random() * 2.5);
        emit(e.position, tmpV, 1.5, 0.07, 0.9);
      }
    }
    // continuous wake while sliding
    if (f.onWater && live.visible) {
      const s = spray.sim;
      s.carry += dt * (90 + f.speed * 22);
      while (s.carry >= 1) {
        s.carry -= 1;
        tmpV.copy(f.velocity).multiplyScalar(-0.18).add(new THREE.Vector3((Math.random() - 0.5) * 2.5, 1.2 + Math.random() * 2.2, 0.8 + Math.random() * 1.6));
        emit(f.position, tmpV, 1.2, 0.055, 0.7);
      }
    }
    // integrate
    const s = spray.sim;
    const posAttr = spray.pts.geometry.getAttribute("position") as THREE.BufferAttribute;
    const aAttr = spray.pts.geometry.getAttribute("aAlpha") as THREE.BufferAttribute;
    const sAttr = spray.pts.geometry.getAttribute("aSize") as THREE.BufferAttribute;
    for (let i = 0; i < spray.n; i++) {
      if (s.age[i] > s.life[i]) { aAttr.array[i] = 0; continue; }
      s.age[i] += dt;
      s.vel[i * 3 + 1] -= 9.81 * dt;
      for (let k = 0; k < 3; k++) {
        s.vel[i * 3 + k] *= 1 - 0.6 * dt;
        s.pos[i * 3 + k] += s.vel[i * 3 + k] * dt;
      }
      const a = s.age[i] / s.life[i];
      posAttr.array[i * 3] = s.pos[i * 3];
      posAttr.array[i * 3 + 1] = s.pos[i * 3 + 1];
      posAttr.array[i * 3 + 2] = s.pos[i * 3 + 2];
      aAttr.array[i] = Math.min(1, a * 12) * (1 - a);
      sAttr.array[i] = s.size[i];
    }
    posAttr.needsUpdate = aAttr.needsUpdate = sAttr.needsUpdate = true;
  });

  return (
    <>
      <primitive object={splash} />
      <primitive object={spray.pts} />
    </>
  );
}
