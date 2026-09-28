# Production and delivery contract

Owner: Nathan. Channel: Texas Trial Tracker. Effective: 2026-09-12.
Scope: Boyd production, repairs, review, delivery, and the daily automation.
This is the operating contract, not evidence that the system already meets it.

Read `WEEKLY-RULE-COVERAGE-2026-09-12.md` for recovered cross-chat requirements,
source turns, preserved examples and current runtime contradictions. Its source
index is `research/user-rules/2026-09-12/sources.json`. Reading this contract in
the supervising task does not inject it into isolated production model calls.
Carry the relevant rules and selected example references into those stage inputs
and verify the resulting artifacts before claiming current-rule compliance.

## Current workflow selection — 2026-09-23

Nathan chooses the deliverable per request. `boyd run --case CASE_KEY --short-only`
builds one Short, one source-portrait cover, a vertical source, and local review
evidence without rendering a long-form or A/B/C. `boyd run --case CASE_KEY`
retains the long-form plus same-case Short package. The main daily automation
remains paused during the current audit. Neither local route uploads or publishes.

Every new Short needs enough context and a complete payoff. Moore's accepted
45–59-second grilling/argument/callout/sentence sequence is a case-specific
reference when the story fits, not a length or beat template for every case.
Nathan's 2026-09-23 release rule: each Short proposed for upload needs a real
courtroom interaction that viewers can take a position on and discuss. Identify
the source-backed claim, response or decision that creates that discussion.
Hold a clean render when it is only a lecture or warning with no meaningful
exchange. Do not invent conflict or add comment bait to replace the footage.
Nathan, 2026-09-24: a banger is anything entertaining that happens in court.
He said the pipeline locks in and anchors rules, so do not add a new picker,
score, or required beat for this. Leave `Analyzer.score`, `score_cases.md`,
`banger_digest.py`, and `hearing_measure.py` unused. Find moments by reading
the auto-captions. A reset or paperwork with no spectacle is still a miss.
Red karaoke and speaker punch-ins stay on; wrapper narration and added sound
effects stay off for now. Full-package A/B/C concepts must be distinct and
source-backed. Audit, Sentence and Roast are optional angles, and the pair
recommendation follows the case evidence. Accepted Moore cuts and images stay
unchanged.

## Current production scope - viral Boyd Shorts until further notice (2026-09-19)

Nathan: "for now until further notice get viral clips or clips from already viral judge boyd videos and then we clip them ourselves"; "always crop out the zoom logo in the bottom"; "crop, cut, make the short, make the thumbnail and thats it".

Find a proven-performing Judge Boyd moment, verify its original courtroom source, and use the best available original video/audio quality. Reuse a matching original download if it is already the best available. Make our own cut, crop out the bottom Zoom logo throughout, preserve the speaker and necessary context, export one vertical Short with minimal generation loss, and make one thumbnail matching the two saved September 19 Shorts references. Inspect the actual cut, audio, crop and thumbnail once. A high export bitrate cannot restore detail absent from the source. Keep basic source accuracy and duplicate checks. This narrower scope replaces the mandatory long-form pair, three thumbnail arms, added narration/intro/CTA and broad pipeline audits for current Shorts work. Existing upload authorization applies only to its stated video; creating this Short does not publish it. Do not create a new production framework to carry out this workflow.

## 1. Mission and authority

**Confirmed production choice, 2026-09-19 recovery implementation.** Nathan:
"i want it to be deepseek for sure". DeepSeek Flash (`deepseek-flash`) performs
production, with Astra coordinating. This resolves the stale Sol sentence in
the replacement workspace bridge. The other editorial, image-generation and
delivery requirements still apply. See recovery item R01.

