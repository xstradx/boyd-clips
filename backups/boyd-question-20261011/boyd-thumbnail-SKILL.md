---
name: boyd-thumbnail
description: Create or improve Judge Boyd titles, thumbnails and Short covers using the current case evidence and Nathan's current direction. Preserve accepted elements during bounded repairs.
---

# Boyd thumbnail

Production project: `C:/Users/natha/Projects/boyd-clips`.
Read its current `CLAUDE.md`, `prompts/editorial_direction.md`, and the current case's review notes. Those are the current authority. Archived examples, old approvals and model-written summaries do not overrule Nathan's present words.

## Understand the case and the intended result

Read the whole hearing's case file and inspect the relevant source footage. Consider visible action, expressions, physical interactions and changes in delivery as well as the transcript. Follow an apparent visual event across frames before describing it. A person walking behind someone does not alone prove restraint or arrest. Cite the source time and frame or clip behind the chosen story promise.

Choose the strongest truthful reason to watch together with the available source moment, camera angle, caption and title. The selected angle should make an interesting situation legible: who is responding to whom, the revealing gesture or object, and what seems unusual here. Thumbnail words sharpen that situation; the title adds context, stakes or a contradiction that makes its explanation worth watching. Leave a meaningful cause, response or outcome to discover while keeping the situation understandable. Find the actual payoff in the hearing. Do not invent dialogue, events or expressions to create curiosity, require a question mark, or force a mystery onto every case. Compare the strongest credible alternative before polishing the layout. Nathan's references can demonstrate the designer's choice without endorsing their appearance. Verified outside reporting may supply context but remains distinct from courtroom dialogue. Explain the decisive choice and intended viewer question using the existing concept fields and review notes, without another template, score or review loop.

Nathan can communicate with plain-language reactions, examples or references to other tools. Read the whole request to infer the viewer experience he is pointing to. Distinguish desired results from examples and supporting context; a detail he mentions to explain the tension is not automatically the thumbnail subject or copy. Translate the scene into its human meaning and a visual result without making him prescribe the technique. Accurate labels or clever references still fail when they miss the emotional appeal. Use dramatic, immediate presentation supported by the footage, without inventing behavior or consequences. Preserve explicit selections during a targeted repair. Fixing lighting does not authorize changing accepted captions, faces, wording or composition.

## Build and review

Before choosing frames and words, read `docs/THUMBNAIL_CRAFT.md`. It covers what outlier thumbnails in 8 other niches do differently, what transfers to real court-cam footage, and three untried patterns. It is craft knowledge, not a template. `tools/package_case.py` puts its compact block in the concept prompt.

1. Use `tools/package_case.py` for long-form case evidence, concepts, real frames and paired A/B/C titles and thumbnails. A/B/C are three fixed bets (Nathan 2026-10-04, spec/SPEC.md section 5): A their words (the defendant's real line that sounds wrong in a courtroom), B the clash (the most heated real moment with Boyd), C the fact (the single most shocking fact or outcome). The bets are fixed; the words, frames and layouts are chosen fresh per case. The three pictures must look different at a glance, every face comes from a burst of real frames (an all-calm slot is held), and B is held when the hearing has no real clash (Nathan 2026-10-05, "1 2 and 3 pls").
2. Make the viewer promise and its timestamped support explicit in the existing concept record. Recommend one grounded option with a brief reason and acknowledge a credible alternative. A recommendation is not a tested winner.
3. For an unresolved design choice, show 2–3 meaningfully different visual options, recommend one, and let Nathan combine elements. Use the smallest useful previews; do not turn a precise correction into a new design competition. A description is not a finished image.
4. Inspect the generated image at full size and phone size. For a bounded revision, use the current accepted artifact and references; when Nathan requests a fresh start, rebuild from original source assets while carrying forward his selected traits. Then compare the result against those accepted traits so an unrelated edit does not undo an earlier fix. Compare faces with real source frames and compare what the final image communicates with its intended promise. Notice distractions, excessive highlights, weak visual hierarchy and awkward typography before handing it over. Preserve what already works.
5. Treat a cold viewer read and feed ranking as limited evidence. Bring that reaction back to the case evidence before proposing a correction. An AI score cannot prove CTR, dictate a replacement or authorize another paid generation. Do not rewrite solely to improve a rank.
6. Keep specific feedback and the reason for an experiment in the existing artifact review. Update project state with verified results. Distinguish an objective defect from a taste choice or dated observation; do not promote every correction into another global rule.

## Boundaries and commands

- Use real source identities and expressions. Find a real frame for the desired expression; do not manufacture it or change legal posture. Do not put Boyd somewhere she was not.
- Verify quotes against source audio before presenting them as exact quotes. Keep disputed statements attributed. Follow current source-truth, censorship and safety rules in `spec/`.
- Preserve current title length and technical readability limits. They do not assign the creative idea. Do not reuse old accepted or rejected phrase lists as universal rules.
- Image generation requires authorization for the current video and scope. Read-only preparation is `boyd package DIR`; generation is `boyd package DIR --approve [--only A]`. Generate only the requested selection. A new concept does not authorize rerendering unrelated assets.
- Short cover: `boyd thumbs --manifest DIR/manifest.json --approve --only cover`. A generated cover is not an upload. Uploading or publishing follows the user's actual authorization.
- Show the inspected deliverable when supported. A local Windows path or localhost page alone does not establish phone delivery.

What is pulling in Nathan's own feed right now (views per day per thumbnail, logged from his daily screenshots) is in `C:/Users/natha/Projects/feed-bank` - run `python report.py [niche] --sheet out.jpg` before creative work; evidence, not a template.

Old winner images and previous skill backups are historical references, not mandatory inputs. There is no permanent layout, required arrow, or fixed example image to reproduce; only the three bets are fixed.
