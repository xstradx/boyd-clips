"""Thumbnail plan for every long-form: which KIND of video this is, which recipe that kind needs, the real reference frames,
and the filled-in ChatGPT prompts (Nathan, Dec 8: thumbnails are made BY HAND in ChatGPT's newest image model from the real
court frames; the build never calls an image API and never uploads anything).

Writes, next to the video: THUMB_PLAN.md and thumb_refs/ (sharp peak frames, native tile + 1920x1080 close-crop upscale).
The decision guide this follows is /workspace/boyd-system/rebuild/thumbs/CHATGPT_THUMB_PROMPT.md (kept in the repo as
rebuild/prompts/CHATGPT_THUMB_PROMPT.md)."""
from __future__ import annotations
import re
from pathlib import Path
import lib

PRIORITY = ["contempt / arrest", "lawyer clash", "defendant meltdown / excuse", "judge clapback", "emotional / crying",
            "sentencing / outcome", "absurd / funny"]
KEYS = {
    "contempt / arrest": r"\b(arrest\w*|handcuff\w*|bailiff|deputy|contempt|remand\w*|custody|remov\w*|escort\w*|banned)\b",
    "lawyer clash": r"\b(attorney|lawyer|counsel|objection|argu\w+|snap\w*|overrul\w+)\b",
    "defendant meltdown / excuse": r"\b(excuse\w*|lie|lies|lying|liar|meltdown|screams?|yell\w*|snap\w*|talks? back|stalled|dodg\w+|denies|deny)\b",
    "judge clapback": r"\b(clapback|shuts? down|fires? back|lectur\w+|i don't see|don't see a|no excuse|not leaving|judge boyd (says|tells|made|makes))\b",
    "emotional / crying": r"\b(cry\w*|tears?|sob\w*|mother|mom|kid|child\w*|baby|family|beg\w*|plead\w*|heartbreak\w*)\b",
    "sentencing / outcome": r"\b(sentence\w*|years?|prison|jail|probation|months?|guilty|revok\w+|state jail)\b",
    "absurd / funny": r"\b(funny|absurd|weird|bizarre|ridiculous|just for fun|laugh\w*|costume|prank)\b",
}
RECIPE = {
    "judge clapback": dict(
        who="Judge Boyd large (35-45% of the width) mid-line, mouth open, eyes on the camera or the defendant; the other person smaller, reacting.",
        frame="the second the judge says the punch line (peak mouth / eyebrows), not the calm lead-in",
        words="the judge's own line, verbatim, 3-5 words, in quotation marks",
        colors="white or yellow caps, thick black outline; yellow on the one key word",
        layout="judge on one side facing inward, the other person on the other side, words on the empty third",
        vs_title="the title gives the case and the outcome; the thumbnail gives the quote. Never both."),
    "defendant meltdown / excuse": dict(
        who="the defendant alone, one face 45-55% of the frame, the exact face of the excuse; judge small, blurred or absent.",
        frame="the frame mid-excuse, eyes up, mouth open",
        words="the excuse verbatim or the twist, 3-4 words",
        colors="yellow on navy/black; red on the one key word",
        layout="one dominant face on one half, words on the other half",
        vs_title="the title says who and what; the thumbnail is the line they said."),
    "lawyer clash": dict(
        who="lawyer AND judge: the lawyer gesturing or arguing, the judge reacting; each 30-40% of the width.",
        frame="the peak of the argument: hand up, mouth open, the judge's raised eyebrow",
        words="role + verb, 2-4 words (\"LAWYER SNAPS AT JUDGE\"), or his quote",
        colors="yellow/white caps; a red label chip for the warning",
        layout="two faces facing each other, words under or between them",
        vs_title="the title names the case; the thumbnail names the move."),
    "emotional / crying": dict(
        who="the crying person alone and close, tears and eyes visible; the judge small or absent. Never exaggerate the expression.",
        frame="the most sincere frame, not the loudest",
        words="their line or a short question, 2-4 words",
        colors="warm white/yellow on navy; no neon",
        layout="the face fills one half, words on the other",
        vs_title="the title is the story; the thumbnail is the one line that breaks the heart."),
    "sentencing / outcome": dict(
        who="defendant and judge, both big (about 40% each), serious faces.",
        frame="the moment the sentence is said, or the second after",
        words="the number or the verbatim ruling, 2-4 words (\"3 YEARS\")",
        colors="a yellow number on black/navy; one colour for the number",
        layout="defendant left, judge right, the number in the lower third (not bottom-right)",
        vs_title="the title says why; the thumbnail carries only the number or the ruling."),
    "absurd / funny": dict(
        who="the odd thing in the real frame (object, outfit, pose) plus one reacting face.",
        frame="the frame where the oddness is plain; a wide shot is fine",
        words="0-3 words, or none; the funny line if there is one",
        colors="bright yellow or white",
        layout="a wide real frame; a circle or arrow only if the picture needs it",
        vs_title="the title explains; the thumbnail should not."),
    "contempt / arrest": dict(
        who="the bailiff/handcuff moment or the judge pointing; the person being removed visible.",
        frame="the moment of movement (hand on the arm, finger point)",
        words="action + role, 2-4 words (\"ARRESTED NEXT DAY\")",
        colors="yellow/white on black; a red label for the action",
        layout="a wide two-tile frame; words at the top or bottom, off faces",
        vs_title="the title gives who and why; the thumbnail the action."),
}