**Runtime supersession, updated 2026-09-19 — orchestration and production.**
Nathan's direction is now Astra as orchestrator with DeepSeek V4.1 doing the
production work as cheaply as practical. `gpt-6-astra` owns decomposition,
authority decisions, integration, and verification. Bounded execution runs
through `scripts/deepseek_worker.py`; isolated pipeline calls use the same
DeepSeek V4.1 Flash stable API name, `deepseek-flash`, on the configured
`deepseek` Responses API provider. This separate process is required because a
ChatGPT-authenticated Astra parent cannot switch a spawned Codex child to an
API-key provider.
Readiness and the
Short-thumbnail directive compare every artifact against the *configured* models
(`analysis.model`, `packaging.thumbnail.direct.model`); a manifest naming any
other model still refuses. `packaging.thumbnail.mode` stays `legacy` because
`direct_gen` needs an image-generation route this provider does not have, so
the three generated A/B/C candidates are a known, tracked gap until one
exists. Everything else in this contract stands, including `autonomy.mode=manual`
and the rule that publishing needs explicit authorization.

Use DeepSeek V4.1 Flash as the production brain. Reuse the accepted pipeline and cheap
local tools. Deliver strong, truthful, complete video packages consistently.
Read the latest user instructions, newest STATE entry, this contract, and the
live configuration. Inspect artifacts before accepting old completion claims.

The original brief is preserved at
`C:/Users/natha/.codex/attachments/5224b0b3-ce0b-44bf-8209-9fb0ca5068be/pasted-text.txt`.
The historical brief replaced Claude with Sol; later runtime directions are
recorded above. The remaining requirements continue: competitors
supply leads; study consistent views and packaging; finish the full audit and
system; produce three real examples; make review work on a phone.

Do work already authorized without asking again. Showing existing images,
inventorying nested output folders, validating artifacts, and repairing local
instruction defects do not need another approval. Do not apply a separate
task's exact `RENDER A` ritual to an already authorized batch. Respect a current
explicit render gate when it actually applies. The present instruction-setting
task does not start another expensive production or image run.

Uploads, external hosting, scheduling, and public posting need authorization
covering that action. Preserve existing authorization across turns; do not ask
for the same action twice. Keep `autonomy.mode=manual` until Nathan changes it.
If an authorization or service dependency blocks one step, complete the other
authorized work and report the exact dependency. Never call the whole job done.

## 2. Definition of one complete full-pair package

| Required item | Evidence required before closeout |
| --- | --- |
| One long-form | Exact MP4; source windows; actual cut plan; full decode; audio and editorial review; complete resolution |
| One same-case Short | Exact MP4; bound source case; rendered sequence compared with Producer/Shorts Brain; readable captions; audio, framing, hook, payoff and CTA reviewed |
| One 9:16 Short thumbnail | Separate 1080x1920 image directed by the configured production model for that Short hook; bound to the exact Short hash; full-size and phone-size visual review |
| Three A/B/C thumbnails | Three actual decodable images from `outputs.thumbnail.candidates`; current hashes; full-size and phone-size visual review |
| Three paired titles | Exact A/B/C labels matched to their images, different hooks, a reason for each combination, evidence for every claim |
| Metadata for both videos | Final titles, descriptions, factual case-specific tags, source credit, appropriate visible-text censorship, platform settings prepared |
| Review evidence | Technical checks, editorial decisions, defects and repairs tied to exact artifact hashes; unknown checks remain unknown |
| Delivery | Long-form, Short and all A/B/C pairs presented through a verified channel Nathan can access from his phone |

Three daily examples mean three packages: three long-forms, three Shorts, nine
thumbnails, and nine paired long-form title concepts. Never substitute only
Shorts or only a favorite thumbnail. A narrower explicit user scope overrides
the default; record what was intentionally excluded.

## 3. Editorial execution

Select the strongest available story across new and banked sources. Use the
existing competitor research for AmericanJusticeFiles, Court Of Justice, and
Boyd's Bench; refresh cadence, typical age-adjusted views, title patterns,
thumbnail patterns, and observable tags when needed. Do not infer private CTR
or retention from public views. Use competitor clips as leads, then verify the
original hearing and build our own edit from its best available source. Record
resolution and source quality. Higher export bitrate cannot recover lost detail.

