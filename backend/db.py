import json
import re
import sqlite3
import statistics
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import DB_PATH


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect():
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    try:
        yield db
        db.commit()
    finally:
        db.close()


def _create_jobs_table(db):
    db.executescript("""
    CREATE TABLE jobs (
        id TEXT PRIMARY KEY,
        prompt TEXT NOT NULL,
        mode TEXT NOT NULL CHECK(mode IN ('text','opening','closing','frames','reference','lip_sync','interpolate','upscale','swap','edit')),
        -- 90 s: a Singularity long take of 9 parts (issue #84); the API holds every other job to 60 s
        duration REAL NOT NULL CHECK(duration BETWEEN 0.5 AND 90),
        audio_start REAL NOT NULL DEFAULT 0,
        audio_duration REAL,
        engine TEXT NOT NULL CHECK(engine IN ('turbo','standard','spectrum','fused_sla','ltx','singularity','pika','omni','post','swap')),
        workflow_variant TEXT NOT NULL DEFAULT 'direct' CHECK(workflow_variant IN ('direct','i2v_fl2v','ref2va','ref2va_multiref','derope','dyrope','skin_god','skin_balanced','skin_max','skin_app','turbo4','rife','film','lanczos','gan','rtx','fsr3','viggle','akatz','swap_join','h3detail','h3edit','openjutsu','ltxup')),
        turbo_profile TEXT NOT NULL CHECK(turbo_profile IN ('v1','v4')),
        attention_mode TEXT NOT NULL DEFAULT 'standard' CHECK(attention_mode IN ('standard','sage','sla','sage_sla','int8')),
        ltx_reference_model TEXT CHECK(ltx_reference_model IS NULL OR ltx_reference_model IN ('2.5','2.3')),
        ltx_sharp_decode INTEGER NOT NULL DEFAULT 0,
        ltx_calm_sampler INTEGER NOT NULL DEFAULT 0,
        skin_options_json TEXT,
        ltx_recipe TEXT,
        post_options_json TEXT,
        swap_options_json TEXT,
        encoder TEXT NOT NULL CHECK(encoder IN ('native','clipproj')),
        steps INTEGER NOT NULL,
        width INTEGER NOT NULL,
        height INTEGER NOT NULL,
        megapixels REAL NOT NULL DEFAULT 0.31,
        aspect_ratio TEXT NOT NULL DEFAULT '16:9',
        seed TEXT NOT NULL,
        sequence_id TEXT,
        sequence_index INTEGER,
        sequence_total INTEGER,
        status TEXT NOT NULL,
        position INTEGER NOT NULL,
        input_path TEXT,
        input_name TEXT,
        reference_images_json TEXT,
        reference_videos_json TEXT,
        reference_audio_path TEXT,
        reference_audio_name TEXT,
        source_audio_path TEXT,
        source_audio_name TEXT,
        no_audio INTEGER NOT NULL DEFAULT 0,
        no_limits INTEGER NOT NULL DEFAULT 0,
        end_frames_json TEXT,
        first_frame_path TEXT,
        first_frame_name TEXT,
        last_frame_path TEXT,
        last_frame_name TEXT,
        output_path TEXT,
        prompt_id TEXT,
        progress REAL NOT NULL DEFAULT 0,
        phase TEXT NOT NULL DEFAULT 'queued',
        step INTEGER NOT NULL DEFAULT 0,
        total_steps INTEGER NOT NULL DEFAULT 0,
        eta_seconds REAL,
        error TEXT,
        metrics_json TEXT,
        runtime_json TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        started_at TEXT,
        finished_at TEXT,
        CHECK((engine='turbo' AND steps BETWEEN 4 AND 12) OR
              (engine='fused_sla' AND steps BETWEEN 4 AND 8) OR
              (engine='ltx' AND steps = 8) OR
              (engine='singularity' AND steps BETWEEN 4 AND 16) OR
              (engine='pika' AND steps IN (4,6)) OR
              (engine='omni' AND steps = 8) OR
              (engine='post' AND steps = 1) OR
              (engine='swap' AND steps IN (1,6,8)) OR
              (engine IN ('standard','spectrum') AND steps BETWEEN 8 AND 30)),
        CHECK((engine='post' AND width BETWEEN 256 AND 4096 AND height BETWEEN 256 AND 4096 AND
               width % 2 = 0 AND height % 2 = 0 AND width * height <= 3800000) OR
              (engine <> 'post' AND width BETWEEN 256 AND 2048 AND height BETWEEN 256 AND 2048 AND
               width % 32 = 0 AND height % 32 = 0 AND width * height <= 2000000)),
        CHECK(mode <> 'reference' OR engine IN ('turbo','standard','spectrum','fused_sla','ltx','singularity','pika','omni')),
        CHECK((sequence_id IS NULL AND sequence_index IS NULL AND sequence_total IS NULL) OR
              (sequence_id IS NOT NULL AND sequence_index BETWEEN 1 AND sequence_total AND sequence_total BETWEEN 2 AND 20))
    );
    CREATE INDEX idx_jobs_queue ON jobs(status, position);
    CREATE INDEX idx_jobs_sequence ON jobs(sequence_id, sequence_index);
    """)


