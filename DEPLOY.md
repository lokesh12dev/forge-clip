# Putting Forge Clip on a server

Forge Clip runs as three containers on one Linux server: the app, PostgreSQL, and Caddy (which handles HTTPS).

## Vercel and the clipping studio

The Vercel project opens Forge Clip at `/app`, offers free account creation at `/signup`, and serves the public
overview at `/about`. The web app and FFmpeg run together inside a persistent Vercel Sandbox named
`forge-clip-studio`. Forge Clip accounts keep each person's videos and clips private. Uploads, playback and
downloads go directly to the sandbox. The hosted studio has no paid tiers, and local video clipping needs no AI key.
Optional AI and social integrations use the relevant provider's credentials and limits.

For a new Sandbox, expose port 8765 and clone this repo into `$HOME/forgeclip-app`. Create the app's `.venv`
with Python 3.11, install `requirements.txt`, and install FFmpeg with libass and the Noto fonts. Place Deno
on `PATH` or under `$HOME/forgeclip-tools/node_modules/.bin`. Then start the server with
`bash deploy/run-vercel-studio.sh https://YOUR-SANDBOX.vercel.run`. The Vercel launcher uses that same script on resume.
Studio data lives in `$HOME/forgeclip-data`. Back it up separately before replacing the sandbox.

Hobby sessions run for up to 45 minutes. Open `/app` again when a session stops. Video jobs can resume from their
saved state. Live recordings stop at the end of a session. Use the Docker setup below for continuous recording.

## What you need

- A Linux server with Docker. Clipping is CPU work: plan on **8+ CPU cores, 16 GB RAM and 200+ GB of disk** if
  several people will use it. Transcription runs at roughly 10x real time per video on 4 cores.
- A domain name pointing at the server (an `A` record).
- Optional: an AI service for live recording or translated captions, and a Google "Web application" OAuth client.
  Use SMTP if the studio accepts public sign-ups.

## Steps

1. Copy this folder to the server (or `git clone` it there).
2. `cp .env.example .env` and fill in `PEAKCUT_DOMAIN`, `POSTGRES_PASSWORD`, and
   `COMPOSE_PROFILES=own-https` if the server is Forge Clip's alone. Put key files, if you use files, in `./secrets/`.
   Generate a URL-safe database password with `openssl rand -hex 24`.
3. `docker compose up -d --build`
   The first start downloads the speech model (about 480 MB) and creates the database tables.
4. Open `https://your-domain` and sign up. With Docker, accounts are on (`PEAKCUT_ACCOUNTS=1`), so everyone signs in.
   Every new account is a normal user.
5. Make yourself an admin, on the server: `docker compose exec app python -m studio.admin grant you@example.com`
   The admin dashboard is then at `https://your-domain/admin`. It answers "not found" for everyone who is not an
   admin, and no page or web request can make someone an admin: only that command can.
6. Paste a public YouTube link or upload a sample video and verify playback and download in **All videos**. For
   live recording or caption translation, sign in as the admin and add an AI service in **Settings, AI**.

## Connecting YouTube, Instagram and TikTok

People connect their accounts with one click in **Settings, Connected apps**: they press Connect, sign in on the
platform's own page, and come back. For that, the server needs one app registered with each platform. An admin can
do it right there: press **Set up** on a platform, follow the steps shown, and paste the app's id and secret (or put
them in `.env`, see `.env.example`). The redirect address to register is shown in the panel, with a Copy button.

- **YouTube** (Google Cloud): an OAuth client of type Web application, with YouTube Data API v3 turned on. Until
  Google verifies the app, people see a warning screen and uploads stay private.
- **Instagram** (Meta for Developers): a Business app with Instagram (API setup with Instagram login). Works with
  Creator and Business accounts. Until Meta reviews the app, only accounts added as testers can connect. Instagram
  fetches each clip from a one-hour signed link on your site, so the site needs a public https address.