def _who_said(words, near, quote, win=40.0):
    """Majority talker label of the quote's words (diarization labels from the build), or None."""
    if not quote or near is None:
        return None
    try:
        ok, ratio, t = lib.quote_found(quote, words, float(near), win)
    except Exception:  # noqa: BLE001
        return None
    if not ok or t is None:
        return None
    ws = [w for w in words if t - 0.1 <= w["start"] <= t + max(1.5, 0.4 * len(lib.norm(quote))) and w.get("spk")]
    if not ws:
        return None
    from collections import Counter
    return Counter(w["spk"] for w in ws).most_common(1)[0][0]


def classify(P: dict, words: list[dict]) -> dict:
    tq = (P.get("long") or {}).get("thumb_quote") or {}
    text = " ".join([P.get("story", ""), (P.get("long") or {}).get("title", ""), (P.get("short") or {}).get("title", ""),
                     tq.get("text", ""), (P.get("hook") or {}).get("text", ""), (P.get("outcome_card") or {}).get("main", ""),
                     " ".join(P.get("keywords") or [])]).lower()
    score = {t: min(3, len(re.findall(k, text))) for t, k in KEYS.items()}   # presence, not repetition ("years" x9 is not 9x more)
    ev = {}
    who = _who_said(words, tq.get("near"), tq.get("quote") or tq.get("text"))
    if who == "judge":
        score["judge clapback"] += 4; ev["quote_said_by"] = "judge"   # the thumbnail is built on this quote: its speaker leads
    elif who and who.startswith("room"):
        roles = P.get("roles") or {}
        r = str(roles.get(f"P{int(who[4:]) + 1}", "")).upper()
        ev["quote_said_by"] = r or who
        score["lawyer clash" if ("LAWYER" in r or "ATTORNEY" in r) else "defendant meltdown / excuse"] += 4
    # sentencing is in almost every video's outcome: it is a supporting type unless it is all there is
    if any(score[t] for t in PRIORITY if t != "sentencing / outcome"):
        score["sentencing / outcome"] = max(0, score["sentencing / outcome"] - 2)
    order = sorted(PRIORITY, key=lambda t: (-score[t], PRIORITY.index(t)))
    typ = order[0] if score[order[0]] else "sentencing / outcome"
    also = next((t for t in order[1:] if score[t] > 0), None)
    return {"type": typ, "also": also, "scores": score, "evidence": ev}


def _sharp(img):
    import cv2
    return float(cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())


