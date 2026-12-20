# Production pipeline

The steps every production followed once it worked, from Shadow On The Block to Kage no Yaiba. The music-video detail
(song analysis, snare cuts, transitions, grade) stays in `../MUSIC_VIDEO_PLAYBOOK.md`; what each production did and
how it ended is in `../journey/PRODUCTIONS.md`.

## The steps

1. **Material first.** The song cut to its final length and mapped (stems, instruments, kicks, lyrics), or the script
   with every line timed.
2. **Treatment:** a table of sections or scenes with world, colours, camera and what is audible.
3. **Sheets** for every character and outfit ([flows/IMAGES.md](flows/IMAGES.md)).
4. **Storyboard:** one new opening frame per shot on one page. Send it and **wait for the user's OK**. Then render
   without asking again.
5. **Pick the flow per shot** (table below) and check the job against [MEMORY_AND_SPEED.md](MEMORY_AND_SPEED.md).
6. **Render through the bridge.** Own Studio project, random seed per job, a JSON log of name, job id, seed, frame and
   song start.
7. **Review every take yourself:** `ffprobe`, a full decode (`ffmpeg -v error -i x -f null -`), a contact sheet of the
   whole clip (6 fps), first and last frames, face crops over speech or singing, a hit check for percussion. Say what
   is wrong and which seconds are usable.
8. **Send** a `?find=<id>` link for every finished take right away, rejected ones too, with the reason.
9. **Approved takes:** finish to 2K 48 fps ([flows/FINISHING.md](flows/FINISHING.md)); file the finished versions in
   the Studio.
10. **Edit:** cut on beats (on the snare in instrumental parts), never two cuts within ~1 s counting the model's own cuts,
    never just after a long-take part join. Run the cut scan on every source and on the finished cut.
11. **Deliver:** send assembled videos here as files or upload them to the Video Vault and say which. Record every
    verdict in `APPROVED_LOOKS.md` and `journey/`.

## Flow per kind of shot

| Shot | Flow |
| --- | --- |
| Realistic person, close, talking or emoting | [Ref2V](flows/REF2V.md), the realism recipe |
| Singer in a world | Ref2V single 5 s takes, frame as Picture 1 + face crop, song locked, a named camera move |
| Action, several characters | [Opening frame, Missed Bus recipe](flows/FRAMES.md) |
| A continuous scene, ad or vlog | [Long take](flows/LONG_TAKES.md), one job |
| A dialogue scene with sound | [Voice lock + ambience branch](flows/LIP_SYNC_AND_SOUND.md) |
| Instrument close-ups, cartoons | [LTX](flows/LTX.md) |
| Transitions between worlds | Composited from frames (domain-warp dissolve, fabric tear), starting from an action on screen, on a snare |

## Direction rules from the user

- Multi-shot scenes with camera moves and changing angles, not static 5 s shots or line-ups.
- The picture matches what is audible: an instrument only while it is heard; no mouthing over wordless parts.
- Actors never look into the lens.
- Something to move past: foreground elements and a layered background (plain drapes read as "too simple").
- Never a location change without a reason; a shot ends before any in-clip colour change or fade.
- Nothing pops in; creatures and side characters are big, close and in contact when they touch.

## Time budget

A 5 s Ref2V take is ~6-7 min, a 15 s long take ~30 min, finishing ~7 min per 5 s (RTX VSR, H3 detail, RTX VSR 2K,
RIFE). Most of the time in past productions went to retakes after the user's review, so review strictly before sending.
