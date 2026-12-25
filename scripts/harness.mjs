import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { once } from "node:events";
import { existsSync } from "node:fs";

export async function launch(mode = "demo") {
  const python =
    process.platform === "win32"
      ? ".venv/Scripts/python.exe"
      : ".venv/bin/python";
  const child = spawn(
    existsSync(python) ? python : "python3",
    ["tests/serve_ui.py", mode],
    { stdio: ["pipe", "pipe", "inherit"] },
  );
  const cap = randomBytes(32).toString("base64url");
  child.stdin.write(cap + "\n");
  const [chunk] = await once(child.stdout, "data");
  const origin = String(chunk).trim();
  return {
    url: origin + "/#" + cap,
    origin,
    close: async () => {
      child.stdin.end();
      await once(child, "exit");
    },
  };
}
