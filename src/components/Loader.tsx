import { useProgress } from "@react-three/drei";
import { useEffect, useState } from "react";
import { useUi } from "../lib/timeline";

/** Quiet loading screen: a thin progress line that fades away once the scene is on screen. */
export function Loader() {
  const { progress } = useProgress();
  const ready = useUi((s) => s.ready);
  const [gone, setGone] = useState(false);
  useEffect(() => {
    if (!ready) return;
    const id = window.setTimeout(() => setGone(true), 1400);
    return () => window.clearTimeout(id);
  }, [ready]);
  if (gone) return null;
  return (
    <div className={`loader ${ready ? "is-done" : ""}`} role="status" aria-live="polite">
      <div className="loader__name">Adarsh Singh</div>
      <div className="loader__bar">
        <span style={{ transform: `scaleX(${Math.max(0.02, progress / 100)})` }} />
      </div>
      <div className="loader__pct">{Math.round(progress)}%</div>
    </div>
  );
}
