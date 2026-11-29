import { setTimeout as pause } from "node:timers/promises";
import { Sandbox } from "@vercel/sandbox";

const destinations = { signup: "/signup", login: "/login" };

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

  try {
    const sandbox = await Sandbox.get({ name: "forge-clip-studio", resume: true });
    const origin = new URL(sandbox.domain(8765));
    if (origin.protocol !== "https:" || !/^sb-[a-z0-9]+\.vercel\.run$/.test(origin.hostname)) {
      throw new Error("Sandbox returned an unexpected Studio URL");
    }
    const screen = request.query?.screen;
    const destination = new URL(Object.hasOwn(destinations, screen) ? destinations[screen] : "/app/videos", origin);
    if (!await ready(origin)) {
      await sandbox.runCommand({
        cmd: "bash",
        args: ["-c", 'exec bash "$HOME/forgeclip-app/deploy/run-vercel-studio.sh" "$1"', "--", origin.origin],
        detached: true
      });
      for (let attempt = 0; attempt < 18; attempt++) {
        await pause(1000);
        if (await ready(origin)) return response.redirect(303, destination.href);
      }
      response.setHeader("Retry-After", "5");
      return response.status(503).send("Forge Clip is starting. Refresh in a few seconds.");
    }
    return response.redirect(303, destination.href);
  } catch (error) {
    console.error("Forge Clip Sandbox startup failed:", error?.name, error?.status);
    if (error?.status === 402 || error?.status === 429) {
      response.setHeader("Retry-After", "60");
      return response.status(503).send("Forge Clip is temporarily at capacity. Try again later.");
    }
    response.setHeader("Retry-After", "15");
    return response.status(503).send("Vercel could not start Forge Clip. Try again in a moment.");
  }
}
