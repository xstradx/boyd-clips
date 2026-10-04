# Latest cross-chat rules: coverage and runtime gaps

Audit date: 2026-09-12. Answer: **the pipeline does not yet demonstrably follow
all current rules and examples.** The supervising Sol task reads the production
contract; that does not automatically update every internal prompt or renderer.

Runtime repair later on 2026-09-12 closed W01, W02, W05–W07, and the saved
lost-hook/payoff readiness gap at their active stage inputs. Producer prompt
`1.3.0` and direct generation now share A Court Of Justice control, B
confrontation, C story/reaction semantics; dialogue attribution is conditional;
fixed all-caps/heavy-outline styling is gone; realism/reference rules are inside
the actual direct prompt. Readiness now recomputes Producer range coverage from
the rendered source timeline and rejects stale/wrong model or prompt evidence.
P2 visual observation, intro/context rendering, full artifact review, and phone
delivery remain open, so the overall answer is still not full compliance.

## Evidence and coverage limits

Read 116 user turns across 14 selected relevant accessible chats, including all
available pages in each selected chat. Preserved the user text, turn IDs, dates,
thread titles and 33 original image files in
`research/user-rules/2026-09-12/sources.json` and its `images/` directory.
Four images were visually inspected; the other 29 are explicitly unreviewed.
An attachment was associated with a chat, not reliably mapped to an individual
turn by the reader. None was promoted automatically to an approved reference.
Generated assistant images were not returned as inspectable image attachments
in these chat reads. A message such as "I like the third one" does not identify
an approved image file by itself; retrieve that exact result before recording a
winner or using it as a permanent reference.

Selected chats: INTRO EDIT; INTRO INFO; Improve Shorts CTA Strategy;
Branch · Improve Shorts CTA Strategy; NEW THUMBNAIL; Thumbnail Project Context;
Make Video Thumbnail; Fix Thumbnail Title; Fix Thumbnail Captions;
Thumbnail A B Testing; YouTube Shorts CTA overlay; Improve Thumbnail Design;
Thumbnail Style Ideas; Create Thumbnails.

This is not an exhaustive audit of every account chat, archived task, private
Claude session, generated image, video, or attachment. Older private Claude links
mentioned in chat were not opened. Historical assistant advice is context, not
a user instruction, approval or verified platform fact. The source index stores
user statements; short answers must be interpreted in their original context.

## Recovered requirements and current disposition

