# Rules this lane does NOT follow (history, not deleted)
Dec 8, 2026, CT. Nathan: "if there's any old rules, instructions or mds holding us back because it was made wrong with the
wrong idea". Nothing below was deleted or edited; the old Shorts pipeline (`shorts/run.py`) still reads its own files.
The new lane (`rebuild/`) simply doesn't load them. Treat them as history for the new lane. Each row says what replaces it.

| Old rule (file) | Why it's history for the new lane | What the new lane does instead |
|---|---|---|
| 1-3 word, one-line Anton captions on the seam (`shorts/layout.py` CAP_MAX_WORDS=3, `fable_build.md`) | Chops sentences into fragments ("SPRAYING THE"). Nathan picked whole phrases on Dec 7. | `captions.py`: whole phrases, 1-2 lines, Barlow ExtraBold, white, <= 1 yellow word. |
| One fixed caption spot (seam) | Lands on faces when the layout changes (Nathan, Dec 7). | Placed per card from the faces actually on screen, inside the Shorts safe zone; `gates.py` fails any frame where text touches a face. |
| `face_sharp`, `top_panel_is_judge`, `caption_sync` as blockers (`shorts/floor.py`, `framecheck.py`) | Would block the 22k handcuff hit; picture quality can't be fixed in the edit. | Warnings only (`gates.py`). |
| Face-first framing, one face blown up to 3x (`shorts/layout.py`) | Cuts out what's being reacted to (lawyer, deputy, family). | `compose.py`: frames everyone in the room, max 2.5x, blur-fill instead of zooming further. |
| Critic that "cannot hear" (`shorts/prompts/codex_critic.md`: "You cannot hear; that is expected") | It missed the deputy, the yelling, the voice cracking. | `reviewer.py`: phone-size frames + the file's own audio (words, loud jolts, silences). Advisory, one fix round. |
| Up to 2 critic rounds + 3 floor-fix rounds | 65 fix calls, mostly story problems settled too late. | Story decided up front (`plan.py`), one review, one fix. |
| Topic-first picking (`docs/WHAT_WORKS.md` rule 4 "drug stories first", rule 2 "hard cap 8 min", rule 3 "no sentence number"; rule 7 "don't plan around viral trials") | Scores the topic or the clock, not the scene. | Long-forms: `picker_v2` (read + hear + see). Shorts: the rivals-trained prompt (`prompts/PROMPT_rivals_draft.md`). Length is the scene. |
| "Picture: in-person beats a Zoom tile" (`shorts/prompts/fable_pick.md`) | Picks by camera quality. | Camera quality is a cut problem, not a pick filter. |
| Ranking cases rivals already got views on (`ttt/scout/picks.py`, Duet Yes sheet) | Copying the case doesn't copy the scene. | Rival clips are used to learn *what kind of opening wins*, and the feed prefers scenes rivals did NOT clip (`UNCLIPPED_TOP15.md`). |
| Duet Boyd_Yes_Sheet.md compliance-only checks | Nothing asks whether anyone would watch it. | Stranger test first (`reviewer.py`), compliance gates second. |
| The Claude scheduled task `ttt-release-nightly` reading `state/release_plan_2026-10.json` | Reads an October plan; has reported "queue empty" since Nov 21. | Not touched. The new Windows task `ttt-rebuild-nightly` builds into a tray and never schedules anything. Retiring the old one is Nathan's call. |

Kept from the old system on purpose: NATHAN_SAID.md (add-only, his words), the hard lines in CLAUDE.md (minors and victims
never named, no invented words, profanity censored, nothing public without his yes on that exact file), the Whisper listen
step, the fact check, the true-peak check, the "already posted" check.