def export_refs(src: Path, t: float, roles: dict, out: Path) -> list[Path]:
    """Sharpest frame within +-1.2 s of t for the judge and for the person who carries the story; native tile crop and a
    1920x1080 close-crop upscale of each. Returns the paths in upload order (judge first)."""
    import cv2
    import compose
    out.mkdir(parents=True, exist_ok=True)
    shot = compose.scan_shot(src, max(0, t - 4), t + 4)
    lay = compose.plan_layout(shot, "short", None)
    srt = sorted(lay["room_people"], key=lambda p: p[0])
    fi = None
    for k in range(1, 6):
        if "DEFENDANT" in str((roles or {}).get(f"P{k}", "")).upper():
            fi = k - 1
    person = srt[fi] if fi is not None and fi < len(srt) else (max(srt, key=lambda p: (p[2] - p[0]) * (p[3] - p[1])) if srt else None)
    judge = lay["judge_box"][0] if lay["judge_box"] else None
    paths = []
    for name, box, tile in (("JUDGE", judge, lay["judge_tile"]), ("PERSON2", person, lay["room_tile"])):
        if box is None:
            continue
        best = None
        for k in range(-6, 7):
            img = lib.frame_at(src, t + 0.2 * k)
            if img is None:
                continue
            x0, y0, x1, y1 = [int(v) for v in box]
            s = _sharp(img[max(0, y0):y1, max(0, x0):x1])
            if best is None or s > best[0]:
                best = (s, t + 0.2 * k, img)
        if best is None:
            continue
        _, tt, img = best
        tx, ty, tw, th = tile
        cv2.imwrite(str(out / f"{len(paths) + 1}_{name}_native_t{tt:.1f}.png"), img[ty:ty + th, tx:tx + tw])
        fw = box[2] - box[0]
        cw = min(tw, 3.2 * fw)
        ch = cw * 9 / 16
        if ch > th:
            ch = th; cw = ch * 16 / 9
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2 + 0.15 * (box[3] - box[1])
        x = min(max(tx, cx - cw / 2), tx + tw - cw); y = min(max(ty, cy - ch / 2), ty + th - ch)
        crop = img[int(y):int(y + ch), int(x):int(x + cw)]
        up = cv2.resize(crop, (1920, 1080), interpolation=cv2.INTER_LANCZOS4)
        p = out / f"{len(paths) + 1}_{name}_closecrop_t{tt:.1f}_1920.png"
        cv2.imwrite(str(p), up)
        paths.append(p)
    return paths


def _opts(P):
    tq = (P.get("long") or {}).get("thumb_quote") or {}
    oc = (P.get("outcome_card") or {}).get("main") or ""
    hook = (P.get("hook") or {}).get("text") or ""
    out = []
    if tq.get("text"):
        out.append(("A", tq["text"].upper(), "the verbatim quote from the plan (lead option)"))
    if oc:
        ws = oc.upper().split()[:4]
        while len(ws) > 2 and ws[-1].lower() in {"in", "of", "to", "for", "the", "a", "and", "with", "on"}:
            ws = ws[:-1]
        out.append(("B", " ".join(ws), "the outcome, 2-4 words (use with a title that does not state the sentence)"))
    if hook and " ".join(hook.upper().replace(",", "").split()[:5]) not in [o[1] for o in out]:
        out.append(("C", " ".join(hook.upper().replace(",", "").split()[:5]), "the first line a viewer hears, 5 words max"))
    return out[:3]


