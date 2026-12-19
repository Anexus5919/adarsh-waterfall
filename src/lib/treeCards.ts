import * as THREE from "three";

/**
 * Shared look for the tree impostor cards (flat camera-facing quads with a rendered plant on them).
 * The card carries the plant's baked albedo (with canopy occlusion) and a baked normal map, so it
 * is lit in 3D by the scene's sun and sky. Normals lean a little towards the sky (crowns catch
 * skylight) and the lower part of each card is shaded the way real crowns shade their trunks.
 */
export function styleTreeCard(mat: THREE.MeshStandardMaterial, tint: THREE.ColorRepresentation) {
  mat.alphaTest = 0.5;
  mat.alphaToCoverage = true;  // with MSAA: soft, stable leaf edges instead of stair-stepped cut-outs
  mat.transparent = false;
  mat.depthWrite = true;       // the glTF marks the cards BLEND, which turns depth writes off
  mat.side = THREE.DoubleSide;
  mat.color.set(tint);
  mat.roughness = 0.82;
  mat.metalness = 0;
  mat.envMapIntensity = 0.6;
  if (mat.map) mat.map.anisotropy = 16;
  if (mat.normalMap) mat.normalScale.set(1, 1);
  const img = mat.map?.image as { width?: number; height?: number } | undefined;
  const texSize = new THREE.Vector2(img?.width ?? 1024, img?.height ?? 1024);
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uTexSize = { value: texSize };
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nuniform vec2 uTexSize;")
      .replace(
        "#include <map_fragment>",
        `#include <map_fragment>
        #ifdef USE_MAP
        {
          // Mipmaps average leaf alpha down, so distant crowns would thin out and vanish:
          // scale alpha up with the mip level being sampled to keep their coverage.
          vec2 tx = dFdx(vMapUv * uTexSize), ty = dFdy(vMapUv * uTexSize);
          float lod = 0.5 * log2(max(dot(tx, tx), dot(ty, ty)));
          diffuseColor.a *= 1.0 + max(0.0, lod) * 0.28;
        }
        #endif
        {
          vec3 c = diffuseColor.rgb;
          float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
          c = max(mix(vec3(l), c, 1.12), 0.0);
          #ifdef USE_MAP
            c *= mix(0.72, 1.05, smoothstep(0.0, 0.8, 1.0 - vMapUv.y)); // glTF v runs top-down
          #endif
          diffuseColor.rgb = c;
        }`,
      )
      .replace(
        "#include <normal_fragment_maps>",
        `#include <normal_fragment_maps>
        normal = normalize(mix(normal, normalize((viewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz), 0.3));`,
      );
  };
  mat.customProgramCacheKey = () => "treeCard2";
  mat.needsUpdate = true;
}
