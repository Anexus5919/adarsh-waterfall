import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import path from "node:path";

/** Reload open pages when Blender re-exports a model, so a rebuild is never hidden behind a stale tab. */
function reloadOnModelChange(): Plugin {
  const dir = path.resolve(fileURLToPath(new URL("./public/models", import.meta.url)));
  return {
    name: "reload-on-model-change",
    configureServer(server) {
      server.watcher.add(dir);
      let timer: ReturnType<typeof setTimeout> | undefined;
      const onFile = (file: string) => {
        if (!path.resolve(file).startsWith(dir)) return;
        clearTimeout(timer);       // a Blender stage writes several files: reload once, after the last
        timer = setTimeout(() => server.ws.send({ type: "full-reload", path: "*" }), 1500);
      };
      server.watcher.on("change", onFile);
      server.watcher.on("add", onFile);
    },
  };
}

export default defineConfig({
  plugins: [react(), reloadOnModelChange()],
  server: { port: 5173, strictPort: true },
  build: {
    chunkSizeWarningLimit: 1600,
    rollupOptions: {
      output: { manualChunks: { three: ["three"], r3f: ["@react-three/fiber", "@react-three/drei"] } },
    },
  },
});
