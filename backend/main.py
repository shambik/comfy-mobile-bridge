import asyncio
import base64
import ctypes
import json
import logging
import math
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import traceback
import uuid
import zipfile
from contextlib import asynccontextmanager
from ctypes import wintypes
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import (OMNI_FILES, PIKA_FILES, PIKA_TURBO4_FILES, PIKA_REF2VA_LORA, PIKA_STEPS, ALLOWED_HOSTS, APP_HOST, APP_PORT, APP_VERSION,
                     AGY_DEFAULT_EFFORT, AGY_DEFAULT_MODEL, AGY_DEFAULT_RUNTIME,
                     CLIPPROJ_NODE_COMMIT, CLIPPROJ_NODE_DIR, COMFY_HOST, COMFY_PORT,
                     CLIPPROJ_PROJECTION, CLIPPROJ_TEXT_ENCODER, FUSED_MAINODES_DIR,
                     FUSED_MOTION_ADAPTER, FUSED_SLA_MODEL, FUSED_SLA_NODE_DIR,
                     FUSED_VIDEO_VAE, FUSED_WORKFLOW_FILES, INPUT, LOGS, MODELS, SKIN_FILES,
                     PRISM_MODEL, SINGULARITY_FULL_MODEL, SKIN_MODELS,
                     LTX_MODEL_FILES, LTX_REFERENCE_FILES, LTX_WORKFLOW,
                     CODEX_DEFAULT_EFFORT, CODEX_DEFAULT_MODEL, CODEX_DEFAULT_RUNTIME,
                     AUDIOLOCK_NODE_DIR, MANAGED_SKILLS, PRODUCTIONS,
                     REF2VA_MODEL, REF2VA_TURBO_LORA, REFERENCE_10S_MARKER, ROOT, STATE,
                     SPECTRUM_NODE_DIR, SPECTRUM_NODE_VERSION, TURBO_LORAS, visual_enhancer_ready)
from .db import (connect, count_jobs, find_jobs, get_job, get_sequence, init_db, jobs_revision, list_jobs,
                 list_sequences, next_position, now_iso)
from .generation import (LONG_TAKE_PART_SECONDS, LONG_TAKE_PROMPT_LIMIT, LTX_DURATION_RANGE, LTX_REFERENCE_MAX_DURATION,
                         OMNI_DURATION_RANGE, PIKA_TURBO4_MAX_DURATION, SKIN_DURATION_RANGE, SKIN_MAX_SECONDS,
                         normalize_generation_settings, normalize_skin_options)
from .workflows import (h3_frame_count, LONG_TAKE_END_FRAMES_MAX, LONG_TAKE_SEPARATOR, long_take_delivered_frames, long_take_wide, SKIN_PEOPLE_LORA, long_take_parts, long_take_saved_parts, skin_loras,
                        skin_prompt)
from .config import OUTPUT as COMFY_OUTPUT
from .h3_still import H3StillError, delete_h3_still, get_h3_still, has_active_h3_still, inspect_h3_still, start_h3_still
from .bot_images import (BotImageError, catalog as bot_image_catalog, compatibility as bot_image_compatibility, delete_run as delete_bot_image_run,
                         get_run as get_bot_image_run, has_active_run as has_active_bot_image_run,
                         inspect_run as inspect_bot_image_run, start_run as start_bot_image_run,
                         workflow_input_directory,
                         workflow_upload_limit)
from .comfy import ComfyClient
from .library import (assign_asset, create_folder, create_project, delete_folder,
                      delete_project, init_library_db, list_library, remove_assignment,
                      rename_asset, rename_folder, rename_project, resolve_asset_path,
                      validate_location)
from .media import extract_last_frame
from .reference_prep import (LAYOUT_AREA_15S, add_layout_sentence, add_sentence, faces_only_sentence, master_sentence,
                             prepare_reference)
from .post_process import (H3_DETAIL, LTX_UPSCALE, plan_ltx_upscale, UPLOAD_MAX_BYTES, UPLOAD_TYPES, VISUAL_ENHANCER_METHODS, aspect_label,
                           h3_detail_input_command, plan_h3_detail, plan_post_process, post_title, prepare_upload,
                           note_cut_check, probe_video, smoothing_cuts)
from .security import COOKIE, new_token, require_csrf
from .video_edit import edit_input_command, plan_edit
from .agents import agent_health, model_catalog, process_manager
from .council import COUNCIL_PIPELINE, LEGACY_PIPELINE
from .council.capabilities import verify_council_config
from .council.contracts import COUNCIL_REQUIRED_ROLE_IDS, CouncilConfig, role_manifest
from .council.controller import council_controller
from .council.db import (add_intervention as add_council_intervention,
                         council_shot_prompt_projection, council_snapshot, get_intervention,
                         init_council_db, retarget_unstarted_tasks, save_config as save_council_config,
                         update_intervention)
from .production import production_orchestrator
from .production_db import (add_config_revision, add_event, add_message, add_reference,
                            create_production, create_shot_attempt, delete_reference, ensure_agent_settings,
                            get_agent_settings, get_artifact, get_attempt_for_production,
                            get_production, get_reference, init_production_db, list_decisions, list_events,
                            import_completed_jobs, list_productions, list_references, list_shots,
                            normalize_production_generation, replace_shot_plan, resolve_decision, update_agent_settings,
                            update_production, update_shot, update_shot_attempt)
from .skill_catalog import (discover_skills, get_skill, install_skill_zip,
                            list_skills, register_skill, remove_skill,
                            set_skill_enabled)
from .video_vault import delete_video_item, list_video_vault, store_video, video_file
from .worker import QueueWorker

worker = QueueWorker()
logger = logging.getLogger(__name__)
EXTRACTED_LAST_FRAMES = STATE / "extracted_last_frames"


def fortnite_running() -> bool:
    """Detect the Windows Fortnite client without touching or stopping it."""
    if os.name != "nt":
        return False
    try:
        result = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq FortniteClient-Win64-Shipping.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=3,
        )
        return "FortniteClient-Win64-Shipping.exe".lower() in result.stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return False


def stop_fortnite() -> bool:
    """Stop only the Fortnite game process; leave the bridge and ComfyUI alone."""
    if os.name != "nt" or not fortnite_running():
        return False
    try:
        result = subprocess.run(
            ["taskkill", "/IM", "FortniteClient-Win64-Shipping.exe", "/T", "/F"],
            capture_output=True, text=True, timeout=10,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


_INVALID_SESSION_ID = 0xFFFFFFFF
_CREATE_NO_WINDOW = 0x08000000
_WTS_ACTIVE = 0
_WTS_SESSION_INFO_LEVEL = 1
_TASK_RUN_USE_SESSION_ID = 0x4


def _win32_error(operation: str) -> str:
    code = ctypes.get_last_error()
    try:
        message = ctypes.WinError(code).strerror or "unknown error"
    except (OSError, ValueError):
        message = "unknown error"
    return f"{operation} (WinError {code}: {message})"


def _windows_dll(name: str):
    return ctypes.WinDLL(name, use_last_error=True)


def _active_console_session_id() -> int | None:
    kernel32 = _windows_dll("kernel32")
    get_session = kernel32.WTSGetActiveConsoleSessionId
    get_session.argtypes = []
    get_session.restype = wintypes.DWORD
    session_id = int(get_session())
    return None if session_id == _INVALID_SESSION_ID else session_id


class _WTSSessionInfo(ctypes.Structure):
    _fields_ = [
        ("session_id", wintypes.DWORD),
        ("station_name", wintypes.LPWSTR),
        ("state", wintypes.DWORD),
    ]


def _active_interactive_session_ids() -> list[int]:
    """Return active, non-service Windows sessions.

    The bridge may run in Session 0, while the desktop user is in a console or
    Remote Desktop session.  WTS enumeration is the authoritative way to see
    all currently active interactive sessions; the console-session API alone
    does not cover an RDP-only desktop.
    """
    try:
        wtsapi32 = _windows_dll("wtsapi32")
        enumerate_sessions = wtsapi32.WTSEnumerateSessionsW
        enumerate_sessions.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.POINTER(_WTSSessionInfo)),
            ctypes.POINTER(wintypes.DWORD),
        ]
        enumerate_sessions.restype = wintypes.BOOL
        free_memory = wtsapi32.WTSFreeMemory
        free_memory.argtypes = [wintypes.LPVOID]
        free_memory.restype = None

        sessions = ctypes.POINTER(_WTSSessionInfo)()
        count = wintypes.DWORD()
        if not enumerate_sessions(None, 0, _WTS_SESSION_INFO_LEVEL,
                                  ctypes.byref(sessions), ctypes.byref(count)):
            return []
        try:
            return sorted({
                int(sessions[index].session_id)
                for index in range(int(count.value))
                if int(sessions[index].state) == _WTS_ACTIVE
                and int(sessions[index].session_id) > 0
            })
        finally:
            if sessions:
                free_memory(sessions)
    except (AttributeError, OSError, TypeError, ValueError):
        logger.debug("Unable to enumerate active Windows sessions", exc_info=True)
        return []


def _process_session_id(pid: int) -> int | None:
    kernel32 = _windows_dll("kernel32")
    process_to_session = kernel32.ProcessIdToSessionId
    process_to_session.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    process_to_session.restype = wintypes.BOOL
    session_id = wintypes.DWORD()
    if not process_to_session(wintypes.DWORD(pid), ctypes.byref(session_id)):
        return None
    return int(session_id.value)


def _target_interactive_session_id() -> int | None:
    """Select the desktop session that should receive a lock request.

    Prefer the bridge's own session when it is active and interactive.  When
    the bridge is in Session 0, prefer the active physical console, then an
    active RDP session.  If session enumeration is unavailable, the two
    single-session APIs remain safe fallbacks.
    """
    active_sessions = _active_interactive_session_ids()
    current_session = _process_session_id(os.getpid())
    if current_session is not None and current_session > 0 and (
        not active_sessions or current_session in active_sessions
    ):
        return current_session

    console_session = _active_console_session_id()
    if console_session is not None and console_session > 0 and (
        not active_sessions or console_session in active_sessions
    ):
        return console_session

    if active_sessions:
        return active_sessions[0]
    if current_session is not None and current_session > 0:
        return current_session
    if console_session is not None and console_session > 0:
        return console_session
    return None