| ID | User instruction and source | Scope and current evidence |
| --- | --- | --- |
| W01 | In **Thumbnail A B Testing**, turn `ed83d27b-a7a2-404e-96f3-3a65613dd107`: the Court Of Justice style must appear in at least 1 of 3 tests every video. | Standing experiment requirement. A defendant-only courtroom control exists in direct generation, but the planner and renderer disagree on A/B families. An A label alone is not proof of the intended style. |
| W02 | In **Fix Thumbnail Captions**, `7e730d5e-e0df-48d5-9b50-27a158d5f7b4`: the words' speakers must be immediately understandable. | Standing conditional rule for dialogue concepts. Single-person hooks remain available. The direct prompt's ONE text element rule cannot consistently represent a genuine two-speaker exchange. Speech bubbles are not automatically approved; the user rejected unclear results. |
| W03 | In **Fix Thumbnail Captions**, `edb97494-5d4b-4508-a690-1ee17f8ae873`: rebuilding is necessary when the previous image starts hallucinating. **Fix Thumbnail Title**, `5607c7e7-a620-411c-a716-bd47853d0a2f`: regenerate from original assets rather than edit the existing result. | Apply to the requested composition rebuilds. Preserve original sources and avoid cumulative generative edits. This is not a prohibition on later explicitly requested surgical edits: **Thumbnail Project Context** repeatedly says to keep the exact image and change one detail. Latest instruction for the exact asset wins. |
| W04 | In **Thumbnail Project Context**, `a361538c-3ce1-4704-9891-053a9c417d65` and `82a18efc-a598-419b-9707-26715a32ac6e`: faces and their actual courtroom must look real. | General realism requirement. Generic courtroom feel is insufficient; preserve the source's real setting, features, clothing, body language and lighting. An identity cosine score does not establish perceived realism. |
| W05 | Same chat: `cc9dfad5-ac0a-4c0b-aa0b-227b8fd14381`, `a0fa5d39-c548-4cea-a963-e71997eea1ff`, `aee69e90-bddb-49c9-97e1-3b26fda83a68`: remove blue from Boyd, background too dark, realism possibly helped by grain. | Preserve natural color and texture. Darkness/grain amounts are case-specific corrections, not universal numerical presets. The current direct prompt still favors darker rooms and warmer people. Inspect the exact result. |
| W06 | **Thumbnail Style Ideas**, `094f0d4f-33a8-4acd-ada0-808422b7fc2a`: serious, varied styles rather than corny/fake thumbnails. **Create Thumbnails**, `4717fb7c-0b9e-49b3-9e16-8a81e674b08e`: genuinely different, tasteful variations. | Standing variety requirement. Forced all-caps, white/yellow and heavy outline in every direct render are old implementation constraints, not a current universal style mandate. |
| W07 | **Thumbnail Style Ideas**, `ed2efc79-b284-437a-a4b2-ba5ce0141a33`: use source assets, only one Boyd, and do not import the female officer from the last style example. | Separate subject/identity assets from layout/type/style references. The shown red-arrow text example is directional, not a source of people or a universal phrase. Never turn THIS COP MESSED UP into permanent channel copy. |
| W08 | **Thumbnail Project Context**, `e38ea11b-8bab-49b2-9e92-4ead0dc7ba94`: the interesting story is the man's attempt to sound intelligent, not merely his gold chain. **Improve Thumbnail Design**, `93cb1c6b-dbd1-4967-bf29-60f345eb539c`: the requested fix concerned the title. | Preserve the user's story correction and exact task scope. Do not reuse an older object/money-angle default when a newer human conflict is specified. Legal-memo titles require an editorial review, not only a name/quote check. |
| W09 | **INTRO EDIT**, `447a8362-5ef8-449c-97b9-1415954a2d8c`: tease without spoiling, intro, then return to the hearing. `d87c7203-65ba-4c6d-9348-1d432a622be3` favors real audio; `d3450d15-5c72-4171-80ce-56d50c1299f9` favors a short tease. | Producer prompt carries much of this. Existing sting/cold-open wiring is not the completed factual intro system. The approximately 5–12s guide comes from the agreed workflow, not a reason to stretch a weaker clip. |
| W10 | **INTRO INFO**, `07319ba9-d777-48ac-a866-f0d72889552c`: defendant flies/swooshes in, eases to a stop and shifts aside for words; explicitly not locked to that one animation. `e2287d12-d333-43af-96a0-ced2dbe846c0`: separate motion and information systems. | Planned, not rendered through the current daily path. Preserve flexible motion grammar, subject-to-text timing, and separate factual/editorial selection. Do not substitute the static branded sting. |
| W11 | **INTRO EDIT**, `e1b028db-db55-4590-b7ae-fdc52b97a86d` and `7392edf6-4573-4bc9-bf98-a588c207a966`: include facts because they explain the later argument, not because they are available. `bcf8a33e-2e73-4ff4-a1b5-ecab81df46f5`: pause with graphics for useful mid-video context. | The plan has sourced intro facts, narration and optional breaks. No consumer of these render fields was found in pipeline.py/render.py. Do not claim finished narration, public-record research or animated interludes. |
| W12 | **YouTube Shorts CTA overlay**, `external-import-turn-4` supersedes turns 1–2: compact FULL VIDEO OUT NOW, about 15–20% width, off-white condensed text, one curved directional cue, 0.25–0.35s text entrance, 0.4–0.6s draw, one 2–3px nudge, quiet sound. | Substantially implemented in cta.py and live config: 0.28s entrance, 0.50s draw, 2.5px nudge, -20dB relative sound, dynamic placement. Exact visual fit, width and playback still need per-output inspection. The old FULL VIDEO plus a separate down-arrow is superseded. |
| W13 | **NEW THUMBNAIL**, `308d5784-3604-4135-af5d-f5f2aac515a3`: find good frames, maintain useful Boyd reactions and learn from A/B performance. | Partial frame/library infrastructure exists. Producer evidence currently samples three nearby sharp frames with generic descriptions. That is not complete scene/mood mining or a first-party results-learning loop. |
| W14 | **Branch · Improve Shorts CTA Strategy** asks about cheaper local overnight work and how good content is recognized; the current Boyd task chooses Sol and bounded cost. | Cost-saving intent persists. Older Codex 5.4/Claude/Astra-worker suggestions do not override Sol. A model installed in another task is not proof of pipeline integration or editorial quality. |

