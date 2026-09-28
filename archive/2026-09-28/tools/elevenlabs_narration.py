"""Direct ElevenLabs narration with character timings; no browser or worker.

Set ELEVENLABS_API_KEY in the existing ignored config/.env or environment.
Default lists Liam voices without generating. After checking the returned ID:
  uv run python tools/elevenlabs_narration.py --voice-id ID --generate
This generates only the configured Moore wrapper text and never changes its cut.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from boydclips.config import load_config


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice-id")
    parser.add_argument("--generate", action="store_true")
    args = parser.parse_args()
    cfg = load_config()
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        print("BLOCKED: set ELEVENLABS_API_KEY in config/.env. No API request or generation made.")
        return 2

    def api(path, payload=None):
        req = urllib.request.Request("https://api.elevenlabs.io" + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"xi-api-key": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            # Never retry a generation automatically: it may consume credits.
            raise RuntimeError(f"ElevenLabs HTTP {exc.code}: " + exc.read().decode()[:500]) from None

    if not args.generate:
        voices = api("/v2/voices?search=Liam&page_size=100").get("voices", [])
        print(json.dumps([{k: v.get(k) for k in ("voice_id", "name", "category", "description")}
                          for v in voices], indent=2))
        return 0 if voices else 1
    if not args.voice_id:
        parser.error("--generate requires a verified --voice-id from the voice list")
    spec = json.loads((ROOT / "assets/narration/elevenlabs_voice.json").read_text())
    if spec.get("voice_id") and args.voice_id != spec["voice_id"]:
        raise ValueError("Voice ID differs from Nathan's saved ElevenLabs selection")
    voice_id = urllib.parse.quote(args.voice_id, safe="")
    voice = api(f"/v1/voices/{voice_id}")
    if voice.get("name", "").split(" - ")[0].strip().casefold() != "liam":
        raise ValueError("The supplied voice ID does not identify Liam")
    narration = cfg.require("output.short.wrapper.narration")
    if narration["case_key"] != "Y3UGSc7Cx3Q:7723":
        raise ValueError("This bounded command is for Moore only")
    output = ROOT / "assets/narration/moore_elevenlabs_2026-09-21"
    if (output / "voice.mp3").exists():
        raise FileExistsError("Existing Moore ElevenLabs take preserved; no repeat generation")
    result = api(f"/v1/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128",
                 {"text": narration["text"], "model_id": spec["model_id"],
                  "voice_settings": spec["voice_settings"]})
    audio = base64.b64decode(result["audio_base64"], validate=True)
    if not audio:
        raise ValueError("ElevenLabs returned no audio")
    output.mkdir(parents=True, exist_ok=True)
    (output / "voice.mp3").write_bytes(audio)
    result.pop("audio_base64")
    (output / "alignment.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    receipt = {"provider": "elevenlabs", "voice_id": args.voice_id, "voice": voice,
               "model_id": spec["model_id"], "voice_settings": spec["voice_settings"],
               "case_key": narration["case_key"], "text": narration["text"],
               "audio_bytes": len(audio)}
    (output / "generation.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(f"Generated once: {output / 'voice.mp3'}; alignment saved for mention cues.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
