import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { Water } from "three/examples/jsm/objects/Water.js";
import { KEY_LIGHT_DIR } from "../hooks/useWaterAnimation";
import { useScene } from "../hooks/useSceneTimeline";
import { makeWaterNormalMap } from "../lib/textures";
import { clocks } from "../lib/timeline";

/**
 * The lake the waterfall drains into: a true planar mirror (three's Water object) with Fresnel
 * reflectance, so it shows deep green-blue water looking down and reflects the cliffs, the falls,
 * the trees, the sky and the name at grazing angles, broken up by drifting ripples and sun glints.
 */
export function Lake() {
  const { data, quality } = useScene();
  const level = data.scene.lake?.level ?? 0.5;

  const water = useMemo(() => {
    const normals = makeWaterNormalMap(256, 17);
    normals.wrapS = normals.wrapT = THREE.RepeatWrapping;
    const size = quality.tier === "high" ? 1024 : 512;
    const w = new Water(new THREE.PlaneGeometry(1600, 1200), {
      textureWidth: size,
      textureHeight: size,
      waterNormals: normals,
      sunDirection: KEY_LIGHT_DIR.clone().normalize(),
      sunColor: 0xfff0d8,
      waterColor: 0x0b2a2e,
      distortionScale: 1.3,
      fog: true,
    });
    w.rotation.x = -Math.PI / 2;
    w.position.set(0, level, -150);
    w.material.uniforms.size.value = 5.5;      // ripple scale (about 19 m per noise tile)
    // Shaded rock undersides would mirror as pure black holes; real water still scatters some light
    // back from below its surface, so the reflection never drops under a faint lake-green floor.
    const mat = w.material as THREE.ShaderMaterial;
    const line = "vec3 reflectionSample = vec3( texture2D( mirrorSampler, mirrorCoord.xy / mirrorCoord.w + distortion ) );";
    if (mat.fragmentShader.includes(line))
      mat.fragmentShader = mat.fragmentShader.replace(line, `${line}\n reflectionSample = max(reflectionSample, vec3(0.035, 0.06, 0.06));`);
    // A shadow on water only dims the light scattered up from below the surface (skylight still lights
    // it), so it never turns into a black print; the sun's glints, though, vanish in the shade.
    const shade = "vec3 albedo = mix( ( sunColor * diffuseLight * 0.3 + scatter ) * getShadowMask(), reflectionSample + specularLight, reflectance );";
    if (mat.fragmentShader.includes(shade))
      mat.fragmentShader = mat.fragmentShader.replace(
        shade,
        "float lit = getShadowMask();\n vec3 albedo = mix( ( sunColor * diffuseLight * 0.3 + scatter ) * mix(0.62, 1.0, lit), reflectionSample + specularLight * lit, reflectance );",
      );
    else console.warn("Lake: Water shader changed, soft shadows not applied");
    w.receiveShadow = quality.shadows;
    // The mirror pass re-renders the whole scene. Behind drifting ripples a reflection refreshed at
    // half the frame rate is indistinguishable, and it halves that cost.
    const mirror = w.onBeforeRender.bind(w);
    let frame = 0;
    w.onBeforeRender = (...args: Parameters<typeof mirror>) => {
      if ((frame++ & 1) === 0) mirror(...args);
    };
    return { w, normals };
  }, [level, quality]);

  useEffect(
    () => () => {
      water.w.geometry.dispose();
      (water.w.material as THREE.Material).dispose();
      water.normals.dispose();
    },
    [water],
  );

  useFrame(() => {
    water.w.material.uniforms.time.value = clocks.water * 0.6;
  });

  return <primitive object={water.w} />;
}
