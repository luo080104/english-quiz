import { createHash } from "node:crypto";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

// Include the actual Vite output names and the bank's image files in the same release.
const files = readdirSync("dist", { recursive: true })
  .map(path => path.replaceAll("\\", "/"))
  .filter(path => /\.(html|js|css|woff2|json|webmanifest|png|jpeg)$/i.test(path) && path !== "sw.js")
  .sort();
const hash = createHash("sha256");
for (const path of files) hash.update(path).update(readFileSync(join("dist", path)));
const template = readFileSync("public/sw.js", "utf8");
writeFileSync("dist/sw.js", template
  .replace('"BUILD_HASH"', JSON.stringify(hash.digest("hex").slice(0, 16)))
  .replace("/* BUILD_FILES */ []", JSON.stringify(files)));