def make(src: Path, words: list[dict], P: dict, out: Path, scene_label: str) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    c = classify(P, words)
    rec = RECIPE[c["type"]]
    tq = (P.get("long") or {}).get("thumb_quote") or {}
    t = float(tq.get("near") or P["hook"].get("near") or 0)
    try:
        refs = export_refs(src, t + 0.5, P.get("roles") or {}, out / "thumb_refs")
    except Exception as e:  # noqa: BLE001
        lib.log(f"thumbplan: refs failed ({e})")
        refs = []
    roles = P.get("roles") or {}
    r2 = next((v for k, v in roles.items() if "DEFENDANT" in str(v).upper()), None) or next(iter(roles.values()), "the other person")
    r2s = str(r2).lower()
    title = (P.get("long") or {}).get("title", "")
    opts = _opts(P)
    repeat = [o for o in opts if o[1].lower().strip('"') in title.lower()]
    p1 = ("Make a YouTube thumbnail, 16:9 landscape (1280 x 720 proportions, not 3:2).\n"
          "Use the uploaded images as the ONLY likeness references: Image 1 is Judge Stephanie Boyd (the judge in the black robe, exactly as in the reference). "
          f"Image 2 is {r2s} (exactly as in the reference). Keep their exact facial features, skin tone, hair, glasses, age and expression. Do not stylize or beautify faces. No new people.\n"
          f"Layout: {rec['layout']}. Who is shown and how: {rec['who']}\n"
          "Leave a clean dark band across the lower third empty for words. Keep the bottom-right corner empty.\n"
          "Look: a real photograph from a courtroom video call, natural skin texture, visible pores, real fluorescent office light, high contrast, sharp eyes, no airbrushing, no glow, no HDR, no cartoon, no painting.\n"
          "No text at all in this pass. No logos, watermarks, badges or extra objects.")
    def p2(w):
        return ("Keep the image exactly as it is: same faces, same pose, same background, same crop. Change only the text: add the words "
                f"\"{w}\" in heavy sans-serif capitals with a thick black outline ({rec['colors']}), on one or two lines in the lower third, as large as fits "
                "without touching any face. Spell exactly as written. No other text anywhere. Keep the bottom-right corner empty.")
    lines = [f"# Thumbnail plan: {scene_label}", "",
             "Made BY HAND in ChatGPT (newest image model) from the real frames. Nothing here calls an image API; nothing is uploaded.",
             "Full guide: `CHATGPT_THUMB_PROMPT.md` (decision guide, rival evidence, routine).", "",
             f"## Type: **{c['type']}**" + (f"  (also: {c['also']})" if c["also"] else ""),
             f"Why: keyword scores {c['scores']}; the quote was said by: {c['evidence'].get('quote_said_by', 'unknown')}.", "",
             f"- **Who / expression:** {rec['who']}", f"- **Frame:** {rec['frame']}", f"- **Words:** {rec['words']}",
             f"- **Colours:** {rec['colors']}", f"- **Layout:** {rec['layout']}", f"- **Words vs title:** {rec['vs_title']}", "",
             f"Title now: {title}"]
    if repeat:
        lines.append(f"**The title already contains option(s) {', '.join(o[0] for o in repeat)}: use a different option or retitle.**")
    lines += ["", "## Upload in this order", *[f"{i + 1}. `thumb_refs/{p.name}`" for i, p in enumerate(refs)],
              "(Image 1 = the judge, Image 2 = the person who carries the story. Sources are 720p: always compare the face with the reference at 320 px wide.)",
              "", "## Words (verbatim from the hearing)", *[f"- **{k}:** \"{w}\" - {why}" for k, w, why in opts], "",
              "## Step 1 - paste this (no text)", "```", p1, "```", "",
              "## Step 2 - then, once per option", *[f"**{k}** (\"{w}\")\n```\n{p2(w)}\n```" for k, w, _ in opts], "",
              "## Follow-ups (only if needed, one per turn)",
              "- Face drifted: `Image N shows the real person. Make the face match it exactly (eyes, nose, mouth, skin tone, hair). Change only the face; keep everything else.`",
              "- Text wrong or small: `Change only the text: it must read exactly \"<WORDS>\". Make it 20% larger, keep the position, keep faces clear.`",
              "- Too glossy: `Remove anything that was not in the references (extra objects, glow, sparkles, gradients). Keep faces and text unchanged. Make it look like a plain photograph.`",
              "", "Save the results as `thumb_options/A.png`, `B.png`, `C.png` next to the video, check each at 320 px wide, pick one. Never use a name, a cause number or the word \"guilty\" on it."]
    (out / "THUMB_PLAN.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    lib.jsave(out / "thumb_plan.json", {"type": c["type"], "also": c["also"], "scores": c["scores"], "evidence": c["evidence"],
                                        "options": opts, "refs": [str(p) for p in refs]})
    lib.log(f"thumbplan: type={c['type']} also={c['also']} refs={len(refs)}")
    return {"type": c["type"], "also": c["also"], "plan": str(out / "THUMB_PLAN.md"), "refs": [str(p) for p in refs], "options": opts}