def _create_sequence_tables(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS sequences (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL CHECK(kind IN ('connected','history')),
        title TEXT NOT NULL,
        status TEXT NOT NULL,
        position INTEGER NOT NULL,
        engine TEXT CHECK(engine IS NULL OR engine IN ('turbo','standard','spectrum','fused_sla')),
        encoder TEXT CHECK(encoder IS NULL OR encoder IN ('native','clipproj')),
        steps INTEGER,
        width INTEGER,
        height INTEGER,
        duration INTEGER,
        progress REAL NOT NULL DEFAULT 0,
        phase TEXT NOT NULL DEFAULT 'queued',
        current_item INTEGER NOT NULL DEFAULT 0,
        total_items INTEGER NOT NULL CHECK(total_items BETWEEN 2 AND 20),
        eta_seconds REAL,
        output_path TEXT,
        error TEXT,
        metrics_json TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        started_at TEXT,
        finished_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_sequences_queue ON sequences(status, position);

    CREATE TABLE IF NOT EXISTS sequence_items (
        sequence_id TEXT NOT NULL,
        item_index INTEGER NOT NULL,
        prompt TEXT,
        job_id TEXT,
        source_job_id TEXT,
        source_sequence_id TEXT,
        clip_path TEXT,
        continuity_frame_path TEXT,
        status TEXT NOT NULL DEFAULT 'queued',
        PRIMARY KEY(sequence_id, item_index),
        FOREIGN KEY(sequence_id) REFERENCES sequences(id) ON DELETE CASCADE
    );
    CREATE INDEX IF NOT EXISTS idx_sequence_items_job ON sequence_items(job_id);
    """)


def _create_video_vault_table(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS video_vault_items (
        id TEXT PRIMARY KEY,
        original_name TEXT NOT NULL,
        stored_name TEXT NOT NULL UNIQUE,
        content_type TEXT NOT NULL,
        size INTEGER NOT NULL CHECK(size > 0),
        sha256 TEXT NOT NULL,
        duration REAL NOT NULL CHECK(duration > 0),
        width INTEGER NOT NULL CHECK(width > 0),
        height INTEGER NOT NULL CHECK(height > 0),
        frame_rate TEXT,
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_video_vault_created ON video_vault_items(created_at DESC);
    """)


def _table_columns(db):
    return {row[1] for row in db.execute("PRAGMA table_info(jobs)").fetchall()}


def _rebuild_jobs_table(db):
    # A previous interrupted rebuild can leave the old source table beside a
    # newly created jobs table. Preserve that source as a numbered archive so
    # the current table can be rebuilt safely without losing user history.
    stale_legacy = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs_legacy'"
    ).fetchone()
    if stale_legacy:
        suffix = 1
        while db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (f"jobs_legacy_archive_{suffix}",),
        ).fetchone():
            suffix += 1
        db.execute(
            f'ALTER TABLE jobs_legacy RENAME TO jobs_legacy_archive_{suffix}'
        )
    old_columns = _table_columns(db)
    db.execute("DROP INDEX IF EXISTS idx_jobs_queue")
    db.execute("DROP INDEX IF EXISTS idx_jobs_sequence")
    db.execute("ALTER TABLE jobs RENAME TO jobs_legacy")
    _create_jobs_table(db)

    columns = [
        "id", "prompt", "mode", "duration", "audio_start", "audio_duration", "engine", "workflow_variant", "turbo_profile", "attention_mode",
        "ltx_reference_model", "ltx_sharp_decode", "ltx_calm_sampler", "skin_options_json", "ltx_recipe", "post_options_json", "swap_options_json", "encoder", "steps", "width", "height", "megapixels", "aspect_ratio",
        "seed", "sequence_id", "sequence_index", "sequence_total", "status", "position",
        "input_path", "input_name", "reference_images_json", "reference_videos_json",
        "reference_audio_path", "reference_audio_name", "source_audio_path", "source_audio_name", "no_audio", "no_limits", "end_frames_json",
        "first_frame_path", "first_frame_name",
        "last_frame_path", "last_frame_name", "output_path", "prompt_id",
        "progress", "phase", "step", "total_steps", "eta_seconds", "error",
        "metrics_json", "runtime_json", "created_at", "updated_at",
        "started_at", "finished_at",
    ]
    defaults = {
        "engine": "CASE WHEN mode='reference' THEN 'standard' ELSE 'turbo' END",
        "workflow_variant": "'direct'",
        "turbo_profile": "'v1'",
        "attention_mode": "'standard'",
        "ltx_reference_model": "NULL",
        "ltx_sharp_decode": "0",
        "ltx_calm_sampler": "0",
        "encoder": "'native'",
        "steps": "CASE WHEN mode='reference' THEN 20 ELSE 4 END",
        "width": "736",
        "height": "416",
        "megapixels": "0.31",
        "aspect_ratio": "'16:9'",
        "audio_start": "0",
        "audio_duration": "NULL",
        "progress": "0",
        "phase": "'queued'",
        "step": "0",
        "total_steps": "0",
        "eta_seconds": "NULL",
        "reference_images_json": "NULL",
        "reference_videos_json": "NULL",
        "source_audio_path": "NULL",
        "source_audio_name": "NULL",
        "no_audio": "0",
        "no_limits": "0",
        "end_frames_json": "NULL",
        "runtime_json": "NULL",
    }
    select_values = []
    for column in columns:
        if column not in old_columns:
            select_values.append(defaults.get(column, "NULL"))
        elif column == "mode":
            # LTX was removed from the active app, but old failed/completed
            # cards must remain readable instead of preventing the bridge from
            # starting. Keep their history as opening-frame jobs.
            select_values.append("CASE WHEN mode='ltx_i2v' THEN 'opening' ELSE mode END")
        elif column in {"width", "height"}:
            # The retired LTX UI accepted dimensions that were not on H3's
            # current 32-pixel grid. Normalize only those archived rows.
            select_values.append(
                f"CASE WHEN mode='ltx_i2v' THEN MAX(256, (MIN(2048, {column}) / 32) * 32) ELSE {column} END"
            )
        else:
            select_values.append(column)
    select_values = ",".join(select_values)
    db.execute(
        f"INSERT INTO jobs ({','.join(columns)}) SELECT {select_values} FROM jobs_legacy"
    )
    db.execute("DROP TABLE jobs_legacy")


