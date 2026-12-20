# Handbook: start here

One page per flow, built from the older docs (`WORKFLOW_GUIDE.md`, `HARDWARE_AND_VRAM.md`, `APPROVED_LOOKS.md`,
`CONTEXT_LOOP_LONG_TAKES.md`, `MUSIC_VIDEO_PLAYBOOK.md`, `H3_VOICE_TUTORIAL.md`, `journey/`). Every number was measured
on this PC. The older docs keep the full test write-ups; this handbook says how to do the job.

Draft 2026-12-18: the older docs have not been changed or trimmed yet.

Paths: `<app>` is this repository's checkout and `<lab>` the lab folder on the PC where the tests ran. Lab notes,
test folders and production folders named here (for example `CONTEXT_LOOP_LONG_TAKES.md`, `MUSIC_VIDEO_PLAYBOOK.md`,
`LAB_NOTES.md`, `<lab>/tests/...`) are in the private lab repo, not in this repository. Lab-only features (no limits,
extra nodes) are marked as such; everything else is in the app.

## The PC in five lines

- RTX 3080 **10 GB**, 64 GB RAM, Windows 10. Everything is tuned to fit 10 GB.
- App bridge: `<app>`, port 8787, ComfyUI 0.44 on 8190.
- Lab bridge: `<lab>/bridge`, port 8798 (Tailscale 10002), ComfyUI 0.45.6 on 8196, "no limits" on.
- One ComfyUI at a time. Every render and every post step is a bridge job the user can see.
- Finals are 2560x1440 at 48 fps.

## I want to make...

| I want | Read | Flow in one line |
| --- | --- | --- |
| A realistic person keeping a look from pictures | [flows/REF2V.md](flows/REF2V.md) | Singularity God Ref2V, int8, 1.5 MP, one full picture + face crops |
| One continuous scene of 10-60 s | [flows/LONG_TAKES.md](flows/LONG_TAKES.md) | Ref2V long take, 5/7/10/15 s parts in one job |
| A shot that starts (or ends) on a given image | [flows/FRAMES.md](flows/FRAMES.md) | Opening frame or first + last; the Missed Bus recipe |
| Someone singing or talking to a given track | [flows/LIP_SYNC_AND_SOUND.md](flows/LIP_SYNC_AND_SOUND.md) | H3 lip-sync, or Ref2V with the locked soundtrack |
| Voices, scene sounds, a redub | [flows/LIP_SYNC_AND_SOUND.md](flows/LIP_SYNC_AND_SOUND.md) | Voice lock + sound pass; "Change what they say" |
| Cartoon or stylized characters, instrument close-ups | [flows/LTX.md](flows/LTX.md) | LTX 2.5, faster, makes its own sound |
| A finished 2K 48 fps master | [flows/FINISHING.md](flows/FINISHING.md) | RTX VSR 1920 -> H3 detail 0.45 -> RTX VSR 2K -> RIFE x2 |
| A swap, an outfit or style edit, motion transfer | [flows/EDIT_SWAP_MOTION.md](flows/EDIT_SWAP_MOTION.md) | Viggle swap, H3 edit LoRAs, pose ControlNet |
| Character sheets, storyboard frames | [flows/IMAGES.md](flows/IMAGES.md) | Codex image tool; Krea for photo sheets |
| A whole production (music video, film scene, ad) | [PRODUCTION_PIPELINE.md](PRODUCTION_PIPELINE.md) | Storyboard -> OK -> renders -> checks -> finishing -> Vault |

## New PC

Set up the app with `.agents/skills/h3-environment-bootstrap/SKILL.md`; it installs ComfyUI and downloads every model in
`manifests/models.json`. The lab's own setup (its ComfyUI, extra nodes and test folders) is in the private lab repo.

## Read before any job

1. [MEMORY_AND_SPEED.md](MEMORY_AND_SPEED.md): what fits 10 GB (pictures, size, length), expected times, how to see a
   spill, speed options.
2. [PROMPTING.md](PROMPTING.md): the structured format, dialogue and delivery tags, sound, acting, props.
3. `../APPROVED_LOOKS.md`: what the user approved and rejected, with job ids. Start from the closest approved clip and
   change one thing at a time.
4. For a music video: `../MUSIC_VIDEO_PLAYBOOK.md` (song analysis, cuts, transitions, grade, upload).

## Working rules (from the user, over two months)

- Never cancel, restart or interrupt a running job unless the user says so.
- Every job gets its own random seed; record it. Each lab test gets its own Studio project; say its name.
- Send a `?find=<id>` link for every finished clip right away, rejected ones too, with the reason.
- New films: show all opening frames as a storyboard and get an OK before rendering.
- Check the whole clip before sending: contact sheet, first and last frames, a face crop over speech.
- Experiments go to the lab, never the app. Packages go into a venv only. Ask before removing anything.
- Diagnose from evidence (logs, the jobs database, the GPU) and A/B against a known-good job before naming a cause.

## Where things are

- Jobs: `?find=id1,id2` on either bridge; `?vault=<id>` for the Video Vault. Databases: `state/jobs.sqlite3` in each
  bridge folder. Every MP4 carries its prompt in the `prompt` tag.
- Approved clips with their exact graphs: `<lab>/bridge/state/approved_looks/clips/`.
- What we tried, when, and what went wrong: `../journey/`.