_INTERACTIVE_LOCK_TASK_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$targetSessionId = __H3_TARGET_SESSION_ID__
if ($targetSessionId -le 0) { throw 'An interactive session ID is required' }
$taskName = 'H3BridgeLock_' + [Guid]::NewGuid().ToString('N')
$folder = $null
try {
    $service = New-Object -ComObject 'Schedule.Service'
    $service.Connect()
    $folder = $service.GetFolder('\')
    $definition = $service.NewTask(0)
    $definition.RegistrationInfo.Description = 'H3 Bridge temporary interactive workstation lock'
    $definition.Principal.LogonType = 3
    $definition.Principal.RunLevel = 1
    $definition.Settings.Enabled = $true
    $definition.Settings.Hidden = $true
    $definition.Settings.StartWhenAvailable = $true
    $definition.Settings.AllowDemandStart = $true
    $trigger = $definition.Triggers.Create(1)
    $trigger.StartBoundary = (Get-Date).ToString('s')
    $trigger.Enabled = $true
    $action = $definition.Actions.Create(0)
    $action.Path = Join-Path $env:WINDIR 'System32\rundll32.exe'
    $action.Arguments = 'user32.dll,LockWorkStation'
    $registered = $folder.RegisterTaskDefinition($taskName, $definition, 6, $null, $null, 3, $null)
    [void]$registered.RunEx($null, 4, $targetSessionId, $null)
    Start-Sleep -Milliseconds 1000
    [Console]::WriteLine("started:$targetSessionId")
} finally {
    if ($folder -and $taskName) {
        try { $folder.DeleteTask($taskName, 0) } catch { }
    }
}
"""


def _powershell_executable() -> str:
    system_root = os.environ.get("WINDIR", r"C:\Windows")
    bundled = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(bundled) if bundled.is_file() else "powershell.exe"


def _launch_interactive_lock_task(session_id: int) -> tuple[bool, str]:
    """Run LockWorkStation through Task Scheduler's interactive token.

    The bridge can be launched in Session 0 when started by a service or a
    detached launcher. CreateProcessWithTokenW looks successful in that case,
    but Windows deliberately keeps the child in the caller's session. A
    one-shot Task Scheduler task with TASK_LOGON_INTERACTIVE_TOKEN and
    TASK_RUN_USE_SESSION_ID dispatches the request to the selected desktop.
    """
    try:
        target_session = int(session_id)
    except (TypeError, ValueError):
        return False, f"Invalid interactive Windows session ID: {session_id!r}"
    if target_session <= 0:
        return False, "An interactive Windows session ID greater than zero is required."
    script = _INTERACTIVE_LOCK_TASK_SCRIPT.replace(
        "__H3_TARGET_SESSION_ID__", str(target_session), 1
    )
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    try:
        result = subprocess.run(
            [
                _powershell_executable(),
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-EncodedCommand",
                encoded,
            ],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"Interactive Windows lock dispatch failed: {exc}"
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout or "").split())
        if len(detail) > 400:
            detail = detail[:397] + "..."
        suffix = f": {detail}" if detail else ""
        return False, f"Interactive Windows lock task failed (exit code {result.returncode}){suffix}"
    return True, f"Windows lock request dispatched to the active desktop session {session_id}."


def lock_windows() -> tuple[bool, str]:
    if os.name != "nt":
        return False, "Windows workstation locking is only available on Windows."
    try:
        active_session = _target_interactive_session_id()
        current_session = _process_session_id(os.getpid())
        if active_session is None:
            return False, "No active interactive Windows session is available."
        if current_session == active_session:
            user32 = _windows_dll("user32")
            lock_workstation = user32.LockWorkStation
            lock_workstation.argtypes = []
            lock_workstation.restype = wintypes.BOOL
            if lock_workstation():
                return True, f"Windows lock request initiated in session {active_session}."
            return False, _win32_error("LockWorkStation")
        return _launch_interactive_lock_task(active_session)
    except (AttributeError, OSError, TypeError, ValueError) as exc:
        return False, f"Windows lock dispatch failed: {exc}"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    init_library_db()
    init_production_db()
    init_council_db()
    ensure_agent_settings({
        "codex_runtime": CODEX_DEFAULT_RUNTIME,
        "codex_model": CODEX_DEFAULT_MODEL, "codex_effort": CODEX_DEFAULT_EFFORT,
        "agy_runtime": AGY_DEFAULT_RUNTIME,
        "agy_model": AGY_DEFAULT_MODEL, "agy_effort": AGY_DEFAULT_EFFORT,
    })
    # Reconcile stale defaults after Codex/AGY refresh their authenticated
    # catalogs. This prevents an old hardcoded model from lingering in the UI.
    catalog = await asyncio.to_thread(model_catalog)
    current_settings = get_agent_settings()
    reconciled: dict[str, str] = {}
    for seat, default_runtime in (("codex", "codex"), ("agy", "agy")):
        runtime = str(current_settings.get(f"{seat}_runtime") or default_runtime)
        if seat == "agy":
            runtime = "agy"
        if runtime not in {"codex", "agy"} or not catalog.get(runtime):
            runtime = default_runtime
        options = catalog.get(runtime) or []
        model = str(current_settings.get(f"{seat}_model") or "")
        option = next((item for item in options if item["id"] == model), options[0] if options else None)
        if option:
            effort = str(current_settings.get(f"{seat}_effort") or option.get("default_effort") or "medium")
            if effort not in option.get("efforts", []):
                effort = str(option.get("default_effort") or option["efforts"][0])
            reconciled.update({f"{seat}_runtime": runtime, f"{seat}_model": option["id"], f"{seat}_effort": effort})
    if reconciled:
        update_agent_settings(**reconciled)
    discover_skills()
    worker.after_swap_hooks.append(lambda: swap_lab.follow(get_job))
    worker.start()
    await worker.run_after_swap_hooks()   # character swap: chains whose job ended while the bridge was down
    production_orchestrator.bind_queue(worker)
    council_controller.bind_queue(worker)
    production_orchestrator.start()
    council_controller.start()
    yield
    await council_controller.stop()
    await production_orchestrator.stop()
    await worker.stop()


app = FastAPI(title="H3 Mobile Bridge", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    """Keep API failures diagnosable instead of returning an opaque 500."""
    print(f"[BRIDGE ERROR] {request.method} {request.url.path}: {exc!r}", flush=True)
    traceback.print_exc()
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": f"Internal server error: {exc}"}, status_code=500)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self'; script-src 'self'; connect-src 'self'"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


class OrderBody(BaseModel):
    ids: list[str]


class JoinBody(BaseModel):
    ids: list[str]


class AgentSettingsBody(BaseModel):
    codex_runtime: str = "codex"
    codex_model: str
    codex_effort: str
    agy_runtime: str = "agy"
    agy_model: str
    agy_effort: str


class H3StillRequest(BaseModel):
    prompt: str
    aspect_ratio: str = "1:1"
    megapixels: float = 1.0
    seed: int | None = None
    input_mode: str = "text"
    engine: str = "standard"
    steps: int = 20
    ref_image_size: str = "max"
    turbo_profile: str = "v1"


class SkillBody(BaseModel):
    enabled: bool


class RegisterSkillBody(BaseModel):
    path: str


class ProductionControlBody(BaseModel):
    cancel_generation: bool = False


class InterventionBody(BaseModel):
    content: str
    recipient: str = "both"


class DecisionBody(BaseModel):
    resolution: str = ""


class ProductionSettingsBody(BaseModel):
    participation_mode: str | None = None
    continuity_mode: str | None = None
    generation_turbo_profile: str | None = None
    generation_steps: int | None = None
    generation_megapixels: float | None = None
    generation_aspect_ratio: str | None = None
    generation_audio_mode: str | None = None
    generation_megapixel_rules: list[dict[str, Any]] | None = None
    codex_runtime: str | None = None
    codex_model: str | None = None
    codex_effort: str | None = None
    agy_runtime: str | None = None
    agy_model: str | None = None
    agy_effort: str | None = None
    skills: list[str] | None = None
    council_config: CouncilConfig | None = None
    reason: str = ""


class CouncilConfigBody(BaseModel):
    config: CouncilConfig


class ShotEditBody(BaseModel):
    title: str | None = None
    prompt: str | None = None
    mode: str | None = None
    continuity: str | None = None
    audio_mode: str | None = None
    audio_source: str | None = None
    audio_start: float | None = None
    audio_duration: float | None = None
    audio_reference_id: str | None = None
    duration: float | None = None
    megapixels: float | None = None
    aspect_ratio: str | None = None
    steps: int | None = None
    engine: str | None = None
    turbo_profile: str | None = None
    reference_ids: list[str] | None = None


class RetryShotBody(BaseModel):
    prompt: str | None = None
    regenerate_downstream: bool = True


class ImportJobsBody(BaseModel):
    job_ids: list[str]


class ReferenceGenerateBody(BaseModel):
    name: str
    prompt: str
    provider: str = "auto"


class ArchiveBody(BaseModel):
    archived: bool = True


class LibraryNameBody(BaseModel):
    name: str


class AssetMoveBody(BaseModel):
    project_id: str | None = None
    folder_id: str | None = None


def raise_library_error(exc: Exception) -> None:
    if isinstance(exc, KeyError):
        raise HTTPException(404, str(exc).strip("'")) from exc
    if isinstance(exc, FileNotFoundError):
        raise HTTPException(410, str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(400, str(exc)) from exc
    raise HTTPException(409, str(exc)) from exc


def raise_video_vault_error(exc: Exception) -> None:
    if isinstance(exc, KeyError):
        raise HTTPException(404, str(exc).strip("'")) from exc
    if isinstance(exc, FileNotFoundError):
        raise HTTPException(410, str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(400, str(exc)) from exc
    if isinstance(exc, (PermissionError, OSError)):
        raise HTTPException(503, str(exc)) from exc
    if isinstance(exc, RuntimeError):
        raise HTTPException(422, str(exc)) from exc
    raise HTTPException(500, str(exc)) from exc


def clipproj_ready() -> bool:
    return all((
        (CLIPPROJ_NODE_DIR / "clipproj_nodes.py").exists(),
        (MODELS / "text_encoders" / CLIPPROJ_TEXT_ENCODER).exists(),
        (MODELS / "clip_projections" / CLIPPROJ_PROJECTION).exists(),
    ))


def audio_lock_ready() -> bool:
    return (AUDIOLOCK_NODE_DIR / "__init__.py").exists()


def fused_sla_ready() -> bool:
    return all((
        (MODELS / "diffusion_models" / FUSED_SLA_MODEL).exists(),
        (MODELS / "vae" / FUSED_VIDEO_VAE).exists(),
        (FUSED_SLA_NODE_DIR / "__init__.py").exists(),
    ))


def singularity_ready() -> bool:
    return all((base / folder / name).exists() for base, folder, name in SKIN_FILES)


def pika_ready() -> bool:
    return all((base / folder / name).exists() for base, folder, name in PIKA_FILES)


def pika_turbo4_ready() -> bool:
    return all((base / folder / name).exists() for base, folder, name in PIKA_TURBO4_FILES)


def omni_ready() -> bool:
    return all((base / folder / name).exists() for base, folder, name in OMNI_FILES)


def ltx_ready() -> bool:
    return LTX_WORKFLOW.exists() and all(
        (MODELS / folder / name).exists() for folder, name in LTX_MODEL_FILES
    )


def ltx_reference_ready(model: str) -> bool:
    return all((MODELS / folder / name).exists() for folder, name in LTX_REFERENCE_FILES[model])


def fused_workflow_ready(variant: str) -> bool:
    if variant not in FUSED_WORKFLOW_FILES or not fused_sla_ready():
        return False
    if not FUSED_WORKFLOW_FILES[variant].exists():
        return False
    if variant in {"derope", "dyrope"} and not (FUSED_MAINODES_DIR / "__init__.py").exists():
        return False
    if variant == "dyrope" and not (MODELS / "loras" / FUSED_MOTION_ADAPTER).exists():
        return False
    return True


def public_health():
    conflict = fortnite_running()
    return {
        "ok": True,
        "version": APP_VERSION,
        "app_host": APP_HOST,
        "app_port": APP_PORT,
        "comfy_host": COMFY_HOST,
        "comfy_port": COMFY_PORT,
        "reference_ready": (MODELS / "diffusion_models" / REF2VA_MODEL).exists(),
        "fused_sla_ready": fused_sla_ready(),
        "fused_direct_ready": fused_workflow_ready("direct"),
        "fused_i2v_fl2v_ready": fused_workflow_ready("i2v_fl2v"),
        "fused_ref2va_ready": fused_workflow_ready("ref2va"),
        "fused_ref2va_multiref_ready": fused_workflow_ready("ref2va_multiref"),
        "fused_derope_ready": fused_workflow_ready("derope"),
        "fused_dyrope_ready": fused_workflow_ready("dyrope"),
        "ltx_ready": ltx_ready(),
        "singularity_ready": singularity_ready(),
        "pika_ready": pika_ready(),
        "pika_turbo4_ready": pika_turbo4_ready(),
        "omni_ready": omni_ready(),
        "ltx_reference_ready": ltx_reference_ready("2.5") or ltx_reference_ready("2.3"),
        "ltx25_reference_ready": ltx_reference_ready("2.5"),
        "ltx23_reference_ready": ltx_reference_ready("2.3"),
        "reference_10s_ready": REFERENCE_10S_MARKER.exists(),
        "spectrum_ready": (SPECTRUM_NODE_DIR / "nodes.py").exists(),
        "spectrum_version": SPECTRUM_NODE_VERSION,
        "clipproj_ready": clipproj_ready(),
        "clipproj_version": CLIPPROJ_NODE_COMMIT[:12],
        "audio_lock_ready": audio_lock_ready(),
        "turbo_v4_ready": (MODELS / "loras" / TURBO_LORAS["v4"]).exists(),
        "visual_enhancer_ready": visual_enhancer_ready(),
        "reference_turbo_ready": (MODELS / "loras" / REF2VA_TURBO_LORA).exists(),
        "active_job": worker.current_job,
        "active_sequence": worker.current_sequence,
        "gpu_conflict": conflict,
        "gpu_conflict_process": "Fortnite" if conflict else None,
    }


@app.get("/api/health")
async def health():
    return public_health()


@app.get("/api/session")
async def session(request: Request):
    token = request.cookies.get(COOKIE) or new_token()
    response = JSONResponse({"csrf_token": token, **public_health()})
    response.set_cookie(COOKIE, token, httponly=True, secure=request.url.scheme == "https", samesite="strict", max_age=86400 * 30)
    return response


def read_comfy_log(limit: int = 300, since: int | None = None) -> tuple[list[str], int]:
    path = LOGS / "comfy-8190.log"
    if not path.exists():
        return [], 0
    try:
        size = path.stat().st_size
        if since is not None:
            offset = max(0, min(int(since), size))
            with path.open("rb") as handle:
                handle.seek(offset)
                lines = handle.read().decode("utf-8", errors="replace").splitlines()
        else:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return [], 0
    return lines[-max(1, min(limit, 1000)):], size


@app.get("/api/comfy/status")
async def comfy_status():
    responsive = await worker.comfy.ready()
    pid = await asyncio.to_thread(worker.comfy.discovered_pid)
    return {
        # A busy H3 forward can make the HTTP server miss the short health
        # timeout while the Python process and GPU generation remain alive.
        # Keep that distinct from a stopped process so the UI does not report
        # a false shutdown during a valid generation.
        "running": responsive or pid is not None,
        "responsive": responsive,
        "busy": bool(pid is not None and not responsive),
        "pid": pid,
        "host": COMFY_HOST,
        "port": COMFY_PORT,
    }


@app.post("/api/h3-still")
async def create_h3_still(request: Request, body: H3StillRequest):
    """Run the isolated H3 first-frame experiment without touching video jobs."""
    require_csrf(request)
    if worker.current_job:
        raise HTTPException(409, "ComfyUI is already running a bridge video job; wait for it to finish")
    if has_active_h3_still():
        raise HTTPException(409, "An H3 still generation is already running")
    if body.seed is not None and not 0 <= body.seed <= (1 << 64) - 1:
        raise HTTPException(400, "Seed must be between 0 and 18446744073709551615")
    if not await worker.comfy.ready():
        raise HTTPException(503, "ComfyUI is not ready")
    try:
        run = await start_h3_still(
            worker.comfy,
            prompt=body.prompt,
            aspect_ratio=body.aspect_ratio,
            megapixels=body.megapixels,
            seed=body.seed,
            input_mode=body.input_mode,
            engine=body.engine,
            steps=body.steps,
            ref_image_size=body.ref_image_size,
            turbo_profile=body.turbo_profile,
        )
    except H3StillError as exc:
        raise HTTPException(400, str(exc)) from exc
    return run.public()


@app.post("/api/h3-still/advanced")
async def create_advanced_h3_still(
    request: Request,
    prompt: str = Form(...),
    input_mode: str = Form("text"),
    engine: str = Form("standard"),
    steps: int = Form(20),
    aspect_ratio: str = Form("1:1"),
    megapixels: float = Form(1.0),
    seed: str = Form(""),
    ref_image_size: str = Form("max"),
    turbo_profile: str = Form("v1"),
    image: UploadFile | None = File(None),
    reference_images: list[UploadFile] = File(default=[]),
):
    """Run H3 still generation with optional image-edit/reference uploads."""
    require_csrf(request)
    if worker.current_job:
        raise HTTPException(409, "ComfyUI is already running a bridge video job; wait for it to finish")
    if has_active_h3_still():
        raise HTTPException(409, "An H3 still generation is already running")
    if not await worker.comfy.ready():
        raise HTTPException(503, "ComfyUI is not ready")
    try:
        selected_seed = normalize_seed(seed)
        if selected_seed is not None:
            selected_seed_int = int(selected_seed)
        else:
            selected_seed_int = None
    except HTTPException:
        raise

    saved_paths: list[str] = []
    image_name: str | None = None
    reference_names: list[str] = []
    try:
        if image:
            image_path, image_name = await save_image(image)
            if image_path:
                saved_paths.append(image_path)
        for reference_image in reference_images:
            reference_path, reference_name = await save_image(reference_image)
            if reference_path and reference_name:
                saved_paths.append(reference_path)
                reference_names.append(reference_name)
        run = await start_h3_still(
            worker.comfy,
            prompt=prompt,
            aspect_ratio=aspect_ratio,
            megapixels=megapixels,
            seed=selected_seed_int,
            input_mode=input_mode,
            engine=engine,
            steps=steps,
            image_name=image_name,
            reference_names=reference_names,
            ref_image_size=ref_image_size,
            turbo_profile=turbo_profile,
        )
    except H3StillError as exc:
        for path in saved_paths:
            Path(path).unlink(missing_ok=True)
        raise HTTPException(400, str(exc)) from exc
    except Exception:
        for path in saved_paths:
            Path(path).unlink(missing_ok=True)
        raise
    return run.public()


@app.get("/api/h3-still/{run_id}")
async def h3_still_status(run_id: str):
    if not run_id.isalnum() or len(run_id) != 32:
        raise HTTPException(404, "H3 still run not found")
    if not get_h3_still(run_id):
        raise HTTPException(404, "H3 still run not found")
    try:
        run = await inspect_h3_still(worker.comfy, run_id)
    except KeyError as exc:
        raise HTTPException(404, "H3 still run not found") from exc
    return run.public()


@app.get("/api/h3-still/{run_id}/image")
async def h3_still_image(run_id: str):
    if not run_id.isalnum() or len(run_id) != 32:
        raise HTTPException(404, "H3 still run not found")
    run = get_h3_still(run_id)
    if not run:
        raise HTTPException(404, "H3 still run not found")
    run = await inspect_h3_still(worker.comfy, run_id)
    if run.status != "completed" or not run.image_path:
        raise HTTPException(404, "H3 still image is not ready")
    return FileResponse(run.image_path, media_type="image/png", filename=run.image_path.name)


@app.delete("/api/h3-still/{run_id}")
async def remove_h3_still(request: Request, run_id: str):
    require_csrf(request)
    if not run_id.isalnum() or len(run_id) != 32:
        raise HTTPException(404, "H3 still run not found")
    try:
        delete_h3_still(run_id)
    except KeyError as exc:
        raise HTTPException(404, "H3 still run not found") from exc
    except H3StillError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": True, "deleted": run_id}


@app.get("/api/bot-images/workflows")
async def bot_image_workflows():
    return {"workflows": bot_image_catalog()}


@app.get("/api/bot-images/status")
async def bot_image_server_status():
    return {"ready": await worker.comfy.ready()}


@app.get("/api/bot-images/compatibility")
async def bot_image_compatibility_status():
    workflows = bot_image_catalog()
    object_info: dict[str, Any] = {}
    if await worker.comfy.ready():
        try:
            object_info = await worker.comfy.object_info()
        except Exception:
            object_info = {}
    status = bot_image_compatibility(object_info) if object_info else {}
    results: dict[str, Any] = {}
    for item in workflows:
        results[item["name"]] = status.get(item["name"], {
            "ready": False, "missing_nodes": [],
            "missing_models": [] if object_info else ["Image engine is offline"],
            "missing_inputs": ["Workflow is not part of this engine catalog"] if object_info else [],
            "field_choices": {},
        })
    return {"workflows": results}


@app.post("/api/bot-images/runs")
async def create_bot_image_run(request: Request, payload: str = Form(...), images: list[UploadFile] = File(default=[])):
    require_csrf(request)
    if worker.current_job or has_active_h3_still() or has_active_bot_image_run():
        raise HTTPException(409, "ComfyUI is already running a bridge generation")
    try:
        body = json.loads(payload)
        if not isinstance(body, dict) or not isinstance(body.get("workflow"), str):
            raise ValueError("Workflow is required")
        if not isinstance(body.get("prompt", ""), str) or not isinstance(body.get("negative", ""), str):
            raise ValueError("Prompts must be text")
        if not isinstance(body.get("overrides", []), list) or not isinstance(body.get("flags", {}), dict):
            raise ValueError("Invalid workflow options")
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    try:
        comfy = worker.comfy
        input_directory = workflow_input_directory(body["workflow"])
        upload_limit = workflow_upload_limit(body["workflow"])
    except BotImageError as exc:
        raise HTTPException(400, str(exc)) from exc
    if len(images) > upload_limit:
        raise HTTPException(400, f"This workflow accepts at most {upload_limit} source images")
    if not await comfy.ready():
        raise HTTPException(503, "The selected image engine is not ready")
    paths: list[str] = []
    names: list[str] = []
    try:
        for upload in images:
            path, name = await save_image(upload, destination=input_directory)
            if path and name:
                paths.append(path)
                names.append(name)
        run = await start_bot_image_run(comfy, body["workflow"], body.get("prompt", ""),
                                         body.get("negative", ""), names, body.get("overrides", []), body.get("flags", {}))
    except BotImageError as exc:
        for path in paths:
            Path(path).unlink(missing_ok=True)
        raise HTTPException(400, str(exc)) from exc
    except Exception:
        for path in paths:
            Path(path).unlink(missing_ok=True)
        raise
    return run.public()


@app.get("/api/bot-images/runs/{run_id}")
async def bot_image_run_status(run_id: str):
    run = get_bot_image_run(run_id)
    if not run:
        raise HTTPException(404, "Image run not found")
    await inspect_bot_image_run(worker.comfy, run)
    return run.public()


@app.get("/api/bot-images/runs/{run_id}/images/{index}")
async def bot_image_output(run_id: str, index: int):
    run = get_bot_image_run(run_id)
    if not run or run.status != "completed" or not 0 <= index < len(run.paths):
        raise HTTPException(404, "Generated image not found")
    return FileResponse(run.paths[index], filename=run.paths[index].name)


@app.delete("/api/bot-images/runs/{run_id}")
async def remove_bot_image_run(request: Request, run_id: str):
    require_csrf(request)
    try:
        delete_bot_image_run(run_id)
    except KeyError as exc:
        raise HTTPException(404, "Image run not found") from exc
    except BotImageError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": True}


@app.get("/api/comfy/logs")
async def comfy_logs(request: Request):
    try:
        limit = int(request.query_params.get("tail", "300"))
    except ValueError:
        limit = 300
    try:
        since_param = request.query_params.get("since")
        since = int(since_param) if since_param is not None else None
    except ValueError:
        since = None
    lines, size = read_comfy_log(limit, since)
    status = await comfy_status()
    return {**status, "lines": lines, "size": size}


@app.post("/api/comfy/start")
async def start_comfy(request: Request):
    require_csrf(request)
    try:
        await worker.start_comfy()
    except Exception as exc:
        raise HTTPException(503, str(exc)) from exc
    return await comfy_status()


@app.post("/api/comfy/stop")
async def stop_comfy(request: Request):
    require_csrf(request)
    await worker.stop_comfy()
    return await comfy_status()


@app.post("/api/gpu/fortnite/stop")
async def stop_fortnite_route(request: Request):
    require_csrf(request)
    stopped = await asyncio.to_thread(stop_fortnite)
    if not stopped and fortnite_running():
        raise HTTPException(503, "Fortnite could not be closed")
    return {"stopped": stopped, **public_health()}


@app.post("/api/system/lock")
async def lock_system(request: Request):
    require_csrf(request)
    locked, detail = await asyncio.to_thread(lock_windows)
    if not locked:
        logger.error("Windows lock request failed: %s", detail)
        raise HTTPException(503, detail)
    return {"locked": True, "detail": detail}


ACTIVE_JOB_STATUSES = {"queued", "starting", "running", "verifying"}


# The job list carries only the run details a card shows (long-take parts, swap window). The full record (ComfyUI
# versions, command line, every node and value) was ~75 % of the list: 4.5 of 5.9 MB for 500 jobs, re-sent on every
# change. The run-details panel loads it per job from /api/jobs/{id} (issue #76).
LIST_RUNTIME_KEYS = ("long_take", "swap")


def job_list_view(job: dict) -> dict:
    runtime = job.get("runtime") or None
    job["runtime_details"] = bool(runtime)
    job["runtime"] = {key: runtime[key] for key in LIST_RUNTIME_KEYS if key in runtime} if runtime else None
    return job


@app.get("/api/jobs")
async def jobs(
    limit: int | None = None,
    offset: int = 0,
    status: str | None = None,
    include_library: bool = True,
    include_sequences: bool = True,
    find: str | None = None,
):
    if find is not None:
        # Issue #98: the results search box (and ?find= links) look through every job, not only the loaded page.
        found: dict[str, Any] = {"jobs": [job_list_view(job) for job in find_jobs(find[:2000])], "find": find[:2000],
                                "revision": jobs_revision(), **public_health()}
        if include_sequences:
            found["sequences"] = list_sequences()
        if include_library:
            found["library"] = list_library()
        return found
    allowed_statuses = {"queued", "starting", "running", "verifying", "completed", "failed", "canceled"}
    requested_statuses = {
        value.strip() for value in (status or "").split(",") if value.strip()
    }
    if requested_statuses - allowed_statuses:
        raise HTTPException(400, "Unsupported job status filter")
    if limit is not None and not requested_statuses:
        # The page limit counts finished jobs only. Active jobs sort first, so a long
        # queue would otherwise push every finished result off the first page.
        listed = list_jobs(statuses=ACTIVE_JOB_STATUSES) + list_jobs(
            limit=limit, offset=offset, statuses=allowed_statuses - ACTIVE_JOB_STATUSES)
    else:
        listed = list_jobs(limit=limit, offset=offset, statuses=requested_statuses or None)
    payload: dict[str, Any] = {
        "jobs": [job_list_view(job) for job in listed],
        "jobs_total": count_jobs(statuses=requested_statuses or None),
        "revision": jobs_revision(),
        **public_health(),
    }
    if include_sequences:
        payload["sequences"] = list_sequences()
    if include_library:
        payload["library"] = list_library()
    return payload


@app.get("/api/jobs/revision")
async def job_catalog_revision():
    """Lightweight polling endpoint used between full Studio refreshes."""
    return {"revision": jobs_revision(), **public_health()}


@app.get("/api/jobs/{job_id}")
async def job_detail(job_id: str):
    """One job with its full run details, for the card's "פרטי ריצה מתקדמים" panel (the list leaves them out)."""
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@app.get("/api/library")
async def asset_library():
    return list_library()


@app.post("/api/library/projects")
async def create_library_project(request: Request, body: LibraryNameBody):
    require_csrf(request)
    try:
        return create_project(body.name)
    except (KeyError, ValueError, FileExistsError, RuntimeError) as exc:
        raise_library_error(exc)


@app.patch("/api/library/projects/{project_id}")
async def rename_library_project(project_id: str, request: Request, body: LibraryNameBody):
    require_csrf(request)
    try:
        return rename_project(project_id, body.name)
    except (KeyError, ValueError, FileExistsError, RuntimeError, OSError) as exc:
        raise_library_error(exc)


@app.delete("/api/library/projects/{project_id}")
async def delete_library_project(project_id: str, request: Request):
    require_csrf(request)
    try:
        delete_project(project_id)
    except (KeyError, ValueError, RuntimeError, OSError) as exc:
        raise_library_error(exc)
    return {"deleted": True}


@app.post("/api/library/projects/{project_id}/folders")
async def create_library_folder(project_id: str, request: Request, body: LibraryNameBody):
    require_csrf(request)
    try:
        return create_folder(project_id, body.name)
    except (KeyError, ValueError, FileExistsError, RuntimeError, OSError) as exc:
        raise_library_error(exc)


@app.patch("/api/library/projects/{project_id}/folders/{folder_id}")
async def rename_library_folder(project_id: str, folder_id: str, request: Request, body: LibraryNameBody):
    require_csrf(request)
    try:
        return rename_folder(project_id, folder_id, body.name)
    except (KeyError, ValueError, FileExistsError, RuntimeError, OSError) as exc:
        raise_library_error(exc)


@app.delete("/api/library/projects/{project_id}/folders/{folder_id}")
async def delete_library_folder(project_id: str, folder_id: str, request: Request):
    require_csrf(request)
    try:
        delete_folder(project_id, folder_id)
    except (KeyError, ValueError, RuntimeError, OSError) as exc:
        raise_library_error(exc)
    return {"deleted": True}


@app.patch("/api/library/assets/{source_type}/{source_id}/location")
async def move_library_asset(source_type: str, source_id: str, request: Request, body: AssetMoveBody):
    require_csrf(request)
    try:
        return {"assignment": assign_asset(source_type, source_id, body.project_id, body.folder_id)}
    except (KeyError, ValueError, FileExistsError, FileNotFoundError, RuntimeError, OSError) as exc:
        raise_library_error(exc)


@app.patch("/api/library/assets/{source_type}/{source_id}/name")
async def rename_library_asset(source_type: str, source_id: str, request: Request, body: LibraryNameBody):
    require_csrf(request)
    try:
        return rename_asset(source_type, source_id, body.name)
    except (KeyError, ValueError, FileExistsError, FileNotFoundError, RuntimeError, OSError) as exc:
        raise_library_error(exc)


@app.get("/api/video-vault")
async def video_vault():
    return {"items": list_video_vault()}


@app.post("/api/video-vault")
async def add_video_to_vault(request: Request, video: UploadFile = File(...), name: str | None = Form(None)):
    require_csrf(request)
    try:
        return await store_video(video, name)
    except (KeyError, FileNotFoundError, ValueError, RuntimeError, PermissionError, OSError) as exc:
        raise_video_vault_error(exc)


@app.get("/api/video-vault/{item_id}/video")
async def vault_video(item_id: str):
    try:
        result = video_file(item_id)
    except (KeyError, FileNotFoundError, RuntimeError, PermissionError, OSError) as exc:
        raise_video_vault_error(exc)
    if not result:
        raise HTTPException(404, "Video not found")
    item, path = result
    return FileResponse(path, media_type=item["content_type"])


@app.get("/api/video-vault/{item_id}/download")
async def download_vault_video(item_id: str):
    try:
        result = video_file(item_id)
    except (KeyError, FileNotFoundError, RuntimeError, PermissionError, OSError) as exc:
        raise_video_vault_error(exc)
    if not result:
        raise HTTPException(404, "Video not found")
    item, path = result
    return FileResponse(path, media_type=item["content_type"], filename=item["original_name"])


@app.delete("/api/video-vault/{item_id}")
async def remove_video_from_vault(item_id: str, request: Request):
    require_csrf(request)
    try:
        return delete_video_item(item_id)
    except (KeyError, FileNotFoundError, ValueError, RuntimeError, PermissionError, OSError) as exc:
        raise_video_vault_error(exc)


@app.get("/api/events")
async def events(request: Request):
    async def stream():
        while not await request.is_disconnected():
            payload = {"jobs": list_jobs(), "sequences": list_sequences(), "library": list_library(), **public_health()}
            yield "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"
            await asyncio.sleep(4)
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


@app.get("/api/agents/status")
async def agents_status():
    return {"agents": agent_health(), "settings": get_agent_settings()}


@app.get("/api/agents/models")
async def agent_models(request: Request):
    refresh = request.query_params.get("refresh", "").lower() in {"1", "true", "yes"}
    return await asyncio.to_thread(model_catalog, refresh)


@app.get("/api/settings/agents")
async def agent_settings():
    return get_agent_settings()


@app.patch("/api/settings/agents")
async def save_agent_settings(request: Request, body: AgentSettingsBody):
    require_csrf(request)
    efforts = {"none", "low", "medium", "high", "xhigh", "max", "ultra"}
    if body.codex_effort not in efforts or body.agy_effort not in efforts:
        raise HTTPException(400, "Unsupported reasoning level")
    if body.codex_runtime not in {"codex", "agy"} or body.agy_runtime not in {"codex", "agy"}:
        raise HTTPException(400, "Agent runtime must be codex or agy")
    if body.agy_runtime != "agy":
        raise HTTPException(400, "The media-analysis seat must use AGY")
    if not body.codex_model.strip() or not body.agy_model.strip():
        raise HTTPException(400, "Both agent models are required")
    catalog = await asyncio.to_thread(model_catalog)
    for runtime, model in ((body.codex_runtime, body.codex_model), (body.agy_runtime, body.agy_model)):
        if model not in {item["id"] for item in catalog[runtime]}:
            raise HTTPException(400, f"Model {model} is not available through {runtime}")
    return update_agent_settings(**body.model_dump())


@app.get("/api/skills")
async def skills():
    return {"skills": discover_skills()}


@app.post("/api/skills/register")
async def register_skill_route(request: Request, body: RegisterSkillBody):
    require_csrf(request)
    try:
        return register_skill(body.path)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/skills/upload")
async def upload_skill_route(request: Request, package: UploadFile = File(...)):
    require_csrf(request)
    if not package.filename or not package.filename.lower().endswith(".zip"):
        raise HTTPException(400, "Skill package must be a ZIP file")
    data = await package.read(50 * 1024 * 1024 + 1)
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(400, "Skill package is larger than 50 MB")
    upload = MANAGED_SKILLS / f".upload-{uuid.uuid4().hex}.zip"
    upload.write_bytes(data)
    try:
        return install_skill_zip(upload)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        upload.unlink(missing_ok=True)


@app.patch("/api/skills/{skill_id}")
async def update_skill_route(skill_id: str, request: Request, body: SkillBody):
    require_csrf(request)
    skill = set_skill_enabled(skill_id, body.enabled)
    if not skill:
        raise HTTPException(404, "Skill not found")
    return skill


@app.delete("/api/skills/{skill_id}")
async def delete_skill_route(skill_id: str, request: Request):
    require_csrf(request)
    mode = request.query_params.get("mode", "unregister")
    try:
        remove_skill(skill_id, mode)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, PermissionError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"deleted": True, "mode": mode}