def init_db():
    with connect() as db:
        # Recover the source table if a previous SQLite rebuild was interrupted
        # after the rename but before rows were copied. DDL can survive an
        # application crash independently of the surrounding transaction.
        legacy = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs_legacy'").fetchone()
        current_count = db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs'"
        ).fetchone() else 0
        if legacy and current_count == 0:
            db.execute("DROP TABLE jobs")
            db.execute("ALTER TABLE jobs_legacy RENAME TO jobs")
        table = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='jobs'").fetchone()
        if table:
            table_sql = table[0] or ""
            required_columns = {
                "first_frame_path", "first_frame_name", "last_frame_path", "last_frame_name",
                "phase", "step", "total_steps", "eta_seconds",
                "engine", "turbo_profile", "encoder", "steps", "width", "height", "megapixels", "aspect_ratio",
                "workflow_variant",
                "audio_start",
                "audio_duration",
                "sequence_id", "sequence_index", "sequence_total",
                "reference_audio_path", "reference_audio_name",
                "source_audio_path", "source_audio_name",
                "reference_images_json", "reference_videos_json", "no_audio",
                "runtime_json",
            }
            if "frames" not in table_sql or "spectrum" not in table_sql or "fused_sla" not in table_sql or "engine='ltx' AND steps = 8" not in table_sql or "engine='singularity' AND steps BETWEEN 4 AND 16" not in table_sql or "engine='pika' AND steps IN (4,6)" not in table_sql or "engine='omni' AND steps = 8" not in table_sql or "skin_app" not in table_sql or "mode <> 'reference' OR engine IN ('turbo','standard','spectrum','fused_sla','ltx','singularity','pika','omni')" not in table_sql or "engine='fused_sla' AND steps BETWEEN 4 AND 8" not in table_sql or "ref2va_multiref" not in table_sql or "workflow_variant" not in table_sql or "clipproj" not in table_sql or "lip_sync" not in table_sql or "turbo_profile" not in table_sql or "2000000" not in table_sql or "duration REAL" not in table_sql or "no_audio" not in table_sql or "'sage_sla','int8'" not in table_sql or "width % 2 = 0 AND height % 2 = 0" not in table_sql or "'rtx','fsr3'" not in table_sql or "'swap_join'" not in table_sql or "'h3edit'" not in table_sql or "'openjutsu'" not in table_sql or "'ltxup'" not in table_sql or "duration BETWEEN 0.5 AND 90" not in table_sql or not required_columns.issubset(_table_columns(db)):
                # SQLite cannot alter a CHECK constraint in place. Rebuild the
                # table while preserving every existing job and its output path.
                _rebuild_jobs_table(db)
            else:
                if "attention_mode" not in _table_columns(db):
                    # A plain column add keeps every existing row; old jobs
                    # read as standard attention.
                    db.execute(
                        "ALTER TABLE jobs ADD COLUMN attention_mode TEXT NOT NULL DEFAULT 'standard' "
                        "CHECK(attention_mode IN ('standard','sage','sla','sage_sla','int8'))"
                    )
                columns = _table_columns(db)
                # LTX reference model and opt-in decode/sampler fixes: plain
                # column adds, so old jobs keep the defaults (unset / off).
                if "ltx_reference_model" not in columns:
                    db.execute(
                        "ALTER TABLE jobs ADD COLUMN ltx_reference_model TEXT "
                        "CHECK(ltx_reference_model IS NULL OR ltx_reference_model IN ('2.5','2.3'))"
                    )
                if "ltx_sharp_decode" not in columns:
                    db.execute("ALTER TABLE jobs ADD COLUMN ltx_sharp_decode INTEGER NOT NULL DEFAULT 0")
                if "ltx_calm_sampler" not in columns:
                    db.execute("ALTER TABLE jobs ADD COLUMN ltx_calm_sampler INTEGER NOT NULL DEFAULT 0")
                if "skin_options_json" not in columns:
                    db.execute("ALTER TABLE jobs ADD COLUMN skin_options_json TEXT")
                if "ltx_recipe" not in columns:
                    db.execute("ALTER TABLE jobs ADD COLUMN ltx_recipe TEXT")
                if "no_limits" not in columns:  # issue #82: the per-job "No limits" switch for the spill rules
                    db.execute("ALTER TABLE jobs ADD COLUMN no_limits INTEGER NOT NULL DEFAULT 0")
                if "end_frames_json" not in columns:  # issue #88: a first + last long take's end image per part
                    db.execute("ALTER TABLE jobs ADD COLUMN end_frames_json TEXT")
                db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_queue ON jobs(status, position)")
                db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_sequence ON jobs(sequence_id, sequence_index)")
        elif not table:
            _create_jobs_table(db)
        _create_sequence_tables(db)
        _create_video_vault_table(db)
        db.execute(
            """
            UPDATE jobs
            SET phase = CASE status
                WHEN 'completed' THEN 'completed'
                WHEN 'failed' THEN 'failed'
                WHEN 'canceled' THEN 'canceled'
                WHEN 'verifying' THEN 'verifying'
                WHEN 'running' THEN 'starting'
                WHEN 'starting' THEN 'starting'
                ELSE phase
            END
            WHERE phase='queued' AND status <> 'queued'
            """
        )


