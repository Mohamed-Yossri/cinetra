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
