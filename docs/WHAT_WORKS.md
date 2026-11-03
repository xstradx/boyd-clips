# WHAT WORKS - single source of truth (Nov 2, 2026)

Source: YouTube Studio lifetime analysis of ~112 videos, Nov 2 2026
(https://cursor.com/canvas/store-e1bd71b0-4bc8-45e1-8108-97b3d9e54365/dc009a8f-0c23-4e13-871f-74e52f7fc2cb).
**This file overrides every older conflicting rule** (CODEX_HANDOFF.md, CLAUDE.md, AGENTS.md,
STATE.md, spec/, docs/, Claude/Codex memory). Old conflicting rules are marked superseded, not deleted.

## The rules
1. **CTR is the main lever.** Spearman CTR->views: 0.71 long-form, 0.48 Shorts. Long-form CTR fell
   5.88% -> 2.86% since Aug 2026. Packaging is the job.
2. **Long-forms are 5-8 min.** 5-8 min median 1,249 views (n=12); 8-20 min median 132-151 (n=38).
   Hard cap: no long-form over ~8 min (check fails >8:30) without a written reason in the packaging file.
3. **Titles:** no sentence number ("Gave Him 4 Years", "Sentenced to 2 Years Probation") and no
   "..., Then..." setups - both lose. Put Judge Boyd's name in the title. Use Boyd's real attitude or
   quote when it fits; never invent or alter quotes.
4. **Topic priority:** drug / high-in-court stories first (long-form median 4,225 vs 151; Shorts
   5,460 vs 1,673), then Boyd personality moments. Procedural titles flop.
5. **Thumbnails:** 2-4 huge words, one face with a strong reaction, vary the layout. STOP the
   defendant-left / Boyd-right / bottom-caption template.
6. **Shorts:** every Short passes Shorts Editor, Shorts Packager and Shorts Viewer Test, plus
   Nathan's yes. Never fill an empty slot with an old held file (Nov 2 vape Short aI3qcZzAhTk was
   called slop). **An empty day beats a bad video.**
7. Soto-type viral trial results are not repeatable - don't plan around them.

## Pre-publish checklist (copy into every video's PACKAGING file; all boxes ticked or it doesn't post)
- [ ] Length: long-form 5:00-8:30 (or written reason) / Short within Shorts limits
- [ ] Title: no sentence number, no ", Then", has "Judge Boyd", any quote verbatim
- [ ] Thumbnail: 2-4 words, one reacting face, not the left/right/bottom-caption template
- [ ] Topic: drug/high-in-court or Boyd personality moment (else written reason)
- [ ] Team passes: Reviewer + Viewer Test (long-form) / Shorts Editor + Shorts Packager + Shorts Viewer Test (Short)
- [ ] Nathan said yes to this exact file

Automated check: `python tools/check_what_works.py --title "..." [--duration 7:45] [--thumb "TEXT"] [--short]`
(`--selftest` to verify). check_title.py also prints these as `WHAT_WORKS` flags.