- **TikTok** (TikTok for Developers): an app with Login Kit and the Content Posting API (Direct Post), scopes
  `user.info.basic` and `video.publish`. Until TikTok audits the app, clips are posted as private (Forge Clip does
  this by itself and says so on the account).

Instagram and TikTok only accept https redirect addresses.

## Google setup (sign-in and YouTube)

In Google Cloud, create an OAuth client of type **Web application** with these redirect URIs:

- `https://your-domain/auth/google/callback`
- `https://your-domain/oauth/youtube/callback`

Enable **YouTube Data API v3** in the same project. Posting publicly to YouTube needs Google's API audit;
until then uploads from the API stay private.

## Email

Set the `PEAKCUT_SMTP_*` lines and `PEAKCUT_MAIL_FROM` to send password-reset and confirmation emails through any
SMTP service. On a public site also set `PEAKCUT_VERIFY_EMAIL=1`, so people confirm their address before clipping.
Without SMTP on an HTTPS site, no reset emails can be sent.

## Good to know

- **Data**: everything lives in two Docker volumes, `pgdata` (accounts, AI usage) and `data` (videos, clips).
  Back both up. `docker compose exec db pg_dump -U peakcut peakcut > backup.sql` dumps the database.
- **Capacity**: `PEAKCUT_JOB_WORKERS` is how many videos are processed at once; `PEAKCUT_MAX_LIVE` is how many live
  streams are recorded at once. Raise them only as far as the CPU allows.
- **One server only**: jobs and live recordings run inside the app process. Do not start a second copy of the app
  against the same data.
- **YouTube downloads from data centres** are sometimes refused by YouTube ("confirm you're not a bot"). If links
  fail on the server but work at home, the server's address is the cause. Forge Clip then pauses YouTube links for a
  few minutes and says so; uploads and Twitch or Kick links keep working.
- **Updates**: `git pull && docker compose up -d --build`. A restart pauses videos in progress (they pick up
  where they stopped) and live recordings (clips already found are finished from the saved stream).
- **Open sign-up**: anyone who can reach the site can make an account and use your AI key. On a public address,
  enable email verification with SMTP and set `PEAKCUT_MAX_JOBS_PER_USER`, `PEAKCUT_MAX_UPLOAD_MB`,
  `PEAKCUT_MAX_VIDEO_HOURS`, and `PEAKCUT_MAX_USER_GB` for the host's capacity. For a private studio, restrict access
  at the reverse proxy or through your VPN.

## A server that already runs other sites

Leave `COMPOSE_PROFILES=own-https` out of `.env`. Forge Clip then listens only on `127.0.0.1:8765` and the web
server that is already there forwards the domain to it: see `deploy/nginx-peakcut.conf`, or
`deploy/docker-compose.traefik.yml` for Traefik.

## Cloudflare CDN in front

With the record proxied (orange cloud):

- Set `PEAKCUT_CLIENT_IP_HEADER=CF-Connecting-IP` in `.env`, so rate limits see each visitor, not Cloudflare. The
  header is only believed for connections that really come from Cloudflare's address ranges.
- Images, videos and scripts under `/brand/` and `/assets/` are cached by Cloudflare automatically. Signed-in
  pages, clips and the API send `private` or `no-store` and are never cached by Cloudflare.
- Use SSL/TLS mode Full (strict) with a Cloudflare origin certificate in `secrets/` and
  `PEAKCUT_CADDYFILE=Caddyfile.origin`.
- Cloudflare's standard plans refuse requests over 100 MB. Forge Clip sends big uploads in pieces
  (`PEAKCUT_UPLOAD_PART_MB`, 40 by default), so large files still work.

## Speech to text on a graphics card

Optional. A second machine with an NVIDIA card can do most of the transcription much faster:
`deploy/gpu/docker-compose.yml` runs it, and `PEAKCUT_ASR_URL` plus `PEAKCUT_ASR_TOKEN` on the main server point
at it. Keep its port closed to the internet. If it is unreachable, the main server carries on with its own
processor.
