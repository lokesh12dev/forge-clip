import { cp, mkdir, readFile, writeFile } from "node:fs/promises";

const source = new URL("../docs/", import.meta.url);
const output = new URL("../vercel-dist/", import.meta.url);
const configured = process.env.FORGECLIP_STUDIO_ORIGIN?.trim();
let studioLink = "";
if (configured) {
  const origin = new URL(configured);
  const domain = /^[a-z0-9.-]+\.[a-z][a-z0-9-]*$/i.test(origin.hostname);
  if (origin.protocol !== "https:" || origin.username || origin.password ||
      origin.pathname !== "/" || origin.search || origin.hash ||
      !domain || /\.(localhost|local)$/i.test(origin.hostname)) {
    throw new Error("FORGECLIP_STUDIO_ORIGIN must be an HTTPS origin such as https://studio.example.com");
  }
  studioLink = '<a class="button primary" href="' + new URL("/app", origin).href + '">Open Studio</a>';
}

const html = await readFile(new URL("index.html", source), "utf8");
const marker = "<!-- hosted-studio-link -->";
if (!html.includes(marker)) throw new Error("The public site is missing its Studio link placeholder");
await mkdir(output, { recursive: true });
await cp(new URL("img/", source), new URL("img/", output), { recursive: true });
await writeFile(new URL("index.html", output), html.replace(marker, studioLink));
