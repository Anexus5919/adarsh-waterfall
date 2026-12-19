import { debug } from "./timeline";

export interface Quality {
  tier: "high" | "low";
  dpr: [number, number];
  shadows: boolean;
  shadowMapSize: number;
  splashParticles: number;
  sprayParticles: number;
  mistParticles: number;
  postFx: boolean;
}

/** Pick settings once at start. Weak or mobile GPUs (or ?quality=low) get the light preset. */
export function detectQuality(): Quality {
  let tier: Quality["tier"] = "high";
  if (debug.quality) tier = debug.quality;
  else {
    const mobile = /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent);
    const cores = navigator.hardwareConcurrency || 4;
    let renderer = "";
    try {
      const gl = document.createElement("canvas").getContext("webgl2");
      const ext = gl?.getExtension("WEBGL_debug_renderer_info");
      renderer = ext ? String(gl!.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : "";
    } catch {
      /* no renderer info */
    }
    const software = /SwiftShader|llvmpipe|Software/i.test(renderer);
    if (mobile || cores <= 4 || software) tier = "low";
  }
  return tier === "high"
    ? { tier, dpr: [1, 2.5], shadows: true, shadowMapSize: 4096, splashParticles: 2600, sprayParticles: 700, mistParticles: 160, postFx: !debug.noFx }
    : { tier, dpr: [0.75, 1.25], shadows: false, shadowMapSize: 1024, splashParticles: 900, sprayParticles: 300, mistParticles: 70, postFx: false };
}
