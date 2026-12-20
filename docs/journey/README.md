# Our journey, October to December 2026

This folder is the record of two months of work on this PC: what we built, what we tested, what the user approved and
rejected, and what went wrong along the way. It was written on 2026-12-18 from the working notes kept during those
sessions, the jobs databases, the git history and the docs. It is a summary of what happened, not a new rule book.
Where it quotes the user, the words and the date are theirs.

Paths: `<app>` is this repository's checkout and `<lab>` the lab folder on the PC where the tests ran; lab notes and
test or production folders named here are in the private lab repo, not in this repository. Personal and family
projects, local machine details and harsh wording were left out of this copy.

Read it before starting a new production or a new lab test, so you don't repeat tests we already ran or mistakes we
already made.

| File | What it holds |
| --- | --- |
| [HOW_TO_SET_UP_JOBS.md](HOW_TO_SET_UP_JOBS.md) | **Read first before queueing anything:** the memory budget (pictures, length, size), expected times, how to spot a spill, the working Ref2V recipe |
| [TIMELINE.md](TIMELINE.md) | Week by week: what was built, tested and shipped, with PR numbers |
| [TESTS_AND_RESULTS.md](TESTS_AND_RESULTS.md) | Every lab test: setup, measured times and memory, the user's verdict, what became of it |
| [PRODUCTIONS.md](PRODUCTIONS.md) | Every film, clip and tutorial we made: how it was made, what the user liked and rejected |
| [WHAT_WORKED_AND_WHAT_DIDNT.md](WHAT_WORKED_AND_WHAT_DIDNT.md) | The successes, the mistakes, the incidents, and what each one cost |
| [BOOK_TRAILER_2026-12-20.md](BOOK_TRAILER_2026-12-20.md) | The *A Slightly Better World* trailer (Astra, then agy): every take, verdict and mistake |

## The story in one page

**The setup.** One PC: RTX 3080 with 10 GB of VRAM, 64 GB of RAM, i9-10980XE, Windows 10. Two bridges, both used from
the user's phone over Tailscale:
- the **app** (`<app>`, branch `main`, port 8787) for real work;
- the **lab** (`<lab>/bridge`, branch `lab/post-process`, port 8798, Tailscale 10002) for tests. Since
  2026-12-17 the lab is the app's `main` plus a small lab layer (no limits, cache-RAM, honest lab job cards, these docs).

Only one ComfyUI runs at a time. Every render and every post step is a bridge job the user can see on the phone.

**Mid to late October.** The app ran MiniMax H3 (Turbo v1/v4 LoRAs) and LTX 2.5 on ComfyUI 0.33. We made the
*Shadow On The Block* music video (H3, published on YouTube) and two *Fluffies* episodes (LTX). A wrong ComfyUI memory
setting (`legacy`) made H3 about 35 % slower for five days before we found it. A ComfyUI 0.35 lab and new lightx2v
LoRAs were tested and rejected on quality.

**Early November.** The big engine month. The skin lab (Singularity, Pika H3 Flex, the official LTX templates) was
ported to the app (#12). We found that every reference job had been running on the prompt alone, because ComfyUI
silently dropped nested reference inputs (fixed in #22), and that the Ref2V Turbo LoRA patched no weights (fixed in
#26). The app moved to ComfyUI 0.44 after 42 flows were replayed side by side and the user said "They all look
identical, that's very good." FastH3 Omni, int8 attention, upscaling and smoothing (RTX VSR, FSR 3, RIFE), the H3
detail pass, character swap (Viggle, akatz, Openjutsu), H3 edit LoRAs and motion transfer all went from lab test to
app feature in about ten days.

**Mid to late November.** Realism and length. We learned how to write Ref2V prompts (the official structured format),
which references give real skin, and what fits in 10 GB. The user picked a realism reference clip (`a6331f7f`). The
Singularity long take through Context-Loop went from a lab script to an app feature with 5/7/10/15 s parts, batches,
small references, cuts and a master frame (#66 to #96). Memory nodes (Chunk FeedForward + Low VRAM Attention) fixed
several spills.

**Early December.** Voice: "change what they say, in their own voice" went into the app (#101), and a four-lesson
voice tutorial was made and published to the public tutorials repo. Search by ID (#100) and longer single takes (#102)
shipped.

**Mid December.** *Kage no Yaiba*, a 4:09 music video in a fabric world, directed shot by shot with the user and
published on YouTube at 1440p48 on 2026-12-17. On the same day three lab features it relied on went into the app: the
locked soundtrack for Ref2V (#109), the frame-count fix for RTX VSR and H3 detail (#110), and the LTX x2 + refine
upscaler (#112).

## Other docs you will need

In the lab (`<lab>/bridge/docs`):
- `MUSIC_VIDEO_PLAYBOOK.md`: the music video pipeline and the user's direction notes from Kage.
- `CONTEXT_LOOP_LONG_TAKES.md`: long takes, joins, RAM per part.
- `LAB_NOTES.md`: lab-only setup and history.
- `CHARACTER_SWAP_GUIDE.md`: the swap sheet.

In the app (`<app>/docs`, also in the lab):
- `APPROVED_LOOKS.md`: every clip the user approved for realism, with its settings and prompt.
- `WORKFLOW_GUIDE.md`: which workflow for what, with measured times.
- `HARDWARE_AND_VRAM.md`: why every memory setting is what it is.
- `H3_PERFORMANCE_TESTS_RTX3080.md`: the speed tests.
- `LAB_2026-10_COMFYUI_AND_TURBO_LORAS.md` and `LAB_2026-11_COMFYUI_044.md`: the two ComfyUI upgrade studies.

Test folders with their own `RESULTS.md` files live under `<lab>/tests/<test name>`. Productions made in the
app live under `<app>/state/productions/<name>`; Kage lives in `<lab>/music-video-kage-no-yaiba`.

## How to find a job by its ID

Job IDs in these files are the first 8 characters. Open the lab with `?find=<id1>,<id2>` (commas, not `+`) and Vault
items with `?vault=<id>`. App jobs are in `<app>/state/jobs.sqlite3`, lab jobs in
`<lab>/bridge/state/jobs.sqlite3`; the full graph of every finished clip is also embedded in its MP4's
`prompt` metadata tag.
