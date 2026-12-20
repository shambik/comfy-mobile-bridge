# What worked and what didn't

A plain account of the successes, the mistakes and the incidents of October to December 2026. Each mistake names
what happened, what it cost and what changed afterwards. Most mistakes are the agent's; the user caught nearly all of
them.

## What worked

**Lab first, then the app.** Almost every feature went the same way: a lab test as visible lab-bridge jobs, the
user's verdict on the clips, then an issue, a PR, a GUI-path render on a test copy, and a merge. About 45 PRs shipped
this way in two months without breaking production. Before risky changes we took a snapshot or a jobs DB backup, and
every table rebuild kept every row.

**Same-seed A/Bs against a known-good job.** This found the real causes several times: the legacy memory mode, other
GPU programs, the nested-input bug, the Turbo LoRA that patched nothing, the ComfyUI 0.44 upgrade. Guessing never did.

**Measuring instead of eyeballing.** Frame-by-frame difference checks for jumps, song correlation for audio locks,
RMS for mixes, power and memory-controller load for spills, Laplacian for sharpness, word timestamps for speech. Where
a measurement was skipped (per-second averages, boundary frames only), a fault got through.

**Recipes the user approved,** kept with their settings and prompts: the realism reference `a6331f7f`, the Missed Bus
look, Pika Turbo 4-step, H3 re-detail, the long-take recipe (small references, layout picture, Hard picture, 7 s parts
at 1.5 MP or 10 s at 1 MP, memory nodes), new words in their own voice, the locked soundtrack, LTX x2 + refine at 0.8.
They are in `APPROVED_LOOKS.md` and `WORKFLOW_GUIDE.md`.

**Storyboards before renders.** From HANDOFF on, showing the frames first saved renders. Kage went further: a rough cut
of the whole song kept current, so verdicts were made in context.

**Codex for images** (since 12-02): character sheets and frames in ~40-50 s, 2-4 in parallel. It refuses recognisable
public figures, realistic people in swimwear, and some violent or gross wording; rewording ("aimed" for "firing")
usually works.

## The agent's mistakes