def row_dict(row):
    if not row:
        return None
    item = dict(row)
    raw_metrics = json.loads(item.pop("metrics_json") or "{}")
    raw_runtime = json.loads(item.pop("runtime_json") or "{}")
    item["metrics"] = {key: raw_metrics[key] for key in ("generation_seconds", "peak_gpu", "ffprobe") if key in raw_metrics}
    item["runtime"] = raw_runtime or None
    source_assets = []

    def add_source(field: str, name: str | None, kind: str):
        if name:
            source_assets.append({
                "field": field,
                "kind": kind,
                "name": name,
                "url": f"/api/jobs/{item['id']}/input/{field}",
            })

    mode = item.get("mode")
    if mode == "reference":
        try:
            reference_images = json.loads(item.get("reference_images_json") or "[]")
        except json.JSONDecodeError:
            reference_images = []
        try:
            reference_videos = json.loads(item.get("reference_videos_json") or "[]")
        except json.JSONDecodeError:
            reference_videos = []
        for index, name in enumerate(reference_images):
            add_source(f"reference_image_{index}", name, "reference image")
        for index, name in enumerate(reference_videos):
            add_source(f"reference_video_{index}", name, "reference video")
        add_source("reference_audio", item.get("reference_audio_name"), "reference audio")
        if (item.get("mode") or mode) == "reference":
            add_source("audio", item.get("source_audio_name"), "locked soundtrack")   # issue #107 locked soundtrack
        if not source_assets and item.get("input_name"):
            add_source("image", item.get("input_name"), "image")
    elif mode in ("interpolate", "upscale", "edit"):
        # Post-process jobs read a copy of the finished source video (served through the same input route).
        add_source("image", item.get("input_name"), "source video")
        if mode == "edit":   # H3 edit (issue #54): the outfit or face photos
            try:
                photos = (json.loads(item.get("post_options_json") or "null") or {}).get("photos") or []
            except json.JSONDecodeError:
                photos = []
            for index, name in enumerate(photos):
                add_source(f"reference_image_{index}", name, "photo")
    else:
        add_source("image", item.get("input_name"), "image")
        add_source("audio", item.get("source_audio_name") or item.get("reference_audio_name"), "audio")
        add_source("first_frame", item.get("first_frame_name"), "opening frame")
        add_source("last_frame", item.get("last_frame_name"), "closing frame")
        try:
            end_frames = json.loads(item.get("end_frames_json") or "[]")
        except json.JSONDecodeError:
            end_frames = []
        for index, name in enumerate(end_frames):   # issue #88: one end image per long-take part
            add_source(f"end_frame_{index}", name, f"end image, part {index + 1}")
    item["source_assets"] = source_assets
    item["no_audio"] = bool(item.get("no_audio"))
    item["no_limits"] = bool(item.get("no_limits"))
    try:
        item["post_options"] = json.loads(item.pop("post_options_json", None) or "null")
    except json.JSONDecodeError:
        item["post_options"] = None
    try:
        item["swap_options"] = json.loads(item.pop("swap_options_json", None) or "null")
    except json.JSONDecodeError:
        item["swap_options"] = None
    output_path = item.pop("output_path", None)
    for private_key in (
        "input_path", "input_name", "reference_images_json", "reference_videos_json",
        "reference_audio_path", "reference_audio_name", "source_audio_path", "source_audio_name",
        "first_frame_path", "first_frame_name",
        "last_frame_path", "last_frame_name", "prompt_id", "end_frames_json",
    ):
        item.pop(private_key, None)
    if output_path:
        # Keep the public API free of local filesystem paths while still
        # telling the UI which concrete file ComfyUI produced.  This is
        # especially important for unassigned results, which have no library
        # assignment from which the frontend could otherwise derive a name.
        item["video_filename"] = Path(output_path).name
        item["video_url"] = f"/api/jobs/{item['id']}/video"
    return item


