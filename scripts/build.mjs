import { build } from "esbuild";
import { mkdir, readFile, writeFile, copyFile } from "node:fs/promises";
const out = "tidetape/public/bundle";
await mkdir(out, { recursive: true });
const fonts = {
  "reader.woff2": "newsreader/files/newsreader-latin-standard-normal.woff2",
  "italic.woff2": "newsreader/files/newsreader-latin-standard-italic.woff2",
  "sans.woff2": "hanken-grotesk/files/hanken-grotesk-latin-wght-normal.woff2",
};
for (const [name, path] of Object.entries(fonts)) {
  await copyFile("node_modules/@fontsource-variable/" + path, out + "/" + name);
}
let license = "";
for (const n of [
  "react",
  "react-dom",
  "scheduler",
  "dompurify",
  "marked",
  "lucide-react",
  "fflate",
  "@fontsource-variable/newsreader",
  "@fontsource-variable/hanken-grotesk",
]) {
  license +=
    n +
    "\n" +
    (await readFile("node_modules/" + n + "/LICENSE", "utf-8")) +
    "\n\n";
}
await writeFile(out + "/NOTICES.txt", license);
await build({
  entryPoints: ["web/app.tsx", "web/app.css"],
  bundle: true,
  outdir: out,
  charset: "utf8",
  minify: true,
  target: ["es2022", "safari16.4"],
  external: ["*.woff2", "*.webp"],
  legalComments: "inline",
  define: { "process.env.NODE_ENV": '"production"' },
});

// The standalone book gets local styles, self-contained fonts and their notices.
let paper = (await readFile(out + "/app.css", "utf8")).replace(
  /url\([^)]*\.webp\)/g,
  "none",
);
for (const file of Object.keys(fonts)) {
  const data = (await readFile(out + "/" + file)).toString("base64");
  paper = paper.replace(
    new RegExp(
      'url\\(["\\x27]?(?:\\./)?' + file.replace(".", "\\.") + '["\\x27]?\\)',
      "g",
    ),
    "url(data:font/woff2;base64," + data + ")",
  );
}
if (/url\((?!data:)/.test(paper))
  throw Error("External asset in offline layout");
const notices = license
  .replaceAll("*/", "* /")
  .replace(/<\/style/gi, "< /style");
await writeFile(
  out + "/paper.css",
  paper +
    "\n" +
    (await readFile("web/paper.css", "utf8")) +
    "\n/*\n" +
    notices +
    "\n*/",
);
await build({
  entryPoints: ["scripts/player.mjs"],
  bundle: true,
  outfile: out + "/player.js",
  charset: "utf8",
  minify: true,
  target: ["es2022", "safari16.4"],
});
