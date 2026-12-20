"""Upscale or interpolate a finished video as its own job (engine "post").

Only what was measured in the lab on the RTX 3080 10 GB (issue #37, D:/h3-omnilab/tests: Missed Bus, The Package
remake, The Last Fold, Pirate & Inventor) is allowed:

- Interpolation 2x (24 -> 48 fps) with RIFE 4.26 (~21 s per 5 s shot at 1632x928, ~1.6 GB) or FILM (~77 s, ~7 GB).
- Upscale with Lanczos (~31-36 s per shot to 2560x1456, also run on 247-frame 48 fps clips) or Real-ESRGAN x2plus
  then a Lanczos fit (~235 s per shot to 2560x1456, ~4 GB).
- RIFE, FILM and Real-ESRGAN: whole clips of up to 150 frames (5 s at 30 fps). RIFE and Real-ESRGAN up to 1080p
  (1920x1080 30 fps uploads: RIFE 31 s / 2.5 GB, Real-ESRGAN 378 s / 6.1 GB, 2026-11-08). FILM stays at 1632x928:
  at 1080p it peaked at 9.77 GB, the edge where this card spills. Lanczos: up to 300 frames (a 5 s 60 fps clip, 73 s).
  Smoothing takes sources up to 30 fps. FILM at 2560x1456 spilled past 10 GB (12+ min per window).
- Longer clips (issue #44): one run of the 18 s, 432-frame 736x1280 clip worked for every method; longer or bigger
  clips are processed in chunks inside one job (see CHUNKED_METHODS); Visual Enhancer is chunked only at hard
  cuts (issue #43, CUT_METHODS).
- Visual Enhancer v22.0 (issue #39, lab 2026-11-08/09), run through the user's own VE_CLI.exe, not ComfyUI:
  RTX Video Super Resolution upscale (11-13 s per shot to 2560 wide, ~1.5 GB; 1920 wide 7 s) and FSR 3 frame
  generation x2 (5-7.5 s, <1 GB). Tested on 1632x928 24 fps (124 frames) and 1920x1080 / 1080x1920 30 fps
  (150 frames); as app jobs, with the crop and encode, 6-18 s and 0.9-1.7 GB. Its
  license forbids redistribution, so the app never ships it: `visual_enhancer_cli` in config.local.json points at it.
"""
from __future__ import annotations

import json
import re
import subprocess
from fractions import Fraction
from pathlib import Path

from .config import (AUDIO_VAE, FL2VA_MODEL, FUSED_VIDEO_VAE, LTX25_LATENT_UPSCALER, LTX_AUDIO_VAE, LTX_TEXT_ENCODER,
                     LTX_TRANSFORMER, LTX_VIDEO_VAE, MODELS, PIKA_FL2VA_LORA, SKIN_MODELS, TEXT_ENCODER, TURBO_LORAS)
from .video_edit import H3_EDIT, edit_node_classes, edit_required_files, edit_title

INTERPOLATION_MODELS = {"rife": "rife_v4.26.safetensors", "film": "film_net_fp16.safetensors"}
UPSCALE_MODELS = {"gan": "RealESRGAN_x2plus.pth"}
METHODS = {"interpolate": ("rife", "film", "fsr3"), "upscale": ("lanczos", "gan", "rtx")}
METHOD_LABELS = {"rife": "RIFE 4.26", "film": "FILM", "lanczos": "Lanczos", "gan": "Real-ESRGAN x2",
                 "rtx": "RTX Video Super Resolution", "fsr3": "FSR 3 frame generation",
                 "h3detail": "H3 detail", "h3edit": "H3 edit", "ltxup": "LTX x2 + refine"}
# Methods the worker runs through Visual Enhancer's VE_CLI.exe instead of a ComfyUI graph.
VISUAL_ENHANCER_METHODS = ("rtx", "fsr3")
VISUAL_ENHANCER_TIMEOUT_SECONDS = 15 * 60  # the lab runs took 5-19 s; a hung run must not hold the queue
# Issue #108: RTX VSR can drop the last 1-4 frames (Kage 2026-12-16: 117 and 120 of 121). It runs on the clip plus this
# many spare frames (its last frames played backwards, so the motion carries on) and is trimmed back to the exact count.
RTX_SPARE_FRAMES = 8

# RIFE and FSR 3 also smooth upscaled clips (issue #41): whole 2560x1440 shots in the lab took RIFE 37-47 s at 2.3 GB
# and FSR 3 13-16 s at 1.5 GB. FILM stays at 1632x928 (at 2560x1456 it used 9.8 GB plus 4 GB of shared memory).
SMOOTH_UPSCALED_MAX = (2560 * 1456, "2560x1456")
MAX_SOURCE = {"rife": SMOOTH_UPSCALED_MAX, "gan": (1920 * 1080, "1920x1080"),
              "rtx": (1920 * 1080, "1920x1080"), "fsr3": SMOOTH_UPSCALED_MAX,
              "film": (1632 * 928, "1632x928 (1.5 MP); at 1080p it nearly fills the 10 GB card, use RIFE")}
TESTED_MAX_FRAMES = 150             # one 5 s clip at 30 fps, whole-clip jobs
GAN_SMOOTHED_MAX_FRAMES = 248       # Real-ESRGAN on a smoothed 48 fps shot up to 1632x928: 247 frames in one pass,
GAN_SMOOTHED_MAX_PIXELS = 1632 * 928  # 454 s, 6.8 GB VRAM, 31 GB ComfyUI RAM (3 lab windows of 83 frames: ~470 s)
LANCZOS_MAX_FRAMES = 300            # a 5 s 60 fps clip, or a smoothed 30 fps clip (299 frames)
INTERPOLATE_MAX_FPS = 30.0          # 24 and 30 fps sources were tested; smoothing a 48/60 fps clip is not
# RIFE 60 / 120 fps (issue #52). Lab 2026-11-10: RIFE x5 on two 24 fps shots (1632x928, 124 frames): 36 and 42 s, 3.7 GB,
# 616 frames at 120 fps. Keeping every second frame gives exactly 60 fps (308 frames). x5 holds 5x the frames in RAM,
# so only that tested size is allowed, as one whole run.
RIFE_HIGH_FPS = (60, 120)
RIFE_HIGH_SOURCE_FPS = 24.0
RIFE_HIGH_MAX_FRAMES = 124          # 5.2 s
RIFE_HIGH_MAX_PIXELS = 1632 * 928
RIFE_HIGH_MULTIPLIER = 5
UPSCALE_LONG_SIDES = (1920, 2560)   # 2560 = the measured 2560x1456 target class
UPSCALE_MAX_PIXELS = 2560 * 1456
# Near-16:9 and near-9:16 sources (the app's sizes are 1.75-1.83, not exactly 1.78) go to the standard delivery
# sizes, 1920x1080 / 2560x1440 and the portrait pair, with a small center crop. Other shapes keep their own.
STANDARD_RATIO_TOLERANCE = 0.04


# Long clips (issue #44): # a clip longer than the flow was tested on in ONE run is cut into chunks inside one job, each chunk is processed like
# a short clip, and the results are joined in order with the source's sound. Smoothing chunks borrow the next chunk's
# first frame so the midpoint at every seam is still made. Whole-clip test on the 18 s swap clip (432 frames, 736x1280,
# tests/post_full_clip): RIFE 42 s / 1.5 GB, FILM 143 s / 4.7 GB, Lanczos 110 s / 1.1 GB, Real-ESRGAN x2 to 1472x2560
# 530 s / 6.8 GB, all in one run. The ComfyUI methods hold the whole clip in RAM, so their single-run limit is that
# many frame-pixels (bigger frames: fewer frames per run). Visual Enhancer (RTX VSR 48 s, FSR 3 14 s on the same clip)
# streams frame by frame and is never chunked for length (FSR 3 only at hard cuts, see CUT_METHODS).
WHOLE_RUN_PIXEL_FRAMES = 432 * 736 * 1280
CHUNKED_METHODS = ("rife", "film", "gan", "lanczos")

