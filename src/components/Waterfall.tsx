import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { useWaterAnimation } from "../hooks/useWaterAnimation";
import { makeWaterNormalMap } from "../lib/textures";
import { clocks } from "../lib/timeline";
import noise from "../shaders/noise.glsl?raw";
import fallVert from "../shaders/waterfall.vert?raw";
import fallFrag from "../shaders/waterfall.frag?raw";
import foamVert from "../shaders/foam.vert?raw";
import foamFrag from "../shaders/foam.frag?raw";

interface SheetParams {
  mode: 0 | 1;       // 0 = free fall, 1 = constant-speed flow
  v0: number;        // m/s at the start of the sheet
  seed: number;
  bulge: number;
  opacity: number;
  foamBias: number;
  streak: number;
  order: number;
}

// Each stream gets its own speed and noise seed, so no two ribbons move in lockstep.
// v0 values match the outward speeds the sheets were built with in Blender (layout.py).
const SHEETS: Record<string, SheetParams> = {
  Fall_High: { mode: 0, v0: 1.25, seed: 3.7, bulge: 0.05, opacity: 0.36, foamBias: 0.02, streak: 1.1, order: 2 },
  Fall_Main_0: { mode: 0, v0: 1.15, seed: 1.3, bulge: 0.04, opacity: 0.32, foamBias: 0.04, streak: 1.3, order: 2 },
  Fall_Main_1: { mode: 0, v0: 1.65, seed: 4.1, bulge: 0.07, opacity: 0.36, foamBias: 0.0, streak: 1.0, order: 2 },
  Fall_Main_2: { mode: 0, v0: 1.8, seed: 7.7, bulge: 0.06, opacity: 0.36, foamBias: 0.02, streak: 0.9, order: 2 },
  Fall_Main_3: { mode: 0, v0: 1.3, seed: 2.9, bulge: 0.03, opacity: 0.3, foamBias: 0.06, streak: 1.4, order: 2 },
  Fall_Spill: { mode: 0, v0: 0.9, seed: 9.4, bulge: 0.03, opacity: 0.38, foamBias: 0.08, streak: 1.2, order: 4 },
  // the basin overflowing into the lake: two short, churned drops (shelf -> ledge -> lake)
  Fall_Cascade_0: { mode: 0, v0: 1.3, seed: 2.2, bulge: 0.03, opacity: 0.42, foamBias: 0.1, streak: 1.15, order: 3 },
  Fall_Cascade_1: { mode: 0, v0: 1.6, seed: 8.1, bulge: 0.04, opacity: 0.42, foamBias: 0.12, streak: 1.0, order: 3 },
  River_High: { mode: 1, v0: 1.6, seed: 6.6, bulge: 0.0, opacity: 0.55, foamBias: -0.12, streak: 0.9, order: 1 },
  River_Top: { mode: 1, v0: 2.2, seed: 5.5, bulge: 0.0, opacity: 0.55, foamBias: -0.16, streak: 0.8, order: 1 },
  Stream_Basin: { mode: 1, v0: 2.8, seed: 6.2, bulge: 0.02, opacity: 0.58, foamBias: 0.06, streak: 1.1, order: 3 },
  Stream_Out: { mode: 1, v0: 2.6, seed: 8.8, bulge: 0.02, opacity: 0.55, foamBias: 0.04, streak: 1.0, order: 3 },
};

