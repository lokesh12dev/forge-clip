"""Local clipping needs no key. Features that use a connected AI still check their key before starting."""
import os, sys, tempfile
os.environ["PEAKCUT_DATA"] = tempfile.mkdtemp(prefix="pc-needkey-")
os.environ.update(DATABASE_URL="", PEAKCUT_ACCOUNTS="0", PEAKCUT_PUBLIC_URL="http://127.0.0.1:8765", PEAKCUT_AI_KEY="",
                  PEAKCUT_AI_KEY_FILE="", PEAKCUT_AI_MODELS="", PEAKCUT_AI_PROVIDER="", PEAKCUT_UPDATE_CHECK="0")
sys.path.insert(0, ".")
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

from studio import ai, brain, config, db as database, media, server

database.init()

fails = []


def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


c = TestClient(server.app, base_url="http://127.0.0.1:8765")
H = {"Origin": "http://127.0.0.1:8765"}

yt = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
r = c.post("/api/jobs", json={"url": yt, "options": {"clip_picker": "ai"}}, headers=H)
check("a connected AI job needs a key", (r.status_code, "AI key" in r.json().get("detail", "")), (409, True))
r = c.post("/api/upload/start", json={"name": "a.mp4", "size": 1000}, headers=H)
check("an AI upload is refused before the file is sent", r.status_code, 409)
check("no video was made", c.get("/api/jobs", headers=H).json(), [])
r = c.post("/api/jobs", json={"url": "https://youtu.be/dQw4w9WgXcQ?t=4"}, headers=H)
check("YouTube share links start locally without a key", (r.status_code, r.json().get("options", {}).get("clip_picker"),
                                                       r.json().get("source", {}).get("url")), (200, "local", yt))
r = c.post("/api/jobs", json={"url": "https://www.youtube.com/playlist?list=test"}, headers=H)
check("a playlist explains that a video is needed", r.status_code, 400)
check("Shorts, replays and embeds resolve to the same video",
      [media.youtube_video_id("https://www.youtube.com/" + p + "/dQw4w9WgXcQ") for p in ("shorts", "live", "embed")],
      ["dQw4w9WgXcQ"] * 3)
for url in ("https://www.twitch.tv/videos/123456789", "https://kick.com/example/videos/12345678-1234-1234-1234-123456789012"):
    r = c.post("/api/jobs", json={"url": url, "options": {"clip_picker": "local"}}, headers=H)
    check("replays can use local clipping without a key", (r.status_code, r.json().get("options", {}).get("clip_picker")), (200, "local"))
r = c.post("/api/upload/start", json={"name": "a.mp4", "size": 1000, "options": {"clip_picker": "local"}}, headers=H)
check("a local upload is accepted without an AI key", r.status_code, 200)

# ---- a key that stopped working is tried once more before anything starts
with patch.object(config, "ai_ready", return_value=True):
    ai.problem.update(text="Gemini refused the key.", at=1e12)
    with patch.object(ai, "test", side_effect=ai.AIError("HTTP 401 bad key")):
        try:
            brain.require_ai(); said = ""
        except ValueError as e:
            said = str(e)
    check("a failing key says so and starts nothing", "isn't working" in said, True)
    with patch.object(ai, "test", side_effect=lambda: ai.clear_problem()):
        brain.require_ai()
    check("once it answers again, work starts", ai.problem["text"], "")

# ---- the connected AI path does not silently replace the requested picker
words = [{"w": f"word{i}.", "s": float(i), "e": i + 0.5} for i in range(60)]
loud = np.linspace(-40.0, -5.0, 61)
with patch.object(brain, "ask_ai", side_effect=RuntimeError("The AI did not answer")):
    try:
        brain.find_clips(words, loud, 60.0); got = "clips"
    except brain.NoAI:
        got = "refused"
check("an AI that never answers gives an error, not loud moments", got, "refused")
with patch.object(brain, "ask_ai", return_value=([], "m", 1)):
    clips, info = brain.find_clips(words, loud, 60.0, force=True)
check("clip anyway with nothing from the AI gives nothing", clips, [])
with patch.object(brain, "ask_ai", side_effect=AssertionError("Local highlights cannot call a service")):
    local = brain.local_clips(words, loud, 60.0, "Example", 2, 15, 25)
    quiet = brain.local_clips([], np.zeros(7), 7, "Quiet example", 6, 15, 60)
check("local speech clips meet the length limit and are separated",
      len(local) == 2 and local[0]["end"] <= local[1]["start"]
      and all(15 <= item["end"] - item["start"] <= 25 for item in local))
check("a short video without speech still gives one clip", [(x["start"], x["end"]) for x in quiet], [(0, 7)])


# ---- only models the key can use are listed (Google also lists retired ones)
class R:
    def __init__(s, code, data=None):
        s.status_code, s._d, s.text = code, data or {}, ""

    def json(s):
        return s._d


listing = {"models": [{"name": "models/" + m, "supportedGenerationMethods": ["generateContent"]}
                      for m in ("gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.1-pro-preview")]}
answers = {"gemini-3.5-flash-lite": 200, "gemini-2.5-flash": 404, "gemini-3.8-flash": 503, "gemini-3.1-pro-preview": 429}
with patch.object(ai.httpx, "get", return_value=R(200, listing)), \
        patch.object(ai.httpx, "post", side_effect=lambda url, **k: R(answers[url.split("/")[-1].split(":")[0]])):
    found = ai.list_models("gemini", "", "k" * 30)
check("retired and paid-only models are left out, busy ones stay", found, ["gemini-3.5-flash-lite", "gemini-3.8-flash"])

# ---- a busy model (HTTP 503) is said in plain words and is not a broken key
busy = ai.AIError('HTTP 503 { "error": { "status": "UNAVAILABLE" } }')
check("a busy model is explained without the raw answer", ("very busy" in ai.explain(busy), "{" in ai.explain(busy)), (True, False))
with patch.object(ai, "ready", return_value=True), patch.object(ai, "models", return_value=["m1"]), \
        patch.object(ai, "call", side_effect=busy), patch("time.sleep"):
    got = ai.test()
check("Save and test treats it as busy, not failed", (got["ok"], got["busy"], ai.problem["text"]), (True, True, ""))

# ---- the saved key can be removed, and then nothing starts
c.put("/api/ai", json={"provider": "gemini", "models": "gemini-3.5-flash-lite", "key": "k" * 30}, headers=H)
check("a key was saved", c.get("/api/ai", headers=H).json()["has_key"], True)
r = c.delete("/api/ai/key", headers=H)
check("Remove forgets it and keeps the service", (r.status_code, r.json()["has_key"], r.json()["provider"]), (200, False, "gemini"))
check("without it no video starts", c.post("/api/upload/start", json={"name": "a.mp4", "size": 1000}, headers=H).status_code, 409)

print("ALL PASSED" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
