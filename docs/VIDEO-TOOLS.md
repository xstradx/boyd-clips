# Choose the tool from the video's need

Nathan asked on October 14, 2026 to learn the approach in [this HyperFrames video](https://www.youtube.com/watch?v=y4YupFxhAog), implement it into Claude, and decide which tool fits each part. The useful approach is to plan a visual from the story, build a small independent asset, make a precise revision, and let the editor place it. The first two [Matt The Method references](reference/MATT-METHOD-2026-10-14.md) explain the viewer question, context and payoff. Tools serve that purpose.

## Dispatch

| Need | Preferred route | What this route establishes |
| --- | --- | --- |
| Choose the case, opening, context and payoff | Source transcript and records; current text planner; existing viewer-promise fields | A source-backed editorial proposal. Scores do not predict virality. |
| Cut courtroom footage, keep source order, synchronize captions, mix speech, place graphics | Existing Python/FFmpeg house and Short pipeline | Reproducible editing and scoped technical checks. |
| An ordinary label, quote, count or static case card | Existing ASS/drawtext/Pillow/card tools | The smallest route with no additional browser renderer. |
| A new animated chart, timeline, comparison or explanatory diagram | Local HyperFrames HTML/CSS/seekable animation asset | A separately rendered motion asset; verify its dimensions, duration, alpha and motion before placement. |
| An existing React or 3D composition, including the researched sting | Existing Remotion composition or accepted export | Reuse existing work. Do not migrate it merely because another tool is new. |
| Identify corruption, silence, black/freeze, loudness, timing or caption text | ffprobe, FFmpeg, transcript/ASS/timeline parsing; local OCR/OpenCV for a specific measurable question | Evidence for that property, not a visual-quality verdict. |
| Read Studio status | Dedicated API when available; otherwise browser DOM text | The observed platform state at the recorded time. |
| A newly generated photographic thumbnail or illustration | Separately authorized native image tool, with source material and exact-output review | A candidate. Outer Claude/Codex image interpretation and the current Codex generation wrapper remain blocked. |

HyperFrames and Remotion both use a browser and FFmpeg. There is no measured general speed advantage here. Node 22.13.1 and FFmpeg are installed; HyperFrames requires Node 22 or newer. HyperFrames is Apache-2.0 software with a free local renderer. Hosted services and any media-generation provider have separate permissions and costs.

## Apply this to courtroom footage

The exchange, reaction and consequence usually carry the video. Keep the useful faces and words visible. An ordinary sentence banner timed to the actual spoken sentence belongs in the existing editor. A request-versus-outcome comparison or a timeline across multiple hearings can earn a separate diagram when the relationship is otherwise hard to follow. Its facts must come from this case, and its position must preserve the hearing's meaning and order. A documentary diagram is an illustration; it must not imply that an unshown event was captured on camera.

Do not apply the reference creator's chart-heavy biotech presentation, colors or glass effects to every hearing. Choose whether a graphic earns its time before selecting a graphics tool. A clear, consequential conversation can need no additional asset.

## How Claude uses this

The global Claude entry file explicitly routes Boyd work to this production repository. Read `CLAUDE.md` and the shared `prompts/editorial_direction.md`. That brief also feeds the production SDK's Short, house and packaging prompts. The SDK is a text planner; it does not load Claude Code plugins or run their tools.

The supervising Claude agent selects and runs the local tool. No broad HyperFrames plugin or additional orchestration framework is needed for the bounded asset route. Keep the existing main editor and its acceptance checks.

The implemented Windows route is `tools/motion_asset.py`, using pinned HyperFrames 0.8.156 and a dedicated Chrome Headless Shell 152.0.7977.30 under the ignored `.cache/boyd-motion/`. The system Chrome preflight failed; it is not the verified browser route. This local helper has no model, cloud, publishing or paid-generation step. It checks the requested dimensions/duration/frame count, full video decode, transparency and frozen local source hashes. It preserves existing output and receipts, and timeout cleanup targets its own process tree. Its receipt remains review pending rather than approving taste or source claims.

Use the following command structure from the production repository, with the chosen asset's declared values and a new output path:

```powershell
python tools/motion_asset.py "ASSET/index.html" --output "NEW/overlay.mov" --width 640 --height 360 --duration 3 --fps 30
```

A byte-verified technical starter with local GSAP is at `.cache/boyd-motion/example/index.html`; it is a synthetic test, not an approved Boyd design. Keep each asset's HTML/code/local resources in its own directory and the output outside that directory. The helper accepts authored local code, not hostile JavaScript. Real case placement must match the main edit's dimensions and verified cue.

Root independently ran the live helper, decoded all 90 RGBA frames of the three-second 640×360 output, verified alpha and measured movement. Its 25 focused positive/negative controls pass. Evidence: `_scratch/video-audit-20261014/hyperframes-probe/root-verification.json`; helper receipt beside `root-output/overlay.mov`. This proves the local route at that tested target, not a general speed advantage, aesthetic quality or production placement.

For an asset job, record these details in the case's existing review notes:

- The specific fact or moment the graphic helps the viewer understand, with source and exact cue. A diagram is an illustration, not footage or proof of an unshown event.
- Its file-time placement, duration and output dimensions. Keep faces, existing captions and platform controls readable. Do not animate an outcome before it is spoken.
- The actual text, fonts, colors, movement, hold and exit. Use known textual tokens or human-described references; do not send images or frames to Claude/Codex.
- Existing input paths, independent output path and the one requested change. Preserve accepted work.

Execute one complete asset first. Decode the actual result, verify expected frame count and dimensions, test transparency when needed, and check that distinct times contain the intended motion. These checks do not judge aesthetic quality. Parallelize additional independent jobs only when that makes the work faster. Place a verified asset through the existing arc overlay interface; preserve the original recipe and output until the bounded revision is verified. Unmeasured overlay comparisons stay incomplete rather than becoming automatic passes.

## Reference limits

The third video's useful instructions are at 05:40–06:11 (choose useful animation spots), 07:15–07:48 (independent parallel jobs), 11:13–11:35 (small assets), 11:37–12:22 (specific motion and narrow edits), and 12:24–12:53 (main editor owns cuts, audio and captions). Its demo aesthetics, audience numbers, plan prices and claims about virality were not verified. Its image-analysis advice conflicts with Nathan's current no-vision instruction, so use text/source data and local measurements instead.

The complete native-caption transcript and source metadata are preserved under `_scratch/video-audit-20261014/reference-y4YupFxhAog/`. No source-video download, model vision or paid transcription was used.