# Cut-aware smoothing (issue #43). RIFE and FILM blend the last frame of one shot into the first of the next at a hard
# cut: one ghost frame (lab job 918e1072). Before a RIFE/FILM job is queued, its cuts are found on the CPU: a frame is
# a cut when FFmpeg's scene score is at least 0.2 AND the PSNR to the previous frame is at most 15, measured on a
# 320 px copy (scene) and a 320x180 grey copy (PSNR). Measured 2026-11-09: cuts 0.24-0.50 / 10.8-13.8; the fastest
# moves without a cut (spark flash, camera swing, Pika jump) 0.01-0.07 / 17.6-24.7. The app's cut-back takes
# (2026-11-30): 0.38-0.42 / 11.5-12.8 at exactly the cut frames. Each shot is then smoothed on its own (the cut
# becomes a chunk edge), and the gap the ghost frame filled holds the shot's last real frame, so the frame count and
# the sound stay as before. FSR 3 blends a warped ghost at a cut too (app test 2026-11-30: the frame before each cut
# matched neither shot, 14 / 27-29 dB); it is split the same way, one Visual Enhancer run per shot (it never needs
# chunks for length). Its extra frame after a shot's last frame is a copy of that frame (72 dB), so it holds the cut by
# itself and no padding is added.
CUT_METHODS = ("rife", "film", "fsr3")
CUT_SCENE_MIN = 0.2
CUT_PSNR_MAX = 15.0
MIN_SHOT_FRAMES = 4      # a shot shorter than this at the start or end is not split off
CUT_ISOLATION = 8        # frames: two cut-like jumps closer than this are fast motion (find_cuts)
CUT_SIGNALS_GRAPH = ("[0:v]split[x][y];[x]scale=320:-2,select='gte(scene,0)',metadata=print[xs];"
                     "[y]scale=320:180,format=gray,split[a][b];[a]trim=start_frame=1,setpts=PTS-STARTPTS[a1];"
                     "[b]setpts=PTS-STARTPTS[b1];[a1][b1]psnr=stats_file=-[p]")


def cut_signals_command(path: Path) -> list[str]:
    """One FFmpeg pass: each frame's scene score (stderr) and its PSNR to the previous frame (stdout)."""
    return ["ffmpeg", "-v", "info", "-nostats", "-i", str(path), "-filter_complex", CUT_SIGNALS_GRAPH,
            "-map", "[xs]", "-f", "null", "-", "-map", "[p]", "-f", "null", "-"]


def find_cuts(scores: list[float], psnr: list[float]) -> list[int]:
    """The frames that start a new shot. scores[i] compares frame i with frame i-1, psnr[i-1] too.

    A cut stands alone: a frame that passes the rule with another one within CUT_ISOLATION frames is fast motion,
    not a cut. Sweep of all 773 finished lab clips (2026-11-30): the rule alone flagged 17 clips with a "cut" every
    4 frames (a run, a man sitting down), the video VAE's 4-frame steps jumping on fast moves; with this check none
    remain. Of the weakest detections left, 6 of 8 were real cuts on the frames; the other 2 (0.20-0.24 / 13.4-14.9,
    one uploaded clip that jumps by itself) only cost one held frame."""
    frames = len(scores)
    passed = [index for index in range(1, frames) if index - 1 < len(psnr)
              and scores[index] >= CUT_SCENE_MIN and psnr[index - 1] <= CUT_PSNR_MAX]
    return [index for index in passed
            if not any(0 < abs(index - other) <= CUT_ISOLATION for other in passed)
            and MIN_SHOT_FRAMES <= index <= frames - MIN_SHOT_FRAMES]


def detect_cuts(path: Path) -> list[int]:
    """The hard cuts in a video (CPU, under a second for a 27 s 1632x928 take)."""
    out = subprocess.run(cut_signals_command(path), capture_output=True, text=True, timeout=600)
    if out.returncode:
        raise ValueError("The cut check could not read the video")
    scores = [float(v) for v in re.findall(r"lavfi\.scene_score=([\d.]+)", out.stderr)]
    psnr = [99.0 if v == "inf" else float(v) for v in re.findall(r"psnr_avg:([\d.]+|inf)", out.stdout)]
    return find_cuts(scores, psnr)


CUT_CHECK_FAILED = "The cut check could not read the video, so it was smoothed as one shot"


def smoothing_cuts(path: Path, operation: str, method: str) -> list[int] | None:
    """Cuts for a RIFE/FILM smoothing job ([] for anything else). None when the check could not read the video: the
    job still runs, as one shot, and says so (note_cut_check)."""
    if operation != "interpolate" or method not in CUT_METHODS:
        return []
    try:
        return detect_cuts(path)
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return None


def note_cut_check(options: dict, cuts: list[int] | None) -> dict:
    if cuts is None:
        options.setdefault("warnings", []).append(CUT_CHECK_FAILED)
    return options