Use the existing BOYD_EDITORIAL_V2, Producer Brain, cap-fit and SHORTS_EDITOR_V2
systems. Require a real setup, conflict and payoff. Preserve important arguments,
Boyd's reasoning, chronology and aftermath in the long-form. Remove true dead
air and recesses without manufacturing causality. Preserve useful setup and
payoff anchors; do not pad a weak case to meet a duration target. A clearly
labeled cold-open tease may precede the chronological hearing body.

Moore case direction, 2026-09-21: preserve the current 53.174-second Moore
reference, `Y3UGSc7Cx3Q:7723`, and the editor in `payoff_editor.py`. The body is
45–59 seconds: Boyd grilling first, the argument and callout retained, and the
complete jail/sentence/revoke line last, in source order. Do not retune the
editor, beats, duration or saved cut points. No sentence-first teaser, replay,
reordered hook or cliffhanger that drops the sentence. Never omit an exonerating
answer to create a false accusation. This explicit lock supersedes conflicting
September 12–16 learned-profile entries and historical stage instructions;
those entries are evidence of earlier preferences, not current editing rules.
Only Nathan's new explicit instruction can change the accepted Moore cut.

Presentation remains separate: fixed caption phrases with the spoken word red
and remaining words white; existing speaker-tile punch-ins, 1–3 at 1.08x. The
historically authorized Moore wrapper plays the hook once, adds moving preceding source
B-roll under narration, then restores the complete explanation. No freeze,
rewind or replay. Use only the supplied four SFX. Case-bound Moore narration
and lead-in footage must never be reused for another case. The wrapper stays
off under the current workflow choice above.

The Short must deliver its approved hook within the first 1–2 seconds, then
enough context, a turn/payoff, and an appropriate CTA. Compare its actual source
sequence and first/last spoken words with `producer_plan.json.short_plan`.
Technical planning must execute the editorial plan. Any change must have a
recorded reason and fresh editorial review. A routine-question opening, lost
payoff, chopped sentence or unapproved contiguous fallback is a defect even
when technical QC passes. Reordering may not fabricate dialogue, reactions,
chronology or causality. Audio-check decisive or garbled caption wording.

Punch-ins follow the current presentation settings above on the grill,
callout and sentence beats. Avoid filler, adjacent jitter and face/caption
collisions; do not change dialogue or saved cut points for a punch-in.

An approved narrated intro may use local voice, SFX, timed captions, and moving
source-shot specs. A case spec may explicitly request a brief source-frame freeze
and measured circle cue; it must return to moving source promptly, and a ding may
not start before the circle is visibly complete on an output frame. Narration
captions default to no speaker label. An approved local transition SFX may start
at the narration/body seam without adding dead air. Required assets or timing
must fail closed; never use a stale voice or freeze the whole narration as a
fallback. External voice generation still requires Nathan's authorization. The
daily pipeline consumes only an explicit approved case spec and never spends
voice credits automatically.

An approved intro may place more than one exact courtroom hook clip before the
narration. Each clip keeps its own source span, complete text, speaker, local
file hash, and duration; clips stay in declared source order and are normalized
for concat. A gap between clips never authorizes joining their captions into a
sentence. Missing, reordered, overlapping, hash-mismatched, or duration-mismatched
hooks fail instead of being silently omitted.

Watch/listen to every Short end to end. Review long-form opening, all edit
boundaries, arguments, payoff and ending against the source; account for all
remaining spans before claiming full editorial review. Contact sheets alone
do not establish timing, audio, comprehension or entertainment value.

## 4. Presentation and packaging

**Current full-package rule, Nathan, 2026-09-23.** Create three distinct, source-backed title and thumbnail concepts with clear editorial wording. Audit, Sentence and Roast are optional angles. Recommend the strongest pair for the case, then keep the reviewed title bound to its image. A Short-only request gets one source-backed cover and no A/B/C. Do not let an older experiment or thumbnail skill impose a fixed pair or design.