@app.get("/api/productions")
async def productions():
    return {
        "productions": list_productions(),
        "active_production": production_orchestrator.current_production,
        "active_productions": sorted(set(production_orchestrator.active_productions + council_controller.active_productions)),
    }


@app.get("/api/council/roles")
async def council_roles():
    # Model discovery has its own cached endpoint. Keeping this endpoint to the
    # static role manifest avoids querying and returning the same catalog twice
    # while the production form loads.
    return {"manifest": role_manifest(),
            "required_role_ids": list(COUNCIL_REQUIRED_ROLE_IDS)}


@app.post("/api/council/validate")
async def validate_council_configuration(request: Request, body: CouncilConfigBody):
    require_csrf(request)
    validation = await asyncio.to_thread(verify_council_config, body.config)
    return validation.model_dump()


@app.get("/api/council/productions/{production_id}")
async def council_production_snapshot(production_id: str):
    production = get_production(production_id, private=True)
    if not production or production.get("pipeline") != COUNCIL_PIPELINE:
        raise HTTPException(404, "Council production not found")
    return council_snapshot(production_id)


def production_with_generation_progress(production: dict[str, Any] | None) -> dict[str, Any] | None:
    """Attach the currently sampled ComfyUI job to a production response."""
    if not production:
        return production
    # Do not let a persisted ``running`` status imply that an agent is still
    # alive.  The in-memory orchestrator/process manager is the source of
    # truth for controller activity; this also lets the room show recovery
    # instead of replaying the last stale agent message.
    is_council = production.get("pipeline") == COUNCIL_PIPELINE
    production["controller_active"] = (
        council_controller.has_active_work(production["id"]) if is_council
        else production_orchestrator.has_active_work(production["id"])
    )
    if is_council:
        production["council"] = council_snapshot(production["id"])
        council = production["council"] or {}
        production["shots"] = council_shot_prompt_projection(
            production["id"], production.get("shots", []),
            deliverables=council.get("deliverables"), tasks=council.get("tasks"),
        )
        return production
    production["agent_activity"] = process_manager.get_activity(production["id"])
    current_job_id = production_orchestrator.current_jobs.get(production["id"])
    if not current_job_id:
        return production
    job = get_job(current_job_id, public=False)
    if not job:
        return production
    current_shot = next(
        (
            shot for shot in production.get("shots", [])
            if any(attempt.get("job_id") == current_job_id for attempt in shot.get("attempts", []))
        ),
        None,
    )
    production["generation_progress"] = {
        "job_id": current_job_id,
        "status": job.get("status"),
        "phase": job.get("phase"),
        "progress": float(job.get("progress") or 0),
        "step": int(job.get("step") or 0),
        "total_steps": int(job.get("total_steps") or 0),
        "eta_seconds": job.get("eta_seconds"),
        "shot_id": current_shot.get("id") if current_shot else None,
        "shot_index": current_shot.get("shot_index") if current_shot else None,
        "shot_title": current_shot.get("title") if current_shot else None,
    }
    return production


@app.get("/api/productions/{production_id}")
async def production_detail(
    production_id: str, message_limit: int = 60, message_before: int | None = None,
    include_resolved_decisions: bool = False,
):
    # The production room only needs the recent council window for its first
    # render. Older messages can be requested explicitly without making every
    # refresh transfer the complete agent transcript.
    safe_limit = max(20, min(message_limit, 500))
    production = get_production(
        production_id, include_messages=True, message_limit=safe_limit,
        message_before=message_before,
    )
    if not production:
        raise HTTPException(404, "Production not found")
    if not include_resolved_decisions:
        # The room only renders actionable review cards. Historical resolved
        # decision payloads can be very large and are already represented in
        # the council transcript/export, so do not resend them every refresh.
        production["decisions"] = [
            decision for decision in production.get("decisions", [])
            if decision.get("status") == "pending"
        ]
    return production_with_generation_progress(production)