# The Studio asks for its whole history when you load it all (issue #76: the old cap of 500 left "N remaining"
# forever on a 1,581-job history).
LIST_LIMIT = 5000


def list_jobs(
    include_sequence_children: bool = False,
    *,
    limit: int | None = None,
    offset: int = 0,
    statuses: set[str] | None = None,
):
    filters: list[str] = []
    params: list[object] = []
    if not include_sequence_children:
        filters.append("sequence_id IS NULL")
    if statuses:
        filters.append(f"status IN ({','.join('?' for _ in statuses)})")
        params.extend(sorted(statuses))
    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""
    limit_clause = ""
    if limit is not None:
        limit_clause = " LIMIT ? OFFSET ?"
        params.append(max(1, min(int(limit), LIST_LIMIT)))
        params.append(max(0, int(offset)))
    with connect() as db:
        rows = db.execute(f"""
          SELECT * FROM jobs
          {where_clause}
          ORDER BY
            CASE status WHEN 'running' THEN 0 WHEN 'starting' THEN 0 WHEN 'verifying' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,
            CASE WHEN status = 'queued' THEN position END ASC,
            CASE WHEN status NOT IN ('queued','starting','running','verifying')
                 THEN COALESCE(finished_at, created_at) END DESC,
            created_at DESC
          {limit_clause}
        """, tuple(params)).fetchall()
    return [row_dict(r) for r in rows]


