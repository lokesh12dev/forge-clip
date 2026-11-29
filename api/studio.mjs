import { createHash, timingSafeEqual } from "node:crypto";
import { setTimeout as pause } from "node:timers/promises";
import { Sandbox } from "@vercel/sandbox";

const hash = (value) => createHash("sha256").update(value).digest();

function allowed(header, access) {
  if (typeof header !== "string" || !header.startsWith("Basic ")) return false;
  const received = Buffer.from(header.slice(6), "base64");
  return timingSafeEqual(hash(received), hash("studio:" + access));
}

async function ready(origin) {
  try {
    const response = await fetch(new URL("/healthz", origin), {
      cache: "no-store", redirect: "error", signal: AbortSignal.timeout(3000)
    });
    return response.ok && (await response.json()).ok === true;
  } catch {
    return false;
  }
}

export default async function handler(request, response) {
  response.setHeader("Cache-Control", "private, no-store");
  response.setHeader("X-Robots-Tag", "noindex, nofollow");
  if (request.method !== "GET" && request.method !== "HEAD") {
    response.setHeader("Allow", "GET, HEAD");
    return response.status(405).send("Open Studio in a browser.");
  }

  const access = process.env.FORGECLIP_STUDIO_ACCESS;
  if (!access) return response.status(503).send("The hosted studio launcher is awaiting configuration.");
  if (!allowed(request.headers.authorization, access)) {
    response.setHeader("WWW-Authenticate", 'Basic realm="Forge Clip Studio", charset="UTF-8"');
    return response.status(401).send("Use your Forge Clip Studio access code.");
  }

  try {
    const sandbox = await Sandbox.get({ name: "forge-clip-studio", resume: true });
    const origin = new URL(sandbox.domain(8765));
    if (origin.protocol !== "https:" || !/^sb-[a-z0-9]+\.vercel\.run$/.test(origin.hostname)) {
      throw new Error("Sandbox returned an unexpected Studio URL");
    }
    if (!await ready(origin)) {
      await sandbox.runCommand({
        cmd: "bash",
        args: ["-c", 'exec bash "$HOME/forgeclip-app/deploy/run-vercel-studio.sh" "$1"', "--", origin.origin],
        detached: true
      });
      for (let attempt = 0; attempt < 18; attempt++) {
        await pause(1000);
        if (await ready(origin)) return response.redirect(303, new URL("/app/videos", origin).href);
      }
      response.setHeader("Retry-After", "5");
      return response.status(503).send("Forge Clip is starting. Refresh in a few seconds.");
    }
    return response.redirect(303, new URL("/app/videos", origin).href);
  } catch (error) {
    console.error("Forge Clip Sandbox startup failed:", error?.name, error?.status);
    response.setHeader("Retry-After", "15");
    return response.status(503).send("Vercel could not start Forge Clip. Try again in a moment.");
  }
}