@app.patch("/api/productions/{production_id}/settings")
async def update_production_settings_route(
    production_id: str, request: Request, body: ProductionSettingsBody,
):
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    supplied_values = {
        key: value for key, value in body.model_dump(exclude={"reason", "council_config"}).items()
        if value is not None
    }
    # Configuration is intentionally live-editable. A provider process that
    # already started keeps the model/effort it was launched with; queued,
    # waiting, and subsequent turns use the newly saved revision. Do not force
    # users to pause a production merely to change an agent model or thinking
    # level.
    values = supplied_values
    if values.get("participation_mode") not in {None, "autonomous", "interactive"}:
        raise HTTPException(400, "Unsupported participation mode")
    if values.get("continuity_mode") not in {None, "sequential", "hard_cut", "segmented", "hybrid"}:
        raise HTTPException(400, "Unsupported continuity mode")
    if values.get("generation_audio_mode") not in {None, "auto", "lip_sync", "silent"}:
        raise HTTPException(400, "Generation audio mode must be auto, lip_sync, or silent")
    merged = {**production, **values}
    try:
        generation_defaults = normalize_production_generation(
            merged.get("generation_turbo_profile", "v1"),
            merged.get("generation_steps", 4),
            merged.get("generation_megapixels", 0.7),
            merged.get("generation_aspect_ratio", "16:9"),
            merged.get("generation_megapixel_rules"),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if any(key in values for key in (
        "generation_turbo_profile", "generation_steps", "generation_megapixels",
        "generation_aspect_ratio", "generation_megapixel_rules",
    )):
        values.update(generation_defaults)
    for key in ("codex_runtime", "agy_runtime"):
        if values.get(key) not in {None, "codex", "agy"}:
            raise HTTPException(400, "Agent runtime must be codex or agy")
    merged = {**production, **values}
    if merged.get("agy_runtime", "agy") != "agy":
        raise HTTPException(400, "The media-analysis seat must use AGY")
    catalog = await asyncio.to_thread(model_catalog)
    council_validation = None
    if production.get("pipeline") == COUNCIL_PIPELINE:
        if body.council_config is None:
            raise HTTPException(400, "Council configuration is required when editing a Council production")
        council_validation = verify_council_config(body.council_config, catalog=catalog)
        if not council_validation.valid:
            raise HTTPException(400, {
                "message": "Council configuration is not runnable",
                "validation": council_validation.model_dump(),
            })
    else:
        for seat in ("codex", "agy"):
            runtime = merged.get(f"{seat}_runtime") or seat
            model = merged[f"{seat}_model"]
            option = next((item for item in catalog[runtime] if item["id"] == model), None)
            if not option:
                raise HTTPException(400, f"Model {model} is unavailable through {runtime}")
            if merged[f"{seat}_effort"] not in option.get("efforts", []):
                raise HTTPException(400, f"Unsupported thinking level for {model}")
    if "skills" in values:
        for skill_id in values["skills"]:
            skill = get_skill(str(skill_id))
            if not skill or not skill["enabled"] or not skill["valid"]:
                raise HTTPException(400, f"Selected skill is unavailable: {skill_id}")
    session_fields = {}
    for seat in ("codex", "agy"):
        if any(key in values for key in (f"{seat}_runtime", f"{seat}_model")):
            session_fields[f"{seat}_session_id"] = None
    revision_config = {key: merged[key] for key in (
        "participation_mode", "continuity_mode", "generation_turbo_profile", "generation_steps",
        "generation_megapixels", "generation_aspect_ratio", "generation_audio_mode", "generation_megapixel_rules",
        "codex_runtime", "codex_model", "codex_effort",
        "agy_runtime", "agy_model", "agy_effort", "skills",
    )}
    revision = add_config_revision(production_id, revision_config, body.reason.strip())
    retargeted_tasks = 0
    council_revision = None
    if body.council_config is not None and council_validation is not None:
        council_revision = save_council_config(production_id, body.council_config, council_validation)
        retargeted_tasks = retarget_unstarted_tasks(production_id, council_revision)
    update_production(production_id, **values, **session_fields)
    add_message(production_id, "user", "both", "configuration",
                f"Updated production configuration (revision {revision}).",
                {"revision": revision, "council_revision": council_revision,
                 "reason": body.reason.strip(), "retargeted_unstarted_tasks": retargeted_tasks,
                 "live_edit": production["status"] not in {"draft", "paused", "stopped", "failed", "awaiting_user", "completed"}})
    return get_production(production_id, include_messages=True)


@app.post("/api/productions/{production_id}/references")
async def upload_production_reference(
    production_id: str, request: Request, media: UploadFile = File(...), notes: str = Form(""),
):
    require_csrf(request)
    if not get_production(production_id, private=True):
        raise HTTPException(404, "Production not found")
    return await _store_production_reference_upload(production_id, media, notes)


async def _store_production_reference_upload(
    production_id: str, media: UploadFile, notes: str = "",
):
    content_type = media.content_type or ""
    if content_type.startswith("image/"):
        kind = "image"
    elif content_type.startswith("video/"):
        kind = "video"
    elif content_type.startswith("audio/") or content_type == "application/ogg":
        kind = "audio"
    else:
        raise HTTPException(400, "Reference must be an image, video, or audio file")
    counts = {value: 0 for value in ("image", "video", "audio")}
    for reference in list_references(production_id, private=True):
        counts[reference["kind"]] = counts.get(reference["kind"], 0) + 1
    limits = {"image": 9, "video": 3, "audio": 1}
    if counts[kind] >= limits[kind]:
        raise HTTPException(409, f"A production supports at most {limits[kind]} {kind} reference file(s)")
    saved = await {"image": save_image, "video": save_video, "audio": save_audio}[kind](media)
    comfy_path, comfy_name = saved
    if not comfy_path or not comfy_name:
        raise HTTPException(400, "Reference upload is empty")
    folder = PRODUCTIONS / production_id / "references" / "media"
    folder.mkdir(parents=True, exist_ok=True)
    stored = folder / f"{uuid.uuid4().hex}{Path(comfy_name).suffix}"
    shutil.copy2(comfy_path, stored)
    return add_reference(
        production_id, kind, media.filename or stored.name, str(stored), comfy_path, comfy_name,
        notes.strip()[:4000],
    )


@app.post("/api/productions/{production_id}/references/generate")
async def generate_production_reference(
    production_id: str, request: Request, body: ReferenceGenerateBody,
):
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    if production["status"] in {"queued", "running", "pausing", "retrying", "stopping"}:
        raise HTTPException(409, "Pause or stop the production before manually generating a reference")
    name = body.name.strip()
    prompt = body.prompt.strip()
    if not name or len(name) > 160:
        raise HTTPException(400, "Reference name is required and must be at most 160 characters")
    if not prompt or len(prompt) > 12_000:
        raise HTTPException(400, "Reference prompt is required and must be at most 12,000 characters")
    if body.provider not in {"auto", "codex", "agy"}:
        raise HTTPException(400, "Image provider must be auto, codex, or agy")
    if sum(1 for item in list_references(production_id, private=True) if item["kind"] == "image") >= 9:
        raise HTTPException(409, "A production supports at most 9 image references")
    try:
        reference = await production_orchestrator.generate_manual_reference(
            production_id, name, prompt, body.provider,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'")) from exc
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"reference": reference, "production": get_production(production_id, include_messages=True)}


@app.post("/api/productions/{production_id}/references/retry")
async def retry_production_reference_generation(production_id: str, request: Request):
    """Resume a failed reference handoff from its persistent checkpoint."""
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    if production["stage"] != "reference_generation":
        raise HTTPException(409, "Reference generation is not the current production stage")
    if production["status"] in {"queued", "running", "pausing", "retrying", "stopping"}:
        raise HTTPException(409, "Reference generation is already running")
    if production["status"] not in {"awaiting_user", "failed", "paused", "stopped"}:
        raise HTTPException(409, "Reference generation cannot be retried from the current state")
    plan_path = PRODUCTIONS / production_id / "references" / "reference_plan.json"
    if not plan_path.is_file():
        raise HTTPException(409, "The approved reference plan is missing")
    update_production(production_id, status="queued", pause_requested=0, stop_requested=0, error=None)
    add_message(
        production_id, "user", "both", "control",
        "Retry reference generation from the last preserved checkpoint.",
        {"stage": "reference_generation", "fresh_attempt": True},
    )
    add_event(production_id, "production.reference_generation_retry_requested", {"stage": "reference_generation"})
    production_orchestrator.notify()
    return get_production(production_id, include_messages=True)


@app.get("/api/productions/{production_id}/references/{reference_id}/file")
async def production_reference_file(production_id: str, reference_id: str):
    reference = get_reference(production_id, reference_id, private=True)
    if not reference:
        raise HTTPException(404, "Reference not found")
    path = Path(reference["path"])
    if not path.is_file():
        raise HTTPException(410, "Reference file is missing")
    return FileResponse(path, filename=reference["name"])


def _production_reference_thumbnail(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened)
        if image.mode != "RGB":
            image = image.convert("RGB")
        image.thumbnail((420, 315), Image.Resampling.LANCZOS)
        temporary = destination.with_suffix(".tmp.jpg")
        image.save(temporary, format="JPEG", quality=78, optimize=True)
        temporary.replace(destination)


@app.get("/api/productions/{production_id}/references/{reference_id}/thumbnail")
async def production_reference_thumbnail(production_id: str, reference_id: str):
    reference = get_reference(production_id, reference_id, private=True)
    if not reference or reference.get("kind") != "image":
        raise HTTPException(404, "Image reference not found")
    source = Path(reference["path"])
    if not source.is_file():
        raise HTTPException(410, "Reference file is missing")
    destination = PRODUCTIONS / production_id / ".thumbnails" / f"{reference_id}.jpg"
    if not destination.is_file() or destination.stat().st_mtime_ns < source.stat().st_mtime_ns:
        try:
            await asyncio.to_thread(_production_reference_thumbnail, source, destination)
        except (OSError, UnidentifiedImageError) as exc:
            raise HTTPException(422, "Reference thumbnail could not be created") from exc
    return FileResponse(destination, media_type="image/jpeg")


@app.delete("/api/productions/{production_id}/references/{reference_id}")
async def delete_production_reference(production_id: str, reference_id: str, request: Request):
    require_csrf(request)
    try:
        reference = delete_reference(production_id, reference_id)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not reference:
        raise HTTPException(404, "Reference not found")
    Path(reference["path"]).unlink(missing_ok=True)
    Path(reference["comfy_path"]).unlink(missing_ok=True)
    return {"deleted": True}


@app.patch("/api/productions/{production_id}/shots/{shot_id}")
async def edit_production_shot(production_id: str, shot_id: str, request: Request, body: ShotEditBody):
    require_csrf(request)
    production = get_production(production_id, private=True)
    shots = list_shots(production_id, private=True)
    shot = next((item for item in shots if item["id"] == shot_id), None)
    if not production or not shot:
        raise HTTPException(404, "Production shot not found")
    editable_while_active = (
        production["status"] in {"queued", "running", "pausing", "retrying", "stopping"}
        and shot.get("status") == "planned"
        and not shot.get("attempts")
    )
    if production["status"] not in {"draft", "paused", "stopped", "failed", "awaiting_user"} and not editable_while_active:
        raise HTTPException(409, "Pause the production before editing shots")
    values = {key: value for key, value in body.model_dump().items() if value is not None}
    merged = {**shot, **values}
    if merged["mode"] not in {"text", "opening", "reference"}:
        raise HTTPException(400, "Shot mode must be text, opening, or reference")
    if merged["continuity"] not in {"hard_cut", "sequential"}:
        raise HTTPException(400, "Shot continuity must be hard_cut or sequential")
    if merged.get("audio_mode", "silent") not in {"silent", "lip_sync"}:
        raise HTTPException(400, "Shot audio mode must be silent or lip_sync")
    if merged.get("audio_source", "song") not in {"song", "reference"}:
        raise HTTPException(400, "Shot audio source must be song or reference")
    if not str(merged["title"]).strip() or not str(merged["prompt"]).strip():
        raise HTTPException(400, "Shot title and prompt are required")
    reference_ids = [str(value) for value in merged.get("reference_ids", [])]
    references = [get_reference(production_id, value, private=True) for value in reference_ids]
    if any(item is None for item in references):
        raise HTTPException(400, "One or more references do not belong to this production")
    if merged["mode"] == "reference" and not reference_ids:
        raise HTTPException(400, "R2V shots require at least one reference")
    if merged.get("audio_mode", "silent") == "lip_sync" and merged["mode"] == "reference":
        raise HTTPException(400, "Production R2V + lip-sync is reserved for a future workflow; use T2V or I2V")
    if merged.get("audio_mode", "silent") == "lip_sync":
        try:
            audio_start = float(merged.get("audio_start") or 0)
            audio_duration = float(merged.get("audio_duration") or merged["duration"])
        except (TypeError, ValueError) as exc:
            raise HTTPException(400, "Lip-sync audio timing must be numeric") from exc
        if not math.isfinite(audio_start) or audio_start < 0:
            raise HTTPException(400, "Lip-sync audio start must be non-negative")
        if not math.isfinite(audio_duration) or not 0.5 <= audio_duration <= 60:
            raise HTTPException(400, "Lip-sync audio duration must be between 0.5 and 60 seconds")
        if merged.get("audio_source", "song") == "reference":
            selected_audio = None
            requested_audio_id = str(merged.get("audio_reference_id") or "")
            if requested_audio_id:
                selected_audio = get_reference(production_id, requested_audio_id, private=True)
                if not selected_audio or selected_audio["kind"] != "audio":
                    raise HTTPException(400, "The selected audio reference does not belong to this production")
                if selected_audio["id"] not in reference_ids:
                    reference_ids.append(selected_audio["id"])
                    references.append(selected_audio)
            else:
                selected_audio = next((item for item in references if item and item["kind"] == "audio"), None)
            if not selected_audio:
                raise HTTPException(400, "Choose an assigned audio reference for this lip-sync shot")
    elif merged.get("audio_source", "song") != "song":
        raise HTTPException(400, "A reference audio source requires lip-sync mode")
    if merged["mode"] == "opening" and merged["continuity"] != "sequential" and not any(item["kind"] == "image" for item in references):
        raise HTTPException(400, "Independent I2V shots require an image reference")
    try:
        normalized = normalize_generation_settings(
            "lip_sync" if merged.get("audio_mode", "silent") == "lip_sync" else merged["mode"],
            merged["engine"], int(merged["steps"]),
            turbo_profile=merged["turbo_profile"], megapixels=float(merged["megapixels"]),
            aspect_ratio=merged["aspect_ratio"],
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    values.update({"title": str(merged["title"]).strip(), "prompt": str(merged["prompt"]).strip(),
                   "steps": normalized.steps, "megapixels": normalized.megapixels,
                   "aspect_ratio": normalized.aspect_ratio, "turbo_profile": normalized.turbo_profile,
                   "reference_ids": reference_ids,
                   "audio_mode": merged.get("audio_mode", "silent"),
                   "audio_source": merged.get("audio_source", "song"),
                   "audio_start": float(merged.get("audio_start") or 0),
                   "audio_duration": float(merged.get("audio_duration") or merged["duration"])
                   if merged.get("audio_mode", "silent") == "lip_sync" else None,
                   "audio_reference_id": merged.get("audio_reference_id") if merged.get("audio_mode", "silent") == "lip_sync" and merged.get("audio_source", "song") == "reference" else None})
    if shot.get("accepted_attempt"):
        values.update({"status": "planned", "accepted_attempt": None})
    update_shot(shot_id, **values)
    add_event(production_id, "shot.updated", {"shot_id": shot_id})
    return production_with_generation_progress(get_production(production_id, include_messages=True))


@app.post("/api/productions/{production_id}/shots/{shot_id}/retry")
async def retry_production_shot(production_id: str, shot_id: str, request: Request, body: RetryShotBody):
    require_csrf(request)
    production = get_production(production_id, private=True)
    shots = list_shots(production_id, private=True)
    shot = next((item for item in shots if item["id"] == shot_id), None)
    if not production or not shot:
        raise HTTPException(404, "Production shot not found")
    if production.get("participation_mode") == "autonomous":
        raise HTTPException(
            409,
            "Autonomous productions regenerate shots automatically after review; no manual retry is required.",
        )
    if production["status"] in {"queued", "running", "pausing", "retrying", "stopping"}:
        raise HTTPException(409, "Pause or stop the production before retrying a shot")
    updates: dict[str, object] = {"status": "planned", "accepted_attempt": None}
    if body.prompt is not None:
        if not body.prompt.strip():
            raise HTTPException(400, "Retry prompt cannot be empty")
        updates["prompt"] = body.prompt.strip()
    update_shot(shot_id, **updates)
    if body.regenerate_downstream:
        for later in shots:
            if later["shot_index"] > shot["shot_index"] and later["continuity"] == "sequential":
                update_shot(later["id"], status="planned", accepted_attempt=None)
    update_production(production_id, status="queued", stage="shot_generation", progress=.65, error=None)
    add_message(production_id, "user", "both", "control", f"Retry {shot['title']} and affected sequential shots.")
    production_orchestrator.notify()
    return get_production(production_id, include_messages=True)


@app.post("/api/productions/{production_id}/imports/jobs")
async def import_jobs_into_production(production_id: str, request: Request, body: ImportJobsBody):
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    if production["status"] in {"queued", "running", "pausing", "retrying", "stopping"}:
        raise HTTPException(409, "Pause the production before importing results")
    if not body.job_ids or len(body.job_ids) > 50 or len(set(body.job_ids)) != len(body.job_ids):
        raise HTTPException(400, "Choose between 1 and 50 unique jobs")
    jobs = [get_job(job_id, public=False) for job_id in body.job_ids]
    resolved_jobs: list[dict[str, Any]] = []
    for job in jobs:
        if not job or job["status"] != "completed":
            raise HTTPException(409, "Every imported job must be completed and its video must exist")
        path = resolve_asset_path("job", job["id"])
        if not path:
            raise HTTPException(409, "Every imported job must be completed and its video must exist")
        resolved_jobs.append({**job, "output_path": str(path)})
    jobs = resolved_jobs
    import_completed_jobs(production_id, jobs)
    return get_production(production_id, include_messages=True)


@app.patch("/api/productions/{production_id}/archive")
async def archive_production(production_id: str, request: Request, body: ArchiveBody):
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    if production["status"] in {"queued", "running", "pausing", "retrying", "stopping"}:
        raise HTTPException(409, "An active production cannot be archived")
    update_production(production_id, archived=int(body.archived))
    add_event(production_id, "production.archived" if body.archived else "production.unarchived")
    return get_production(production_id, include_messages=True)


@app.post("/api/productions/{production_id}/duplicate")
async def duplicate_production(production_id: str, request: Request):
    require_csrf(request)
    source = get_production(production_id, private=True)
    if not source:
        raise HTTPException(404, "Production not found")
    duplicate_id = uuid.uuid4().hex
    intake = PRODUCTIONS / duplicate_id / "intake"
    intake.mkdir(parents=True, exist_ok=False)
    song_source = Path(source["song_path"])
    song_target = intake / song_source.name
    shutil.copy2(song_source, song_target)
    try:
        duplicate = create_production({
            "id": duplicate_id, "title": source["title"] + " (copy)", "lyrics": source["lyrics"],
            "song_path": str(song_target), "song_name": source["song_name"], "concept": source["concept"],
            "participation_mode": source["participation_mode"], "continuity_mode": source["continuity_mode"],
            "codex_runtime": source.get("codex_runtime", "codex"), "codex_model": source["codex_model"],
            "codex_effort": source["codex_effort"], "agy_runtime": source.get("agy_runtime", "agy"),
            "agy_model": source["agy_model"], "agy_effort": source["agy_effort"],
            "generation_turbo_profile": source.get("generation_turbo_profile", "v1"),
            "generation_steps": source.get("generation_steps", 4),
            "generation_megapixels": source.get("generation_megapixels", 0.7),
            "generation_aspect_ratio": source.get("generation_aspect_ratio", "16:9"),
            "generation_megapixel_rules": source.get("generation_megapixel_rules"),
            "skills": source["skills"], "approval_gates": source["approval_gates"],
        })
        # Duplicate reusable reference media, never generated attempts/results.
        reference_map: dict[str, str] = {}
        for reference in list_references(production_id, private=True):
            suffix = Path(reference["path"]).suffix
            stored_dir = PRODUCTIONS / duplicate_id / "references" / "media"
            stored_dir.mkdir(parents=True, exist_ok=True)
            stored = stored_dir / f"{uuid.uuid4().hex}{suffix}"
            comfy = INPUT / f"production_ref_{uuid.uuid4().hex}{suffix}"
            shutil.copy2(reference["path"], stored)
            shutil.copy2(reference["path"], comfy)
            copied = add_reference(duplicate_id, reference["kind"], reference["name"], str(stored), str(comfy), comfy.name, reference["notes"])
            reference_map[reference["id"]] = copied["id"]
        source_shots = list_shots(production_id, private=True)
        if source_shots:
            replace_shot_plan(duplicate_id, [{
                "title": shot["title"], "prompt": shot["prompt"], "mode": shot["mode"],
                "continuity": shot["continuity"], "duration": shot["duration"],
                "audio_mode": shot.get("audio_mode", "silent"), "audio_source": shot.get("audio_source", "song"),
                "audio_start": shot.get("audio_start", 0), "audio_duration": shot.get("audio_duration"),
                "audio_reference_id": reference_map.get(shot.get("audio_reference_id")) if shot.get("audio_reference_id") else None,
                "megapixels": shot["megapixels"], "aspect_ratio": shot["aspect_ratio"],
                "steps": shot["steps"], "engine": shot["engine"],
                "turbo_profile": shot["turbo_profile"],
                "reference_ids": [reference_map[value] for value in shot.get("reference_ids", []) if value in reference_map],
            } for shot in source_shots])
        return get_production(duplicate_id, include_messages=True) or duplicate
    except (KeyError, ValueError, FileExistsError, FileNotFoundError, RuntimeError, OSError) as exc:
        shutil.rmtree(PRODUCTIONS / duplicate_id, ignore_errors=True)
        with connect() as db:
            db.execute("DELETE FROM productions WHERE id=?", (duplicate_id,))
        raise


@app.get("/api/productions/{production_id}/export")
async def export_production(production_id: str):
    production = get_production(production_id, include_messages=True)
    private = get_production(production_id, private=True)
    if not production or not private:
        raise HTTPException(404, "Production not found")
    folder = PRODUCTIONS / production_id
    export_path = folder / f"{production_id}-export.zip"
    manifest = folder / "export-manifest.json"
    manifest.write_text(json.dumps(production, ensure_ascii=False, indent=2), encoding="utf-8")
    with zipfile.ZipFile(export_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in folder.rglob("*"):
            if path.is_file() and path != export_path:
                archive.write(path, path.relative_to(folder))
    return FileResponse(export_path, filename=f"{production['title']}-production.zip", media_type="application/zip")


@app.delete("/api/productions/{production_id}")
async def delete_production_route(production_id: str, request: Request):
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    if production["status"] in {"queued", "running", "pausing", "retrying", "stopping"}:
        raise HTTPException(409, "Stop the production before deleting it")
    references = list_references(production_id, private=True)
    target = (PRODUCTIONS / production_id).resolve()
    if target.parent != PRODUCTIONS.resolve():
        raise HTTPException(400, "Invalid production folder")
    with connect() as db:
        db.execute("DELETE FROM productions WHERE id=?", (production_id,))
    for reference in references:
        Path(reference["comfy_path"]).unlink(missing_ok=True)
    shutil.rmtree(target, ignore_errors=True)
    return {"deleted": True}


@app.post("/api/productions")
async def create_production_route(
    request: Request,
    pipeline: str = Form(LEGACY_PIPELINE),
    title: str = Form(...),
    lyrics: str = Form(...),
    song: UploadFile = File(...),
    concept: str = Form(""),
    participation_mode: str = Form("interactive"),
    continuity_mode: str = Form("hybrid"),
    generation_turbo_profile: str = Form("v1"),
    generation_steps: int = Form(4),
    generation_megapixels: float = Form(0.7),
    generation_aspect_ratio: str = Form("16:9"),
    generation_audio_mode: str = Form("auto"),
    generation_megapixel_rules_json: str = Form("[]"),
    codex_runtime: str = Form(""),
    codex_model: str = Form(""),
    codex_effort: str = Form(""),
    agy_runtime: str = Form(""),
    agy_model: str = Form(""),
    agy_effort: str = Form(""),
    skills_json: str = Form("[]"),
    approval_gates_json: str = Form("[]"),
    council_config_json: str = Form(""),
    reference_files: list[UploadFile] = File(default=[]),
):
    require_csrf(request)
    if not title.strip() or len(title) > 160:
        raise HTTPException(400, "Production title is required and must be at most 160 characters")
    if pipeline != COUNCIL_PIPELINE and not lyrics.strip():
        raise HTTPException(400, "Lyrics are required and must be at most 200,000 characters")
    if len(lyrics) > 200_000:
        raise HTTPException(400, "Lyrics must be at most 200,000 characters")
    if participation_mode not in {"autonomous", "interactive"}:
        raise HTTPException(400, "Participation mode must be autonomous or interactive")
    if continuity_mode not in {"sequential", "hard_cut", "segmented", "hybrid"}:
        raise HTTPException(400, "Unsupported continuity mode")
    if pipeline not in {LEGACY_PIPELINE, COUNCIL_PIPELINE}:
        raise HTTPException(400, "Unsupported production pipeline")
    if generation_audio_mode not in {"auto", "lip_sync", "silent"}:
        raise HTTPException(400, "Generation audio mode must be auto, lip_sync, or silent")
    try:
        generation_megapixel_rules = json.loads(generation_megapixel_rules_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(400, "Megapixel rules must be a JSON array") from exc
    if not isinstance(generation_megapixel_rules, list):
        raise HTTPException(400, "Megapixel rules must be a JSON array")
    try:
        generation_defaults = normalize_production_generation(
            generation_turbo_profile, generation_steps, generation_megapixels,
            generation_aspect_ratio, generation_megapixel_rules or None,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    allowed_audio = {
        "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3",
        "audio/mp4": ".m4a", "audio/x-m4a": ".m4a", "audio/aac": ".aac",
        "audio/flac": ".flac", "audio/ogg": ".ogg", "audio/webm": ".webm",
        "video/webm": ".webm",
    }
    content_type = (song.content_type or "").split(";", 1)[0].strip().lower()
    suffix = allowed_audio.get(content_type)
    if not suffix:
        raise HTTPException(400, "Song must be WAV, MP3, M4A, AAC, FLAC, OGG or WebM")
    data = await song.read(250 * 1024 * 1024 + 1)
    if len(data) > 250 * 1024 * 1024:
        raise HTTPException(400, "Song is larger than 250 MB")
    try:
        selected_skills = json.loads(skills_json)
        approval_gates = json.loads(approval_gates_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(400, "Skills and approval gates must be JSON arrays") from exc
    if not isinstance(selected_skills, list) or not isinstance(approval_gates, list):
        raise HTTPException(400, "Skills and approval gates must be arrays")
    for skill_id in selected_skills:
        skill = get_skill(str(skill_id))
        if not skill or not skill["enabled"] or not skill["valid"]:
            raise HTTPException(400, f"Selected skill is unavailable: {skill_id}")
    settings = get_agent_settings()
    catalog = await asyncio.to_thread(model_catalog)
    council_config: CouncilConfig | None = None
    council_validation = None
    if pipeline == COUNCIL_PIPELINE:
        if not council_config_json.strip():
            raise HTTPException(400, "Council configuration is required")
        try:
            council_config = CouncilConfig.model_validate_json(council_config_json)
            council_validation = verify_council_config(council_config, catalog=catalog)
        except (ValueError, ValidationError) as exc:
            raise HTTPException(400, f"Invalid council configuration: {exc}") from exc
        if not council_validation.valid:
            raise HTTPException(400, {"message": "Council configuration is not runnable", "validation": council_validation.model_dump()})
        primary = council_config.seats[0]
        selected_codex_runtime = primary.runtime
        selected_codex_model = primary.model
        selected_codex_effort = primary.effort
        selected_agy_runtime = primary.runtime
        selected_agy_model = primary.model
        selected_agy_effort = primary.effort
    else:
        selected_codex_runtime = codex_runtime.strip() or settings.get("codex_runtime", "codex")
        selected_agy_runtime = agy_runtime.strip() or settings.get("agy_runtime", "agy")
        if selected_codex_runtime not in {"codex", "agy"} or selected_agy_runtime not in {"codex", "agy"}:
            raise HTTPException(400, "Agent runtime must be codex or agy")
        if selected_agy_runtime != "agy":
            raise HTTPException(400, "The media-analysis seat must use AGY")
        codex_options = {item["id"]: item for item in catalog[selected_codex_runtime]}
        agy_options = {item["id"]: item for item in catalog[selected_agy_runtime]}
        selected_codex_model = codex_model.strip() or settings["codex_model"]
        selected_agy_model = agy_model.strip() or settings["agy_model"]
        if not codex_model.strip() and selected_codex_model not in codex_options and catalog[selected_codex_runtime]:
            selected_codex_model = catalog[selected_codex_runtime][0]["id"]
        if not agy_model.strip() and selected_agy_model not in agy_options and catalog[selected_agy_runtime]:
            selected_agy_model = catalog[selected_agy_runtime][0]["id"]
        if selected_codex_model not in codex_options:
            raise HTTPException(400, f"Model {selected_codex_model} is unavailable through {selected_codex_runtime}")
        if selected_agy_model not in agy_options:
            raise HTTPException(400, f"Model {selected_agy_model} is unavailable through {selected_agy_runtime}")
        selected_codex_effort = codex_effort.strip() or settings["codex_effort"]
        selected_agy_effort = agy_effort.strip() or settings["agy_effort"]
        if selected_codex_effort not in codex_options[selected_codex_model].get("efforts", []):
            if codex_effort.strip():
                raise HTTPException(400, f"Unsupported thinking level for {selected_codex_model}")
            selected_codex_effort = codex_options[selected_codex_model].get("default_effort") or codex_options[selected_codex_model]["efforts"][0]
        if selected_agy_effort not in agy_options[selected_agy_model].get("efforts", []):
            if agy_effort.strip():
                raise HTTPException(400, f"Unsupported thinking level for {selected_agy_model}")
            selected_agy_effort = agy_options[selected_agy_model].get("default_effort") or agy_options[selected_agy_model]["efforts"][0]
    production_id = uuid.uuid4().hex
    intake = PRODUCTIONS / production_id / "intake"
    intake.mkdir(parents=True, exist_ok=False)
    song_path = intake / ("song" + suffix)
    song_path.write_bytes(data)
    try:
        created = create_production({
            "id": production_id, "pipeline": pipeline, "title": title.strip(), "lyrics": lyrics.strip(),
            "song_path": str(song_path), "song_name": song.filename or song_path.name,
            "concept": concept.strip(), "participation_mode": participation_mode,
            "continuity_mode": continuity_mode,
            "codex_runtime": selected_codex_runtime,
            "codex_model": selected_codex_model,
            "codex_effort": selected_codex_effort,
            "agy_runtime": selected_agy_runtime,
            "agy_model": selected_agy_model,
            "agy_effort": selected_agy_effort,
            "generation_audio_mode": generation_audio_mode,
            **generation_defaults,
            "skills": [str(value) for value in selected_skills],
            "approval_gates": [str(value) for value in approval_gates],
        })
        if council_config and council_validation:
            save_council_config(production_id, council_config, council_validation)
        for reference_file in reference_files:
            await _store_production_reference_upload(production_id, reference_file)
        return get_production(production_id, include_messages=True) or created
    except Exception:
        shutil.rmtree(PRODUCTIONS / production_id, ignore_errors=True)
        raise


@app.post("/api/productions/{production_id}/start")
async def start_production(production_id: str, request: Request):
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    if production["status"] not in {"draft", "paused", "stopped", "failed"}:
        raise HTTPException(409, "Production cannot be started from its current state")
    is_council = production.get("pipeline") == COUNCIL_PIPELINE
    stage = "song_analysis" if production["status"] == "draft" else production["stage"]
    update_production(
        production_id, status="queued", stage=stage, pause_requested=0,
        stop_requested=0, intervention_requested=0, error=None,
    )
    add_message(production_id, "user", "both", "control", "Start or resume production.")
    (council_controller if is_council else production_orchestrator).notify()
    return get_production(production_id, include_messages=True)


@app.post("/api/productions/{production_id}/pause")
async def pause_production(production_id: str, request: Request):
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    if production["status"] in {"queued", "running", "retrying"}:
        update_production(production_id, status="pausing" if production["status"] == "running" else "paused", pause_requested=1 if production["status"] == "running" else 0)
        if production["status"] == "running":
            if production.get("pipeline") == COUNCIL_PIPELINE:
                await council_controller.cancel(production_id)
            else:
                await production_orchestrator.cancel_agents(production_id)
    return get_production(production_id, include_messages=True)


@app.post("/api/productions/{production_id}/resume")
async def resume_production(production_id: str, request: Request):
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    if production["status"] not in {"paused", "stopped", "failed"}:
        raise HTTPException(409, "Production is not paused")
    update_production(
        production_id, status="queued", pause_requested=0,
        stop_requested=0, intervention_requested=0, error=None,
    )
    add_message(production_id, "user", "both", "control", "Resume from the last checkpoint.")
    (council_controller if production.get("pipeline") == COUNCIL_PIPELINE else production_orchestrator).notify()
    return get_production(production_id, include_messages=True)


@app.post("/api/productions/{production_id}/stop")
async def stop_production(production_id: str, request: Request, body: ProductionControlBody):
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    active = production["status"] in {"running", "retrying", "pausing"}
    update_production(production_id, status="stopping" if active else "stopped", stop_requested=1 if active else 0)
    is_council = production.get("pipeline") == COUNCIL_PIPELINE
    if active:
        if is_council:
            await council_controller.cancel(production_id)
        else:
            await production_orchestrator.cancel_agents(production_id)
    if body.cancel_generation and not is_council:
        await production_orchestrator.cancel_generation(production_id)
    add_message(production_id, "user", "both", "control", "Stop production and preserve the current checkpoint.")
    return get_production(production_id, include_messages=True)


@app.post("/api/productions/{production_id}/interventions")
async def production_intervention(production_id: str, request: Request, body: InterventionBody):
    require_csrf(request)
    if not body.content.strip() or len(body.content) > 20_000:
        raise HTTPException(400, "Message is required and must be at most 20,000 characters")
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    content = body.content.strip()
    if production.get("pipeline") == COUNCIL_PIPELINE:
        snapshot = council_snapshot(production_id) or {}
        seats = snapshot.get("seats") or []
        seat_ids = {str(seat["id"]) for seat in seats}
        if body.recipient == "both":
            targets = sorted(seat_ids)
        elif body.recipient in {"codex", "agy"}:
            targets = [str(seat["id"]) for seat in seats if seat.get("runtime") == body.recipient]
        elif body.recipient in seat_ids:
            targets = [body.recipient]
        else:
            raise HTTPException(400, "Recipient must be all seats, a runtime, or a configured Council seat")
        if not targets:
            raise HTTPException(400, "No Council seat matches the selected recipient")
        comfy_active = await council_controller.comfy_generation_running(production_id)
        controller_active = council_controller.has_active_work(production_id)
        intervention = add_council_intervention(
            production_id, content, targets,
            queued_reason=("ComfyUI generation is active; deliver at the next safe checkpoint"
                           if comfy_active else
                           "current Council work will be cancelled and resumed from the saved checkpoint"
                           if controller_active else "Council is idle"),
        )
        message = add_message(
            production_id, "user", body.recipient, "intervention", content,
            {"pipeline": COUNCIL_PIPELINE, "intervention_id": intervention["id"],
             "target_seat_ids": targets,
             "execution_status": "queued" if comfy_active else "accepted"},
        )
        if comfy_active:
            # Never interrupt an actively sampled Comfy job. The next Council
            # turn consumes the durable intervention after the safe checkpoint.
            update_production(
                production_id, status="running", pause_requested=0, stop_requested=0,
                intervention_requested=1, error=None,
            )
            add_message(
                production_id, "system", "all", "intervention_status",
                "Council intervention queued for the active ComfyUI generation. It will be delivered at the next safe checkpoint; the current generation is not being interrupted.",
                {"pipeline": COUNCIL_PIPELINE, "intervention_id": intervention["id"],
                 "target_seat_ids": targets, "state": "queued",
                 "comfy_generation_running": True},
            )
        else:
            # Match Legacy: an agent/controller turn is cancellable immediately
            # when Comfy is idle or stopped.  The durable Council intervention
            # remains acknowledged (rather than falsely applied) until the
            # addressed saved session consumes it on its next turn.
            cancelled = {"controller": False, "agent": False, "generation": False}
            if controller_active:
                try:
                    cancelled["controller"] = await council_controller.cancel(production_id)
                except Exception as exc:
                    cancelled["cancel_error"] = type(exc).__name__
            update_intervention(
                intervention["id"], "acknowledged",
                acknowledged_at=now_iso(),
                queued_reason="Accepted immediately; no active ComfyUI generation was running",
            )
            update_production(
                production_id, status="queued", pause_requested=0, stop_requested=0,
                intervention_requested=0, error=None,
            )
            add_message(
                production_id, "system", "all", "intervention_status",
                "Council intervention accepted immediately because ComfyUI is not actively generating. The cancelled or idle controller will resume from the saved checkpoint and the addressed sessions will receive your guidance.",
                {"pipeline": COUNCIL_PIPELINE, "intervention_id": intervention["id"],
                 "target_seat_ids": targets, "state": "acknowledged",
                 "applied_immediately": True, "comfy_generation_running": False,
                 "cancelled": cancelled},
            )
        council_controller.notify()
        return {"message": message, "intervention": get_intervention(intervention["id"]) or intervention,
                "production": production_with_generation_progress(get_production(production_id, include_messages=True))}
    if body.recipient not in {"both", "codex", "agy"}:
        raise HTTPException(400, "Recipient must be both, codex or agy")
    autonomous = production.get("participation_mode") == "autonomous"
    message = add_message(
        production_id, "user", body.recipient, "intervention", content,
        {"priority": "user", "interrupt": True, "execution_status": "pending",
         "previous_status": production["status"]},
    )
    # Stop every in-memory owner before re-queuing. Killing only the CLI child
    # leaves a controller task registered and prevents the scheduler from ever
    # applying the intervention.
    active = production["status"] in {"running", "retrying", "pausing"} or production_orchestrator.has_active_work(production_id)
    if active and not autonomous:
        update_production(
            production_id, status="pausing", intervention_requested=1,
            pause_requested=0, stop_requested=0, error=None,
        )
        add_message(
            production_id, "system", "all", "status",
            "Autonomous intervention received. Replacing the current turn at the next safe checkpoint and continuing automatically."
            if autonomous
            else "Intervention received. Stopping the current agent work and preparing to resume from the last safe checkpoint.",
            {"intervention": True, "recipient": body.recipient, "interrupt": True,
             "autonomous": autonomous, "auto_continue": autonomous},
        )
        add_event(production_id, "production.intervention_requested", {
            "recipient": body.recipient,
            "stage": production.get("stage"),
            "cancel_generation_requested": bool(production_orchestrator.current_jobs.get(production_id)),
        })
        cancelled: dict[str, Any] = {
            "agent": False, "generation": False, "controller": False,
            "controller_cancel_requested": False,
        }
        try:
            # Keep cancellation alive even if the phone closes the request or
            # temporarily loses its Tailscale connection mid-intervention.
            cancellation = asyncio.create_task(
                production_orchestrator.interrupt_active_work(production_id),
            )
            cancelled = await asyncio.shield(cancellation)
        except BaseException as exc:
            # Persist the handoff even if cancellation itself is interrupted by
            # a provider, client disconnect, or bridge shutdown. The existing
            # controller remains registered until it exits, so queuing here
            # cannot create concurrent production controllers.
            cancelled["handoff_error"] = type(exc).__name__
        finally:
            update_production(
                production_id, status="queued", intervention_requested=0,
                pause_requested=0, stop_requested=0, error=None,
            )
        add_message(
            production_id, "system", "all", "status",
            "Autonomous intervention applied. The saved agent sessions will continue from the checkpoint automatically."
            if autonomous
            else "Intervention applied. Current work stopped; the production is queued to resume from the last safe checkpoint with the saved agent sessions.",
            {"intervention": True, "recipient": body.recipient,
             "resumed_from_checkpoint": True, "cancelled": cancelled,
             "autonomous": autonomous, "auto_continue": autonomous},
        )
        add_event(production_id, "production.intervention_applied", cancelled)
        production_orchestrator.notify()
    elif active:
        # Autonomous work is allowed to finish only when this production owns
        # a prompt that ComfyUI confirms is actively sampling.  A controller
        # can otherwise be busy with an agent turn while ComfyUI is idle or
        # stopped; leaving the intervention flagged in that state made the UI
        # look active forever and prevented the saved conversation from being
        # applied.
        comfy_generation_running = await production_orchestrator.comfy_generation_running(production_id)
        if comfy_generation_running:
            update_production(
                production_id, status="running", intervention_requested=1,
                pause_requested=0, stop_requested=0, error=None,
            )
            add_message(
                production_id, "system", "all", "status",
                "Autonomous intervention queued for the next safe checkpoint because ComfyUI is actively generating. The current generation will finish and the agents will apply your guidance automatically.",
                {"intervention": True, "recipient": body.recipient, "queued_at_safe_checkpoint": True,
                 "comfy_generation_running": True, "autonomous": True, "auto_continue": True},
            )
            add_event(production_id, "production.intervention_queued", {
                "recipient": body.recipient, "stage": production.get("stage"),
                "cancel_generation_requested": False, "comfy_generation_running": True,
                "autonomous": True,
            })
            production_orchestrator.notify()
        else:
            # There is no active Comfy generation to protect.  Cancel only the
            # current agent/controller turn, then immediately hand the saved
            # checkpoint back to the scheduler.  This is an agent intervention,
            # not a Comfy queue wait.
            cancelled: dict[str, Any] = {
                "agent": False, "generation": False, "controller": False,
                "controller_cancel_requested": False,
            }
            if production_orchestrator.has_active_work(production_id):
                try:
                    cancellation = asyncio.create_task(
                        production_orchestrator.interrupt_active_work(production_id),
                    )
                    cancelled = await asyncio.shield(cancellation)
                except BaseException as exc:
                    cancelled["handoff_error"] = type(exc).__name__
            update_production(
                production_id, status="queued", intervention_requested=0,
                pause_requested=0, stop_requested=0, error=None,
            )
            add_message(
                production_id, "system", "all", "status",
                "Autonomous intervention is being applied immediately because ComfyUI is not actively generating. No ComfyUI checkpoint queue was created; the saved agent sessions will continue with your guidance.",
                {"intervention": True, "recipient": body.recipient,
                 "applied_immediately": True, "comfy_generation_running": False,
                 "cancelled": cancelled, "autonomous": True, "auto_continue": True},
            )
            add_event(production_id, "production.intervention_applied_immediately", {
                "recipient": body.recipient, "stage": production.get("stage"),
                "cancel_generation_requested": False, "comfy_generation_running": False,
                "cancelled": cancelled, "autonomous": True,
            })
            production_orchestrator.notify()
    else:
        # Conversation is itself executable work. A paused/failed/awaiting-user
        # production must not require a separate Resume click merely to let the
        # addressed agents answer or apply the request. The intervention turn
        # restores/preserves the prior state according to the agents' explicit
        # resume policy once it has finished.
        update_production(
            production_id, status="queued", intervention_requested=0,
            pause_requested=0, stop_requested=0, error=None,
        )
        add_message(
            production_id, "system", "all", "status",
            "Your message was queued for the addressed agent session. No separate Resume action is required.",
            {"intervention": True, "recipient": body.recipient, "conversation_queued": True},
        )
        production_orchestrator.notify()
    return {"message": message, "production": get_production(production_id, include_messages=True)}


@app.post("/api/productions/{production_id}/decisions/{decision_id}/approve")
async def approve_production_decision(production_id: str, decision_id: str, request: Request, body: DecisionBody):
    require_csrf(request)
    production = get_production(production_id, private=True)
    if not production:
        raise HTTPException(404, "Production not found")
    pending_decision = next(
        (item for item in list_decisions(production_id) if item["id"] == decision_id and item["status"] == "pending"),
        None,
    )
    if not pending_decision:
        raise HTTPException(409, "Decision is not pending")
    if not resolve_decision(production_id, decision_id, "approved", "user", body.resolution):
        raise HTTPException(409, "Decision is not pending")
    if production.get("pipeline") == COUNCIL_PIPELINE:
        if production["stage"] == "user_review":
            update_production(production_id, status="completed", stage="completed", progress=1,
                              finished_at=now_iso(), error=None)
        elif production["stage"] == "planning_review":
            council_controller.approve_planning(production_id)
        elif production["stage"] == "shot_review":
            if not council_controller.approve_waiting_shot(production_id, pending_decision.get("payload") or {}):
                raise HTTPException(409, "No preserved Council shot is waiting for user approval")
        else:
            if not council_controller.approve_waiting_task(production_id, pending_decision.get("payload") or {}):
                raise HTTPException(409, "No Council task is waiting for user approval")
        add_message(production_id, "user", "all", "decision", body.resolution.strip() or "Approved.")
        return get_production(production_id, include_messages=True)
    if production["stage"] == "user_review":
        update_production(production_id, status="completed", stage="completed", progress=1,
                          finished_at=now_iso(), error=None)
        add_message(production_id, "user", "both", "decision", body.resolution.strip() or "Final video approved.")
        return get_production(production_id, include_messages=True)
    next_stage = {"treatment_review": "reference_development", "reference_review": "reference_generation",
                  "prompt_review": "shot_generation", "shot_review": "shot_generation"}.get(production["stage"])
    if next_stage:
        update_production(production_id, status="queued", stage=next_stage, error=None)
        production_orchestrator.notify()
    add_message(production_id, "user", "both", "decision", body.resolution.strip() or "Approved.")
    return get_production(production_id, include_messages=True)


@app.post("/api/productions/{production_id}/decisions/{decision_id}/reject")
async def reject_production_decision(production_id: str, decision_id: str, request: Request, body: DecisionBody):
    require_csrf(request)
    if not body.resolution.strip():
        raise HTTPException(400, "A rejection reason is required")
    if not resolve_decision(production_id, decision_id, "rejected", "user", body.resolution.strip()):
        raise HTTPException(409, "Decision is not pending")
    production = get_production(production_id, private=True)
    if production and production.get("pipeline") == COUNCIL_PIPELINE:
        update_production(production_id, status="paused", error=None)
        add_message(production_id, "user", "all", "decision", "Rejected: " + body.resolution.strip())
        return get_production(production_id, include_messages=True)
    stage = {
        "treatment_review": "treatment_consultation",
        "reference_review": "reference_development",
        "prompt_review": "prompt_consultation",
        "shot_review": "shot_generation",
        "user_review": "revision_consultation",
    }.get(production["stage"] if production else "", production["stage"] if production else "intake")
    update_production(production_id, status="paused", stage=stage, error=None)
    add_message(production_id, "user", "both", "decision", "Rejected: " + body.resolution.strip())
    return get_production(production_id, include_messages=True)


@app.get("/api/productions/{production_id}/artifacts/{artifact_id}")
async def production_artifact(production_id: str, artifact_id: str):
    artifact = get_artifact(production_id, artifact_id)
    if not artifact:
        raise HTTPException(404, "Artifact not found")
    path = Path(artifact["path"])
    if not path.is_file():
        raise HTTPException(410, "Artifact file is missing")
    return FileResponse(path, filename=path.name, media_type="video/mp4" if path.suffix.lower() == ".mp4" else None)


@app.get("/api/productions/{production_id}/artifacts/attempt/{attempt_id}/{field}")
async def production_attempt_artifact(production_id: str, attempt_id: str, field: str):
    if field not in {"opening_frame_path", "output_path"}:
        raise HTTPException(404, "Unknown attempt artifact")
    attempt = get_attempt_for_production(production_id, attempt_id)
    if not attempt or not attempt.get(field):
        raise HTTPException(404, "Attempt artifact not found")
    path = Path(attempt[field])
    if field == "output_path" and attempt.get("job_id"):
        resolved = resolve_asset_path("job", attempt["job_id"])
        if resolved:
            path = resolved
            if str(path) != str(attempt.get(field)):
                update_shot_attempt(attempt_id, output_path=str(path))
    if not path.is_file():
        raise HTTPException(410, "Attempt artifact file is missing")
    return FileResponse(path, filename=path.name)


@app.get("/api/productions/{production_id}/artifacts/attempt/{attempt_id}/frame/{frame_index}")
async def production_attempt_frame(production_id: str, attempt_id: str, frame_index: int):
    attempt = get_attempt_for_production(production_id, attempt_id)
    if not attempt:
        raise HTTPException(404, "Attempt not found")
    try:
        frames = json.loads(attempt.get("frames_json") or "[]")
        path = Path(frames[frame_index])
    except (IndexError, TypeError, json.JSONDecodeError):
        raise HTTPException(404, "Review frame not found") from None
    if not path.is_file():
        raise HTTPException(410, "Review frame file is missing")
    return FileResponse(path, filename=path.name, media_type="image/jpeg")


@app.get("/api/productions/{production_id}/events")
async def production_events(production_id: str, request: Request):
    if not get_production(production_id):
        raise HTTPException(404, "Production not found")
    try:
        cursor = int(request.headers.get("last-event-id") or request.query_params.get("after") or 0)
    except ValueError:
        cursor = 0

    async def stream():
        nonlocal cursor
        while not await request.is_disconnected():
            events = list_events(production_id, cursor)
            for event in events:
                cursor = event["id"]
                yield f"id: {cursor}\nevent: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
            yield ": heartbeat\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


async def save_image(upload: UploadFile | None, *, destination: Path = INPUT) -> tuple[str | None, str | None]:
    if not upload or not upload.filename:
        return None, None
    allowed = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    if upload.content_type not in allowed:
        raise HTTPException(400, "Only JPG, PNG or WebP images are allowed")
    data = await upload.read(20 * 1024 * 1024 + 1)
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(400, "Image is larger than 20 MB")
    suffix = allowed[upload.content_type]
    name = f"upload_{uuid.uuid4().hex}{suffix}"
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / name
    target.write_bytes(data)
    try:
        with Image.open(target) as image:
            image.verify()
    except (UnidentifiedImageError, OSError):
        target.unlink(missing_ok=True)
        raise HTTPException(400, "The uploaded file is not a valid image")
    return str(target), name


async def save_audio(upload: UploadFile | None, *, allow_longer: bool = False) -> tuple[str | None, str | None]:
    if not upload or not upload.filename:
        return None, None
    allowed = {
        "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3",
        "audio/mp4": ".m4a", "audio/x-m4a": ".m4a", "audio/aac": ".aac",
        "audio/flac": ".flac", "audio/ogg": ".ogg", "audio/webm": ".webm",
        "application/ogg": ".ogg",
    }
    content_type = (upload.content_type or "").split(";", 1)[0].strip().lower()
    if content_type not in allowed:
        raise HTTPException(400, "Only WAV, MP3, M4A, AAC, FLAC, OGG or WebM audio is allowed")
    data = await upload.read(50 * 1024 * 1024 + 1)
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(400, "Audio is larger than 50 MB")
    name = f"audio_{uuid.uuid4().hex}{allowed[content_type]}"
    target = INPUT / name
    target.write_bytes(data)
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        target.unlink(missing_ok=True)
        raise HTTPException(503, "ffprobe is required to validate reference audio")
    duration, has_audio = probe_audio_file(target)
    max_duration = 3600 if allow_longer else 60
    if not has_audio or not 0.1 <= duration <= max_duration:
        target.unlink(missing_ok=True)
        limit = "3600" if allow_longer else "60"
        raise HTTPException(400, f"The uploaded file is not valid audio between 0.1 and {limit} seconds")
    return str(target), name


def packet_audio_duration(payload: dict) -> float:
    """Estimate duration when a browser WebM has no container duration metadata."""
    ranges: list[tuple[float, float]] = []
    for packet in payload.get("packets", []):
        try:
            start = float(packet.get("pts_time"))
        except (TypeError, ValueError):
            continue
        try:
            packet_duration = float(packet.get("duration_time") or 0)
        except (TypeError, ValueError):
            packet_duration = 0.0
        if not math.isfinite(start) or not math.isfinite(packet_duration):
            continue
        ranges.append((start, start + max(0.0, packet_duration)))
    if not ranges:
        return 0.0
    return max(0.0, max(end for _, end in ranges) - min(start for start, _ in ranges))


def probe_audio_file(path: Path) -> tuple[float, bool]:
    """Return duration and audio presence, including durationless browser WebM."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise HTTPException(503, "ffprobe is required to validate reference audio")
    try:
        result = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,duration",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        payload = json.loads(result.stdout) if result.returncode == 0 else {}
    except (OSError, TypeError, json.JSONDecodeError, subprocess.TimeoutExpired):
        return 0.0, False
    streams = payload.get("streams", [])
    has_audio = any(stream.get("codec_type") == "audio" for stream in streams)
    try:
        duration = float(payload.get("format", {}).get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration <= 0 and has_audio:
        try:
            packets = subprocess.run(
                [ffprobe, "-v", "error", "-select_streams", "a:0",
                 "-show_entries", "packet=pts_time,duration_time", "-of", "json", str(path)],
                capture_output=True, text=True, timeout=30,
            )
            packet_payload = json.loads(packets.stdout) if packets.returncode == 0 else {}
            duration = packet_audio_duration(packet_payload)
        except (OSError, TypeError, json.JSONDecodeError, subprocess.TimeoutExpired):
            duration = 0.0
    return duration, has_audio


def probe_audio_duration(path: Path) -> float:
    duration, has_audio = probe_audio_file(path)
    if not has_audio or duration <= 0:
        raise HTTPException(400, "Could not read the uploaded audio duration")
    return duration


def trim_audio(path: Path, start: float, duration: float) -> tuple[str, str]:
    """Create a normalized WAV segment, padding trailing silence when needed."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise HTTPException(503, "ffmpeg is required to trim uploaded audio")
    target = INPUT / f"audio_{uuid.uuid4().hex}_trimmed.wav"
    result = subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-ss", f"{start:.6f}", "-i", str(path),
         "-af", "apad", "-t", f"{duration:.6f}", "-ar", "48000", "-ac", "2",
         "-c:a", "pcm_s16le", str(target)],
        capture_output=True, text=True, timeout=120,
    )
    if result.returncode or not target.exists():
        target.unlink(missing_ok=True)
        raise HTTPException(400, "Could not trim the uploaded audio")
    trimmed_duration = probe_audio_duration(target)
    if trimmed_duration < max(0.1, duration - 0.08):
        target.unlink(missing_ok=True)
        raise HTTPException(400, "Could not prepare the requested audio duration")
    return str(target), target.name


async def save_video(upload: UploadFile | None) -> tuple[str | None, str | None]:
    if not upload or not upload.filename:
        return None, None
    allowed = {
        "video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm",
        "video/x-matroska": ".mkv", "video/mpeg": ".mpeg",
    }
    if upload.content_type not in allowed:
        raise HTTPException(400, "Only MP4, MOV, WebM or MKV videos are allowed")
    data = await upload.read(500 * 1024 * 1024 + 1)
    if len(data) > 500 * 1024 * 1024:
        raise HTTPException(400, "Reference video is larger than 500 MB")
    name = f"reference_video_{uuid.uuid4().hex}{allowed[upload.content_type]}"
    target = INPUT / name
    target.write_bytes(data)
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        target.unlink(missing_ok=True)
        raise HTTPException(503, "ffprobe is required to validate reference video")
    prepared = INPUT / f".reference_video_{uuid.uuid4().hex}.part.mp4"

    def probe(path: Path) -> tuple[float, float, float, bool]:
        result = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,duration,avg_frame_rate,r_frame_rate",
             "-of", "json", str(path)], capture_output=True, text=True, timeout=60,
        )
        if result.returncode:
            raise ValueError("ffprobe could not read the reference video")
        payload = json.loads(result.stdout)
        streams = payload.get("streams", [])
        video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
        if video is None:
            raise ValueError("Reference media has no video stream")
        container_duration = float(payload.get("format", {}).get("duration") or 0)
        video_duration = float(video.get("duration") or container_duration)
        if not all(math.isfinite(value) and value > 0 for value in (container_duration, video_duration)):
            raise ValueError("Reference video duration is invalid")
        rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/0"
        try:
            numerator, denominator = (float(part) for part in rate.split("/", 1))
            frame_rate = numerator / denominator if denominator else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            frame_rate = 0.0
        return container_duration, video_duration, frame_rate, any(
            stream.get("codec_type") == "audio" for stream in streams
        )

    try:
        container_duration, video_duration, frame_rate, has_audio = probe(target)
        if video_duration < 2 or video_duration > 15.125:
            raise HTTPException(400, f"Reference video is {video_duration:.3f} seconds; it must be between 2 and 15 seconds")
        if max(container_duration, video_duration) > 15:
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                raise HTTPException(503, "ffmpeg is required to prepare a 15-second reference video")
            common = [ffmpeg, "-hide_banner", "-v", "error", "-n", "-i", str(target), "-map", "0:v:0"]
            if has_audio:
                common += ["-map", "0:a:0", "-af", "atrim=duration=15,asetpts=PTS-STARTPTS",
                           "-c:a", "aac", "-b:a", "192k"]
            attempts: list[list[str]] = []
            if math.isfinite(frame_rate) and 1 <= frame_rate <= 120:
                attempts.append(common + ["-frames:v", str(math.floor(15 * frame_rate)),
                                          "-c:v", "copy", "-movflags", "+faststart", str(prepared)])
            attempts.append(common + ["-vf", "trim=duration=15,setpts=PTS-STARTPTS",
                                      "-fps_mode:v", "passthrough", "-c:v", "libx264",
                                      "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                                      "-movflags", "+faststart", str(prepared)])
            for command in attempts:
                prepared.unlink(missing_ok=True)
                result = subprocess.run(command, capture_output=True, text=True, timeout=120)
                if result.returncode or not prepared.is_file():
                    continue
                try:
                    prepared_duration, prepared_video_duration, _, _ = probe(prepared)
                    if 14.75 <= prepared_video_duration <= 15.005 and prepared_duration <= 15.005:
                        decoded = subprocess.run(
                            [ffmpeg, "-v", "error", "-xerror", "-i", str(prepared),
                             "-map", "0:v:0", "-f", "null", "-"],
                            capture_output=True, timeout=60,
                        )
                        if decoded.returncode == 0:
                            break
                except (OSError, ValueError, TypeError, json.JSONDecodeError, subprocess.TimeoutExpired):
                    pass
            else:
                raise HTTPException(400, "Could not prepare the reference video within the 15-second limit")
            normalized = target.with_suffix(".mp4")
            os.replace(prepared, normalized)
            original = target
            target = normalized
            if normalized != original:
                original.unlink(missing_ok=True)
            name = target.name
    except HTTPException:
        prepared.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        raise
    except (OSError, ValueError, TypeError, json.JSONDecodeError, subprocess.TimeoutExpired):
        prepared.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        raise HTTPException(400, "Reference video must contain video and be between 2 and 15 seconds")
    return str(target), name


MAX_SEED = (1 << 64) - 1


def normalize_seed(raw: str | None) -> str | None:
    value = (raw or "").strip()
    if not value:
        return None
    if not value.isascii() or not value.isdecimal():
        raise HTTPException(400, "Seed must be a non-negative integer")
    parsed = int(value)
    if parsed > MAX_SEED:
        raise HTTPException(400, "Seed must be between 0 and 18446744073709551615")
    return str(parsed)


def parse_prompts(raw: str, batch: bool) -> list[str]:
    raw = raw.strip()
    if not raw:
        raise HTTPException(400, "Prompt is required")
    prompts = [part.strip() for part in raw.replace("\r\n", "\n").split("\n\n") if part.strip()] if batch else [raw]
    if len(prompts) > 20:
        raise HTTPException(400, "Batch is limited to 20 prompts")
    if any(len(prompt) > 4000 for prompt in prompts):
        raise HTTPException(400, "Each prompt is limited to 4,000 characters")
    return prompts


@app.post("/api/jobs")
async def create_jobs(
    request: Request,
    prompt: str = Form(...), mode: str = Form("text"), duration: float = Form(5),
    engine: str | None = Form(None), steps: int | None = Form(None),
    resolution: str | None = Form(None),
    megapixels: float | None = Form(None), aspect_ratio: str | None = Form(None),
    encoder: str | None = Form(None), turbo_profile: str | None = Form(None),
    workflow_variant: str | None = Form(None),
    attention_mode: str | None = Form(None),
    ltx_quality: str | None = Form(None),
    ltx_reference_model: str | None = Form(None),
    ltx_sharp_decode: bool = Form(False),
    ltx_recipe: str | None = Form(None),
    ltx_calm_sampler: bool = Form(False),
    skin_options: str | None = Form(None),
    seed: str = Form(""),
    batch: bool = Form(False),
    connected: bool = Form(False), image: UploadFile | None = File(None),
    reference_images: list[UploadFile] = File(default=[]),
    reference_videos: list[UploadFile] = File(default=[]),
    reference_audio: UploadFile | None = File(None),
    audio: UploadFile | None = File(None),
    audio_start: float = Form(0),
    audio_duration: float | None = Form(None),
    audio_pretrimmed: bool = Form(False),
    audio_original_start: float | None = Form(None),
    no_audio: bool = Form(False),
    no_limits: bool = Form(False),
    end_frames: list[UploadFile] = File(default=[]),
    first_frame: UploadFile | None = File(None), last_frame: UploadFile | None = File(None),
    project_id: str = Form(""), folder_id: str = Form(""),
):
    require_csrf(request)
    # Issue #84: a Singularity long take of 9 parts runs up to 90 s (its own checks below hold it to parts x length).
    max_duration = 90 if (engine or "") == "singularity" else 60
    if mode not in ("text", "opening", "closing", "frames", "reference", "lip_sync") or not 0.5 <= duration <= max_duration:
        raise HTTPException(400, f"Duration must be between 0.5 and {max_duration} seconds")
    selected_seed = normalize_seed(seed)
    selected_project = project_id.strip() or None
    selected_folder = folder_id.strip() or None
    try:
        validate_location(selected_project, selected_folder)
    except (KeyError, ValueError) as exc:
        raise_library_error(exc)
    try:
        generation = normalize_generation_settings(
            mode, engine, steps, resolution, encoder, turbo_profile,
            megapixels=megapixels, aspect_ratio=aspect_ratio,
            workflow_variant=workflow_variant, attention_mode=attention_mode,
            ltx_quality=ltx_quality, ltx_reference_model=ltx_reference_model or None,
            ltx_sharp_decode=ltx_sharp_decode, ltx_calm_sampler=ltx_calm_sampler,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if generation.encoder == "clipproj" and not clipproj_ready():
        raise HTTPException(409, "ClipProj is not fully installed yet")
    if generation.engine == "fused_sla" and not fused_sla_ready():
        raise HTTPException(409, "H3 Fused SLA is not fully installed yet")
    if generation.engine == "fused_sla" and not fused_workflow_ready(generation.workflow_variant):
        raise HTTPException(409, f"The Fused {generation.workflow_variant} workflow is not fully installed yet")
    skin_options_value = None
    long_take_audio_seconds: float | None = None
    ref_roles: list[str] = []
    ref_crops: list = []
    if ltx_recipe not in (None, "", "app", "official"):
        raise HTTPException(400, "ltx_recipe must be app or official")
    if ltx_recipe == "official" and (generation.engine != "ltx" or mode not in ("opening", "frames")):
        raise HTTPException(400, "The official LTX templates cover opening frame and first + last frame only")
    if skin_options and generation.engine != "singularity":
        raise HTTPException(400, "Singularity options need the singularity engine")
    if generation.engine == "pika":
        if not pika_ready():
            raise HTTPException(409, "The Pika H3 Flex LoRAs are not installed yet")
        if not SKIN_DURATION_RANGE[0] <= duration <= SKIN_DURATION_RANGE[1]:
            raise HTTPException(400, "Pika supports 2 to 7 seconds")
        if generation.workflow_variant == "turbo4":
            if not pika_turbo4_ready():
                raise HTTPException(409, "The Pika Turbo 4-step LoRA is not installed yet")
            # Every approved Turbo clip was 5 s; longer clips were never tested.
            if duration > PIKA_TURBO4_MAX_DURATION:
                raise HTTPException(400, f"Pika Turbo 4-step was tested up to {PIKA_TURBO4_MAX_DURATION:g} seconds")
        if connected:
            raise HTTPException(400, "Pika is available for standalone jobs only")
    if generation.engine == "omni":
        if not omni_ready():
            raise HTTPException(409, "The Omni model is not installed yet")
        if not OMNI_DURATION_RANGE[0] <= duration <= OMNI_DURATION_RANGE[1]:
            raise HTTPException(400, "Omni supports 2 to 7 seconds")
        if connected:
            raise HTTPException(400, "Omni is available for standalone jobs only")
        # The lab ran one reference video. Larger sizes with a video are allowed but very slow (the form warns).
        if len(reference_videos) > 1:
            raise HTTPException(400, "Omni was tested with one reference video")
    if generation.engine == "singularity":
        try:
            skin_options_value = normalize_skin_options(skin_options)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if skin_options_value["model"] == "prism" and not (SKIN_MODELS / "diffusion_models" / PRISM_MODEL).exists():
            raise HTTPException(409, "The PRISM model is not in the models folder yet")
        if skin_options_value["model"] == "full" and not (SKIN_MODELS / "diffusion_models" / SINGULARITY_FULL_MODEL).exists():
            raise HTTPException(409, "The full Singularity model is not downloaded yet")
        if not singularity_ready():
            raise HTTPException(409, "The Singularity skin engine is not fully installed yet")
        ref_roles, ref_crops = skin_options_value["ref_roles"], skin_options_value["ref_crops"]
        if ref_roles or ref_crops:
            # Issue #86: face crops and a layout picture, one role per uploaded reference picture.
            if mode != "reference":
                raise HTTPException(400, "Picture roles are for reference mode")
            if len(ref_roles) != len(reference_images):
                raise HTTPException(400, "Give one role per reference picture")
        long_parts = skin_options_value["parts"]
        if long_parts > 1:
            # Long take (issue #65): Context-Loop renders `long_parts` continuous parts; issue #88: in every mode
            # but closing frame (lab 2026-11-24: text, opening frame, first + last and lip-sync all work).
            if mode not in ("reference", "text", "opening", "frames", "lip_sync"):
                raise HTTPException(400, "The Singularity long take runs in text, opening frame, first + last, "
                                         "reference and lip-sync modes")
            if mode == "frames":
                if long_parts > LONG_TAKE_END_FRAMES_MAX:
                    raise HTTPException(400, f"A first + last long take has at most {LONG_TAKE_END_FRAMES_MAX} parts")
                if last_frame or len(end_frames) != long_parts:
                    raise HTTPException(400, "A first + last long take needs one end image per part, in part order")
            part_cuts = skin_options_value["part_cuts"]
            if part_cuts:
                # Issue #91: how each part starts (continue / cut / cut back to the wide)
                if len(part_cuts) != long_parts:
                    raise HTTPException(400, "Give one start (continue, cut or cut back) per part")
                if "cutback" in part_cuts:
                    if mode != "reference":
                        raise HTTPException(400, "Cutting back to the wide needs reference mode: the master frame "
                                                 "goes in as a reference picture")
                    if len(reference_images) + (1 if image else 0) > 8:
                        raise HTTPException(400, "Cutting back adds the master frame as a picture: use up to 8 of your own")
            elif skin_options_value["part_cuts"]:
                raise HTTPException(400, "Cuts are for long takes")
            if mode == "lip_sync" and (first_frame or last_frame):
                raise HTTPException(400, "A lip-sync long take runs without opening or closing frames")
            if mode == "lip_sync" or (mode == "reference" and audio):
                # Issue #107: a Singularity reference long take with an uploaded song locks it the same way, so the
                # lips and the movement follow the song (Ref2V + song).
                # Issue #88: Context-Loop locks the voice track to the take's clock: it must cover what the take
                # delivers (part 1 plus each later part's new frames), which is shorter than parts x length.
                long_take_audio_seconds = long_take_delivered_frames(
                    long_parts, skin_options_value["continuity"], skin_options_value["part_seconds"],
                    skin_options_value["part_cuts"]) / 24
            if generation.workflow_variant == "skin_app":
                raise HTTPException(400, "The long take uses the T8 tiers (God, Balanced, Max), not App flow")
            if batch:
                raise HTTPException(400, "A long take is one job: write its parts in one prompt")
            part_seconds = skin_options_value["part_seconds"]
            if duration != long_parts * part_seconds:
                raise HTTPException(400, f"A {long_parts}-part long take of {part_seconds} s parts is "
                                         f"{long_parts * part_seconds:g} seconds")
            if part_seconds == 10 and generation.width * generation.height > 1_100_000:
                # Issue #84, lab 2026-11-25: 10 s parts at 1.5 MP spill even with the memory nodes.
                raise HTTPException(400, "10 s parts run at 1 MP only; at 1.5 MP use 7 s parts")
            if (part_seconds == 15) != (generation.megapixels == 0.8):
                # Issue #95, lab 2026-11-25: 15 s parts spill at 1 MP; they fit at 0.8 MP, which is only for them.
                raise HTTPException(400, "15 s parts run at 0.8 MP, and 0.8 MP is only for 15 s parts")
            if long_parts * part_seconds > 90:
                raise HTTPException(400, f"A long take is at most 90 seconds ({90 // part_seconds} parts of "
                                         f"{part_seconds} s)")
        else:
            # Issue #97: the longest single job depends on the size (measured: 7 s at 1.5 MP, 10 s at 1 MP, 15 s at 0.8 MP).
            longest = SKIN_MAX_SECONDS.get(generation.megapixels, SKIN_DURATION_RANGE[1])
            if not SKIN_DURATION_RANGE[0] <= duration <= longest:
                raise HTTPException(400, f"Singularity at {generation.megapixels:g} MP supports "
                                         f"{SKIN_DURATION_RANGE[0]:g} to {longest:g} seconds "
                                         "(7 s at 1.5 MP, 10 s at 1 MP, 15 s at 0.8 MP)")
        if skin_options_value["flow"] == "pika" and (generation.steps != PIKA_STEPS or generation.workflow_variant == "skin_app"):
            raise HTTPException(400, f"The Pika flow runs {PIKA_STEPS} steps in the T8 tiers")
        if skin_options_value["speed_lora"] == "pika" and not (SKIN_MODELS / "loras" / PIKA_REF2VA_LORA).exists():
            raise HTTPException(409, "The Pika H3 Flex LoRAs are not downloaded yet")
        if connected:
            raise HTTPException(400, "The Singularity skin engine is available for standalone jobs only")
    if connected and (not batch or mode != "text"):
        raise HTTPException(400, "Connected generation requires multiple prompts in text mode")
    if connected and generation.engine == "fused_sla":
        raise HTTPException(400, "H3 Fused SLA is currently available for standalone jobs only")
    if mode == "text" and any((image, reference_audio, first_frame, last_frame)):
        raise HTTPException(400, "Text mode does not accept reference media")
    if mode == "lip_sync" and (reference_images or reference_videos or reference_audio):
        raise HTTPException(400, "Lip-sync accepts optional opening and closing frames and one uploaded audio track")
    if mode == "lip_sync" and not audio:
        raise HTTPException(400, "Lip-sync requires an uploaded audio track")
    if mode == "lip_sync" and no_audio:
        raise HTTPException(400, "Lip-sync always keeps the uploaded audio")
    # Issue #107 locked soundtrack: a long take locks the song through Context-Loop; a single take locks it with Native
    # AudioLock on the Ref2V latent, as lip-sync does. The file starts where the take starts and covers all of it.
    locked_soundtrack = (mode == "reference" and audio is not None and generation.engine == "singularity"
                         and bool(skin_options_value) and skin_options_value["parts"] >= 1)
    if locked_soundtrack and skin_options_value["parts"] == 1:
        long_take_audio_seconds = h3_frame_count(duration) / 24
    if locked_soundtrack and no_audio:
        raise HTTPException(400, "A locked soundtrack keeps the uploaded audio")
    if locked_soundtrack and (audio_start or audio_pretrimmed or audio_duration is not None):
        raise HTTPException(400, "A locked soundtrack starts at the beginning of the uploaded file and covers the take")
    if mode != "lip_sync" and audio and not locked_soundtrack:
        raise HTTPException(400, "Uploaded audio is available in lip-sync mode or as a locked soundtrack "
                                 "(Singularity reference)")
    if mode != "lip_sync" and audio_pretrimmed:
        raise HTTPException(400, "Pretrimmed audio is available in lip-sync mode only")
    if audio_original_start is not None:
        if mode != "lip_sync" or isinstance(audio_original_start, bool) or not math.isfinite(audio_original_start) or audio_original_start < 0:
            raise HTTPException(400, "Original audio start must be zero or a positive number")
    if mode == "lip_sync" and (isinstance(audio_start, bool) or audio_start < 0):
        raise HTTPException(400, "Audio start must be zero or a positive number")
    selected_audio_duration = duration
    if mode == "lip_sync":
        if audio_duration is not None:
            if isinstance(audio_duration, bool) or not math.isfinite(audio_duration):
                raise HTTPException(400, "Audio duration must be a finite number")
            selected_audio_duration = audio_duration
        if long_take_audio_seconds is not None:
            selected_audio_duration = round(long_take_audio_seconds, 3)   # issue #88: the take's delivered length
        if not 0.5 <= selected_audio_duration <= 90:
            raise HTTPException(400, "Audio duration must be between 0.5 and 90 seconds")
        if long_take_audio_seconds is None and selected_audio_duration > 60:
            raise HTTPException(400, "Audio duration must be between 0.5 and 60 seconds")
    elif audio_duration is not None:
        raise HTTPException(400, "Audio duration is available in lip-sync mode only")
    if end_frames and not (generation.engine == "singularity" and mode == "frames" and skin_options_value
                           and skin_options_value["parts"] > 1):
        raise HTTPException(400, "End images per part are for a Singularity first + last long take")
    if mode == "frames" and (image or not first_frame):
        raise HTTPException(400, "I2V mode requires an opening image; the closing image is optional")
    if mode in ("opening", "closing") and not image:
        raise HTTPException(400, "This mode requires one image")
    if mode == "reference" and not (image or reference_images or reference_videos):
        raise HTTPException(400, "Reference mode requires at least one image or video")
    if generation.engine == "fused_sla" and generation.workflow_variant == "ref2va":
        reference_image_count = len(reference_images) + (1 if image else 0)
        if reference_image_count != 1 or reference_videos or reference_audio:
            raise HTTPException(400, "The official Fused Ref2VA workflow accepts exactly one reference image and no reference video or audio")
    if mode in ("opening", "closing", "reference") and (first_frame or last_frame):
        raise HTTPException(400, "This mode accepts one image only")
    if mode != "reference" and (reference_images or reference_videos):
        raise HTTPException(400, "Reference images and videos are available in reference mode only")
    if len(reference_images) + (1 if image and mode == "reference" else 0) > 9:
        raise HTTPException(400, "Reference mode supports up to 9 images")
    if len(reference_videos) > 3:
        raise HTTPException(400, "Reference mode supports up to 3 videos")
    if mode not in ("reference",) and reference_audio:
        raise HTTPException(400, "Reference audio is available in reference mode only")
    if mode == "lip_sync" and generation.engine not in ("standard", "turbo", "fused_sla", "ltx", "singularity", "pika"):
        raise HTTPException(400, "Lip-sync supports the Standard, Turbo, Fused SLA, LTX 2.5, Singularity or Pika engine")
    if generation.engine == "ltx":
        if mode == "lip_sync" and not first_frame:
            raise HTTPException(400, "LTX 2.5 lip-sync needs an opening image; a face close-up works best")
        if mode == "lip_sync" and last_frame:
            raise HTTPException(400, "LTX 2.5 lip-sync uses the opening image only")
        if not LTX_DURATION_RANGE[0] <= duration <= LTX_DURATION_RANGE[1]:
            raise HTTPException(400, "LTX 2.5 supports 1 to 10 seconds")
        if connected:
            raise HTTPException(400, "LTX 2.5 is available for standalone jobs only")
        if mode == "reference":
            label = f"LTX {generation.ltx_reference_model} reference mode"
            sheets = len(reference_images) + (1 if image else 0)
            if sheets != 1 or reference_videos or reference_audio:
                raise HTTPException(400, f"{label} takes exactly one reference sheet image, no videos or audio")
            if duration > LTX_REFERENCE_MAX_DURATION:
                raise HTTPException(400, f"{label} supports up to {LTX_REFERENCE_MAX_DURATION:g} seconds")
            missing_reference = [name for folder, name in LTX_REFERENCE_FILES[generation.ltx_reference_model]
                                 if not (MODELS / folder / name).exists()]
            if missing_reference:
                raise HTTPException(409, f"{label} is not fully installed: " + ", ".join(missing_reference))
        else:
            missing_ltx = [name for folder, name in LTX_MODEL_FILES if not (MODELS / folder / name).exists()]
            if missing_ltx or not LTX_WORKFLOW.exists():
                raise HTTPException(409, "LTX 2.5 is not fully installed: " + ", ".join(missing_ltx or [LTX_WORKFLOW.name]))
    if mode == "lip_sync" and generation.encoder != "native":
        raise HTTPException(400, "Lip-sync uses the native 32B encoder")
    if mode == "lip_sync" and batch:
        raise HTTPException(400, "Lip-sync creates one video at a time")
    if mode != "reference" and generation.turbo_profile == "v4" and not (MODELS / "loras" / TURBO_LORAS["v4"]).exists():
        raise HTTPException(409, "Turbo v4 is not installed yet")
    if mode == "reference" and generation.engine == "turbo" and not (MODELS / "loras" / REF2VA_TURBO_LORA).exists():
        raise HTTPException(409, "Ref2VA Turbo LoRA is not installed yet")
    long_take = generation.engine == "singularity" and skin_options_value["parts"] > 1
    if long_take:
        parts = long_take_parts(prompt or "")
        if len(parts) != skin_options_value["parts"]:
            raise HTTPException(400, f"Write {skin_options_value['parts']} parts separated by a line with only "
                                     f"'{LONG_TAKE_SEPARATOR}' (found {len(parts)})")
        if any(len(part) > LONG_TAKE_PROMPT_LIMIT for part in parts):
            raise HTTPException(400, f"Each long-take part is limited to {LONG_TAKE_PROMPT_LIMIT:,} characters")
        prompts = parts
    else:
        prompts = parse_prompts(prompt or "The subject is actively singing or speaking along to the uploaded audio. Synchronize mouth opening, vowels, consonants, jaw and facial movement to each audible vocal phrase. During instrumental-only moments keep the mouth naturally closed. Do not smile continuously, invent words, or add unrelated speech. Keep the face and camera stable.", batch)
    cuts = (skin_options_value or {}).get("part_cuts") or []
    wide = long_take_wide(cuts, len(prompts)) if long_take else [True] * len(prompts)
    if "layout" in ref_roles:
        # Issue #86: every part is told the layout picture holds the place, unless it already names it; issue #91:
        # a close-up part keeps the place but not the framing.
        layout_number = ref_roles.index("layout") + 1 + (1 if image and mode == "reference" else 0)
        prompts = [add_layout_sentence(text, layout_number, closeup=not wide[index]) for index, text in enumerate(prompts)]
        offset = 1 if image and mode == "reference" else 0
        face_numbers = [index + 1 + offset for index, role in enumerate(ref_roles) if role == "face"]
        if long_take and face_numbers and (skin_options_value or {}).get("part_seconds") == 15:
            # Issue #95: the 15 s run that held the place told every part the face pictures are only for faces.
            line = faces_only_sentence(face_numbers, layout_number)
            prompts = [add_sentence(text, line) if "only for" not in text else text for text in prompts]
    if long_take and "cutback" in cuts:
        # Issue #91: the master frame comes in as the last picture from the cut back on; the cut back and the wide
        # parts after it name it (the lab's fix 2c).
        master_number = len(reference_images) + (1 if image else 0) + 1
        first_back = cuts.index("cutback")
        prompts = [add_sentence(text, master_sentence(master_number))
                   if index >= first_back and wide[index] and f"<Picture {master_number}>" not in text else text
                   for index, text in enumerate(prompts)]
    if generation.engine == "singularity":
        # Store the prompt as the model gets it, with the People LoRA trigger when that LoRA is on.
        people = (skin_options_value["people_strength"] > 0 if generation.workflow_variant == "skin_app"
                  else any(lora == SKIN_PEOPLE_LORA for lora, _ in skin_loras(generation.workflow_variant, skin_options_value)))
        prompts = [skin_prompt(text, people) for text in prompts]
        if long_take:  # one job: its parts stored in order, separated as the user wrote them
            prompts = [f"\n{LONG_TAKE_SEPARATOR}\n".join(prompts)]
    if connected and len(prompts) < 2:
        raise HTTPException(400, "Connected generation requires at least two prompts")
    stored_audio_start = audio_original_start if audio_pretrimmed and audio_original_start is not None else audio_start
    input_path = input_name = None
    reference_audio_path = reference_audio_name = None
    source_audio_path = source_audio_name = None
    first_frame_path = first_frame_name = None
    last_frame_path = last_frame_name = None
    saved_paths: list[str] = []
    reference_image_names: list[str] = []
    reference_video_names: list[str] = []
    end_frame_names: list[str] = []
    try:
        if image:
            input_path, input_name = await save_image(image)
            if input_path:
                saved_paths.append(input_path)
                if mode == "reference" and input_name:
                    reference_image_names.append(input_name)
        for index, reference_image in enumerate(reference_images):
            path, name = await save_image(reference_image)
            if path and name:
                saved_paths.append(path)
                role = ref_roles[index] if ref_roles else "full"
                crop = ref_crops[index] if ref_crops else None
                if role != "full" or crop:
                    # Issue #86: the model gets only the marked area, scaled down for face and layout.
                    try:
                        # issue #95: 15 s parts use the bigger location picture of their lab run
                        area = (LAYOUT_AREA_15S if role == "layout" and long_take
                                and (skin_options_value or {}).get("part_seconds") == 15 else None)
                        prepared, _ = await asyncio.to_thread(prepare_reference, Path(path), role, crop, INPUT, area)
                    except (ValueError, OSError) as exc:
                        raise HTTPException(400, f"Reference picture {index + 1}: {exc}") from exc
                    Path(path).unlink(missing_ok=True)
                    saved_paths.remove(path)
                    path, name = str(prepared), prepared.name
                    saved_paths.append(path)
                reference_image_names.append(name)
        for reference_video in reference_videos:
            path, name = await save_video(reference_video)
            if path and name:
                saved_paths.append(path)
                reference_video_names.append(name)
        if reference_audio:
            reference_audio_path, reference_audio_name = await save_audio(reference_audio)
            if reference_audio_path:
                saved_paths.append(reference_audio_path)
        if audio and locked_soundtrack:
            source_audio_path, source_audio_name = await save_audio(audio, allow_longer=True)
            if source_audio_path:
                saved_paths.append(source_audio_path)
            if not source_audio_path or probe_audio_duration(Path(source_audio_path)) + 0.001 < (long_take_audio_seconds or 0):
                raise HTTPException(400, f"The locked soundtrack must cover {long_take_audio_seconds or 0:.3f} seconds")
        elif audio:
            source_audio_path, source_audio_name = await save_audio(audio, allow_longer=True)
            if source_audio_path:
                saved_paths.append(source_audio_path)
                reference_audio_path, reference_audio_name = source_audio_path, source_audio_name
                source_duration = probe_audio_duration(Path(source_audio_path))
                pretrimmed_window = audio_pretrimmed and abs(source_duration - selected_audio_duration) <= 0.08
                if not pretrimmed_window and source_duration - audio_start < 0.5:
                    raise HTTPException(400, f"Audio start {audio_start:.2f}s leaves less than 0.5s of the {source_duration:.2f}s audio: the clip would be silent")
                if not pretrimmed_window and (audio_start > 0.01 or source_duration > selected_audio_duration + 0.08 or source_duration < audio_start + selected_audio_duration - 0.08):
                    trimmed_path, trimmed_name = trim_audio(Path(source_audio_path), audio_start, selected_audio_duration)
                    saved_paths.append(trimmed_path)
                    reference_audio_path, reference_audio_name = trimmed_path, trimmed_name
        if first_frame:
            first_frame_path, first_frame_name = await save_image(first_frame)
            if first_frame_path:
                saved_paths.append(first_frame_path)
        if last_frame:
            last_frame_path, last_frame_name = await save_image(last_frame)
            if last_frame_path:
                saved_paths.append(last_frame_path)
        for end_frame in end_frames:   # issue #88: a first + last long take's end image per part, in order
            path, name = await save_image(end_frame)
            if path and name:
                saved_paths.append(path)
                end_frame_names.append(name)
    except Exception:
        for path in saved_paths:
            Path(path).unlink(missing_ok=True)
        raise
    created = []
    with connect() as db:
        position = next_position(db)
        sequence_id = None
        if connected:
            sequence_id = uuid.uuid4().hex
            now = now_iso()
            title = f"רצף מחובר · {len(prompts)} שוטים"
            db.execute(
                """INSERT INTO sequences
                       (id,kind,title,status,position,engine,encoder,steps,width,height,duration,
                        progress,phase,current_item,total_items,created_at,updated_at)
                   VALUES(?,'connected',?,'queued',?,?,?,?,?,?,?,0,'queued',0,?,?,?)""",
                (sequence_id, title, position, generation.engine, generation.encoder,
                 generation.steps, generation.width, generation.height, duration,
                 len(prompts), now, now),
            )
        for index, text in enumerate(prompts):
            job_id = uuid.uuid4().hex
            now = now_iso()
            job_seed = selected_seed or str(secrets.randbits(64))
            if connected:
                db.execute(
                    """INSERT INTO jobs
                       (id,prompt,mode,duration,engine,workflow_variant,turbo_profile,attention_mode,encoder,steps,width,height,megapixels,aspect_ratio,seed,
                        sequence_id,sequence_index,sequence_total,status,position,created_at,updated_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'queued',?,?,?)""",
                    (job_id, text, "text", duration, generation.engine, generation.workflow_variant, generation.turbo_profile, generation.attention_mode, generation.encoder,
                     generation.steps, generation.width, generation.height, generation.megapixels, generation.aspect_ratio,
                     job_seed, sequence_id, index + 1, len(prompts), position, now, now),
                )
            else:
                db.execute("""INSERT INTO jobs
                  (id,prompt,mode,duration,audio_start,audio_duration,engine,workflow_variant,turbo_profile,attention_mode,
                   ltx_reference_model,ltx_sharp_decode,ltx_calm_sampler,encoder,steps,width,height,megapixels,aspect_ratio,seed,status,position,input_path,input_name,
                   reference_images_json,reference_videos_json,no_audio,
                   reference_audio_path,reference_audio_name,
                   source_audio_path,source_audio_name,
                   first_frame_path,first_frame_name,last_frame_path,last_frame_name,
                   created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'queued',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (job_id, text, mode, duration, stored_audio_start, selected_audio_duration if mode == "lip_sync" else None, generation.engine, generation.workflow_variant, generation.turbo_profile, generation.attention_mode,
                   generation.ltx_reference_model, int(generation.ltx_sharp_decode), int(generation.ltx_calm_sampler), generation.encoder,
                   generation.steps, generation.width, generation.height, generation.megapixels, generation.aspect_ratio,
                   job_seed, position + index,
                   input_path, input_name, json.dumps(reference_image_names), json.dumps(reference_video_names), int(no_audio),
                   reference_audio_path, reference_audio_name,
                   source_audio_path, source_audio_name,
                   first_frame_path, first_frame_name,
                   last_frame_path, last_frame_name, now, now))
                if skin_options_value is not None:
                    db.execute("UPDATE jobs SET skin_options_json=? WHERE id=?", (json.dumps(skin_options_value), job_id))
                if end_frame_names:
                    db.execute("UPDATE jobs SET end_frames_json=? WHERE id=?", (json.dumps(end_frame_names), job_id))
                if ltx_recipe == "official":
                    db.execute("UPDATE jobs SET ltx_recipe=? WHERE id=?", ("official", job_id))
            if no_limits:  # issue #82: this job runs without the spill rules' cancels
                db.execute("UPDATE jobs SET no_limits=1 WHERE id=?", (job_id,))
            created.append(job_id)
    try:
        if selected_project:
            if sequence_id:
                assign_asset("sequence", sequence_id, selected_project, selected_folder)
            else:
                for job_id in created:
                    assign_asset("job", job_id, selected_project, selected_folder)
    except Exception as exc:
        with connect() as db:
            db.executemany(
                "DELETE FROM asset_assignments WHERE source_type='job' AND source_id=?",
                [(job_id,) for job_id in created],
            )
            if sequence_id:
                db.execute("DELETE FROM asset_assignments WHERE source_type='sequence' AND source_id=?", (sequence_id,))
                db.execute("DELETE FROM jobs WHERE sequence_id=?", (sequence_id,))
                db.execute("DELETE FROM sequences WHERE id=?", (sequence_id,))
            else:
                for job_id in created:
                    db.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        for path in saved_paths:
            Path(path).unlink(missing_ok=True)
        raise_library_error(exc)
    worker.notify()
    return {"created": created, "sequence_id": sequence_id}


@app.patch("/api/queue/order")
async def reorder(request: Request, body: OrderBody):
    require_csrf(request)
    if len(body.ids) != len(set(body.ids)):
        raise HTTPException(400, "Duplicate job id")
    with connect() as db:
        rows = db.execute(
            """SELECT id,position FROM jobs
               WHERE status='queued' AND sequence_id IS NULL ORDER BY position"""
        ).fetchall()
        queued = {row["id"] for row in rows}
        if set(body.ids) != queued:
            raise HTTPException(409, "Order must contain every standalone queued job exactly once")
        positions = sorted(row["position"] for row in rows)
        for pos, job_id in zip(positions, body.ids):
            db.execute("UPDATE jobs SET position=?,updated_at=? WHERE id=?", (pos, now_iso(), job_id))
    return {"ok": True}


@app.post("/api/sequences/join")
async def join_history(request: Request, body: JoinBody):
    require_csrf(request)
    if not 2 <= len(body.ids) <= 20:
        raise HTTPException(400, "Choose between 2 and 20 completed videos")
    if len(body.ids) != len(set(body.ids)):
        raise HTTPException(400, "The same result cannot be selected twice")

    sources = []
    with connect() as db:
        for reference in body.ids:
            source_type, separator, source_id = reference.partition(":")
            if not separator:
                source_type, source_id = "job", reference
            if source_type == "job":
                row = db.execute(
                    "SELECT id,prompt,status,output_path FROM jobs WHERE id=?", (source_id,)
                ).fetchone()
                if not row or row["status"] != "completed":
                    raise HTTPException(409, "Every selected job must be completed")
                path = resolve_asset_path("job", row["id"])
                if not path:
                    raise HTTPException(409, "Every selected job must have a video file")
                sources.append({
                    "prompt": row["prompt"], "path": str(path),
                    "source_job_id": row["id"], "source_sequence_id": None,
                })
            elif source_type == "sequence":
                row = db.execute(
                    "SELECT id,title,status,output_path FROM sequences WHERE id=?", (source_id,)
                ).fetchone()
                if not row or row["status"] != "completed":
                    raise HTTPException(409, "Every selected sequence must be completed")
                path = resolve_asset_path("sequence", row["id"])
                if not path:
                    raise HTTPException(409, "Every selected sequence must have a video file")
                sources.append({
                    "prompt": row["title"], "path": str(path),
                    "source_job_id": None, "source_sequence_id": row["id"],
                })
            else:
                raise HTTPException(400, "Unknown result type")

        if any(not Path(source["path"]).exists() for source in sources):
            raise HTTPException(409, "One of the selected video files is missing")

        sequence_id = uuid.uuid4().hex
        now = now_iso()
        position = next_position(db)
        title = f"חיבור מההיסטוריה · {len(sources)} קטעים"
        db.execute(
            """INSERT INTO sequences
               (id,kind,title,status,position,progress,phase,current_item,total_items,created_at,updated_at)
               VALUES(?,'history',?,'queued',?,0,'queued',0,?,?,?)""",
            (sequence_id, title, position, len(sources), now, now),
        )
        for index, source in enumerate(sources, 1):
            db.execute(
                """INSERT INTO sequence_items
                   (sequence_id,item_index,prompt,source_job_id,source_sequence_id,clip_path,status)
                   VALUES(?,?,?,?,?,?,'ready')""",
                (sequence_id, index, source["prompt"], source["source_job_id"],
                 source["source_sequence_id"], source["path"]),
            )
    worker.notify()
    return {"sequence_id": sequence_id}


@app.post("/api/sequences/{sequence_id}/cancel")
async def cancel_sequence(request: Request, sequence_id: str):
    require_csrf(request)
    if not await worker.cancel_sequence(sequence_id):
        raise HTTPException(409, "Sequence cannot be canceled at this stage")
    return {"ok": True}


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job(request: Request, job_id: str):
    require_csrf(request)
    if not await worker.cancel(job_id):
        raise HTTPException(409, "Job cannot be canceled")
    job = get_job(job_id, public=False)
    if job and job["engine"] == "swap" and job["status"] == "canceled":
        await worker.run_after_swap_hooks()   # a queued swap job canceled: its swap shows it at once
    return {"ok": True}


def require_visual_enhancer(method: str):
    """RTX VSR and FSR 3 run through the user's own VE_CLI.exe; refuse them clearly when it is not set up."""
    if method in VISUAL_ENHANCER_METHODS and not visual_enhancer_ready():
        raise HTTPException(400, "Visual Enhancer is not set up: point visual_enhancer_cli in config.local.json "
                                 "at your VE_CLI.exe (it is not bundled with the app)")


class PostProcessBody(BaseModel):
    operation: str
    method: str
    long_side: int | None = None
    fps_target: int | None = None   # RIFE 60 or 120 fps (issue #52)
    detail: str | None = None   # H3 detail strength (issue #50): s30, s45, s60, s60x3 or s75x3; LTX refine (issue #111): s80 or s72
    prompt: str | None = None   # H3 detail prompt (issue #69); empty = the original clip's prompt


@app.post("/api/jobs/{job_id}/post-process")
async def post_process_job(request: Request, job_id: str, body: PostProcessBody):
    """Queue an upscale or interpolation of a finished video as its own job, filed next to the source."""
    require_csrf(request)
    require_visual_enhancer(body.method)
    source = get_job(job_id, public=False)
    if not source:
        raise HTTPException(404, "Job not found")
    if source["status"] != "completed":
        raise HTTPException(409, "Only a finished video can be upscaled or interpolated")
    source_path = resolve_asset_path("job", job_id)
    if not source_path or not Path(source_path).is_file():
        raise HTTPException(409, "The source video file is missing")
    if body.method in (H3_DETAIL, LTX_UPSCALE):
        return await _queue_h3_detail_job(source, Path(source_path), body.detail, body.prompt, body.method)
    try:
        probe = await asyncio.to_thread(probe_video, Path(source_path))
        cuts = await asyncio.to_thread(smoothing_cuts, Path(source_path), body.operation, body.method)  # issue #43
        options = note_cut_check(plan_post_process(probe, body.operation, body.method, body.long_side,
                                                   body.fps_target, cuts), cuts)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    new_id = uuid.uuid4().hex
    input_name = f"post_{new_id}_source{Path(source_path).suffix or '.mp4'}"
    await asyncio.to_thread(shutil.copyfile, source_path, INPUT / input_name)
    options["source_job_id"] = job_id
    return _queue_post_job(new_id, input_name, options, source["prompt"],
                           source.get("aspect_ratio") or aspect_label(probe["width"], probe["height"]), job_id)


def h3_detail_original(job: dict) -> dict | None:
    """The generation job a video comes from: the job itself, or followed back through post-process cards
    (upscale, smoothing, an earlier detail pass). None for an uploaded video."""
    seen = set()
    while job and job.get("engine") == "post" and job["id"] not in seen:
        seen.add(job["id"])
        try:
            options = json.loads(job.get("post_options_json") or "null") or {}
        except json.JSONDecodeError:
            return None
        parent = options.get("source_job_id")
        job = get_job(parent, public=False) if parent else None
    return job


async def _queue_h3_detail_job(source: dict, source_path: Path, level: str | None, prompt: str | None,
                               method: str = H3_DETAIL) -> dict:
    """H3 detail (issue #50) on any finished video (issue #69, user decision: no conditions, warnings only). LTX x2 +
    refine (issue #111) is queued the same way: the original clip's prompt, the clip fitted to 24 fps and padded."""
    original = h3_detail_original(source)
    try:
        probe = await asyncio.to_thread(probe_video, source_path)
        plan = plan_ltx_upscale if method == LTX_UPSCALE else plan_h3_detail
        options = plan(probe, original, level, prompt)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    options["source_job_id"] = source["id"]
    new_id = uuid.uuid4().hex
    input_name = f"post_{new_id}_source.mp4"
    out = await asyncio.to_thread(subprocess.run, h3_detail_input_command(options, source_path, INPUT / input_name),
                                  capture_output=True, text=True, timeout=600)
    if out.returncode or not (INPUT / input_name).is_file():
        (INPUT / input_name).unlink(missing_ok=True)
        raise HTTPException(500, "The clip could not be prepared for "
                                 + ("LTX" if method == LTX_UPSCALE else "H3 detail"))
    response = _queue_post_job(new_id, input_name, options, (original or source)["prompt"],
                               source.get("aspect_ratio") or aspect_label(options["width"], options["height"]), source["id"])
    return {**response, "warnings": options["warnings"]}


@app.post("/api/edit")
async def edit_video(request: Request, task: str = Form(...), size: str = Form("480"), seconds: int = Form(5),
                     prompt: str = Form(""), style: str = Form(""), face: str = Form(""),
                     character: str = Form(""), action: str = Form(""), place: str = Form(""),
                     character_id: str = Form(""),
                     line: str = Form(""), line_start: float = Form(0.0), who: str = Form(""),
                     person: str = Form(""), strength: str = Form(""),
                     face_x: float | None = Form(None), face_y: float | None = Form(None),
                     source_job_id: str | None = Form(None), video: UploadFile | None = File(None),
                     photos: list[UploadFile] = File(default=[])):
    """Edit a finished video (source_job_id) or an uploaded one with an H3 edit LoRA (issue #54), as a post job.

    Only the measured sizes and lengths are accepted (backend/video_edit.py says why)."""
    require_csrf(request)
    photos = [photo for photo in photos if photo and photo.filename]
    if len(photos) > 2:
        raise HTTPException(400, "Attach at most two photos")
    library_image = None
    if character_id:   # motion transfer: a character from the swap library instead of an uploaded sheet
        known = {item["id"]: item for item in swap_lab.list_characters()}
        if character_id not in known or photos:
            raise HTTPException(400, "Choose one character: a library character or a photo")
        library_image = swap_lab.CHARACTERS / Path(known[character_id]["image"]).name
        if not library_image.is_file():
            raise HTTPException(409, "The library character's picture is missing")
    new_id = uuid.uuid4().hex
    input_name = f"post_{new_id}_source.mp4"
    location_job = None
    cleanup: list[Path] = []
    try:
        if source_job_id:
            source = get_job(source_job_id, public=False)
            if not source:
                raise HTTPException(404, "Job not found")
            if source["status"] != "completed":
                raise HTTPException(409, "Only a finished video can be edited")
            source_path = resolve_asset_path("job", source_job_id)
            if not source_path or not Path(source_path).is_file():
                raise HTTPException(409, "The source video file is missing")
            source_path = Path(source_path)
            source_prompt, location_job = source["prompt"], source_job_id
        elif video and video.filename:
            if video.content_type not in UPLOAD_TYPES:
                raise HTTPException(400, "Only MP4, MOV, WebM or MKV videos are allowed")
            raw = INPUT / f".edit_{new_id}_upload{UPLOAD_TYPES[video.content_type]}"
            source_path = INPUT / f".edit_{new_id}_converted.mp4"
            cleanup += [raw, source_path]
            size_read = 0
            with raw.open("wb") as handle:
                while chunk := await video.read(4 * 1024 * 1024):
                    size_read += len(chunk)
                    if size_read > UPLOAD_MAX_BYTES:
                        raise HTTPException(400, "The video is larger than 500 MB")
                    handle.write(chunk)
            try:
                await asyncio.to_thread(prepare_upload, raw, source_path)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            source_prompt = f"External video: {Path(video.filename).name[:120]}"
        else:
            raise HTTPException(400, "Choose a video to edit")
        try:
            probe = await asyncio.to_thread(probe_video, source_path)
            options = plan_edit(probe, task, size, seconds, prompt, style, face,
                                len(photos) + (1 if library_image else 0), character, action, place,
                                line=line, line_start=line_start, who=who, person=person, strength=strength,
                                face_x=face_x, face_y=face_y)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        for photo in photos:
            path, name = await save_image(photo, destination=INPUT)
            cleanup.append(Path(path))
            options["photos"].append(name)
        if library_image:
            name = f"upload_{uuid.uuid4().hex}{library_image.suffix.lower()}"
            await asyncio.to_thread(shutil.copyfile, library_image, INPUT / name)
            cleanup.append(INPUT / name)
            options["photos"].append(name)
            options["character_id"] = character_id
        out = await asyncio.to_thread(subprocess.run, edit_input_command(options, source_path, INPUT / input_name),
                                      capture_output=True, text=True, timeout=600)
        if out.returncode or not (INPUT / input_name).is_file():
            raise HTTPException(500, "The video could not be prepared for the edit")
        if source_job_id:
            options["source_job_id"] = source_job_id
        else:
            options["source_filename"] = Path(video.filename).name[:120]
        result = _queue_post_job(new_id, input_name, options, source_prompt,
                                 aspect_label(options["width"], options["height"]), location_job)
        cleanup = [path for path in cleanup if path.name.startswith(".edit_")]   # keep the photos for the job
        return result
    except BaseException:
        (INPUT / input_name).unlink(missing_ok=True)
        raise
    finally:
        for path in cleanup:
            path.unlink(missing_ok=True)


from . import character_swap as swap_lab  # noqa: E402


def _swap_public(swap: dict) -> dict:
    """Image URLs for the sheet (the worker follows the render jobs: swap_lab.follow after each swap job)."""
    swap = {k: v for k, v in swap.items() if k != "built"}
    version = int(float(swap.get("painted_version") or 0))
    for shot in swap.get("shots", []):
        base = f"/api/swap/{swap['id']}/image"
        shot["frame_url"] = f"{base}/{shot['frame']}"
        if shot.get("painted"):
            shot["painted_url"] = f"{base}/{shot['painted']}?v={version}"
    return swap


@app.get("/api/swap/characters")
async def swap_characters():
    return {"characters": [{**c, "image_url": f"/api/swap/characters/{c['id']}/image"}
                           for c in swap_lab.list_characters()]}


@app.post("/api/swap/characters")
async def swap_add_character(request: Request, image: UploadFile = File(...), name: str = Form(...),
                             look: str = Form("")):
    require_csrf(request)
    raw = await image.read()
    if len(raw) > 60 * 1024 * 1024:   # big character sheets are fine: they are shrunk to 2048 px
        raise HTTPException(400, "The image is larger than 60 MB")
    try:
        return await asyncio.to_thread(swap_lab.add_character, name, raw, look)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/swap/characters/{char_id}/image")
async def swap_character_image(char_id: str):
    item = next((c for c in swap_lab.list_characters() if c["id"] == char_id), None)
    if not item:
        raise HTTPException(404, "Character not found")
    return FileResponse(swap_lab.CHARACTERS / item["image"])


class SwapCharacterBody(BaseModel):
    name: str | None = None
    look: str | None = None


@app.patch("/api/swap/characters/{char_id}")
async def swap_edit_character(request: Request, char_id: str, body: SwapCharacterBody):
    require_csrf(request)
    try:
        return swap_lab.update_character(char_id, body.name, body.look)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.delete("/api/swap/characters/{char_id}")
async def swap_delete_character(request: Request, char_id: str):
    require_csrf(request)
    try:
        swap_lab.delete_character(char_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"deleted": True}


@app.get("/api/swaps")
async def swap_list():
    return {"swaps": [_swap_public(s) for s in swap_lab.list_swaps()]}


@app.post("/api/swap")
async def swap_create(request: Request, job_id: str | None = Form(None), video: UploadFile | None = File(None)):
    """Start a swap from a finished job (job_id) or an uploaded video; returns the shots to mark."""
    require_csrf(request)
    if job_id:
        job = get_job(job_id, public=False)
        if not job or job["status"] != "completed":
            raise HTTPException(404, "Pick a finished video")
        path = resolve_asset_path("job", job_id)
        if not path or not Path(path).is_file():
            raise HTTPException(409, "The video file is missing")
        with connect() as db:
            place = db.execute("SELECT p.name, f.name FROM asset_assignments a JOIN asset_projects p ON p.id=a.project_id "
                               "LEFT JOIN asset_folders f ON f.id=a.folder_id WHERE a.source_type='job' AND a.source_id=?",
                               (job_id,)).fetchone()
        where = " / ".join(x for x in (place or ()) if x) or "Studio"
        title, source = f"{where} · job {job_id[:8]}", Path(path)
    elif video is not None:
        if video.content_type not in UPLOAD_TYPES:
            raise HTTPException(400, "Only MP4, MOV, WebM or MKV videos are allowed")
        raw = swap_lab.SWAPS / f".upload_{uuid.uuid4().hex}{UPLOAD_TYPES[video.content_type]}"
        swap_lab.SWAPS.mkdir(parents=True, exist_ok=True)
        size = 0
        with raw.open("wb") as handle:
            while chunk := await video.read(4 * 1024 * 1024):
                size += len(chunk)
                if size > UPLOAD_MAX_BYTES:
                    raw.unlink(missing_ok=True)
                    raise HTTPException(400, "The video is larger than 500 MB")
                handle.write(chunk)
        title, source = f"Upload: {Path(video.filename or 'video').name[:100]}", raw
    else:
        raise HTTPException(400, "Pick a finished video or upload one")
    try:
        swap = await asyncio.to_thread(swap_lab.create_swap, source, title, job_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        if not job_id:
            source.unlink(missing_ok=True)
    return _swap_public(swap)


@app.get("/api/swap/{swap_id}")
async def swap_get(swap_id: str):
    try:
        return _swap_public(swap_lab.get_swap(swap_id))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.delete("/api/swap/{swap_id}")
async def swap_delete(request: Request, swap_id: str):
    require_csrf(request)
    try:
        swap_lab.delete_swap(swap_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"deleted": True}


@app.get("/api/swap/{swap_id}/image/{name}")
async def swap_image(swap_id: str, name: str):
    try:
        folder = swap_lab._swap_dir(swap_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    if not re.fullmatch(r"shot\d+_(frame|painted|marked)\.png", name) or not (folder / name).is_file():
        raise HTTPException(404, "Image not found")
    return FileResponse(folder / name)


class SwapMarksBody(BaseModel):
    marks: list[dict]
    mode: str = "reference"
    notes: str = ""
    engine: str = "viggle"
    empty: list[int] = []
    openjutsu: dict | None = None


@app.put("/api/swap/{swap_id}/marks")
async def swap_marks(request: Request, swap_id: str, body: SwapMarksBody):
    require_csrf(request)
    try:
        return _swap_public(swap_lab.set_marks(swap_id, body.marks, body.mode, body.notes, body.engine, body.empty,
                                                   body.openjutsu))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/swap/{swap_id}/prepare")
async def swap_prepare(request: Request, swap_id: str):
    require_csrf(request)
    try:
        return _swap_public(swap_lab.start_prepare(swap_id))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/swap/{swap_id}/shots/{shot}/repaint")
async def swap_repaint(request: Request, swap_id: str, shot: int):
    require_csrf(request)
    try:
        return _swap_public(swap_lab.start_repaint(swap_id, shot))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/swap/{swap_id}/shots/{shot}/painted")
async def swap_upload_painted(request: Request, swap_id: str, shot: int, image: UploadFile = File(...)):
    """Your own painted frame for a shot (painted-keyframes mode): made in any image tool, then uploaded."""
    require_csrf(request)
    raw = await image.read()
    if len(raw) > 25 * 1024 * 1024:
        raise HTTPException(400, "The image is larger than 25 MB")
    try:
        return _swap_public(await asyncio.to_thread(swap_lab.set_painted, swap_id, shot, raw))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class SwapSplitBody(BaseModel):
    frame: int


@app.post("/api/swap/{swap_id}/parts/{index}/split")
async def swap_split_part(request: Request, swap_id: str, index: int, body: SwapSplitBody):
    require_csrf(request)
    try:
        return _swap_public(await asyncio.to_thread(swap_lab.split_part, swap_id, index, body.frame))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class SwapRerenderBody(BaseModel):
    from_part: int
    only: bool = False


@app.post("/api/swap/{swap_id}/rerender")
async def swap_rerender(request: Request, swap_id: str, body: SwapRerenderBody):
    """Re-render from one part onward, keeping the finished video before that part's window."""
    require_csrf(request)
    try:
        return _swap_public(await asyncio.to_thread(swap_lab.rerender_from, swap_id, body.from_part, None, body.only))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/swap/{swap_id}/render")
async def swap_render(request: Request, swap_id: str):
    require_csrf(request)
    try:
        swap = swap_lab.get_swap(swap_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    location = None
    if swap.get("source_job_id"):
        with connect() as db:
            row = db.execute("SELECT project_id, folder_id FROM asset_assignments WHERE source_type='job' AND "
                             "source_id=?", (swap["source_job_id"],)).fetchone()
        location = (row[0], row[1]) if row else None
    if not location:
        library = list_library()
        project = next((p for p in library["projects"] if p["name"] == "Character swap"), None)
        if not project:
            project = create_project("Character swap")
        folder = next((f for f in project.get("folders", []) if f["name"] == "From the swap sheet"), None)
        if not folder:
            folder = create_folder(project["id"], "From the swap sheet")
        location = (project["id"], folder["id"])
    try:
        return _swap_public(await asyncio.to_thread(swap_lab.render, swap_id, location))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc




def _queue_swap_job(*, title: str, variant: str, steps: int, width: int, height: int, duration: float,
                    portrait: bool, seed: str, options: dict, folder_ref, source_job_id: str | None) -> str:
    """Insert one character-swap job (a window chain, an akatz run, or the join of a long clip) into the queue,
    filed in the swap's folder (issue #46)."""
    new_id = uuid.uuid4().hex
    now = now_iso()
    with connect() as db:
        position = next_position(db)
        db.execute(
            """INSERT INTO jobs
               (id,prompt,mode,duration,engine,workflow_variant,turbo_profile,attention_mode,encoder,steps,width,height,
                megapixels,aspect_ratio,seed,status,position,no_audio,swap_options_json,created_at,updated_at)
               VALUES(?,?,'swap',?,'swap',?,'v1',?,'native',?,?,?,?,?,?,'queued',?,0,?,?,?)""",
            (new_id, title, max(0.5, min(60.0, duration)), variant,
             "standard", steps, width, height,
             round(width * height / 1_000_000, 2), "9:16" if portrait else "16:9", str(int(seed) % 2 ** 63), position,
             json.dumps(options), now, now),
        )
    if folder_ref:
        try:
            assign_asset("job", new_id, folder_ref[0], folder_ref[1])
        except Exception:
            logging.exception("Could not file swap job %s", new_id)
    worker.notify()
    return new_id


swap_lab.set_job_queue(_queue_swap_job)

@app.post("/api/post-process")
async def post_process_upload(request: Request, video: UploadFile = File(...), operation: str = Form(...),
                              method: str = Form(...), long_side: int | None = Form(None),
                              fps_target: int | None = Form(None), detail: str | None = Form(None),
                              prompt: str | None = Form(None)):
    """Queue an upscale, interpolation or H3 detail pass (issue #69) of an uploaded video."""
    require_csrf(request)
    require_visual_enhancer(method)
    if video.content_type not in UPLOAD_TYPES:
        raise HTTPException(400, "Only MP4, MOV, WebM or MKV videos are allowed")
    new_id = uuid.uuid4().hex
    raw = INPUT / f".post_{new_id}_upload{UPLOAD_TYPES[video.content_type]}"
    input_name = f"post_{new_id}_source.mp4"
    size = 0
    try:
        with raw.open("wb") as handle:
            while chunk := await video.read(4 * 1024 * 1024):
                size += len(chunk)
                if size > UPLOAD_MAX_BYTES:
                    raise HTTPException(400, "The video is larger than 500 MB")
                handle.write(chunk)
        prepared = INPUT / f".post_{new_id}_prepared.mp4"
        try:
            if method in (H3_DETAIL, LTX_UPSCALE):   # issue #69: uploads too, fitted like any clip (24 fps, padded)
                probe = await asyncio.to_thread(prepare_upload, raw, prepared)
                plan = plan_ltx_upscale if method == LTX_UPSCALE else plan_h3_detail
                options = plan(probe, None, detail, prompt)
                out = await asyncio.to_thread(subprocess.run, h3_detail_input_command(options, prepared, INPUT / input_name),
                                              capture_output=True, text=True, timeout=600)
                if out.returncode or not (INPUT / input_name).is_file():
                    raise ValueError("The video could not be prepared for "
                                     + ("LTX" if method == LTX_UPSCALE else "H3 detail"))
            else:
                probe = await asyncio.to_thread(prepare_upload, raw, INPUT / input_name)
                cuts = await asyncio.to_thread(smoothing_cuts, INPUT / input_name, operation, method)   # issue #43
                options = note_cut_check(plan_post_process(probe, operation, method, long_side, fps_target, cuts), cuts)
        except ValueError as exc:
            (INPUT / input_name).unlink(missing_ok=True)
            raise HTTPException(400, str(exc)) from exc
    finally:
        raw.unlink(missing_ok=True)
        prepared.unlink(missing_ok=True)
    filename = Path(video.filename or "video").name[:120]
    options["source_filename"] = filename
    return _queue_post_job(new_id, input_name, options, f"External video: {filename}",
                           aspect_label(probe["width"], probe["height"]), None)


def _queue_post_job(new_id: str, input_name: str, options: dict, source_prompt: str, aspect: str,
                    source_job_id: str | None) -> dict:
    """Insert the post job; a job made from a finished video is filed in the same project folder."""
    input_path = INPUT / input_name
    now = now_iso()
    location = None
    try:
        with connect() as db:
            position = next_position(db)
            db.execute(
                """INSERT INTO jobs
                   (id,prompt,mode,duration,engine,workflow_variant,turbo_profile,attention_mode,encoder,steps,width,height,
                    megapixels,aspect_ratio,seed,status,position,input_path,input_name,no_audio,post_options_json,
                    created_at,updated_at)
                   VALUES(?,?,?,?,'post',?,'v1','standard','native',1,?,?,?,?,?,'queued',?,?,?,?,?,?,?)""",
                (new_id, post_title(options, source_prompt), options["operation"],
                 max(0.5, min(60.0, options.get("output_duration") or options["source_duration"])), options["method"], options["width"], options["height"],
                 round(options["width"] * options["height"] / 1_000_000, 2), aspect,
                 str(secrets.randbits(63)), position, str(input_path), input_name, int(not options["audio"]),
                 json.dumps(options), now, now),
            )
            if source_job_id and db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='asset_assignments'"
            ).fetchone():
                location = db.execute(
                    "SELECT project_id, folder_id FROM asset_assignments WHERE source_type='job' AND source_id=?",
                    (source_job_id,),
                ).fetchone()
    except Exception:
        input_path.unlink(missing_ok=True)
        raise
    if location:
        try:
            assign_asset("job", new_id, location[0], location[1])
        except Exception:
            logging.exception("Could not file post-process job %s next to its source", new_id)
    worker.notify()
    return {"created": [new_id], "options": options}


@app.delete("/api/jobs/{job_id}")
async def delete_job(request: Request, job_id: str):
    require_csrf(request)
    job = get_job(job_id, public=False)
    if not job:
        raise HTTPException(404, "Job not found")
    if job["status"] in ("running", "starting", "verifying"):
        raise HTTPException(409, "Cancel the running job first")
    with connect() as db:
        in_active_assembly = db.execute(
            """SELECT COUNT(*) FROM sequence_items i JOIN sequences s ON s.id=i.sequence_id
               WHERE i.source_job_id=? AND s.status IN ('queued','starting','running','verifying')""",
            (job_id,),
        ).fetchone()[0]
    if in_active_assembly:
        raise HTTPException(409, "This video is currently used by an active join")
    output_path = resolve_asset_path("job", job_id)
    input_paths = {
        job.get(key) for key in (
            "input_path", "reference_audio_path", "source_audio_path", "first_frame_path", "last_frame_path",
        ) if job.get(key)
    }
    remove_assignment("job", job_id)
    with connect() as db:
        db.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        for path in input_paths:
            remaining = db.execute("""
                SELECT COUNT(*) FROM jobs
                WHERE input_path=? OR reference_audio_path=? OR source_audio_path=? OR first_frame_path=? OR last_frame_path=?
            """, (path, path, path, path, path)).fetchone()[0]
            if remaining == 0:
                Path(path).unlink(missing_ok=True)
    if output_path:
        output_path.unlink(missing_ok=True)
    _last_frame_target("job", job_id).unlink(missing_ok=True)
    return {"ok": True}


@app.delete("/api/sequences/{sequence_id}")
async def delete_sequence(request: Request, sequence_id: str):
    require_csrf(request)
    sequence = get_sequence(sequence_id, public=False)
    if not sequence:
        raise HTTPException(404, "Sequence not found")
    if sequence["status"] in ("queued", "starting", "running", "verifying"):
        raise HTTPException(409, "Cancel the active sequence first")

    sequence_path = resolve_asset_path("sequence", sequence_id)
    paths: set[str] = {str(sequence_path)} if sequence_path else set()
    with connect() as db:
        in_active_assembly = db.execute(
            """SELECT COUNT(*) FROM sequence_items i JOIN sequences s ON s.id=i.sequence_id
               WHERE i.source_sequence_id=? AND s.status IN ('queued','starting','running','verifying')""",
            (sequence_id,),
        ).fetchone()[0]
    if in_active_assembly:
        raise HTTPException(409, "This sequence is currently used by an active join")
    remove_assignment("sequence", sequence_id)
    child_rows: list[Any] = []
    if sequence["kind"] == "connected":
        with connect() as db:
            child_rows = db.execute(
                """SELECT id,output_path,first_frame_path,last_frame_path,input_path,reference_audio_path
                   FROM jobs WHERE sequence_id=?""",
                (sequence_id,),
            ).fetchall()
        for row in child_rows:
            child_path = resolve_asset_path("job", row["id"])
            if child_path:
                paths.add(str(child_path))
            paths.update(path for path in row if path)
    with connect() as db:
        if sequence["kind"] == "connected":
            db.execute("DELETE FROM jobs WHERE sequence_id=?", (sequence_id,))
        db.execute("DELETE FROM sequences WHERE id=?", (sequence_id,))
        for path in paths:
            Path(path).unlink(missing_ok=True)
    _last_frame_target("sequence", sequence_id).unlink(missing_ok=True)
    return {"ok": True}


def _last_frame_target(source_type: str, source_id: str) -> Path:
    """Return a private, deterministic path for an extracted generated frame."""
    safe_id = "".join(character if character.isalnum() or character in "-_" else "_" for character in source_id)
    return EXTRACTED_LAST_FRAMES / f"{source_type}_{safe_id}.png"


def _completed_generated_asset(source_type: str, source_id: str) -> tuple[dict[str, Any], Path]:
    if source_type == "job":
        asset = get_job(source_id, public=False)
    elif source_type == "sequence":
        asset = get_sequence(source_id, public=False)
    else:
        raise HTTPException(404, "Generated video not found")
    if not asset or asset.get("status") != "completed":
        raise HTTPException(404, "Generated video not found")
    path = resolve_asset_path(source_type, source_id)
    if not path:
        raise HTTPException(404, "Generated video file is missing")
    return asset, path


async def _extract_generated_last_frame(source_type: str, source_id: str) -> dict[str, Any]:
    asset, video_path = _completed_generated_asset(source_type, source_id)
    width = int(asset.get("width") or 0)
    height = int(asset.get("height") or 0)
    if width <= 0 or height <= 0:
        raise HTTPException(422, "Generated video dimensions are unavailable")
    target = _last_frame_target(source_type, source_id)
    temporary = target.with_name(f"{target.stem}.tmp.png")
    try:
        await asyncio.to_thread(extract_last_frame, video_path, temporary, width, height)
        temporary.replace(target)
    except (OSError, RuntimeError, ValueError) as exc:
        temporary.unlink(missing_ok=True)
        raise HTTPException(422, f"Could not extract the last frame: {exc}") from exc
    return {
        "source_type": source_type,
        "source_id": source_id,
        "image_url": f"/api/{source_type}s/{source_id}/last-frame",
        "filename": target.name,
        "width": width,
        "height": height,
    }


def _serve_generated_last_frame(source_type: str, source_id: str) -> FileResponse:
    _completed_generated_asset(source_type, source_id)
    target = _last_frame_target(source_type, source_id)
    if not target.is_file():
        raise HTTPException(404, "Extract the last frame first")
    return FileResponse(target, media_type="image/png", filename=target.name)


@app.post("/api/jobs/{job_id}/last-frame")
async def extract_job_last_frame(request: Request, job_id: str):
    require_csrf(request)
    return await _extract_generated_last_frame("job", job_id)


@app.get("/api/jobs/{job_id}/last-frame")
async def job_last_frame(job_id: str):
    return _serve_generated_last_frame("job", job_id)


@app.get("/api/jobs/{job_id}/video")
async def video(job_id: str):
    job = get_job(job_id, public=False)
    if not job or job["status"] != "completed":
        raise HTTPException(404, "Video not found")
    path = resolve_asset_path("job", job_id)
    if not path:
        raise HTTPException(404, "Video file is missing")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


def _job_input_asset_path(job: dict, asset_key: str) -> Path | None:
    """Resolve a previously uploaded job input without accepting a filesystem path from the client."""
    direct_paths = {
        "image": job.get("input_path"),
        "audio": job.get("source_audio_path") or job.get("reference_audio_path"),
        "reference_audio": job.get("reference_audio_path"),
        "first_frame": job.get("first_frame_path"),
        "last_frame": job.get("last_frame_path"),
    }
    path_value = direct_paths.get(asset_key)
    if asset_key.startswith("reference_image_"):
        try:
            index = int(asset_key.removeprefix("reference_image_"))
            names = json.loads(job.get("reference_images_json") or "[]")
            if not names and job.get("mode") == "edit":   # H3 edit photos live in the post options (issue #54)
                names = (json.loads(job.get("post_options_json") or "null") or {}).get("photos") or []
            name = names[index]
            path_value = str(INPUT / Path(name).name)
        except (ValueError, IndexError, TypeError, json.JSONDecodeError):
            path_value = None
    elif asset_key.startswith("end_frame_"):   # issue #88
        try:
            index = int(asset_key.removeprefix("end_frame_"))
            path_value = str(INPUT / Path(json.loads(job.get("end_frames_json") or "[]")[index]).name)
        except (ValueError, IndexError, TypeError, json.JSONDecodeError):
            path_value = None
    elif asset_key.startswith("reference_video_"):
        try:
            index = int(asset_key.removeprefix("reference_video_"))
            names = json.loads(job.get("reference_videos_json") or "[]")
            name = names[index]
            path_value = str(INPUT / Path(name).name)
        except (ValueError, IndexError, TypeError, json.JSONDecodeError):
            path_value = None
    if not path_value:
        return None
    path = Path(path_value).resolve()
    return path if path.is_file() else None


@app.get("/api/jobs/{job_id}/parts/{part}")
async def job_long_take_part(job_id: str, part: int):
    """One saved part of a Context-Loop long take, playable while the job still renders. The run folder comes from
    the job's own runtime record (written by the worker from its graph), never from the client."""
    job = get_job(job_id)
    long_take = ((job or {}).get("runtime") or {}).get("long_take") or {}
    run = str(long_take.get("run") or "")
    if not job or not run:
        raise HTTPException(404, "Not a long take")
    saved = await asyncio.to_thread(long_take_saved_parts, COMFY_OUTPUT, run)
    if not 1 <= part <= len(saved):
        raise HTTPException(404, "That part is not saved yet")
    video = saved[part - 1]
    # Context-Loop saves each part's picture (segments/*.mp4, no audio track) and sound (generated_audio/*.wav)
    # separately and only joins them at assembly; join them here so the card plays the part with its sound.
    audio = video.parent.parent / "generated_audio" / f"{video.stem}.wav"
    if audio.is_file():
        preview = STATE / "long_take_parts" / run / video.name
        if not preview.is_file() or preview.stat().st_mtime < max(video.stat().st_mtime, audio.stat().st_mtime):
            await asyncio.to_thread(_mux_long_take_part, video, audio, preview)
        video = preview
    return FileResponse(video, media_type="video/mp4", filename=f"{job_id[:8]}_part{part}.mp4")


def _mux_long_take_part(video: Path, audio: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".partial.mp4")
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", str(partial)],
        capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        partial.unlink(missing_ok=True)
        raise HTTPException(500, f"Could not join the part's picture and sound: {result.stderr.strip()[:300]}")
    partial.replace(target)


@app.post("/api/jobs/{job_id}/assemble-parts")
async def assemble_long_take_parts(job_id: str, request: Request):
    """Join a long take's saved parts into the job's video when Context-Loop's own assembly did not finish (the PC lost
    power, the job was canceled after the last part, or assembly refused a checkpoint as on 2026-11-22). Uses only the
    saved part videos and their generated sound, the files the card already plays, so the job becomes a normal finished
    video with upscale / interpolation. Every part must be saved."""
    require_csrf(request)
    from .comfy import media_probe
    from .db import update_job
    from .library import finalize_completed_asset

    job = get_job(job_id)  # the public view carries the parsed runtime record
    if not job:
        raise HTTPException(404, "Job not found")
    long_take = (job.get("runtime") or {}).get("long_take") or {}
    run, parts = str(long_take.get("run") or ""), int(long_take.get("parts") or 0)
    if not run or parts < 2:
        raise HTTPException(400, "Not a long take")
    if job["status"] not in ("failed", "canceled"):
        raise HTTPException(409, "Only a failed or canceled long take is assembled from its saved parts")
    saved = await asyncio.to_thread(long_take_saved_parts, COMFY_OUTPUT, run)
    if len(saved) != parts:
        raise HTTPException(409, f"{len(saved)} of {parts} parts are saved; every part is needed")
    audio = [video.parent.parent / "generated_audio" / f"{video.stem}.wav" for video in saved]
    with_audio = not job.get("no_audio")
    if with_audio and not all(path.is_file() for path in audio):
        raise HTTPException(409, "A saved part is missing its sound")
    target = COMFY_OUTPUT / f"h3_bridge_{job_id}_00001_.mp4"
    if target.exists():
        raise HTTPException(409, "This job already has a video")
    await asyncio.to_thread(_concat_long_take_parts, saved, audio if with_audio else [], target)
    try:
        probe = await asyncio.to_thread(media_probe, target, require_audio=with_audio)
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(500, f"The joined video failed its check: {exc}") from exc
    with connect() as db:
        row = db.execute("SELECT metrics_json FROM jobs WHERE id=?", (job_id,)).fetchone()
    metrics = json.loads((row["metrics_json"] if row else None) or "{}")
    metrics.update({"ffprobe": probe, "assembled_from_parts": {
        "parts": [path.name for path in saved], "previous_error": job.get("error"), "at": now_iso()}})
    update_job(job_id, status="completed", phase="completed", progress=1, eta_seconds=0, output_path=str(target),
               metrics=metrics, error=None)
    await asyncio.to_thread(finalize_completed_asset, "job", job_id)
    return get_job(job_id)


def _concat_entry(path: Path) -> str:
    """One line of an ffmpeg concat list; a quote inside the path is closed, escaped and reopened."""
    quoted = path.resolve().as_posix().replace("'", "'\\''")
    return f"file '{quoted}'\n"


def _concat_long_take_parts(videos: list[Path], audio: list[Path], target: Path) -> None:
    """Context-Loop saves trimmed parts (no overlap), so they join end to end: picture stream-copied, sound re-encoded."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".partial.mp4")
    lists = []
    try:
        command = ["ffmpeg", "-v", "error", "-y"]
        for files in (videos, audio):
            if not files:
                continue
            listing = target.with_name(f".{target.stem}.{len(lists)}.concat.txt")
            listing.write_text("".join(_concat_entry(path) for path in files), encoding="utf-8")
            lists.append(listing)
            command += ["-f", "concat", "-safe", "0", "-i", str(listing)]
        command += ["-map", "0:v:0"] + (["-map", "1:a:0", "-c:a", "aac", "-b:a", "256k"] if audio else [])
        command += ["-c:v", "copy", "-movflags", "+faststart", str(partial)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=600)
        if result.returncode != 0:
            raise HTTPException(500, f"Could not join the parts: {result.stderr.strip()[:300]}")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
        for listing in lists:
            listing.unlink(missing_ok=True)


@app.get("/api/jobs/{job_id}/input/{asset_key}")
async def job_input(job_id: str, asset_key: str):
    job = get_job(job_id, public=False)
    if not job:
        raise HTTPException(404, "Job not found")
    path = _job_input_asset_path(job, asset_key)
    if not path:
        raise HTTPException(404, "Input asset not found")
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, filename=path.name)


@app.get("/api/artifacts/final-video")
async def final_video_artifact():
    path = ROOT / "state" / "e2e_belly_of_the_beast" / "belly_of_the_beast_final.mp4"
    if not path.exists():
        raise HTTPException(404, "The final video has not been created")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


@app.get("/api/sequences/{sequence_id}/video")
async def sequence_video(sequence_id: str):
    sequence = get_sequence(sequence_id, public=False)
    if not sequence or sequence["status"] != "completed":
        raise HTTPException(404, "Joined video not found")
    path = resolve_asset_path("sequence", sequence_id)
    if not path:
        raise HTTPException(404, "Joined video file is missing")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


@app.post("/api/sequences/{sequence_id}/last-frame")
async def extract_sequence_last_frame(request: Request, sequence_id: str):
    require_csrf(request)
    return await _extract_generated_last_frame("sequence", sequence_id)


@app.get("/api/sequences/{sequence_id}/last-frame")
async def sequence_last_frame(sequence_id: str):
    return _serve_generated_last_frame("sequence", sequence_id)


dist = ROOT / "dist"
if dist.exists():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}")
    async def spa(path: str):
        candidate = (dist / path).resolve()
        if path and candidate.is_relative_to(dist.resolve()) and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(dist / "index.html")