**Historical text-only experiment, Nathan, 2026-09-19.** "i feel like the words in the thumbnail kinda suck you need to make a permament fix for that"; then "yeah and i need you to make the thumbnailshow audit the court does them and then a/b test what it says on the thumbnail". Audit the Court was the visual reference for that experiment: photographic courtroom framing, recognizable close faces, sentence-case bold white type with yellow emphasis, black text separation, and a purposeful small red pointer where appropriate. Inspect the actual images when reusing that direction.

For that historical text-only experiment, hold the underlying image, people, crop, color, pointer, typography treatment and video title constant; vary only the thumbnail wording across A/B/C. This applied to that controlled comparison, not the current full-package default. A common base and versioned text-layer recipe establishes the controlled comparison. Existing image checks and independent copy review still apply. Accurate but generic topic labels do not constitute strong hooks. Compare source-supported options for specific tension, a choice, contradiction or an unanswered question; preserve uncertainty and do not invent admissions, cheating, guilt or outcomes. The rejected phone-case wording is case feedback, not a universal banned-words list.

Preparing three images is not a live A/B test. Verify the available YouTube Studio test control, exact uploaded variants, fixed title, experiment state and eventual result separately. Report the platform's actual result metric; never infer a winner from local quality scores or raw view counts. Public release remains subject to the existing review and publishing authorization boundary.

**Headline refinement in the same session.** Nathan selected the blunt source-backed control "Your relationship is doomed!", then said "make sure its only one row", "pay attentiopn how its mostly 4 words", and "but thats what you could a/b test with". Use one row and roughly four words as the default for this Audit-style direction. Word count can be an experiment variable: the current proposed set compares three, four and five words while holding the photo, title, font size and treatment fixed. Four is a starting hypothesis, not a proven winner or an absolute limit on every future headline. Do not wrap or truncate to force a fit; shorten and review the copy when a readable single row will not fit.

**Latest clarification:** "ehhh fell like it could just be better" rejected the near-duplicate wording set. Nathan then clarified: "mix of all it just depends whats strongest for you to use, u shopuld always judge a few of them". Compare several genuinely different, source-backed candidates using blunt quotes, callouts and curiosity before choosing. The editor owns that judgment; do not repeatedly ask Nathan to select a writing category. The three/four/five-word set above is superseded as a required design. Word count remains a possible variable, not a reason to submit weaker near-synonyms. Retain an inspectable shortlist and reasons for the selected test arms. Local ranking is editorial judgment, never a prediction or measurement of CTR.

**Latest selection:** "i only like the first 1 the other 2 dont make sense". For phone case `IDGfe1rPUQo:6130`, keep A, "Your relationship is doomed!", exactly as shown in `recovery_2026-09-19/controlled_final_test/text_test/variant_A.png`. B, "Leave or accept it!", and C, "What if she cheated?", are rejected. The hash-bound selection is in that recovery folder's `thumbnail_human_feedback.json`. Only one arm is accepted, so the experiment is held; this does not approve either video, a platform upload or release. Do not resubmit those rejected lines or force weak alternatives merely to fill three slots. Before looking at source context, judge whether a new viewer understands each candidate from its words, title and visible image alone. Then separately verify the source meaning. Both model reviews assist editorial judgment; neither can override Nathan's rejection or establish appeal or CTR.

Every Short needs its own 9:16 vertical thumbnail using authentic frames and
per-case approved crops. Nathan's September 19 Shorts reference is
[the first screenshot](reference/SHORTS-THUMBNAIL-REFERENCE-2026-09-19.png) and
[the second screenshot](reference/SHORTS-THUMBNAIL-REFERENCE-2026-09-19-B.png).
Use a close judge/speaker view above the defendant or relevant participant,
bold uppercase white text with a black outline across the middle, and red
emphasis on the strongest word(s). Keep the hook short, usually around four
words, not a rigid word count. Usually use two compact lines; a third is fine
when a natural phrase needs it and remains readable, as in the examples.
Use a simple curved red arrow and a red circle when they clarify the exchange.
Choose source-backed wording and real expressions that make immediate sense.
This is the Shorts style reference; the accepted long-form's one-row wording
stays separate. Compare a few wording candidates internally and show the winner.
Readiness verifies
decoded 1080x1920 dimensions, image and Short hashes, configured-model direction, and separate
full-size and phone-size review. Generation cannot self-certify those reviews.