def single_run_frames(method: str, width: int, height: int) -> int | None:
    """The most frames one run of this method was tested on at this frame size (None: no limit, never chunked)."""
    if method not in CHUNKED_METHODS:
        return None
    return max(TESTED_MAX_FRAMES, WHOLE_RUN_PIXEL_FRAMES // (width * height))


def chunk_plan(method: str, operation: str, frames: int, width: int = 736, height: int = 1280,
               multiplier: int = 2, cuts: list[int] | tuple = ()) -> list[dict]:
    """The chunks of a long clip ({start, count, borrow, cut}); empty when one run covers it and there is no cut. A RIFE xN run holds N/2
    times the frames of a x2 run in RAM, so its chunks are sized from the one measured x5 run (issue #52: 124 frames at
    1632x928). Smoothing never crosses a cut (issue #43): every shot is chunked on its own, and the chunk that ends a
    shot is marked "cut" (it borrows nothing; its gap holds its last frame)."""
    size = single_run_frames(method, width, height)
    if size is not None and operation == "interpolate" and multiplier > 2:
        # anchored to the measured RIFE x5 run: 124 frames at 1632x928 in one run (~50 at 2560x1440)
        size = max(8, RIFE_HIGH_MAX_FRAMES * RIFE_HIGH_MAX_PIXELS * RIFE_HIGH_MULTIPLIER // (width * height * multiplier))
    cuts = sorted(c for c in cuts if 0 < c < frames) if operation == "interpolate" else []
    if size is None:               # Visual Enhancer streams any length: one chunk per shot, only when there are cuts
        if not cuts:
            return []
        size = frames + 1
    if frames <= size and not cuts:
        return []
    if operation == "interpolate":
        size -= 1                                   # a chunk also reads the next chunk's first frame
    chunks, edges = [], [0, *cuts, frames]
    for shot_start, shot_end in zip(edges, edges[1:]):
        length = shot_end - shot_start
        pieces = -(-length // size)                 # as few chunks as possible, of even length
        even = -(-length // pieces)
        start = shot_start
        while start < shot_end:
            count = min(even, shot_end - start)
            ends_shot = start + count >= shot_end
            chunk = {"start": start, "count": count, "borrow": operation == "interpolate" and not ends_shot}
            if ends_shot and shot_end < frames:
                chunk["cut"] = True
            chunks.append(chunk)
            start += count
    return chunks


def chunk_keep(options: dict, chunk: dict) -> int:
    """How many output frames of a chunk go into the joined clip.

    Upscale: one per input frame. RIFE/FILM give 2n-1 frames for n inputs: a chunk that borrowed the next frame keeps
    2n (through the seam midpoint), the last chunk keeps all 2n-1. FSR 3 gives 2n (it also adds one after the last
    frame): keep 2n, so the whole clip ends like a single FSR 3 run. A chunk that ends a shot (issue #43) keeps 2n
    too: its 2n-1 frames plus its last frame held where the ghost frame would have been."""
    n = chunk["count"]
    if options["operation"] == "upscale" or options["method"] == "fsr3":
        return n if options["operation"] == "upscale" else 2 * n
    multiplier = int(options.get("multiplier") or 2)    # RIFE xN: (n - 1) * N + 1 frames, N per input through a seam
    return multiplier * n if chunk["borrow"] or chunk.get("cut") else multiplier * (n - 1) + 1


def probe_video(path: Path) -> dict:
    """Width, height, frame count, frame rate, duration and whether there is sound."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,width,height,r_frame_rate,nb_frames:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise ValueError("The source video could not be read")
    data = json.loads(out.stdout)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not video:
        raise ValueError("The source has no video stream")
    fps = float(Fraction(video.get("r_frame_rate") or "0/1")) if video.get("r_frame_rate") else 0.0
    duration = float(data.get("format", {}).get("duration") or 0)
    frames = int(video.get("nb_frames") or round(duration * fps))
    return {"width": int(video["width"]), "height": int(video["height"]), "fps": fps, "frames": frames,
            "duration": duration, "audio": any(s.get("codec_type") == "audio" for s in data.get("streams", []))}


def upscale_size(width: int, height: int, long_side: int) -> tuple[int, int]:
    """Standard 16:9 / 9:16 size when the source is close to it; otherwise its own shape on multiples of 16."""
    landscape = width >= height
    standard = 16 / 9 if landscape else 9 / 16
    if abs((width / height) / standard - 1) <= STANDARD_RATIO_TOLERANCE:
        short = long_side * 9 // 16
        return (long_side, short) if landscape else (short, long_side)
    scale = long_side / max(width, height)
    return (round(width * scale / 16) * 16, round(height * scale / 16) * 16)


def crop_percent(width: int, height: int, target_width: int, target_height: int) -> float:
    """How much of the source the center crop removes to reach the target's shape."""
    ratio = (width / height) / (target_width / target_height)
    return round((1 - min(ratio, 1 / ratio)) * 100, 1)


def post_warnings(method: str, width: int, height: int, fps: float) -> list[str]:
    """Where a request goes past what the lab measured (user decision 2026-11-29: warn, never refuse)."""
    warnings = []
    if method in MAX_SOURCE and width * height > MAX_SOURCE[method][0]:
        warnings.append(f"{METHOD_LABELS[method]} was measured on sources up to {MAX_SOURCE[method][1]}; this one is "
                        f"{width}x{height}" + (" (FILM spilled past 10 GB at 2560x1456)" if method == "film" else ""))
    if fps > INTERPOLATE_MAX_FPS:
        warnings.append(f"measured on 24 and 30 fps sources; this one is {fps:g} fps")
    return warnings


def plan_post_process(source: dict, operation: str, method: str, long_side: int | None = None,
                      fps_target: int | None = None, cuts: list[int] | None = None) -> dict:
    """Plan the request and return the stored options (raises ValueError only for impossible requests). User decision
    2026-11-29: no size, frame-rate or length limits on upscaling and smoothing; long or big clips run in chunks
    inside the job, and what goes past the lab's measurements is recorded as warnings."""
    if operation not in METHODS:
        raise ValueError("Choose upscale or interpolate")
    if method not in METHODS[operation]:
        raise ValueError(f"{operation.capitalize()} supports: " + ", ".join(METHOD_LABELS[m] for m in METHODS[operation]))
    width, height, frames, fps = source["width"], source["height"], source["frames"], source["fps"]
    if fps <= 0:
        raise ValueError("The source has no frame rate")
    options = {"operation": operation, "method": method, "source_width": width, "source_height": height,
               "source_frames": frames, "source_fps": round(fps, 3), "source_duration": round(source["duration"], 3),
               "audio": bool(source["audio"])}
    warnings = post_warnings(method, width, height, fps)
    if warnings:
        options["warnings"] = warnings
    cuts = [c for c in (cuts or []) if 0 < c < frames] if operation == "interpolate" and method in CUT_METHODS else []
    if cuts:
        options["cuts"] = cuts            # issue #43: each shot is smoothed on its own
    if fps_target is not None:
        return _plan_rife_high_fps(options, operation, method, fps_target)
    chunks = chunk_plan(method, operation, frames, width, height, cuts=cuts)
    if chunks:
        options["chunks"] = chunks
    if operation == "interpolate":
        # FrameInterpolate adds a frame between each pair; FSR 3 also generates one after the last frame.
        options.update(width=width, height=height, fps=round(fps * 2, 3),
                       frames=frames * 2 if method == "fsr3" else frames * 2 - 1)
    else:
        if long_side not in UPSCALE_LONG_SIDES:
            raise ValueError("Upscale targets: long side 1920 or 2560")
        target = upscale_size(width, height, long_side)
        if target[0] <= width or target[1] <= height:
            raise ValueError(f"The source ({width}x{height}) is already at least that size")
        options.update(width=target[0], height=target[1], fps=round(fps, 3), frames=frames, long_side=long_side,
                       crop_percent=crop_percent(width, height, *target))
    return options


def rife_high_steps(fps: float, target: int) -> tuple[int, int | None]:
    """RIFE multiplier and frame step that turn `fps` into exactly `target` (24 -> 120: x5 every frame; 24 -> 60: x5
    every second frame, as tested in issue #52; 30 -> 60: x2). Without an exact pair up to x8, the multiplier that
    reaches the target and None: the result is then resampled to the target rate."""
    for multiplier in range(2, 9):
        step = fps * multiplier / target
        if step >= 1 and abs(step - round(step)) < 0.01:
            return multiplier, round(step)
    return max(2, min(8, -(-int(target) // max(1, int(fps))))), None


def _plan_rife_high_fps(options: dict, operation: str, method: str, fps_target: int) -> dict:
    """RIFE xN to 60 or 120 fps (issue #52: 24 fps clips up to 5.2 s at 1632x928 tested, x5). User decision 2026-11-29:
    any source rate, length and size; long or big clips run in chunks sized for the multiplier."""
    if operation != "interpolate" or method != "rife":
        raise ValueError("60 and 120 fps are RIFE smoothing options")
    if fps_target not in RIFE_HIGH_FPS:
        raise ValueError("Choose 60 or 120 fps")
    width, height = options["source_width"], options["source_height"]
    frames, fps = options["source_frames"], options["source_fps"]
    if fps >= fps_target:
        raise ValueError(f"The clip is already {fps:g} fps")
    multiplier, keep_every = rife_high_steps(fps, fps_target)
    tested = (abs(fps - RIFE_HIGH_SOURCE_FPS) <= 0.01 and frames <= RIFE_HIGH_MAX_FRAMES
              and width * height <= RIFE_HIGH_MAX_PIXELS)
    if not tested:
        options.setdefault("warnings", []).append(
            "60 and 120 fps were measured on 24 fps clips of up to 5.2 s at 1632x928")
    produced = (frames - 1) * multiplier + 1
    graph_fps = round(fps * multiplier, 3)
    options.update(width=width, height=height, fps=float(fps_target), fps_target=fps_target, multiplier=multiplier,
                   graph_fps=graph_fps, keep_every=keep_every or 0,
                   frames=-(-produced // keep_every) if keep_every else round(produced * fps_target / graph_fps))
    chunks = chunk_plan(method, operation, frames, width, height, multiplier, options.get("cuts") or ())
    if chunks:
        options["chunks"] = chunks
    return options


def needs_rate_step(options: dict) -> bool:
    """Whether the smoothed clip still needs its rate step to reach 60 / 120 fps (decimate_command)."""
    return bool(options.get("fps_target")) and float(options.get("graph_fps") or 0) != float(options["fps"])


def decimate_command(options: dict, source: Path, out: Path) -> list[str]:
    """FFmpeg command that brings the RIFE xN clip to the target rate: every `keep_every`-th frame (exact), or a
    resample to the target when no exact step exists (CPU only; sound copied)."""
    every, fps = int(options.get("keep_every") or 0), float(options["fps"])
    rate = f"select='not(mod(n,{every}))',setpts=N/({fps:g}*TB)" if every else f"fps={fps:g}"
    command = ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-vf",
               rate, "-r", f"{fps:g}", "-fps_mode", "cfr",
               "-c:v", "libx264", "-crf", "12", "-preset", "medium", "-pix_fmt", "yuv420p"]
    command += ["-c:a", "copy"] if options.get("audio") else ["-an"]
    return [*command, "-movflags", "+faststart", str(out)]


def chunk_cut_command(options: dict, chunk: dict, source: Path, out: Path) -> list[str]:
    """FFmpeg command for one chunk's frames (plus the next chunk's first frame when it borrows one), at the source's
    own frame rate. Without the explicit rate FFmpeg fell back to 25 fps and duplicated frames (145 -> 150), so the
    smoothed chunks drifted away from the source (2026-11-09)."""
    fps = f"{float(options['source_fps']):g}"
    end = chunk["start"] + chunk["count"] + int(chunk["borrow"])
    return ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-an", "-vf",
            f"trim=start_frame={chunk['start']}:end_frame={end},setpts=N/({fps})/TB", "-r", fps,
            "-fps_mode", "cfr", "-c:v", "libx264", "-crf", "10", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            str(out)]


def chunk_join_command(options: dict, parts: list[Path], source: Path, output: Path) -> list[str]:
    """FFmpeg command that joins processed chunks: each chunk's kept frames in order, at the target frame rate,
    cropped to the target for RTX VSR (VE renders at the source's shape), with the source's own sound."""
    fps = float(options.get("graph_fps") or options["fps"])   # 60 / 120 fps: joined at the RIFE rate, stepped after
    keeps = [chunk_keep(options, chunk) for chunk in options["chunks"]]
    crop = ""
    if options["method"] == "rtx":
        width, height = options["width"], options["height"]
        crop = f",crop={width}:{height}:(iw-{width})/2:(ih-{height})/2,setsar=1"
    multiplier = int(options.get("multiplier") or 2)
    # a chunk that ends a shot (issue #43) holds its last frame for the frames that would have blended into the next
    hold = [f"tpad=stop_mode=clone:stop={multiplier - 1}," if chunk.get("cut") and options["method"] != "fsr3" else ""
            for chunk in options["chunks"]]   # FSR 3 already ends each shot on a copy of its last frame
    graph = [f"[{i}:v]{hold[i]}trim=start_frame=0:end_frame={keep},setpts=PTS-STARTPTS[v{i}]"
             for i, keep in enumerate(keeps)]
    graph.append("".join(f"[v{i}]" for i in range(len(parts)))
                 + f"concat=n={len(parts)}:v=1:a=0,setpts=N/({fps})/TB{crop}[v]")
    command = ["ffmpeg", "-v", "error", "-y"]
    for part in parts:
        command += ["-i", str(part)]
    if options.get("audio"):
        command += ["-i", str(source)]
    command += ["-filter_complex", ";".join(graph), "-map", "[v]", "-r", f"{fps:g}", "-fps_mode", "cfr",
                "-c:v", "libx264", "-crf", "12", "-preset", "medium", "-pix_fmt", "yuv420p"]
    if options.get("audio"):
        command += ["-map", f"{len(parts)}:a:0", "-c:a", "copy", "-t", f"{sum(keeps) / fps:.4f}"]
    return [*command, "-movflags", "+faststart", str(output)]


# Issue #119: ComfyUI's SaveVideo re-encodes sound with FFmpeg's built-in AAC encoder at its default rate. On some quiet
# stereo sound that encoder fails its own check ("Assertion diff >= 0 && diff <= 120 failed at libavcodec/aacenc.c") and
# aborts the whole ComfyUI process: lab H3 detail jobs 6fd9bcdd and f793f4d9 hung that way on 2026-12-20, and the same
# clip aborts on the CPU at the default rate but not at 320k or with the fast coder. Graphs that only pass the source's
# own sound through therefore save the picture alone, and the bridge puts the source's sound back with these commands.
def source_sound_commands(video: Path, source: Path, out: Path, seconds: float) -> list[list[str]]:
    """The processed picture with the source's sound, in the order to try: the sound copied as it is (no encoder at all),
    then re-encoded at the bridge's 320k when the MP4 cannot hold it as it is, then with the fast AAC coder."""
    base = ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(source), "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-t", f"{seconds:.6f}"]
    tail = ["-movflags", "+faststart", str(out)]
    return [[*base, "-c:a", "copy", *tail],
            [*base, "-c:a", "aac", "-b:a", "320k", *tail],
            [*base, "-c:a", "aac", "-aac_coder", "fast", "-b:a", "320k", *tail]]


def uses_visual_enhancer(options: dict) -> bool:
    return options.get("method") in VISUAL_ENHANCER_METHODS


def visual_enhancer_size(options: dict) -> tuple[int, int]:
    """RTX VSR output size with the source's own shape.

    VE stretches to whatever --size it gets, so it renders at the source's shape and the finishing FFmpeg pass
    center-crops to the target, the same way the ComfyUI upscalers do (ImageScale crop=center).
    """
    width, height = options["source_width"], options["source_height"]
    scale = max(options["width"] / width, options["height"] / height)
    return (max(options["width"], round(width * scale / 2) * 2), max(options["height"], round(height * scale / 2) * 2))


def visual_enhancer_command(cli: Path, options: dict, source: Path, output: Path) -> list[str]:
    """VE_CLI arguments for one job (the lab runs used exactly these engines and flags)."""
    if options["method"] == "rtx":
        width, height = visual_enhancer_size(options)
        action = ["upscale", str(source), "--engine", "rtx", "--size", f"{width}x{height}"]
    elif options["method"] == "fsr3":
        action = ["interpolate", str(source), "--interpolator", "fsr3", "--multiplier", "2"]
    else:
        raise ValueError(f"{options['method']} is not a Visual Enhancer method")
    # "best" is visually lossless and a third of "max"; the finishing pass re-encodes at the app's CRF 12 anyway.
    return [str(cli), *action, "-o", str(output), "--codec", "h264", "--container", "mp4", "--quality", "best",
            "--json"]


def spare_frames_command(source: Path, out: Path, frames: int, fps: float, spare: int = RTX_SPARE_FRAMES) -> list[str]:
    """FFmpeg command for `frames` frames of the clip followed by `spare` spare frames: its last frames played backwards
    (the last frame held when the clip is too short for that), video only, at the clip's own rate (issue #108)."""
    rate = f"{float(fps):g}"
    spare = max(0, int(spare))
    if spare and frames - 1 >= spare:
        graph = (f"[0:v]trim=end_frame={frames},setpts=PTS-STARTPTS,split[a][b];"
                 f"[b]trim=start_frame={frames - 1 - spare}:end_frame={frames - 1},setpts=PTS-STARTPTS,reverse[r];"
                 f"[a][r]concat=n=2:v=1:a=0,setpts=N/({rate})/TB[v]")
    else:
        graph = (f"[0:v]trim=end_frame={frames},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop={spare},"
                 f"setpts=N/({rate})/TB[v]")
    return ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-filter_complex", graph, "-map", "[v]", "-an",
            "-r", rate, "-fps_mode", "cfr", "-frames:v", str(frames + spare),
            "-c:v", "libx264", "-crf", "10", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(out)]


def visual_enhancer_finish_command(options: dict, rendered: Path, source: Path, output: Path) -> list[str]:
    """Crop to the target size, encode like SaveVideo (H.264 CRF 12) and copy the source's original sound.

    VE re-encodes the sound at a lower bitrate, so its audio track is dropped in favour of the source's. RTX VSR ran on
    the clip plus spare frames (issue #108): the result is trimmed back to exactly the source's frames, holding the last
    frame if VE still came back short.
    """
    width, height = options["width"], options["height"]
    vf = f"crop={width}:{height}:(iw-{width})/2:(ih-{height})/2,setsar=1"
    frames = int(options.get("source_frames") or 0)
    exact = options["method"] == "rtx" and frames > 0
    rate = f"{float(options.get('source_fps') or options.get('fps') or 24):g}"
    if exact:
        vf = f"tpad=stop_mode=clone:stop={RTX_SPARE_FRAMES},trim=end_frame={frames},setpts=N/({rate})/TB," + vf
    command = ["ffmpeg", "-v", "error", "-y", "-i", str(rendered)]
    if options.get("audio"):
        command += ["-i", str(source)]
    command += ["-map", "0:v:0", "-vf", vf]
    if exact:
        command += ["-r", rate, "-fps_mode", "cfr", "-frames:v", str(frames)]
    command += ["-c:v", "libx264", "-crf", "12", "-preset", "medium", "-pix_fmt", "yuv420p"]
    if options.get("audio"):
        command += ["-map", "1:a:0", "-c:a", "copy"]
        command += ["-t", f"{frames / float(rate):.6f}"] if exact else ["-shortest"]
    return [*command, "-movflags", "+faststart", str(output)]


def post_node_classes(options: dict) -> set[str]:
    if options["method"] == H3_EDIT:
        return edit_node_classes(options)
    if options["method"] == LTX_UPSCALE:
        return LTX_UPSCALE_NODE_CLASSES
    if options["method"] == H3_DETAIL:
        lora_node = "LoraLoaderModelOnly" if options["chain"] == "pika" else "MiniMaxH3TurboLoRA"
        return H3_DETAIL_NODE_CLASSES | {lora_node}
    classes = {"LoadVideo", "GetVideoComponents", "CreateVideo", "SaveVideo"}
    if options["method"] in INTERPOLATION_MODELS:
        classes |= {"FrameInterpolationModelLoader", "FrameInterpolate"}
    else:
        classes.add("ImageScale")
        if options["method"] == "gan":
            classes |= {"UpscaleModelLoader", "ImageUpscaleWithModel"}
    return classes


def post_model_files(options: dict) -> list[tuple[str, str]]:
    """(models subfolder, filename) the job needs."""
    if options["method"] in INTERPOLATION_MODELS:
        return [("frame_interpolation", INTERPOLATION_MODELS[options["method"]])]
    if options["method"] in UPSCALE_MODELS:
        return [("upscale_models", UPSCALE_MODELS[options["method"]])]
    return []


def post_process_workflow(options: dict, video_name: str, prefix: str) -> dict:
    """The ComfyUI graph for one post-process job, saved under the job's prefix with the source's sound."""
    g = {"1": {"class_type": "LoadVideo", "inputs": {"file": video_name}},
         "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}}}
    frames, fps = ["2", 0], ["2", 2]
    method = options["method"]
    if method in INTERPOLATION_MODELS:
        g["10"] = {"class_type": "FrameInterpolationModelLoader", "inputs": {"model_name": INTERPOLATION_MODELS[method]}}
        g["11"] = {"class_type": "FrameInterpolate", "inputs": {"interp_model": ["10", 0], "images": frames,
                                                                "multiplier": int(options.get("multiplier", 2))}}
        # x5 runs at 120 fps; the 60 fps choice keeps every second frame afterwards (decimate_command)
        frames, fps = ["11", 0], float(options.get("graph_fps", options["fps"]))
    else:
        if method == "gan":
            g["10"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALE_MODELS["gan"]}}
            g["11"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["10", 0], "image": frames}}
            frames = ["11", 0]
        g["12"] = {"class_type": "ImageScale", "inputs": {"image": frames, "upscale_method": "lanczos",
                                                         "width": options["width"], "height": options["height"],
                                                         "crop": "center"}}
        frames = ["12", 0]
    # saved without sound; the bridge copies the source's sound back (issue #119, source_sound_commands)
    g["30"] = {"class_type": "CreateVideo", "inputs": {"images": frames, "fps": fps}}
    g["31"] = {"class_type": "SaveVideo", "inputs": {"video": ["30", 0], "filename_prefix": prefix, "format": "mp4",
                                                     "format.codec": "h264", "format.codec.encoding": "re-encode",
                                                     "format.codec.encoding.crf": 12.0}}
    return g


# --- H3 detail (issue #50, any video since #69) ------------------------------------------------------------------
# A short second H3 pass over an upscaled clip (measured on RTX VSR 1920 clips) redraws real detail (fabric, skin, eyes, hair, background) with the
# source clip's own prompt and model, through bbaudio-2025/Comfyui-MMH3-UltimateUpscale (time chunks, audio carried
# through). Lab A/B on the RTX 3080 10 GB, 2026-11-10 (D:/h3-omnilab/tests/h3_detail_pass/RESULTS.md); the user rated
# every one of these good: Missed Bus face and The Package rooftop jump (Singularity Pika flow, 1632x928, 124 frames,
# ~332 s), The Last Fold (Pika flow, 1024x576 -> 1920x1080, two hard cuts, 345 frames, ~900 s, peak RAM 61 GB) and a
# Turbo v4 lip-sync clip (928x1632 -> 1080x1920, 107 frames, ~275 s). Peak VRAM 9.5-9.7 GB in every run.
H3_DETAIL = "h3detail"
# Explicit sigmas (er_sde): a BasicScheduler "denoise" at shift 6 starts much higher (0.40 -> 0.774), which redrew mouths.
H3_DETAIL_LEVELS = {
    "s30": ("0.3, 0.15, 0.0", "light, 0.30"),
    "s45": ("0.45, 0.2, 0.0", "medium, 0.45"),
    "s60": ("0.6, 0.3, 0.0", "strong, 0.60"),
    "s60x3": ("0.6, 0.4, 0.2, 0.0", "strong, 0.60, 3 steps"),
    "s75x3": ("0.75, 0.5, 0.25, 0.0", "strongest, 0.75, 3 steps"),   # painted patterns start to change
}
H3_DETAIL_FPS = 24.0                             # H3's rate; other clips are converted (issue #69)
H3_DETAIL_MAX_FRAMES = 362                       # longest measured: The Last Fold, 15 s (peak RAM 61 GB of 64); a warning
H3_DETAIL_CHUNK = (68, 17, 0.99)                 # time chunk, overlap (frames), frame-0 anchor strength
H3_DETAIL_SEED_MOD = 2 ** 50


# User decision 2026-11-24 (issue #69): H3 detail is an independent tool with no conditions. Any finished video (any
# engine, mode, size, length or upload) is accepted and fitted automatically; the sheet warns where it will be slow
# instead of refusing. Do not re-add the RTX-1920 / tested-source limits. Measured on the RTX 3080 10 GB: 1920x1080
# fits (9.5-9.7 GB); larger frames spill into system RAM (very slow); 362 frames peaked at 61 GB RAM of 64.
H3_DETAIL_WARN_LONG_SIDE = 1920
H3_DETAIL_WARN_FRAMES = H3_DETAIL_MAX_FRAMES
H3_DETAIL_DEFAULT_PROMPT = ("Keep this video exactly as it is: the same people, faces, expressions, clothes, places, "
                            "motion, camera and sound, with sharper, natural fine detail.")


def h3_detail_chain(source: dict | None) -> tuple[str, str]:
    """The model chain for the detail pass: Turbo v4 for Turbo v4 lip-sync clips (as tested), the Pika flow (FL2VA int8
    + Pika Flex LoRA) for everything else; the second value says when the source is not one of the tested kinds."""
    source = source or {}
    engine, mode = source.get("engine"), source.get("mode")
    if engine == "turbo" and (source.get("turbo_profile") or "v1") == "v4" and mode == "lip_sync":
        return "turbo_v4", ""
    try:
        skin = json.loads(source.get("skin_options_json") or "{}")
    except json.JSONDecodeError:
        skin = {}
    pika = (engine == "pika" and source.get("workflow_variant") != "turbo4") or (
        engine == "singularity" and skin.get("speed_lora") == "pika" and skin.get("model") == "base")
    if pika and mode == "opening":
        return "pika", ""
    return "pika", "the Pika flow is used; it was tested on Pika-flow opening-frame and Turbo v4 lip-sync clips"


def h3_detail_frames(frames: int) -> int:
    """H3 needs 17n+5 frames: the fewest such frames that hold the whole clip. Issue #108: the clip is padded up to it
    (its last frames played backwards) and the result trimmed back, instead of losing its end (121 -> 107 frames)."""
    return -(-(frames - 5) // 17) * 17 + 5 if frames >= 5 else 0


def h3_detail_warnings(width: int, height: int, frames: int, fps: float, note: str = "") -> list[str]:
    warnings = []
    if max(width, height) > H3_DETAIL_WARN_LONG_SIDE:
        warnings.append(f"{width}x{height} is above {H3_DETAIL_WARN_LONG_SIDE} on the long side: it does not fit in "
                        "10 GB of VRAM and spills into system RAM, so it runs very slowly")
    if frames > H3_DETAIL_WARN_FRAMES:
        warnings.append(f"{frames} frames is longer than the 15 s ({H3_DETAIL_WARN_FRAMES} frames) that were measured; "
                        "system RAM gets tight (61 GB of 64 at 15 s)")
    if abs(fps - H3_DETAIL_FPS) > 0.01:
        warnings.append(f"the {fps:g} fps clip is converted to 24 fps (H3's rate)")
    if note:
        warnings.append(note)
    return warnings


def plan_h3_detail(clip: dict, original: dict | None, level: str | None, prompt: str | None = None) -> dict:
    """Options for an H3 detail pass over any video (issue #69): `clip` is the probe of the video to detail,
    `original` the generation job it comes from when the app knows it (prompt and model chain), `prompt` an optional
    prompt typed in the sheet. Only an unknown strength or a clip too short for H3 (under 5 frames) is refused."""
    if level not in H3_DETAIL_LEVELS:
        raise ValueError("Choose a detail strength: " + ", ".join(label for _, label in H3_DETAIL_LEVELS.values()))
    chain, note = h3_detail_chain(original)
    width, height, fps = clip["width"], clip["height"], float(clip["fps"] or H3_DETAIL_FPS)
    convert = abs(fps - H3_DETAIL_FPS) > 0.01
    frames = round(float(clip["duration"]) * H3_DETAIL_FPS) if convert else int(clip["frames"])
    keep = h3_detail_frames(frames)   # padded length H3 runs at; the result is trimmed back to `frames`
    if keep < 5:
        raise ValueError("The clip is too short for H3 (it needs at least 5 frames)")
    text = (prompt or "").strip() or ((original or {}).get("prompt") or "").strip() or H3_DETAIL_DEFAULT_PROMPT
    sigmas, label = H3_DETAIL_LEVELS[level]
    return {"operation": "upscale", "method": H3_DETAIL, "detail": level, "detail_label": label, "sigmas": sigmas,
            "chain": chain, "prompt": text, "original_job_id": (original or {}).get("id"),
            "source_width": width, "source_height": height, "source_frames": int(clip["frames"]),
            "source_fps": round(fps, 3), "source_duration": round(float(clip["duration"]), 3),
            "audio": bool(clip["audio"]), "width": width, "height": height, "fps": H3_DETAIL_FPS, "frames": keep,
            "out_frames": frames, "pad_frames": keep - frames, "trimmed_frames": 0, "convert_fps": convert, "long_side": max(width, height),
            "crop_percent": 0.0, "warnings": h3_detail_warnings(width, height, keep, fps, note)}


def h3_detail_input_command(options: dict, source: Path, out: Path) -> list[str]:
    """Copy the clip for the job at 24 fps, padded up to the 17n+5 frames H3 takes (issue #108): the clip's frames, then
    its last frames played backwards (the last frame held when the clip is too short for that). The sound is padded
    with silence to the same length; a clip without sound gets a silent track, because the graph encodes the sound too."""
    frames, fps = options["frames"], float(options["fps"])
    keep = int(options.get("out_frames") or frames)
    pad = frames - keep
    rate = f"{fps:g}"
    head = f"[0:v]{'fps=' + rate + ',' if options.get('convert_fps') else ''}trim=end_frame={keep},setpts=PTS-STARTPTS"
    if pad <= 0:
        graph = f"{head},setpts=N/({rate})/TB[v]"
    elif keep - 1 >= pad:
        graph = (f"{head},split[a][b];[b]trim=start_frame={keep - 1 - pad}:end_frame={keep - 1},"
                 f"setpts=PTS-STARTPTS,reverse[r];[a][r]concat=n=2:v=1:a=0,setpts=N/({rate})/TB[v]")
    else:
        graph = f"{head},tpad=stop_mode=clone:stop={pad},setpts=N/({rate})/TB[v]"
    command = ["ffmpeg", "-v", "error", "-y", "-i", str(source)]
    if options.get("audio"):
        graph += ";[0:a]apad[a]"
    else:
        command += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    command += ["-filter_complex", graph, "-map", "[v]", "-map", "[a]" if options.get("audio") else "1:a",
                "-r", rate, "-fps_mode", "cfr", "-frames:v", str(frames), "-t", f"{frames / fps:.6f}",
                "-c:v", "libx264", "-crf", "8", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k"]
    return [*command, "-movflags", "+faststart", str(out)]


def h3_detail_trim_command(options: dict, video: Path, out: Path) -> list[str]:
    """Issue #108: the detailed clip back to the source's own frame count (the padded frames cut off), sound kept."""
    frames, fps = int(options.get("out_frames") or options["frames"]), float(options["fps"])
    command = ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-map", "0:v:0", "-vf",
               f"trim=end_frame={frames},setpts=N/({fps:g})/TB", "-r", f"{fps:g}", "-fps_mode", "cfr",
               "-frames:v", str(frames), "-c:v", "libx264", "-crf", "12", "-preset", "medium", "-pix_fmt", "yuv420p"]
    command += ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "320k", "-t", f"{frames / fps:.6f}"] if options.get("audio") else ["-an"]
    return [*command, "-movflags", "+faststart", str(out)]


def h3_detail_prompt(options: dict) -> str:
    """The source prompt, without the People LoRA trigger line (that LoRA is not part of the pass)."""
    lines = (options.get("prompt") or "").strip().splitlines()
    while lines and lines[0].strip().lower() == "r34l1sm":
        lines.pop(0)
    return "\n".join(lines).strip()


def h3_detail_workflow(options: dict, video_name: str, prefix: str, seed: int) -> dict:
    """The lab graph: RTX clip -> 32-px grid -> H3 video/audio encode -> MMH3 Ultimate Upscale with the source's prompt
    and model (int8 kitchen attention, frame 0 as the first frame, er_sde, explicit sigmas, time chunks) -> tiled
    decode -> back to the RTX size, with the clip's own sound, CRF 12."""
    out_w, out_h, frames = options["width"], options["height"], options["frames"]
    w, h = -(-out_w // 32) * 32, -(-out_h // 32) * 32
    chunk, overlap, anchor = H3_DETAIL_CHUNK
    g = {"1": {"class_type": "LoadVideo", "inputs": {"file": video_name}},
         "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
         "3": {"class_type": "ImageScale", "inputs": {"image": ["2", 0], "upscale_method": "lanczos", "width": w,
                                                      "height": h, "crop": "disabled"}},
         "4": {"class_type": "VAELoader", "inputs": {"vae_name": FUSED_VIDEO_VAE}},
         "5": {"class_type": "VAELoader", "inputs": {"vae_name": AUDIO_VAE}},
         "6": {"class_type": "VAEEncode", "inputs": {"pixels": ["3", 0], "vae": ["4", 0]}},
         "7": {"class_type": "VAEEncodeAudio", "inputs": {"audio": ["2", 1], "vae": ["5", 0]}},
         "8": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": ["6", 0], "audio_latent": ["7", 0]}},
         "9": {"class_type": "ImageFromBatch", "inputs": {"image": ["3", 0], "batch_index": 0, "length": 1}},
         "10": {"class_type": "CLIPLoader", "inputs": {"clip_name": TEXT_ENCODER, "type": "minimax", "device": "default"}},
         "11": {"class_type": "MiniMaxH3ImageToVideo", "inputs": {
             "clip": ["10", 0], "vae": ["4", 0], "prompt": h3_detail_prompt(options), "width": w, "height": h,
             "length": frames, "first_frame": ["9", 0]}},
         "20": {"class_type": "UNETLoader", "inputs": {"unet_name": FL2VA_MODEL, "weight_dtype": "default"}}}
    if options["chain"] == "pika":
        g["21"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["20", 0], "lora_name": PIKA_FL2VA_LORA,
                                                                   "strength_model": 1.0}}
    else:
        g["21"] = {"class_type": "MiniMaxH3TurboLoRA", "inputs": {"model": ["20", 0], "lora_name": TURBO_LORAS["v4"],
                                                                  "strength": 1.0, "low_vram": True}}
    g["22"] = {"class_type": "ModelAttentionBackend", "inputs": {"model": ["21", 0], "attention": "comfy kitchen attention"}}
    g["30"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": int(seed) % H3_DETAIL_SEED_MOD}}
    g["31"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "er_sde"}}
    g["32"] = {"class_type": "ManualSigmas", "inputs": {"sigmas": options["sigmas"]}}
    g["33"] = {"class_type": "MMH3TemporalSplitParams", "inputs": {"chunk_length": chunk, "temporal_overlap": overlap,
                                                                   "anchor_strength": anchor}}
    g["40"] = {"class_type": "MMH3UltimateUpscale", "inputs": {
        "model": ["22", 0], "conditioning": ["11", 0], "latent": ["8", 0], "noise": ["30", 0], "sampler": ["31", 0],
        "sigmas": ["32", 0], "cfg": 1.0, "temporal_split_param": ["33", 0]}}
    g["41"] = {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["40", 0], "vae": ["4", 0], "tile_size": 512,
                                                          "overlap": 64, "temporal_size": 64, "temporal_overlap": 8}}
    g["42"] = {"class_type": "ImageScale", "inputs": {"image": ["41", 0], "upscale_method": "lanczos", "width": out_w,
                                                      "height": out_h, "crop": "disabled"}}
    # saved without sound; the bridge copies the source's sound back (issue #119, source_sound_commands)
    g["43"] = {"class_type": "CreateVideo", "inputs": {"images": ["42", 0], "fps": float(options["fps"])}}
    g["44"] = {"class_type": "SaveVideo", "inputs": {"video": ["43", 0], "filename_prefix": prefix, "format": "mp4",
                                                     "format.codec": "h264", "format.codec.encoding": "re-encode",
                                                     "format.codec.encoding.crf": 12.0}}
    return g


H3_DETAIL_NODE_CLASSES = {
    "LoadVideo", "GetVideoComponents", "ImageScale", "VAELoader", "VAEEncode", "VAEEncodeAudio", "LTXVConcatAVLatent",
    "ImageFromBatch", "CLIPLoader", "MiniMaxH3ImageToVideo", "UNETLoader", "ModelAttentionBackend", "RandomNoise",
    "KSamplerSelect", "ManualSigmas", "MMH3TemporalSplitParams", "MMH3UltimateUpscale", "VAEDecodeTiled",
    "CreateVideo", "SaveVideo",
}


def post_required_files(options: dict) -> list[Path]:
    """Every model file the job needs, as full paths."""
    if options["method"] == H3_EDIT:
        return edit_required_files(options)
    if options["method"] == LTX_UPSCALE:
        return [MODELS / folder / name for folder, name in LTX_UPSCALE_FILES]
    if options["method"] == H3_DETAIL:
        lora = (SKIN_MODELS / "loras" / PIKA_FL2VA_LORA if options["chain"] == "pika"
                else MODELS / "loras" / TURBO_LORAS["v4"])
        return [MODELS / "diffusion_models" / FL2VA_MODEL, lora, MODELS / "text_encoders" / TEXT_ENCODER,
                MODELS / "vae" / FUSED_VIDEO_VAE, MODELS / "vae" / AUDIO_VAE]
    return [MODELS / folder / name for folder, name in post_model_files(options)]


def post_title(options: dict, source_prompt: str) -> str:
    if options["method"] == H3_EDIT:
        return edit_title(options, source_prompt)
    label = METHOD_LABELS[options["method"]]
    if options["method"] in (H3_DETAIL, LTX_UPSCALE):
        head = f"{label} ({options['detail_label']}) · {options['width']}x{options['height']}"
        return f"{head} · {source_prompt.strip()[:160]}"
    if options["operation"] == "interpolate":
        times = "x5" if options.get("multiplier") == 5 else "2x"
        head = f"{label} {times} · {options['source_fps']:g} -> {options['fps']:g} fps"
    else:
        head = f"{label} upscale · {options['source_width']}x{options['source_height']} -> {options['width']}x{options['height']}"
    return f"{head} · {source_prompt.strip()[:160]}"


UPLOAD_TYPES = {"video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm", "video/x-matroska": ".mkv"}
UPLOAD_MAX_BYTES = 500 * 1024 * 1024
UPLOAD_MAX_SECONDS = 600.0   # user decision 2026-11-29: long clips run in chunks; was 60 s


def prepare_upload(raw: Path, target: Path) -> dict:
    """Re-encode an uploaded video to what LoadVideo reads reliably and probe it.

    Phone clips often carry a rotation flag, a variable frame rate or HEVC; FFmpeg applies the rotation, makes the
    frame rate constant and writes near-lossless H.264 (CRF 10) with AAC sound, so the job sees what the user sees.
    """
    first = probe_video(raw)
    if first["duration"] > UPLOAD_MAX_SECONDS:
        raise ValueError(f"The video is {first['duration']:.0f} s; upload clips of up to {UPLOAD_MAX_SECONDS:.0f} s")
    out = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-map", "0:v:0", "-map", "0:a:0?",
                          "-c:v", "libx264", "-crf", "10", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                          "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-fps_mode", "cfr",
                          "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(target)],
                         capture_output=True, text=True, timeout=600)
    if out.returncode:
        target.unlink(missing_ok=True)
        raise ValueError("The video could not be converted: " + (out.stderr.strip().splitlines() or ["unknown error"])[-1])
    return probe_video(target)


def aspect_label(width: int, height: int) -> str:
    ratio = width / height
    return min(("16:9", 16 / 9), ("9:16", 9 / 16), ("1:1", 1.0), ("4:3", 4 / 3), ("3:4", 3 / 4),
               key=lambda item: abs(item[1] - ratio))[0]


# --- LTX x2 + refine (issue #111) -----------------------------------------------------------------------------------
# A generative upscaler from the lab A/B (2026-12-01, D:/h3-omnilab/tests/upscaler_ab_kage/run_ltx.py and
# run_ltx_chain.py): the clip at half size (960 on the long side) -> LTX 2.5 video VAE -> LTX 2.5 latent spatial
# upscaler x2 -> a light refine with the 22B distilled int8 model (euler_ancestral, explicit sigmas) on the clip's own
# prompt, the clip's sound held fixed (zero noise mask) -> tiled decode -> 1920 on the long side. It redraws texture
# (fabric, threads, stitches) and was the only upscaler the user rated better on the Kage fabric shots, but it changes
# faces, so it is for shots without faces. Measured on the RTX 3080 10 GB (lab ComfyUI): 121 frames in one run
# 182-239 s, 97-frame pieces 138-193 s, peak 9.5-9.75 GB, no spill. Clips longer than one run are chained pieces with a
# 9-frame overlap; every piece after the first pins its frame 0 to the previous piece's refined frame
# (LTXVImgToVideoInplace, strength 1) so the design carries over, and the joins are crossfades over the overlap
# (the Kage 15 s fabric shots, 0.8, four 97-frame pieces). A random seed per piece.
LTX_UPSCALE = "ltxup"
LTX_UPSCALE_LEVELS = {
    "s80": ("0.8, 0.65, 0.4219, 0.0", "0.80, 3 steps"),   # the Kage fabric finals (user 2026-12-13 "Yes lets try 0.8")
    "s72": ("0.725, 0.4219, 0.0", "0.725, 2 steps"),       # closer to the source, a bit softer
}
LTX_UPSCALE_FPS = 24.0
LTX_UPSCALE_SINGLE_MAX = 121     # one run (5 s), measured
LTX_UPSCALE_PIECE_MAX = 97       # chained pieces, measured on 15 s clips
LTX_UPSCALE_OVERLAP = 9          # frames shared by two pieces, crossfaded
LTX_UPSCALE_HALF_LONG = 960      # the clip goes in at half the output size
LTX_UPSCALE_LONG = 1920
LTX_UPSCALE_WARN_FRAMES = 362    # longest measured (15 s)
LTX_UPSCALE_FILES = (("diffusion_models", LTX_TRANSFORMER), ("text_encoders", LTX_TEXT_ENCODER),
                     ("vae", LTX_VIDEO_VAE), ("vae", LTX_AUDIO_VAE), ("latent_upscale_models", LTX25_LATENT_UPSCALER))
LTX_UPSCALE_NEGATIVE = ("blurry, soft focus, smudged, smeared texture, low detail, compression artifacts, plastic skin, "
                        "distorted hands, flicker")
LTX_UPSCALE_DETAIL = ("Sharp, crisp, highly detailed: every thread, stitch, fibre, pore and strand of hair is clearly "
                      "resolved. ")
LTX_UPSCALE_DEFAULT_PROMPT = ("Keep this video exactly as it is: the same subjects, places, motion, camera and sound, "
                              "with sharper, natural fine detail.")
LTX_UPSCALE_NODE_CLASSES = {
    "LoadVideo", "GetVideoComponents", "ImageFromBatch", "ImageScale", "UNETLoader", "VAELoader", "CLIPLoader",
    "VAEEncode", "LatentUpscaleModelLoader", "LTXVLatentUpsampler", "LTXVAudioVAEEncode", "SolidMask",
    "SetLatentNoiseMask", "LTXVConcatAVLatent", "CLIPTextEncode", "LTXVConditioning", "LTXVDualCFGGuider",
    "KSamplerSelect", "ManualSigmas", "RandomNoise", "SamplerCustomAdvanced", "LTXVSeparateAVLatent",
    "VAEDecodeTiled", "CreateVideo", "SaveVideo", "LoadImage", "LTXVImgToVideoInplace",
}


def ltx_frames(frames: int) -> int:
    """LTX takes 8n+1 frames: the fewest such frames that hold `frames`."""
    return -(-(max(frames, 1) - 1) // 8) * 8 + 1


def ltx_upscale_pieces(frames: int) -> list[dict]:
    """The runs for a clip of `frames` frames: one run up to 121 frames, else equal chained pieces of at most 97
    frames (8n+1) that overlap by 9 frames, as few as possible. The last piece may reach past the clip; the clip is
    padded for it and the result cut back."""
    if frames <= LTX_UPSCALE_SINGLE_MAX:
        return [{"start": 0, "frames": ltx_frames(frames)}]
    step = LTX_UPSCALE_PIECE_MAX - LTX_UPSCALE_OVERLAP
    count = -(-(frames - LTX_UPSCALE_OVERLAP) // step)
    length = ltx_frames(-(-(frames + (count - 1) * LTX_UPSCALE_OVERLAP) // count))
    return [{"start": i * (length - LTX_UPSCALE_OVERLAP), "frames": length} for i in range(count)]


def ltx_upscale_sizes(width: int, height: int) -> tuple[tuple[int, int], tuple[int, int]]:
    """(the half size the clip goes in at, multiples of 32) and (the output size, 1920 on the long side, the standard
    16:9 / 9:16 size for near-standard shapes)."""
    scale = LTX_UPSCALE_HALF_LONG / max(width, height)
    half = (max(32, round(width * scale / 32) * 32), max(32, round(height * scale / 32) * 32))
    return half, upscale_size(width, height, LTX_UPSCALE_LONG)


def ltx_upscale_prompt(prompt: str | None, original: dict | None) -> str:
    """The typed prompt, else the original clip's (a leading realism-LoRA trigger word removed), else a neutral one;
    always led by the lab's sharp-detail line."""
    text = (prompt or "").strip() or re.sub(r"^\s*r34l1sm\s*", "", ((original or {}).get("prompt") or "")).strip()
    return LTX_UPSCALE_DETAIL + (text or LTX_UPSCALE_DEFAULT_PROMPT)


def plan_ltx_upscale(clip: dict, original: dict | None, level: str | None, prompt: str | None = None) -> dict:
    """Options for an LTX x2 + refine pass over any video (issue #111). Like H3 detail nothing is refused but an
    unknown strength; the sheet warns where the lab did not measure."""
    if level not in LTX_UPSCALE_LEVELS:
        raise ValueError("Choose a refine strength: " + ", ".join(label for _, label in LTX_UPSCALE_LEVELS.values()))
    width, height, fps = clip["width"], clip["height"], float(clip["fps"] or LTX_UPSCALE_FPS)
    convert = abs(fps - LTX_UPSCALE_FPS) > 0.01
    frames = round(float(clip["duration"]) * LTX_UPSCALE_FPS) if convert else int(clip["frames"])
    if frames < 2:
        raise ValueError("The clip is too short")
    pieces = ltx_upscale_pieces(frames)
    padded = pieces[-1]["start"] + pieces[-1]["frames"]
    (half_w, half_h), (out_w, out_h) = ltx_upscale_sizes(width, height)
    sigmas, label = LTX_UPSCALE_LEVELS[level]
    warnings = ["LTX redraws texture but changes faces: use it on shots without faces (fabric, places, objects)"]
    if width < height or abs((width / height) / (16 / 9) - 1) > 0.04:
        warnings.append(f"measured on 16:9 landscape clips; this one is {width}x{height}")
    if frames > LTX_UPSCALE_WARN_FRAMES:
        warnings.append(f"{frames} frames is longer than the 15 s that were measured ({len(pieces)} pieces)")
    if convert:
        warnings.append(f"the {fps:g} fps clip is converted to 24 fps (LTX's rate)")
    return {"operation": "upscale", "method": LTX_UPSCALE, "detail": level, "detail_label": label, "sigmas": sigmas,
            "prompt": ltx_upscale_prompt(prompt, original), "original_job_id": (original or {}).get("id"),
            "source_width": width, "source_height": height, "source_frames": int(clip["frames"]),
            "source_fps": round(fps, 3), "source_duration": round(float(clip["duration"]), 3),
            "audio": bool(clip["audio"]), "width": out_w, "height": out_h, "half_width": half_w, "half_height": half_h,
            "fps": LTX_UPSCALE_FPS, "frames": padded, "out_frames": frames, "pad_frames": padded - frames,
            "trimmed_frames": 0, "pieces": pieces, "overlap": LTX_UPSCALE_OVERLAP, "convert_fps": convert,
            "long_side": max(out_w, out_h), "crop_percent": crop_percent(width, height, out_w, out_h),
            "warnings": warnings}


def ltx_piece_command(options: dict, piece: dict, source: Path, out: Path) -> list[str]:
    """One piece of the prepared (24 fps, padded) clip, video and sound, for one LTX run."""
    start, frames, fps = piece["start"], piece["frames"], float(options["fps"])
    return ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-filter_complex",
            f"[0:v]trim=start_frame={start}:end_frame={start + frames},setpts=PTS-STARTPTS[v];"
            f"[0:a]atrim=start={start / fps:.6f}:end={(start + frames) / fps:.6f},asetpts=PTS-STARTPTS[a]",
            "-map", "[v]", "-map", "[a]", "-r", f"{fps:g}", "-fps_mode", "cfr", "-frames:v", str(frames),
            "-c:v", "libx264", "-crf", "8", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k",
            "-movflags", "+faststart", str(out)]


def ltx_pin_command(video: Path, index: int, out: Path) -> list[str]:
    """Frame `index` of a refined piece as a PNG, the next piece's frame-0 pin."""
    return ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"select=eq(n\\,{index})", "-frames:v", "1",
            str(out)]


def ltx_upscale_workflow(options: dict, video_name: str, prefix: str, seed: int, frames: int,
                         pin_name: str | None = None) -> dict:
    """The lab's LTX x2 + refine graph for one piece (run_ltx.graph + run_ltx_chain.chain_graph)."""
    half_w, half_h = options["half_width"], options["half_height"]
    g = {
        "1": {"class_type": "LoadVideo", "inputs": {"file": video_name}},
        "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
        "3": {"class_type": "ImageFromBatch", "inputs": {"image": ["2", 0], "batch_index": 0, "length": frames}},
        "4": {"class_type": "ImageScale", "inputs": {"image": ["3", 0], "upscale_method": "lanczos", "width": half_w,
                                                     "height": half_h, "crop": "center"}},
        "ltx_transformer": {"class_type": "UNETLoader", "inputs": {"unet_name": LTX_TRANSFORMER,
                                                                   "weight_dtype": "default"}},
        "ltx_video_vae": {"class_type": "VAELoader", "inputs": {"vae_name": LTX_VIDEO_VAE}},
        "ltx_audio_vae": {"class_type": "VAELoader", "inputs": {"vae_name": LTX_AUDIO_VAE}},
        "ltx_clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": LTX_TEXT_ENCODER, "type": "ltxv",
                                                            "device": "default"}},
        "5": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["ltx_video_vae", 0]}},
        "6": {"class_type": "LatentUpscaleModelLoader", "inputs": {"model_name": LTX25_LATENT_UPSCALER}},
        "7": {"class_type": "LTXVLatentUpsampler", "inputs": {"samples": ["5", 0], "upscale_model": ["6", 0],
                                                              "vae": ["ltx_video_vae", 0]}},
        "8": {"class_type": "LTXVAudioVAEEncode", "inputs": {"audio": ["2", 1], "audio_vae": ["ltx_audio_vae", 0]}},
        "9": {"class_type": "SolidMask", "inputs": {"value": 0, "width": 64, "height": 64}},
        "10": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["8", 0], "mask": ["9", 0]}},
        "11": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": ["7", 0], "audio_latent": ["10", 0]}},
        "12": {"class_type": "CLIPTextEncode", "inputs": {"text": options["prompt"], "clip": ["ltx_clip", 0]}},
        "13": {"class_type": "CLIPTextEncode", "inputs": {"text": LTX_UPSCALE_NEGATIVE, "clip": ["ltx_clip", 0]}},
        "14": {"class_type": "LTXVConditioning", "inputs": {"frame_rate": LTX_UPSCALE_FPS, "positive": ["12", 0],
                                                            "negative": ["13", 0]}},
        "15": {"class_type": "LTXVDualCFGGuider", "inputs": {"video_cfg": 1, "audio_cfg": 1,
                                                             "model": ["ltx_transformer", 0],
                                                             "positive": ["14", 0], "negative": ["14", 1]}},
        "16": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler_ancestral"}},
        "17": {"class_type": "ManualSigmas", "inputs": {"sigmas": options["sigmas"]}},
        "30": {"class_type": "RandomNoise", "inputs": {"noise_seed": int(seed)}},
        "18": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["30", 0], "guider": ["15", 0],
                                                                 "sampler": ["16", 0], "sigmas": ["17", 0],
                                                                 "latent_image": ["11", 0]}},
        "19": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["18", 0]}},
        "20": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["19", 0], "vae": ["ltx_video_vae", 0],
                                                          "tile_size": 512, "overlap": 64, "temporal_size": 64,
                                                          "temporal_overlap": 16}},
        "21": {"class_type": "ImageScale", "inputs": {"image": ["20", 0], "upscale_method": "lanczos",
                                                      "width": options["width"], "height": options["height"],
                                                      "crop": "center"}},
        # pieces are saved without sound: the join takes the source's own sound (issue #119)
        "43": {"class_type": "CreateVideo", "inputs": {"images": ["21", 0], "fps": LTX_UPSCALE_FPS}},
        "44": {"class_type": "SaveVideo", "inputs": {"video": ["43", 0], "filename_prefix": prefix, "format": "mp4",
                                                     "format.codec": "h264", "format.codec.encoding": "re-encode",
                                                     "format.codec.encoding.crf": 12.0}},
    }
    if pin_name:   # frame 0 = the previous piece's refined frame at the same source frame (run_ltx_chain.chain_graph)
        g["p1"] = {"class_type": "LoadImage", "inputs": {"image": pin_name}}
        g["p2"] = {"class_type": "ImageScale", "inputs": {"image": ["p1", 0], "upscale_method": "lanczos",
                                                         "width": half_w * 2, "height": half_h * 2, "crop": "disabled"}}
        g["p3"] = {"class_type": "LTXVImgToVideoInplace", "inputs": {"vae": ["ltx_video_vae", 0], "image": ["p2", 0],
                                                                    "latent": ["7", 0], "strength": 1.0,
                                                                    "bypass": False}}
        g["11"]["inputs"]["video_latent"] = ["p3", 0]
    return g