FIND_LIMIT = 200
_FIND_FILE = re.compile(r"h3_bridge_([0-9a-f]{6,32})", re.IGNORECASE)


def find_terms(text: str) -> list[str]:
    """Split a search box entry into pieces (issue #98): an output file name ``h3_bridge_<id>_00001_.mp4`` becomes its
    ID, quotes and brackets are dropped, one-character pieces are ignored unless they are the whole search."""
    pieces: list[str] = []
    for token in re.split(r"[\s,;]+", (text or "").strip()):
        found = _FIND_FILE.search(token)
        cleaned = found.group(1) if found else token.strip("\"'`()[]<>")
        if cleaned:
            pieces.append(cleaned.lower())
    if len(pieces) > 1:
        pieces = [piece for piece in pieces if len(piece) > 1]
    return list(dict.fromkeys(pieces))[:30]


def find_jobs(text: str) -> list[dict]:
    """Jobs where the pieces appear anywhere in the ID, the title/prompt, the output file name or the project and
    folder name, newest first. Only the jobs matching the MOST pieces are returned: words narrow the search ("sound
    fix" = jobs with both words), while several pasted IDs still all show (each job matches one of them)."""
    pieces = find_terms(text)
    if not pieces:
        return []
    with connect() as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        library = {"asset_assignments", "asset_projects", "asset_folders"} <= tables
        fields = ["j.id", "j.prompt", "COALESCE(j.output_path, '')"]
        joins = ""
        if library:
            fields += ["COALESCE(p.name, '')", "COALESCE(f.name, '')", "COALESCE(a.filename, '')"]
            joins = """
              LEFT JOIN asset_assignments a ON a.source_type = 'job' AND a.source_id = j.id
              LEFT JOIN asset_projects p ON p.id = a.project_id
              LEFT JOIN asset_folders f ON f.id = a.folder_id"""
        haystack = " || ' ' || ".join(fields)
        hits = " + ".join(f"(({haystack}) LIKE ? ESCAPE '!')" for _ in pieces)
        params = [f"%{piece.replace('!', '!!').replace('%', '!%').replace('_', '!_')}%" for piece in pieces]
        rows = db.execute(f"""
          SELECT * FROM (SELECT j.*, ({hits}) AS find_hits FROM jobs j {joins} WHERE j.sequence_id IS NULL)
          WHERE find_hits > 0
          ORDER BY find_hits DESC, COALESCE(finished_at, created_at) DESC, created_at DESC LIMIT ?
        """, (*params, FIND_LIMIT)).fetchall()
    best = rows[0]["find_hits"] if rows else 0
    jobs = [row_dict(row) for row in rows if row["find_hits"] == best]
    for job in jobs:
        job.pop("find_hits", None)
    return jobs