The older intro, narration and CTA proposals remain in the closeout queue;
they are not requirements for the current Short-only route. Keep wrapper
narration and added sound effects off. If a later request uses a CTA, keep it
readable and preserve the live dialogue and ending. A written plan does not
prove a rendered feature.

For a requested full package, produce three meaningfully different source-backed
concepts. A courtroom/defendant view or competitor reference can help when the
case supports it; neither is mandatory. Avoid copying another channel's media
or freezing one reference into every output.

Preserve identity, real expressions, realistic skin and source detail. Use
appropriate real frames and the Boyd reaction library. Reject pale/blue faces,
fake reactions, visual artifacts, unreadable text, face collisions and pointless
arrows. Inspect each actual image at full size and roughly 168x94 feed size.
Check that the finished image matches its paired concept, not merely its filename.

For a back-and-forth hook, make the speakers unmistakable using the actual
exchange and the appropriate real subjects. A two-speaker layout is conditional,
not mandatory for every thumbnail. Rebuild from original source assets when
redesigning a flawed composition; preserve an exact image when Nathan explicitly
requests a surgical change. Keep identity/source assets separate from style
examples. Never import people, objects, quotes or circumstances from a reference
thumbnail into a different case. At least one A/B/C test must represent the
requested Court Of Justice direction. All-caps heavy outlines and one text block
are not universal requirements merely because an older prompt hard-codes them.

No defendant names in public titles. Titles and thumbnail text must complement
each other. Nathan's September 12 correction permits faithful paraphrases and
stylistic quotation marks in displayed thumbnail copy. This supersedes older
verbatim-only thumbnail wording rules. Transcript evidence, audio and subtitles
must remain faithful to what was actually said. Every thumbnail line must make
sense without a planning explanation; a reply must address the preceding claim.
Do not approve fragments such as "YOU BEING THE ADULT" or an exchange such as
"PROBABLY HAUNTED" / "YOU SHOULDN'T". Rewrite the meaning before generating.
The daily route requires a separate configured-model meaning review of all A/B/C pairs
before image spending. Copy, title or evidence changes invalidate that review.
Keep copy within 12 words including attribution; do not amputate a sentence to
meet the older seven-word default. Feed readability and face-clearance checks
still apply. Prefer the shortest complete phrase; twelve words is a ceiling.
When Nathan supplies exact wording, preserve it, including omitted speaker labels.
For Perry B his latest selection is only "YOU PAWNED STOLEN PROPERTY?".
The earlier longer teen-following caption is superseded. OCR may merge adjacent
words, but a matching chunk must contain the complete word sequence; missing
negations or numbers remain failures.
Generated wording must match the reviewed copy, and image checks bind it to the
current file hash. Missing, stale or failed evidence blocks package readiness;
passing automated checks still requires inspection of the actual thumbnails.
Do not fabricate guilt, outcome or repeat behavior. Censor profanity in visible
text while preserving source audio. Derive useful specific tags from supported
facts; a shared list of judge/court tags alone does not fulfill case-specific
packaging. Inspect saved tag chips after authorized Studio edits.

Prepare Made for Kids as No per the channel instruction. Verify the factual
basis for other platform declarations. A burned-in "FULL VIDEO OUT NOW" CTA
does not establish that a long-form is public or linked. Verify the actual
related-video setting, end screen and publication state before release.

## 5. Required closeout procedure

1. Inventory requested case keys and exact manifests. Follow nested thumbnail
   candidate paths; a top-level directory listing cannot prove thumbnails absent.
   Inspect running jobs and prior outputs before launching replacements.