def ltx_join_command(options: dict, parts: list[Path], source: Path, output: Path) -> list[str]:
    """The refined pieces joined with a crossfade over every overlap, cut back to the clip's own frame count, with the
    prepared clip's sound (none for a silent clip)."""
    fps, frames = float(options["fps"]), int(options["out_frames"])
    overlap = int(options.get("overlap") or LTX_UPSCALE_OVERLAP)
    graph, last = [], "[0:v]"
    for i, piece in enumerate(options["pieces"][1:], start=1):
        graph.append(f"{last}[{i}:v]xfade=transition=fade:duration={overlap / fps:.6f}:"
                     f"offset={piece['start'] / fps:.6f}[x{i}]")
        last = f"[x{i}]"
    graph.append(f"{last}trim=end_frame={frames},setpts=N/({fps:g})/TB[v]")
    command = ["ffmpeg", "-v", "error", "-y"]
    for part in parts:
        command += ["-i", str(part)]
    if options.get("audio"):
        command += ["-i", str(source)]
    command += ["-filter_complex", ";".join(graph), "-map", "[v]", "-r", f"{fps:g}", "-fps_mode", "cfr",
                "-frames:v", str(frames), "-c:v", "libx264", "-crf", "12", "-preset", "medium", "-pix_fmt", "yuv420p"]
    if options.get("audio"):
        command += ["-map", f"{len(parts)}:a:0", "-c:a", "aac", "-b:a", "320k", "-t", f"{frames / fps:.6f}"]
    else:
        command += ["-an"]
    return [*command, "-movflags", "+faststart", str(output)]