## Runtime contradictions to fix before claiming current-rule compliance

1. **Separate internal prompts.** `src/boydclips/llm.py:271` executes in a
   temporary directory and receives explicit system/user text; tools and vision
   inspection are disabled. `Analyzer.producer_plan` forwards the prepared
   Producer request. It does not ingest this audit, the supervisor's contract,
   cross-chat examples, or their visual content automatically. Put a concise
   versioned set of relevant rules into each stage's explicit input. Do not
   remove isolation or tool restrictions to solve missing context.
2. **A/B semantic mismatch.** `prompts/producer_brain_v1.md:66` uses A
   confrontation/B courtroom-only, while `tools/thumb_direct.py:475` requires
   A defendant-only/B duo/C prop. Family rules override case-specific directions.
   Preserve exact title-image pairing through one canonical concept mapping;
   test rejected swaps and source-required subjects. Do not merely rename files.
3. **Old typography and dialogue restriction.** `tools/thumb_direct.py:482`
   imposes one text element, all caps, white/yellow and heavy dark outline.
   Support source-grounded speaker attribution when the story needs two voices,
   plus restrained single-subject controls and deliberate style variation.
   Reconcile the schema, prompt and QC together rather than adding contradictory
   instructions. Check existing rejected conversation thumbnails first.
4. **No honest visual evidence in text-only planning.**
   `src/boydclips/thumbnail.py:103` creates file paths with generic descriptions.
   The Producer's CLI call has no image attachment argument and cannot open
   images. Its realism/expression scores cannot be described as actual visual
   inspection. Supply verified compact visual observations or an explicitly
   budgeted image-capable review, with provenance. Thumbnail generation later
   has image references; that does not retroactively validate earlier scores.
5. **Wrong editorial output can still pass readiness.** The previous closeout
   audit's phone-dispute and jury-trial Shorts deviate from their planned hook/
   payoff. Keep those bad controls. A complete file count does not prove that
   the current editorial rules were obeyed.
6. **Planned presentation is still planning.** Intro narration, context breaks
   and long-form end CTA exist as schema/report fields; no corresponding field
   consumer was found in the daily video renderer. Preserve the distinction.

## Sol's required next action

Use this source index as input to the existing P0/P1 closeout queue. For each
relevant rule, record its ID, source turn, scope, active stage input, implementation
owner and output check. Mark it implemented, partial, missing, superseded,
case-specific or unverified. Preserve current user instructions over old examples.

First reconcile concept families and stage inputs, then prove hook/payoff and
dialogue-layout behavior with focused bad controls. Inspect the relevant original
examples, including rejected work, before changing visual policy. Store selected
example paths/hashes and the exact property being borrowed in the production
brief; do not send all 33 files to every model. Require final artifact review.

This audit updates instructions and evidence only. No runtime repair, new
generation, upload, approval or broad test rerun occurred. The retained image
files are review inputs, not a completed approved-example library.