2. Run `boydclips.readiness.validate_candidate_bundle(Path(manifest_path))`
   with its default video probing. Check all requested packages, not one sample.
   Never disable probing, restamp changed files, edit pass flags or lower gates
   merely to get a pass. Legitimate repairs need fresh checks and a new stamp;
   previous approval cannot survive changed artifacts without reapproval.
3. Review the exact output against the story and packaging plan. Record technical
   and editorial results separately. A local validator pass proves only its
   implemented checks; it does not prove phone delivery, taste or full playback.
4. Repair the failed component at its owning pipeline stage. Add a focused
   regression with a bad control for recurring implementation defects. Reuse
   good artifacts. Check every affected package after a shared fix. Do not
   re-render all media to fix a link or hide a failed component behind a report.
5. Produce `DELIVERY.md` in each review directory, bound to the current manifest
   and artifact hashes. Include both videos, exact A/B/C title-image pairs and
   reasons, metadata, checks performed, open defects, and delivery/platform state.
   This receipt must not contain invented approvals, playback checks or URLs.
6. Show all A/B/C images inline with their paired titles, and deliver both video
   formats through the authorized phone-accessible route. A recommendation is
   not Nathan's selection; do not record an approval or upload merely to show work.
7. Update STATE and the closeout queue with evidence, remaining work and next
   action. Before the final answer, compare requested counts with delivered
   counts. Report any missing component explicitly and continue authorized repairs.

Nathan is on a phone. Windows paths, `file://`, localhost, LAN-only URLs,
Explorer windows, a PC media player or copies into OneDrive folders do not prove
phone access. Use native in-chat media attachments when supported and verify the
returned attachment. Otherwise use an already authorized remote review route
and reopen the returned URL to verify processing/playback and visibility. If no
route is available or authorized, record delivery as blocked; ask only for the
missing action after preparing the complete review package. Do not upload to an
arbitrary public service. Do not promise that an inline embed reached the phone
without attachment evidence or user confirmation.

## 6. Completion states and cost discipline

Report these independently: assets, technical QC, editorial QC, phone delivery,
packaging selection, upload, scheduling and publication. Allowed states include
pending, passed, failed, blocked and verified with an evidence reference.
"Generated", "candidate", "ready locally", "delivered for review", "uploaded",
"scheduled" and "published" are different claims. Tests passing is not delivery.
Do not invent a reason for failure; state what was observed and what is unknown.

The configured daily ceiling is one pair, 20 production-model calls, one attempt per call,
nine generated thumbnail images, and six competitor leads. Verify live limits
and preserve them. Local deterministic work handles files, transcripts, renders
and measurable QC; the configured production model supplies editorial plans,
which still need human review. Never silently substitute another production
model. Astra orchestration is separate from that selection. Image generation
has a separate allowance. Cache and resume work;
do not relaunch failed runs to reset a budget. Stop expensive work before the
allowance is exhausted and report consumed/remaining amounts when known.

Use one scheduler and the guarded driver. Inspect the current run record;
report honest HOLD/SKIP and technical failures distinctly. The automation being
active does not guarantee tomorrow's output or posting. Earn autonomy with
distinct reviewed runs, then an explicitly authorized draft trial, and only
later authorized public scheduling. Keep an approved backlog for weak days.

Preserve the remaining original goals: reliable backlog and recovery, efficient
multi-appearance sourcing, documentary context, platform links and scheduling,
and first-party performance learning. Track actual CTR, watch time, retention,
Shorts behavior and A/B results by asset revision; leave unavailable data unknown.
Never optimize CTR alone or silently mark future features complete.

## 7. Response discipline

Use concise caveman-style conversation. Keep the complete evidence in the
package receipt. Show work instead of announcing that files exist. A final
review response must include both videos and all paired images, plus one short
status line naming open blockers. Never say "done", "fully autonomous" or
"posting tomorrow" when an applicable requirement remains unverified.