def count_jobs(*, include_sequence_children: bool = False, statuses: set[str] | None = None) -> int:
    filters: list[str] = []
    params: list[object] = []
    if not include_sequence_children:
        filters.append("sequence_id IS NULL")
    if statuses:
        filters.append(f"status IN ({','.join('?' for _ in statuses)})")
        params.extend(sorted(statuses))
    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""
    with connect() as db:
        row = db.execute(f"SELECT COUNT(*) FROM jobs {where_clause}", tuple(params)).fetchone()
    return int(row[0] if row else 0)


def jobs_revision() -> str:
    """Return a cheap revision for job, sequence, and library catalog changes.

    The Studio uses this before downloading the full generation history.  It
    avoids repeatedly transferring and parsing every old generation while
    still detecting queue progress and asset-organization changes.
    """
    tables = ("jobs", "sequences", "asset_projects", "asset_folders", "asset_assignments")
    parts: list[str] = []
    with connect() as db:
        for table in tables:
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,),
            ).fetchone()
            if not exists:
                parts.append(f"{table}:0:")
                continue
            count, updated = db.execute(
                f"SELECT COUNT(*), COALESCE(MAX(updated_at),'') FROM {table}"
            ).fetchone()
            parts.append(f"{table}:{count}:{updated}")
    return "|".join(parts)


def get_job(job_id: str, public=True):
    with connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    return row_dict(row) if public else (dict(row) if row else None)


def next_position(db) -> int:
    return int(db.execute("""
        SELECT COALESCE(MAX(position), 0) + 1 FROM (
            SELECT position FROM jobs
            UNION ALL
            SELECT position FROM sequences
        )
    """).fetchone()[0])


def update_job(job_id: str, **values):
    if not values:
        return
    values["updated_at"] = now_iso()
    if "metrics" in values:
        values["metrics_json"] = json.dumps(values.pop("metrics"), ensure_ascii=False)
    if "runtime" in values:
        values["runtime_json"] = json.dumps(values.pop("runtime"), ensure_ascii=False)
    assignments = ",".join(f"{key}=?" for key in values)
    with connect() as db:
        db.execute(f"UPDATE jobs SET {assignments} WHERE id=?", (*values.values(), job_id))


PROGRESS_WRITABLE_STATUSES = ("starting", "running")


def update_running_job(job_id: str, **values) -> bool:
    """Write live-progress fields only while the job is still starting or running.

    ComfyUI's progress feed can deliver events after the worker has moved the job on. Without this guard a
    late event turned a completed job back into "running" 2.4 s after it finished (issue #117). Returns
    whether the row was written.
    """
    if not values:
        return False
    values["updated_at"] = now_iso()
    if "runtime" in values:
        values["runtime_json"] = json.dumps(values.pop("runtime"), ensure_ascii=False)
    assignments = ",".join(f"{key}=?" for key in values)
    allowed = ",".join("?" for _ in PROGRESS_WRITABLE_STATUSES)
    with connect() as db:
        cursor = db.execute(
            f"UPDATE jobs SET {assignments} WHERE id=? AND status IN ({allowed})",
            (*values.values(), job_id, *PROGRESS_WRITABLE_STATUSES),
        )
        return cursor.rowcount > 0


