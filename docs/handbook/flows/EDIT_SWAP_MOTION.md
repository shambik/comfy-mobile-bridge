# Editing finished clips: swap, edit, motion transfer

Flows that change a finished or uploaded video. Each runs as its own job filed next to the source; the source is
never changed. "Change what they say" is in [LIP_SYNC_AND_SOUND.md](LIP_SYNC_AND_SOUND.md).

Sources: `WORKFLOW_GUIDE.md` ("Character swap", "H3 video edit", "Motion transfer"), `CHARACTER_SWAP_GUIDE.md`,
`journey/TESTS_AND_RESULTS.md` section 5.

## Character swap (card button "החלפת דמות")

| Flow | Result | Time per ~5 s |
| --- | --- | --- |
| **Viggle, painted frames per part** (default) | Best: 2 people on an 18 s stage clip right in every part, joins seamless | ~9 min + painting |
| Viggle, character picture only | Good for one person close to the camera; look-alikes blended | ~8-9 min |
| akatz V1.5 | One person, follows through cuts; swaps whoever matches when they leave | ~6 min |
| Openjutsu | 1-3 people from one clean picture each, no painting; user still prefers Viggle's look | 7-8 min at 736p |

- Viggle: 1280x736 / 736x1280, int8, up to 4 windows per job; longer clips chain jobs.
- Paint each later part from the first painted frame of the same character, or the look changes at the join.
- Codex refuses frames it sees as a public figure: use another editor or a frame from another render.
- A swap keeps the source's lips: new words need "Change what they say".
- TARA (2-3 characters) and akatz with one SAM track per person also worked in the lab (lab only); TARA flipped boxers at 1.5 MP.

## H3 video edit (card button "עריכה")

Alissonerdx edit LoRAs on Ref2VA int8 + DMAD 4-step, 4 steps. Motion, face, lips and sound stay.

| Edit | What to write | 480x864 | 704x1280 |
| --- | --- | --- | --- |
| Text edit | One English sentence: change X into Y, while preserving Z | 133 s | 322 s, sharper |
| Outfit from photos | 1-2 photos (one piece each, plain background), named @1 / @2 | 133 s, misses about 1 in 3 | no change: 480 only |
| Style | Anime, comic, manga, cartoon, or your own sentence | 128 s | 314 s |
| Head swap | One photo of the whole head + a short description | 138 s | 331 s |

- 10 s works at 480 only (~290 s). Each job gets its own seed: queue again when it misses.
- Sharper 480 results: RTX VSR on the edit's card.

## Motion transfer (edit sheet, "העברת תנועה")

The body pose from a video, everything else from a character picture and three boxes (character, what they do, new
place). SDPose stick figure -> H3 Fun ControlNet Union on Ref2VA + DMAD at 0.7, 8 steps.

- 704x1280 ~390 s (9.9 GB), 480x864 ~205 s, 5 s only.
- Works for clear, slower moves (dance, tai chi, gestures). A fast rooftop jump never leapt.
- For music-video dancing, moves written per beat in a Ref2V prompt looked better; motion transfer copied the moves
  exactly but looked poor.

## Not in the app

- Regenerate (pixaroma): not ported.
- Klein 9B 4-view sheets for motion transfer: no clear gain; verdict deferred by the user.
- CodecOPSD movie edit (a movie clip as video ref + one character sheet + a shot-by-shot prompt): paused.
