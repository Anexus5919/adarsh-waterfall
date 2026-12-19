import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { useScene } from "../hooks/useSceneTimeline";
import { contentBox, fitCamera } from "../lib/layout";
import { live } from "../lib/live";
import { clocks, debug, useUi } from "../lib/timeline";

/**
 * Fixed primary composition solved for the current viewport, plus a very small mouse parallax and an
 * optional slow cinematic drift. Both move the camera only, so text/dot alignment is unaffected.
 */
export function CameraController() {
  const { data, layout, trajectory } = useScene();
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const size = useThree((s) => s.size);
  const cinematic = useUi((s) => s.cinematic);
  const vfov = data.scene.camera.vfov;

  const fit = useMemo(() => {
    const p = new THREE.Vector3(...data.scene.camera.position);
    const t = new THREE.Vector3(...data.scene.camera.target);
    const dir = t.sub(p).normalize();
    const box = contentBox(data, layout, trajectory.flight.apex);
    const aspect = size.width / size.height;
    const f = fitCamera(box, dir, vfov, aspect, aspect < 0.85 ? 1.04 : 1.07);
    const right = new THREE.Vector3().crossVectors(dir, new THREE.Vector3(0, 1, 0)).normalize();
    const up = new THREE.Vector3().crossVectors(right, dir).normalize();
    return { ...f, right, up };
  }, [data, layout, trajectory, size.width, size.height, vfov]);

  const pointer = useRef(new THREE.Vector2());
  const smoothP = useRef(new THREE.Vector2());
  const blend = useRef(0);
  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      if (e.pointerType !== "mouse") return;
      pointer.current.set((e.clientX / window.innerWidth) * 2 - 1, (e.clientY / window.innerHeight) * 2 - 1);
    };
    window.addEventListener("pointermove", onMove);
    return () => window.removeEventListener("pointermove", onMove);
  }, []);

  const pos = useMemo(() => new THREE.Vector3(), []);
  const offset = useMemo(() => new THREE.Vector3(), []);
  useFrame((_, delta) => {
    if (camera.fov !== vfov) {
      camera.fov = vfov;
      camera.updateProjectionMatrix();
    }
    const k = 1 - Math.exp(-delta * 2.5);
    smoothP.current.lerp(pointer.current, k);
    blend.current += ((cinematic ? 1 : 0) - blend.current) * (1 - Math.exp(-delta * 1.2));
    const t = clocks.water;
    const c = blend.current;
    const d = fit.distance;

    pos.copy(fit.position);
    // parallax: at most ~1.5% of the viewing distance
    offset.copy(fit.right).multiplyScalar(smoothP.current.x * d * 0.015).addScaledVector(fit.up, -smoothP.current.y * d * 0.009);
    pos.add(offset);
    if (c > 0.001) {
      const yaw = Math.sin(t * 0.11) * 0.16 * c;
      const dolly = 1 - 0.1 * c * (0.5 + 0.5 * Math.sin(t * 0.07));
      pos.sub(fit.target).multiplyScalar(dolly).applyAxisAngle(new THREE.Vector3(0, 1, 0), yaw).add(fit.target);
      pos.y += Math.sin(t * 0.09) * 0.8 * c;
    }
    if (debug.follow) {
      const c = live.frame.position;
      camera.position.set(c.x + 1.5, c.y + 1.2, c.z + 9);
      camera.lookAt(c);
      return;
    }
    camera.position.copy(pos);
    camera.lookAt(fit.target);
  }, -3);

  return null;
}
