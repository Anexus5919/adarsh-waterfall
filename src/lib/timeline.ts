import { create } from "zustand";
import type { Phase } from "./trajectory";

const params = new URLSearchParams(window.location.search);

/** URL switches, mainly for automated checks: ?t=6.2&freeze&quality=low&nofx&ui=0&wt=3 */
export const debug = {
  startTime: params.has("t") ? parseFloat(params.get("t") || "0") : 0,
  freeze: params.has("freeze"),
  quality: (params.get("quality") as "high" | "low" | null) ?? null,
  noFx: params.has("nofx"),
  hideUi: params.get("ui") === "0",
  follow: params.has("follow"),         // debug: camera tracks the character closely
  waterTime: params.has("wt") ? parseFloat(params.get("wt") || "0") : null,
  supersample: params.has("ss") ? parseFloat(params.get("ss") || "0") : null,   // debug: fixed 0..1 resolution boost
};

/**
 * Two clocks, advanced once per frame by AnimationController and read by everything else.
 * story: the master timeline for the character (pausable, replayable, deterministic).
 * water: always running, never reset, so the waterfall is independent of the story.
 */
export const clocks = {
  story: debug.startTime,
  water: debug.waterTime ?? 0,
  rate: 1,
};

interface UiState {
  playing: boolean;
  phase: Phase;
  sound: boolean;
  cinematic: boolean;
  ready: boolean;
  duration: number;
  replayToken: number;
  togglePlay: () => void;
  replay: () => void;
  toggleSound: () => void;
  toggleCinematic: () => void;
  setPhase: (p: Phase) => void;
  setReady: () => void;
  setDuration: (d: number) => void;
}

export const useUi = create<UiState>((set, get) => ({
  playing: !debug.freeze,
  phase: "intro",
  sound: false,
  cinematic: false,
  ready: false,
  duration: 0,
  replayToken: 0,
  togglePlay: () => set({ playing: !get().playing }),
  replay: () => {
    clocks.story = 0;
    set({ playing: true, replayToken: get().replayToken + 1 });
  },
  toggleSound: () => set({ sound: !get().sound }),
  toggleCinematic: () => set({ cinematic: !get().cinematic }),
  setPhase: (phase) => {
    if (get().phase !== phase) set({ phase });
  },
  setReady: () => set({ ready: true }),
  setDuration: (duration) => set({ duration }),
}));
