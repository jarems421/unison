import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { defineConfig, Plugin } from "vite";
import react from "@vitejs/plugin-react";

/** Writes sw.js with the exact files of this build, so an open trip still opens with no signal. */
const offline = (): Plugin => ({
  name: "offline", apply: "build", enforce: "post",
  generateBundle(_options, bundle) {
    // The example trips and the alphabets nobody needs offline stay out.
    const files = Object.keys(bundle).filter(f => /\.(js|css|html)$/.test(f) && !f.includes("UnisonApp") || /inter-latin-wght/.test(f)).sort();
    const hash = createHash("sha256");
    for (const f of files) { const b = bundle[f]; hash.update(f).update(b.type === "chunk" ? b.code : b.source); }
    const list = files.map(f => (f === "index.html" ? "/" : "/" + f)).concat("/unison.svg");
    const source = readFileSync(new URL("src/sw.js", import.meta.url), "utf8")
      .replace('"BUILD"', JSON.stringify("unison-" + hash.digest("hex").slice(0, 12))).replace('["FILES"]', JSON.stringify(list));
    this.emitFile({ type: "asset", fileName: "sw.js", source });
  },
});

export default defineConfig({
  plugins: [react(), offline()],
  server: {
    host: true,
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8000" }
  }
});