| Date | What happened | Cost | What changed |
| --- | --- | --- | --- |
| 10-19 | Named causes for slow H3 (RAM, then clip length) without checking | Wrong diagnoses | Replay a known-good job before naming a cause |
| 10-21 | Three ComfyUIs alive at once | RAM ran out, the test runner was killed | One ComfyUI at a time |
| 10-22 | Opened issues on the upstream repo | Cleanup | `-R shambik/comfy-mobile-bridge` on every `gh` call |
| 10-23 | Posted a graph straight to ComfyUI | The user saw nothing in the app | All GPU work as bridge jobs |
| 10-23 to 10-28 | The legacy memory flag (set while fixing a frozen shot) was never re-tested | H3 ~35 % slower for 5 days | Check the job's ComfyUI command line when H3 is slow |
| 10-27 | One fixed seed for every test job | "Use random seeds" | Random seed per job, recorded |
| 10-27 | Fluffies 06 characters laughing in every scene | Episode rework | Each shot gets its own expression, gesture, interaction and sound |
| 10-28 | Same opening frame for two shots; a frame with eyes closed; first+last frames of different places | Rejected Shadow shots | New frame per shot; compare both frames with the location reference |
| 10-31 | Queued 30 Fluffies shots on H3 instead of LTX | Cancelled batch | Ask the engine when it isn't settled |
| 11-05, 11-10, 12-02 | Removed a worktree whose `node_modules` was a junction, three times | The app's `node_modules` emptied each time; `npm ci` to recover | Delete the link from PowerShell, check it's gone, then remove |
| 11-06 | Ran upscaler A/Bs as raw graphs on the lab ComfyUI | "we're testing it from the app" | Lab tests as lab-bridge jobs |
| 11-06 | "Try the ltx ... on 2 mp" during speed work, rendered once | The user wanted a speed A/B | During speed work, such requests are A/Bs |
| 11-07 | Uploaded single shots to the Vault | "only stitched clips goes there" | Vault = stitched cuts only |
| 11-09 | Ran RTX VSR from a script | The user couldn't find the results | Post steps are bridge jobs too |
| 11-09 | Script tests passed, but the GUI path failed on the user's first try | Four bugs found by the user | A real GUI-path render before "try it" |
| 11-11 | Lab test jobs inside a crowded project | "Where do I see the jobs?" | New Studio project per test, named in the message |
| 11-11 | Restarted both bridges from my own session | App and lab down for up to an hour when the session ended | Start bridges detached through WMI |
| 11-12 | Listed open items from stale notes | Items reported open were already done | Check git, PRs and the DB before listing anything as open |
| 11-18 | Passed an Alien Delivery shot whose per-second average hid a jump | The user found the jump | Frame-by-frame diffs, flag anything over 3x the median |
| 11-18 | Lab job cards showed a stand-in's settings and wrong titles | Cards were misleading | Cards show what really ran (fixed again 12-02) |
| 11-18 | Plain prose prompts instead of the official H3 format | Weaker takes | Official structured format |
| 11-20 | Cancelled a lab job just as the user wrote "leave it" | A lost run | Ask before any cancel |
| 11-20 | Held renders back after the user said "lets do the whole thing" | "Why i don't see any jobs in the app" | After go, queue at once |
| 11-23 | Four separate jobs cut by hand instead of one long take | Rework | Multi-part videos as one long take |
| 11-23 | Compared only boundary frames at long-take joins | Missed a hard cut 4 frames in | Diff the first 25 frames of each part |
| 11-24 | Re-ran a stand-in graph instead of the real job | A squeezed 5 s clip instead of 10 s | Take real graphs from the MP4's metadata |
| 11-25 | A step-limit guard counted start-up as a step | A healthy batch cancelled | Only real steps count |
| 11-29 | Left the lab-only locked soundtrack out of a lab rebuild, in a backup patch | The Kage singer tests failed two weeks later | List what a merge would drop and ask; a backup is not asking |
| 12-02 | Two full sheets at max on a 7 s 1.5 MP job | 70 min stuck, cancelled | Small refs and 5 s first |
| 12-02 | Sent bare job IDs | "This is very hard to find the jobs" | `?find=` links (commas), `?vault=` for Vault items |
| 12-03 | Sent a clip after comparing two stills | Leaked frames at both ends, a frozen open mouth from my own prompt | Contact sheet + first and last frames; no held expressions in prompts |
| 12-03 | Silent captions-only tutorial draft | "all of them had a voice" | Narration from the first draft |
| 12-03 | Cut tutorial references to 0.3 MP | Film v1 rejected on quality | Full refs when quality matters, small refs when memory does |
| 12-09 | Shortened lesson 2 and also moved the line onto the cut | "no lipsync" | Change only what was asked; check mouth crops over the voice window |
| 12-09 | Solved lip-sync by having her look into the lens; bed 18 dB under the voice | "its a movie scene"; "no background sound" | Three-quarter view toward the listener; bed ~10 dB under the voice |
| 12-09 | TTS style instruction read aloud on every line | Film v6 rejected | Never pass `--style`; strict transcription of the rendered file |
| 12-13 | Read only the Codex handoff and missed this session's Kage work | Work repeated | Read both before continuing |
| 12-14 | Sent 14 Kage shots without the song because a lab rule blocked it | Shots unusable | A blocked requirement means stop and ask |
| 12-14 to 12-16 | Static, locked-camera, line-up shots; reviews too kind | Many rejected takes | Direction checklist in `MUSIC_VIDEO_PLAYBOOK.md` |
| 12-16 | Finished Kage at 1080 when the user had asked for 2K | A day of finishing work | State the target size before any finishing run |
| 12-16 | Held back takes I judged as failed | The user wanted to see them | Send every finished take with the reason |
| 12-18/19 | Astra and agy used posed mid-action stills and flat-lit "neutral" stills as pictures | Two batches rejected | Neutral pose, cinematic light, action in the prompt (`handbook/flows/REF2V.md`) |
| 12-19 | agy tried start/end pictures and first + last after "only Singularity realism" | Rejected; the user asked for Singularity Ref2V only | Follow the stated flow; ideas go to the lab first |
| 12-19 | agy rendered silent clips, invented London, repeated broken glass, used Morpheus and pip without asking | Several cuts redone | Plan lines and sound first; book facts only; existing scripts, ask first |
| 12-20 | agy drafted app docs with untested claims ("start/end 85-95 %", "no cuts in long takes") | Corrected before commit | Write only what was tested and what the user said |

## Incidents outside the code

Hardware problems on this PC (disk dropouts, power cuts at GPU load, one blue screen) are kept in the lab
notes. What matters for jobs: after a crash, mark interrupted jobs failed before restarting the bridges, and check
state files (a production JSON was zeroed once).

**Bridges down.** The app was found down on 11-29 and from 11-30 to 12-02 with no error in its log. Neither bridge
starts on its own after a reboot. The lab bridge needs Python 3.10 (the default 3.12 exits at once).

**CI.** Commit subjects must have a scope, be at most 72 characters and contain no dots ("0.8 MP" broke main's CI from
#96 to #102). CI has no FFmpeg.

**Disk space.** C: was down to 18 GB on 12-17; old Temp files (85 GB, mostly leftover render browser profiles) and the
pip cache (17 GB) were cleared. The uv cache (33 GB) was in use and is still there.

## Still open on 2026-12-18

Verdicts never given: PRISM vs God as the default model; choreography written per beat; SparkVSR results; FaceFix and
the reference trick; Klein sheets (the user will decide, don't ask). Paused by the user: *The Last Rune* (LTX),
CodecOPSD tests. Lab-only and not ported: voice + model sounds (test 4), FaceFix, TARA, SeedVR2 one pass, H3 Timeline.
