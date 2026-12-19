import { PerformanceMonitor } from "@react-three/drei";
import { useThree } from "@react-three/fiber";
import { useCallback, useEffect } from "react";
import { debug } from "../lib/timeline";
import type { Quality } from "../lib/quality";

/**
 * Supersampling that adapts to the GPU: the scene starts at the screen's own resolution and climbs to up to 1.6x its
 * pixel density (sharper foliage, water and rock detail after downsampling) while the frame rate has
 * headroom, stepping back down if it cannot hold.
 */
export function AdaptiveResolution({ quality }: { quality: Quality }) {
  const setDpr = useThree((s) => s.setDpr);
  const native = Math.min(window.devicePixelRatio || 1, 2);
  const top = quality.tier === "high" ? Math.min(native * 1.6, 2.5) : native;
  const apply = useCallback((factor: number) => setDpr(native + (top - native) * factor), [setDpr, native, top]);
  useEffect(() => {
    if (debug.supersample !== null) apply(debug.supersample);
  }, [apply]);
  if (debug.supersample !== null) return null;
  return (
    <PerformanceMonitor
      factor={0}
      step={0.25}
      flipflops={6}
      bounds={(hz) => (hz > 90 ? [55, 90] : [48, 58])}
      onChange={({ factor }) => apply(factor)}
      onFallback={() => apply(0)}
    />
  );
}
