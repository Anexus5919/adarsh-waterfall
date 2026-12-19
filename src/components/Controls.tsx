import { useUi } from "../lib/timeline";

/** Minimal controls: replay, pause/resume, sound, cinematic camera. */
export function Controls() {
  const { ready, playing, sound, cinematic, togglePlay, replay, toggleSound, toggleCinematic } = useUi();
  return (
    <nav className={`controls ${ready ? "is-ready" : ""}`} aria-label="Animation controls">
      <button type="button" onClick={replay}>Replay</button>
      <button type="button" onClick={togglePlay} aria-pressed={!playing}>{playing ? "Pause" : "Resume"}</button>
      <button type="button" onClick={toggleSound} aria-pressed={sound}>{sound ? "Sound on" : "Sound off"}</button>
      <button type="button" onClick={toggleCinematic} aria-pressed={cinematic}>Cinematic</button>
    </nav>
  );
}