def _sequence_items(db, sequence_id: str) -> list[dict]:
    rows = db.execute(
        """
        SELECT i.*, COALESCE(j.status, i.status) AS resolved_status
        FROM sequence_items i
        LEFT JOIN jobs j ON j.id=i.job_id
        WHERE i.sequence_id=?
        ORDER BY i.item_index
        """,
        (sequence_id,),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        items.append({
            "item_index": item["item_index"],
            "prompt": item.get("prompt"),
            "job_id": item.get("job_id"),
            "source_job_id": item.get("source_job_id"),
            "source_sequence_id": item.get("source_sequence_id"),
            "status": item.get("resolved_status") or item.get("status"),
        })
    return items


def _sequence_row_dict(db, row):
    if not row:
        return None
    item = dict(row)
    raw_metrics = json.loads(item.pop("metrics_json") or "{}")
    item["metrics"] = {
        key: raw_metrics[key]
        for key in ("assembly_seconds", "source_count", "source_durations", "ffprobe")
        if key in raw_metrics
    }
    output_path = item.pop("output_path", None)
    if output_path:
        item["video_url"] = f"/api/sequences/{item['id']}/video"
    item["items"] = _sequence_items(db, item["id"])
    return item


def list_sequences():
    with connect() as db:
        rows = db.execute("""
          SELECT * FROM sequences
          ORDER BY
            CASE status WHEN 'running' THEN 0 WHEN 'starting' THEN 0 WHEN 'verifying' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,
            CASE WHEN status = 'queued' THEN position END ASC,
            CASE WHEN status NOT IN ('queued','starting','running','verifying')
                 THEN COALESCE(finished_at, created_at) END DESC,
            created_at DESC
        """).fetchall()
        return [_sequence_row_dict(db, row) for row in rows]


def get_sequence(sequence_id: str, public: bool = True):
    with connect() as db:
        row = db.execute("SELECT * FROM sequences WHERE id=?", (sequence_id,)).fetchone()
        return _sequence_row_dict(db, row) if public else (dict(row) if row else None)


def update_sequence(sequence_id: str, **values):
    if not values:
        return
    values["updated_at"] = now_iso()
    if "metrics" in values:
        values["metrics_json"] = json.dumps(values.pop("metrics"), ensure_ascii=False)
    assignments = ",".join(f"{key}=?" for key in values)
    with connect() as db:
        db.execute(
            f"UPDATE sequences SET {assignments} WHERE id=?",
            (*values.values(), sequence_id),
        )


def historical_generation_seconds(
    mode: str,
    duration: int,
    engine: str,
    steps: int,
    width: int,
    height: int,
    encoder: str = "native",
    turbo_profile: str = "v1",
    attention_mode: str = "standard",
) -> float | None:
    """Return a same-machine baseline for an honest ETA estimate."""
    with connect() as db:
        rows = db.execute(
            """
            SELECT metrics_json FROM jobs
            WHERE status='completed' AND mode=? AND duration=? AND engine=? AND encoder=?
              AND turbo_profile=? AND COALESCE(attention_mode, 'standard')=?
              AND steps=? AND width=? AND height=? AND metrics_json IS NOT NULL
            ORDER BY finished_at DESC LIMIT 12
            """,
            (mode, duration, engine, encoder, turbo_profile, attention_mode, steps, width, height),
        ).fetchall()

    values = []
    for row in rows:
        try:
            seconds = float(json.loads(row[0]).get("generation_seconds", 0))
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        if seconds > 0:
            values.append(seconds)
    return float(statistics.median(values)) if values else None
