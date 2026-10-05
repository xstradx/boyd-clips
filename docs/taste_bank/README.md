# Thumbnail taste bank

Started 2026-10-04. Nathan: *"youre just going to make a huge ab test of random things honestly till we get
everything corecct"* and *"then we could build a bank of what we like and dont like"*.

## What it is

Every thumbnail Nathan rates goes in `bank.jsonl`, one line per image:

- `image`: the image file in `images/`
- what went into it: `layout`, `frames` (the real source moments), `text`, `text_style`
- his rating: `verdict` (yes / no / maybe), `why` (his words, quoted exactly), and `rated` (the date)

The variations are random mixes of moment, layout, words and text style. Every one uses the same realistic
Zoom-court look, and every quote is a real line from the hearing.

## How to use it

- Patterns across many ratings are evidence. For example, if black-bar captions get "yes" 6 times out of 7,
  that's a pattern. A single yes is not a template.
- Read the `why` text first. His reasons beat counts.
- When a pattern holds across several cases, it can inform the three bets in `spec/SPEC.md` section 5. It does
  not replace them, and no single liked image becomes a layout to copy.
- Keep his rejections: they are as useful as the likes.

## Decisions so far (his words)

- **Grain: LIGHT** (2026-10-05). *"i only like the lightest level."* Applied after every generated image by
  `tools/realify.py` level 1: webcam softness, light grain, slightly muted color, mild compression. The image model ignores
  "add grain", so this is done in code.
- **Look:** realistic Zoom-court still, natural angles, faces less white-glared. *"definitely need them to look less ai
  like and a little grainy"*. Lettering that is too crisp reads as AI: *"letters look too high quality too sharp"*.
- **Words need context:** *"'poll worker' with no context doesnt make sense"*.
- **Hands:** no smeared or blurred hands. *"hands are retarded just like in all the others"*.
- **Words (126 rated, 2026-10-05):** wins are a lie or denial the viewer can tell is false ("IT WASN'T MINE.",
  "I DON'T STEAL CARS"), Boyd calling the lie ("I DON'T BELIEVE YOU."), or the shocking act in plain words
  ("JAIL GUARD TASED HIS OWN TRAINEES"). Losses are shrugs and dodges, Boyd's lecture lines, side jokes, and bare charge
  labels.
- **Picture:** the defendant alone, big, with their strongest real expression won 42% vs 22% for two faces. Two people
  win only when Boyd holds the proof or calls out the lie.
- **Lettering:** huge condensed white with a black outline and a yellow last word leads overall (35% yes vs yellow strip
  25%, black bar 23%). In dial 4 on the same image, outlined white (#79) and the yellow strip (#106) both got yes,
  the black bar got maybe and the red box got no, so outlined vs yellow strip is still open. Quotes keep their
  quotation marks.
- **Recipe test:** 5 of 15 yes (33%) with style held constant. The known-yes control stayed yes, so what's left
  deciding it is the moment and the words. These rules are in `tools/package_case.py` (concept prompt and image
  brief).
- **Lettering made in code loses every time (2026-10-05).** 35 test images with code lettering (Anton, stacked)
  on text-free model images got 0 yes, 2 maybe, 33 no. That includes words that got yes with the model's own
  lettering on the same people ("It wasn't mine.", "Jail guard tased his own trainees", "I don't steal cars").
  The lettering and how it sits in the picture decide it; the words test in that batch carries no signal about
  words. A feed mockup with code lettering plus a cut-out, blurred courtroom drew: *"the afters look way worse
  look at the ai slop that placed it generated the words all weird"*. Keep the image model's lettering and the
  real background; don't fake portrait-mode separation.
- **Words test with model lettering (2026-10-05, 24 images, only the words change per picture):** meth 1/6 yes (only
  "IT WASN'T MINE."), poll worker 4/6, pizza 4/6, jail guard 0/6. The frame sets the ceiling. Lines that lost even on
  good frames: side jokes, bare charge labels, sympathetic lines with no twist, lines longer than about six words.
- **Colors test (10 images):** all white, all yellow and white + yellow last word all won; red last word mixed; a
  yellow strip or red box behind the words lost. Rule: outlined letters, no box.
- **Frame test (2026-10-05, 18 images, same words, only the moment changes):** yes = eyes up and visible with a face
  wrong for the moment (smug chin-up, a big grin, wide-eyed caught mid-denial or stunned). No = eyes down, face in
  hands, head down, pleading, flat mid-sentence talking. Noise check: the pizza smirk with "I DON'T STEAL CARS" got
  yes once and no once on two renders, so trust patterns that repeat across cases.
- **First unattended run (2026-10-05, #242-246, two hearings the pipeline had not seen):** the pipeline followed the
  look and lettering on its own, but three gaps showed, and Nathan asked for all three fixes (*"1 2 and 3 pls"*):
  B was padded when the case file itself said "there is no heated argument in this hearing"; A and C were the same
  man at the same size with different words; every face was calm. Now in `tools/package_case.py`: B holds when there is
  no real clash, the three pictures must differ, and every face is picked from a burst of frames (an all-calm slot holds).
