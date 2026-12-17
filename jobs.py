"""One worker per local editing station. Postgres owns the queue and leases."""

import hashlib
import json
import os
import signal
import subprocess
import sys
import time
import uuid
from typing import Literal

from psycopg.types.json import Jsonb

import projects as pj
import timeline as tl
from database import connection
from src.vfx_agent.domain.contracts import RenderOutput, RenderRequest, micros
from src.vfx_agent.domain.runtime import Settings, event


def enqueue_render(
    project_id: str,
    revision: int,
    profile: Literal["preview", "final"] = "preview",
    encoder: Literal["auto", "libx264", "h264_nvenc"] = "auto",
    start: float = 0,
    end: float | None = None,
) -> dict[str, object]:
    """Queue an immutable revision. Run .venv/bin/python jobs.py worker separately."""
    job = str(uuid.uuid4())
    with connection() as db:
        pj.active(pj.row(db, project_id, write=True))
        m = pj.snapshot(db, project_id, revision)["manifest"]
        stop = m["duration"] if end is None else end
        if not 0 <= start < stop <= m["duration"]:
            raise ValueError("Invalid range")
        req = RenderRequest(
            project_id=project_id,
            revision=revision,
            profile=profile,
            encoder=encoder,
            start_us=micros(start),
            end_us=micros(stop),
            manifest_hash=checksum(m),
        ).model_dump()
        req["request_hash"] = checksum(req)
        db.execute(
            "INSERT INTO render_jobs(id,project_id,revision,status,profile,request) VALUES(%s,%s,%s,'queued',%s,%s)",
            (job, project_id, revision, profile, Jsonb(req)),
        )
    return {"job_id": job, "status": "queued", **req}


def checksum(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def cancel_render(job_id: str) -> dict[str, object]:
    """Cancel a queued or running worker job. Synchronous renders cannot be cancelled here."""
    with connection() as db:
        row = db.execute(
            """UPDATE render_jobs SET cancel_requested=true,
        finished_at=CASE WHEN status='queued' THEN now() END,
        status=CASE WHEN status='queued' THEN 'cancelled' ELSE status END
        WHERE id=%s AND request IS NOT NULL AND status IN ('queued','running') RETURNING status,cancel_requested""",
            (job_id,),
        ).fetchone()
        if not row:
            raise ValueError("No active queue job")
        return row


def claim():
    with connection() as db:
        db.execute("""UPDATE render_jobs SET status=CASE WHEN cancel_requested THEN 'cancelled' ELSE 'failed' END,
        finished_at=now(),result='{"code":"LEASE_EXPIRED"}' WHERE status='running' AND request IS NOT NULL AND heartbeat<now()-interval '90 seconds'""")
        return db.execute("""UPDATE render_jobs SET status='running',heartbeat=now()
        WHERE id=(SELECT id FROM render_jobs WHERE status='queued' ORDER BY created_at,id FOR UPDATE SKIP LOCKED LIMIT 1)
        RETURNING id""").fetchone()


def execute(job):
    with connection() as db:
        row = db.execute(
            "SELECT * FROM render_jobs WHERE id=%s AND status='running'", (job,)
        ).fetchone()
        m = pj.snapshot(db, row["project_id"], row["revision"])["manifest"]
    r = row["request"]
    if checksum(m) != r["manifest_hash"]:
        raise ValueError("Manifest changed")
    start = r["start_us"] / 1e6 if "start_us" in r else r["start"]
    stop = r["end_us"] / 1e6 if "end_us" in r else r["end"]
    result = tl.export(
        m,
        row["profile"] == "preview",
        r["encoder"],
        start,
        min(stop, m["duration"]),
        job_id=job,
    )
    sys.stdout.write(json.dumps(result))


def supervise(job):
    child = subprocess.Popen(
        [sys.executable, __file__, "execute", str(job)],
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + Settings.load().timeout
    try:
        while child.poll() is None:
            with connection() as db:
                live = db.execute(
                    """UPDATE render_jobs SET heartbeat=now() WHERE id=%s AND status='running' AND NOT cancel_requested RETURNING id""",
                    (job,),
                ).fetchone()
            if not live:
                return "cancelled", {}
            if time.monotonic() > deadline:
                return "failed", {"code": "RESOURCE_LIMIT"}
            try:
                child.wait(timeout=1)
            except subprocess.TimeoutExpired:
                continue
        if child.returncode:
            return "failed", {"code": "RENDER_FAILED"}
        return "succeeded", json.load(child.stdout)
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
        child.stdout.close()
        for prefix in ["render", "mux", "sound"]:
            for ext in ["mp4", "m4a", "sha256"]:
                (tl.e.OUT / f".{prefix}-{job.hex}.{ext}").unlink(missing_ok=True)


def finish(job, status, result):
    stage = tl.e.OUT / f".deliver-{job.hex}.mp4"
    try:
        with connection() as db:
            lease = db.execute(
                "SELECT cancel_requested,profile FROM render_jobs WHERE id=%s AND status='running' AND heartbeat>now()-interval '90 seconds' FOR UPDATE",
                (job,),
            ).fetchone()
            if not lease:
                return "expired"
            if lease["cancel_requested"]:
                status, result = "cancelled", {}
            if status == "succeeded":
                if (
                    stage.is_symlink()
                    or result["file"] != stage.name
                    or tl.digest(stage) != result["sha256"]
                ):
                    status, result = "failed", {"code": "ASSET_CHANGED"}
                else:
                    target = tl.e.OUT / f"edit-{job.hex}.mp4"
                    result["file"] = target.name
                    register_output(db, job, lease["profile"], result)
            db.execute(
                "UPDATE render_jobs SET finished_at=now(),status=%s,result=%s WHERE id=%s",
                (status, Jsonb(result), job),
            )
            if status == "succeeded":
                os.link(stage, target)
            return status
    finally:
        stage.unlink(missing_ok=True)


def register_output(db, job, profile, result):
    output = RenderOutput(
        asset_id=str(uuid.uuid4()),
        checksum=result["sha256"],
        duration_us=result["duration_us"],
        frame_count=result["frame_count"],
        actual_backend=result["visual_encoder"],
    )
    result["outputs"] = [output.model_dump()]
    db.execute(
        """INSERT INTO render_outputs(job_id,asset_id,profile,checksum,filename,duration_us) VALUES(%s,%s,%s,%s,%s,%s)""",
        (
            job,
            output.asset_id,
            profile,
            result["sha256"],
            result["file"],
            result["duration_us"],
        ),
    )


def work_once():
    row = claim()
    if not row:
        return False
    job = row["id"]
    begin = time.monotonic()
    try:
        status, result = supervise(job)
    except (OSError, ValueError, RuntimeError):
        status, result = "failed", {"code": "RENDER_FAILED"}
    status = finish(job, status, result)
    sys.stderr.write(event(str(job), status, time.monotonic() - begin) + "\n")
    return True


if __name__ == "__main__":
    if sys.argv[1:] == ["worker"]:
        while True:
            if not work_once():
                time.sleep(2)
    elif sys.argv[1:] == ["once"]:
        work_once()
    elif len(sys.argv) == 3 and sys.argv[1] == "execute":
        execute(str(uuid.UUID(sys.argv[2])))
    else:
        sys.exit("Expected worker or once")