export function Waterfall() {
  const { scene } = useGLTF("/models/water.glb");
  const shared = useWaterAnimation();
  const normalMaps = useMemo(() => [makeWaterNormalMap(256, 3), makeWaterNormalMap(256, 11)], []);

  const materials = useMemo(() => {
    const created: THREE.Material[] = [];
    scene.traverse((o) => {
      const m = o as THREE.Mesh;
      if (!m.isMesh) return;
      const g = m.geometry as THREE.BufferGeometry;
      // glTF stores V flipped (v' = 1 - v); undo it so "along" is metres / fraction from the source again
      const unflip = (src: THREE.BufferAttribute | THREE.InterleavedBufferAttribute | undefined, name: string) => {
        if (!src || g.getAttribute(name)) return;
        const out = new Float32Array(src.count * 2);
        for (let i = 0; i < src.count; i++) {
          out[i * 2] = src.getX(i);
          out[i * 2 + 1] = 1 - src.getY(i);
        }
        g.setAttribute(name, new THREE.BufferAttribute(out, 2));
      };
      unflip(g.getAttribute("uv") as THREE.BufferAttribute | undefined, "aMeters");
      unflip(g.getAttribute("uv1") as THREE.BufferAttribute | undefined, "aFlow");
      if (o.name.startsWith("Pool_Lower")) { m.visible = false; return; }   // the lake replaces it
      const sheet = SHEETS[o.name];
      if (sheet) {
        const mat = new THREE.ShaderMaterial({
          vertexShader: noise + fallVert,
          fragmentShader: noise + fallFrag,
          uniforms: {
            ...shared,
            uMode: { value: sheet.mode },
            uV0: { value: sheet.v0 },
            uSeed: { value: sheet.seed },
            uBulge: { value: sheet.bulge },
            uOpacity: { value: sheet.opacity },
            uFoamBias: { value: sheet.foamBias },
            uStreakScale: { value: sheet.streak },
            uDeep: { value: new THREE.Color(0.07, 0.12, 0.13) },
            uFoam: { value: new THREE.Color(0.9, 0.94, 0.96) },
          },
          transparent: true,
          depthWrite: false,
          side: THREE.DoubleSide,
        });
        m.material = mat;
        m.renderOrder = sheet.order;
        created.push(mat);
      } else if (o.name.startsWith("Foam_")) {
        const mat = new THREE.ShaderMaterial({
          vertexShader: noise + foamVert,
          fragmentShader: noise + foamFrag,
          uniforms: {
            ...shared,
            uSeed: { value: o.name.length * 3.1 + (o.name.endsWith("1") ? 5.0 : 0) },
            uStrength: { value: o.name.includes("Pool") ? 0.95 : 0.85 },
            uFoam: { value: new THREE.Color(0.92, 0.95, 0.97) },
          },
          transparent: true,
          depthWrite: false,
        });
        m.material = mat;
        m.renderOrder = 5;
        created.push(mat);
      } else if (o.name === "Pool" || o.name === "Pool_Lower") {
        const mat = new THREE.MeshPhysicalMaterial({
          color: new THREE.Color(0.35, 0.5, 0.52),
          roughness: 0.06,
          metalness: 0,
          transmission: 0.92,
          ior: 1.333,
          thickness: 1.1,
          attenuationColor: new THREE.Color(0.1, 0.32, 0.33),
          attenuationDistance: 1.6,
          normalMap: normalMaps[0],
          normalScale: new THREE.Vector2(0.45, 0.45),
          clearcoat: 1,
          clearcoatRoughness: 0.04,
          clearcoatNormalMap: normalMaps[1],
          clearcoatNormalScale: new THREE.Vector2(0.3, 0.3),
          envMapIntensity: 0.8,
        });
        normalMaps[0].repeat.set(0.35, 0.35);
        normalMaps[1].repeat.set(0.6, 0.6);
        m.material = mat;
        m.receiveShadow = true;
        created.push(mat);
      } else if (o.name.endsWith("Bed")) {
        m.material = new THREE.MeshStandardMaterial({ color: new THREE.Color(0.025, 0.03, 0.03), roughness: 0.9 });
        m.receiveShadow = true;
      }
    });
    return created;
  }, [scene, shared, normalMaps]);

  useEffect(() => () => materials.forEach((m) => m.dispose()), [materials]);
  useEffect(() => () => normalMaps.forEach((t) => t.dispose()), [normalMaps]);

  // animated normal maps for the pool: two layers drifting in different directions
  useFrame(() => {
    const t = clocks.water;
    normalMaps[0].offset.set(t * 0.031, -t * 0.047);
    normalMaps[1].offset.set(-t * 0.052, t * 0.018);
  });

  return <primitive object={scene} />;
}

useGLTF.preload("/models/water.glb");
