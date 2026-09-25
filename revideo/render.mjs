import fs from "node:fs";
import { renderVideo } from "@revideo/renderer";
const spec = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const output = process.argv[3];
const result = await renderVideo({
  projectFile: "./src/project.ts",
  variables: { spec },
  settings: {
    outFile: "raw.mp4",
    outDir: output,
    workers: 1,
    logProgress: true,
    projectSettings: {
      // The 0.11 WASM encoder reads the project's default FPS instead of this
      // runtime FPS. FFmpeg honors the approved clock, preventing short exports
      // from becoming a long freeze when the compositor normalizes their length.
      exporter: { name: "@revideo/core/ffmpeg", options: { format: "mp4" } },
      size: { x: spec.style.width, y: spec.style.height },
      fps: spec.style.fps,
      background: spec.style.background,
      range: [0, spec.scene.duration],
    },
    ffmpeg: { ffmpegPath: "/usr/bin/ffmpeg" },
    puppeteer: { args: ["--no-sandbox", "--disable-dev-shm-usage"] },
    viteConfig: {
      server: { host: "127.0.0.1" },
      optimizeDeps: {
        include: [
          "@revideo/core",
          "@revideo/2d",
          "@revideo/2d/lib/jsx-dev-runtime",
          "@revideo/renderer/lib/client/render",
        ],
      },
      resolve: { dedupe: ["@revideo/core"] },
    },
  },
});
console.log(result);
