"""Reusable moving source B-roll for explicitly approved Short narration."""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import render
from PIL import ImageFont


@dataclass(frozen=True)
class Shot:
    source_start_s: float
    voice_end_s: float
    crop: str


@dataclass(frozen=True)
class NarratedIntroSpec:
    voice_path: Path
    text: str
    shots: tuple[Shot, ...]
    caption_cues: tuple[tuple[float, float, str], ...]
    narrator_label: str = "NARRATOR"

    def validate(self, voice_duration: float) -> None:
        if not self.voice_path.is_file():
            raise FileNotFoundError(f"approved narration missing: {self.voice_path}")
        if not self.shots or not self.caption_cues:
            raise ValueError("approved narration requires moving shots and timed caption cues")
        ends = [s.voice_end_s for s in self.shots]
        if any(end <= 0 for end in ends) or any(b <= a for a, b in zip(ends, ends[1:])) or abs(ends[-1] - voice_duration) > 0.12:
            raise ValueError("shot timing must end on the measured narration duration")
        if abs(self.caption_cues[-1][1] - voice_duration) > 0.2:
            raise ValueError("narrator captions must cover the measured narration duration")
        for shot in self.shots:
            parts = [int(v) for v in shot.crop.split(":" )]
            if len(parts) != 4 or min(parts) < 0:
                raise ValueError(f"invalid source crop: {shot.crop}")
            if shot.source_start_s < 0:
                raise ValueError("source shot time cannot be negative")
        previous = -1.0
        spoken = []
        for start, end, text in self.caption_cues:
            if start < 0 or end <= start or start < previous or end > voice_duration + 0.12:
                raise ValueError("narrator caption cues overlap or leave the voice range")
            previous = end; spoken.append(text)
        norm = lambda s: re.sub(r"[^a-z0-9']+", " ", s.replace(r"\N", " ").lower()).strip()
        if norm(" ".join(spoken)) != norm(self.text):
            raise ValueError("narrator caption text does not match the approved spoken text")


def _ass(spec: NarratedIntroSpec, path: Path) -> None:
    def ts(t: float) -> str:
        cs = round(t * 100); return f"0:{cs // 6000:02d}:{(cs // 100) % 60:02d}.{cs % 100:02d}"
    head = """[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\nStyle: Narrator,Archivo,68,&H00FFFFFF,&H00FFFFFF,&H00101010,&H70000000,1,0,0,0,100,100,0,0,1,4,1,2,90,90,330,1\nStyle: Label,Archivo,28,&H003FD2FF,&H003FD2FF,&H00101010,&H70000000,1,0,0,0,100,100,1,0,1,3,0,2,90,90,430,1\n\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"""
    font_path = Path(__file__).resolve().parents[2] / "assets/fonts/Archivo-Var.ttf"
    font = ImageFont.truetype(str(font_path), 68)
    def wrap(text: str) -> str:
        if r"\N" in text:
            lines = text.split(r"\N")
            if len(lines) != 2 or max(font.getlength(line) for line in lines) > 850:
                raise ValueError("explicit narrator caption split exceeds two phone-safe lines")
            return text
        words = text.split(); best = text; best_balance = float("inf")
        for k in range(1, len(words)):
            a, b = " ".join(words[:k]), " ".join(words[k:])
            widths = [font.getlength(a), font.getlength(b)]
            balance = abs(widths[0] - widths[1])
            if max(widths) <= 850 and balance < best_balance:
                best = a + r"\N" + b
                best_balance = balance
        if r"\N" not in best and font.getlength(best) > 850:
            raise ValueError("narrator caption cannot fit within x=90..940 in two lines")
        return best
    rows = []
    for start, end, text in spec.caption_cues:
        rows.append(f"Dialogue: 0,{ts(start)},{ts(end)},Label,,0,0,0,,{{\\pos(540,1390)}}{spec.narrator_label}")
        rows.append(f"Dialogue: 0,{ts(start)},{ts(end)},Narrator,,0,0,0,,{{\\pos(540,1530)}}{wrap(text)}")
    path.write_text(head + "\n".join(rows) + "\n", encoding="utf-8")


def render_moving_broll(source: Path, source_offset_s: float, spec: NarratedIntroSpec,
                        output: Path, encode_cfg: dict, evidence_path: Path | None = None) -> dict:
    """Render normal-speed source shots; missing approved timing fails closed."""
    duration = render.probe_duration(spec.voice_path)
    spec.validate(duration)
    ass = output.with_suffix(".narrator.ass")
    _ass(spec, ass)
    inputs: list[str] = []
    filters: list[str] = []
    prior = 0.0
    if not source.is_file():
        raise FileNotFoundError(f"source video missing: {source}")
    source_duration = render.probe_duration(source)
    for i, shot in enumerate(spec.shots):
        d = shot.voice_end_s - prior
        local_start = shot.source_start_s - source_offset_s
        if local_start < 0 or local_start + d > source_duration + 0.05:
            raise ValueError("approved narration shot lies outside the local source")
        inputs += ["-ss", f"{shot.source_start_s-source_offset_s:.3f}", "-t", f"{d:.3f}", "-i", str(source)]
        bg = (f"[{i}:v]crop={shot.crop},setpts=PTS-STARTPTS,split=2[b{i}][p{i}];[b{i}]scale=1080:1920:force_original_aspect_ratio=increase,"
              f"crop=1080:1920,gblur=sigma=28,eq=brightness=-0.22[bg{i}];"
              f"[p{i}]scale=1080:1198:flags=lanczos[panel{i}];"
              f"[bg{i}][panel{i}]overlay=0:100,setsar=1,fps=30[v{i}]")
        filters.append(bg); prior = shot.voice_end_s
    inputs += ["-i", str(spec.voice_path)]
    filters.append("".join(f"[v{i}]" for i in range(len(spec.shots))) + f"concat=n={len(spec.shots)}:v=1:a=0[cat]")
    escaped = str(ass).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    fonts = str(Path(__file__).resolve().parents[2] / "assets/fonts").replace("\\", "/").replace(":", "\\:")
    filters.append(f"[cat]subtitles='{escaped}':fontsdir='{fonts}'[sub]")
    wm_inputs, wm_filter = render._watermark_chain(encode_cfg, 1080, 1920, "sub", "v", 0.11,
                                                    wm_index=len(spec.shots) + 1, y=135)
    inputs += wm_inputs
    filters.append(wm_filter)
    cmd = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters),
           "-map", "[v]", "-map", f"{len(spec.shots)}:a", *render.encode_args(encode_cfg),
           "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-shortest", str(output)]
    subprocess.run(cmd, check=True)
    record = {"output": str(output.resolve()), "duration_s": render.probe_duration(output), "text": spec.text,
              "shots": [s.__dict__ for s in spec.shots], "caption_cues": list(spec.caption_cues),
              "moving_source": True, "court_dialogue_captions": False}
    if evidence_path:
        evidence_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record
