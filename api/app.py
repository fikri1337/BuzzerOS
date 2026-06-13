from datetime import date
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api.auth import create_token, require_auth, revoke_token, verify_password
from api.database import (
    clear_all_job_history,
    close_database,
    delete_job_history,
    get_job_history,
    get_job_history_summary,
    init_database,
    is_database_enabled,
    list_job_history,
)
from api.jobs import job_manager
from api.live_scheduler import live_verify_scheduler
from src import account_care, mass_comment, mass_ekse, mass_follow, mass_like
from src.accounts import (
    list_deferred_worker_slots,
    list_images,
    load_accounts,
    parse_comments_entries,
    parse_comments_text,
    plan_mass_comments,
    worker_account_name,
)
from src.session_manager import (
    compact_account_numbers,
    delete_account,
    ensure_accounts_compact,
    get_account_detail,
    list_existing_akun_numbers,
    save_account,
    suggest_next_account_name,
    update_account as update_account_record,
)
from src.live_session import (
    get_live_cache,
    reconcile_live_cache_with_accounts,
    remap_live_cache_after_renames,
    trigger_live_verify_if_needed,
    verify_accounts_live,
)
from src.account_labels import get_account_label
from src.fingerprint import short_user_agent
from src.paths import IMAGE_SOURCE_DIR, PROXIES_DIR, ROOT, SESSIONS_DIR
from src.proxy_loader import format_proxy_display
from src.image_source import build_images_payload, delete_image_file, save_uploaded_image
from src.runner import preflight_check

load_dotenv(ROOT / ".env")


def _parse_history_date(value: str | None, field_name: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=f"Format {field_name} tidak valid. Gunakan YYYY-MM-DD.",
        ) from error


app = FastAPI(title="Empas Guard API", version="1.2.0")


@app.on_event("startup")
def start_live_verify_scheduler() -> None:
    init_database()
    renumbered = compact_account_numbers()
    if renumbered:
        remap_live_cache_after_renames(renumbered)
    reconcile_live_cache_with_accounts()
    live_verify_scheduler.start()
    trigger_live_verify_if_needed()


@app.on_event("shutdown")
def stop_live_verify_scheduler() -> None:
    live_verify_scheduler.stop()
    close_database()


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    password: str = Field(min_length=1)


class JobOptions(BaseModel):
    headless: bool = True


class AccountCareRequest(JobOptions):
    caption: str = Field(min_length=1)
    parallel: bool = True
    max_parallel: int = Field(default=20, ge=1, le=20)


class PostUrlRequest(JobOptions):
    post_url: str = Field(min_length=1)
    parallel: bool = True
    max_parallel: int = Field(default=20, ge=1, le=20)


class MassCommentRequest(JobOptions):
    post_url: str = Field(min_length=1)
    comments_content: str = Field(min_length=1)
    single_account: bool = False
    parallel: bool = True
    max_parallel: int = Field(default=20, ge=1, le=20)


class FollowRequest(JobOptions):
    target: str = Field(min_length=1)
    parallel: bool = True
    max_parallel: int = Field(default=20, ge=1, le=20)


class MassReportRequest(JobOptions):
    target: str = Field(min_length=1)
    parallel: bool = True
    max_parallel: int = Field(default=20, ge=1, le=20)


class CommentsParseRequest(BaseModel):
    content: str
    single_account: bool = False


class AddAccountRequest(BaseModel):
    name: str = Field(min_length=1)
    account_username: str = Field(min_length=1)
    session_json: str = Field(min_length=1)
    proxy: str | None = None


class UpdateAccountRequest(BaseModel):
    proxy: str | None = None
    account_username: str | None = None
    update_proxy: bool = False


AuthToken = Annotated[str, Depends(require_auth)]


def build_accounts_payload() -> dict:
    try:
        accounts = load_accounts()
    except FileNotFoundError:
        return {"accounts": [], "live_checked_at": None}

    problems = {
        account.name: (message, code)
        for account, message, code in preflight_check(accounts)
    }
    live_cache, live_checked_at = get_live_cache()

    payload = []
    for index, account in enumerate(accounts, start=1):
        problem = problems.get(account.name)
        live = live_cache.get(account.name)
        cookie_valid = problem is None

        if live is not None:
            session_valid = live["valid"]
            session_error = live.get("message")
            session_error_code = live.get("code")
            check_mode = "live"
        else:
            session_valid = cookie_valid
            session_error = problem[0] if problem else None
            session_error_code = problem[1] if problem else None
            check_mode = "cookie"

        payload.append(
            {
                "slot": index,
                "name": account.name,
                "account_username": get_account_label(account.name),
                "user_id": account.user_id,
                "user_agent": short_user_agent(account.user_agent),
                "proxy": format_proxy_display(account.proxy),
                "cookie_valid": cookie_valid,
                "session_valid": session_valid,
                "session_error": session_error,
                "session_error_code": session_error_code,
                "check_mode": check_mode,
                "live_checked_at": live_checked_at,
            }
        )

    return {"accounts": payload, "live_checked_at": live_checked_at}


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "empas-guard"}


@app.post("/api/auth/login")
def login(body: LoginRequest) -> dict:
    if not verify_password(body.password):
        raise HTTPException(status_code=401, detail="Password salah.")
    token = create_token()
    return {"authenticated": True, "token": token}


@app.post("/api/auth/logout")
def logout(token: AuthToken) -> dict:
    revoke_token(token)
    return {"ok": True}


@app.get("/api/auth/me")
def auth_me(token: AuthToken) -> dict:
    return {"authenticated": True}


@app.get("/api/overview")
def overview(_: AuthToken) -> dict:
    try:
        accounts = load_accounts()
    except FileNotFoundError:
        accounts = []

    try:
        image_count = len(list_images())
    except FileNotFoundError:
        image_count = 0

    return {
        "accounts_count": len(accounts),
        "images_count": image_count,
        "database_enabled": is_database_enabled(),
        "paths": {
            "sessions": str(SESSIONS_DIR),
            "images": str(IMAGE_SOURCE_DIR),
            "proxies": str(PROXIES_DIR),
        },
    }


@app.get("/api/accounts")
def get_accounts(_: AuthToken) -> dict:
    ensure_accounts_compact()
    trigger_live_verify_if_needed()
    return build_accounts_payload()


@app.post("/api/accounts/live-verify")
def live_verify_accounts(body: JobOptions, _: AuthToken) -> dict:
    if job_manager.has_running_jobs():
        payload = build_accounts_payload()
        payload["live_verify_skipped"] = True
        payload["live_verify_reason"] = (
            "Bot sedang berjalan. Cek live ditunda agar tidak mengganggu operasi."
        )
        return payload
    try:
        verify_accounts_live(headless=body.headless)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error)) from error
    payload = build_accounts_payload()
    payload["live_verify_skipped"] = False
    return payload


@app.get("/api/accounts/suggest-name")
def suggest_account_name(_: AuthToken) -> dict:
    ensure_accounts_compact()
    existing = list_existing_akun_numbers()
    suggested = suggest_next_account_name()
    return {
        "name": suggested,
        "existing_akun": existing,
        "next_number": int(suggested.removeprefix("akun")),
    }


@app.post("/api/accounts")
def add_account(body: AddAccountRequest, _: AuthToken) -> dict:
    try:
        return save_account(
            body.name,
            body.session_json,
            body.proxy,
            body.account_username,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Gagal menyimpan akun: {error}",
        ) from error


@app.get("/api/accounts/{name}")
def get_account(name: str, _: AuthToken) -> dict:
    try:
        return get_account_detail(name)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.patch("/api/accounts/{name}")
def update_account(name: str, body: UpdateAccountRequest, _: AuthToken) -> dict:
    try:
        return update_account_record(
            name,
            proxy=body.proxy,
            account_username=body.account_username,
            update_proxy=body.update_proxy,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.delete("/api/accounts/{name}")
def remove_account(name: str, _: AuthToken) -> dict:
    try:
        return delete_account(name)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/comments/parse")
def parse_comments(body: CommentsParseRequest, _: AuthToken) -> dict:
    comment_entries = parse_comments_entries(body.content)
    assignments_payload: list[dict] = []
    deferred_slots: list[int] = []
    active_count = 0
    assignment_error = None
    try:
        accounts = load_accounts()
        deferred_slots = (
            []
            if body.single_account
            else list_deferred_worker_slots(accounts, comment_entries)
        )
        assignments = plan_mass_comments(
            accounts,
            body.content,
            single_account=body.single_account,
        )
        active_count = len(assignments)
        assignments_payload = [
            {
                "slot": item.slot,
                "account": item.account.name,
                "worker": worker_account_name(item.slot),
                "comment": item.comment,
            }
            for item in assignments
        ]
    except FileNotFoundError as error:
        assignment_error = str(error)
    except ValueError as error:
        assignment_error = str(error)
        try:
            accounts = load_accounts()
            if not body.single_account:
                deferred_slots = list_deferred_worker_slots(accounts, comment_entries)
        except FileNotFoundError:
            deferred_slots = []

    return {
        "entries": [{"slot": slot, "comment": comment} for slot, comment in comment_entries],
        "map": {str(k): v for k, v in parse_comments_text(body.content).items()},
        "count": len(comment_entries),
        "active_count": active_count,
        "assignment_error": assignment_error,
        "single_account": body.single_account,
        "assignments": assignments_payload,
        "deferred_slots": deferred_slots,
        "worker_mode": not body.single_account,
    }


@app.get("/api/images")
def get_images(_: AuthToken) -> dict:
    return build_images_payload()


@app.post("/api/images/upload")
async def upload_image(_: AuthToken, file: UploadFile = File(...)) -> dict:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Nama file tidak ditemukan.")
    try:
        content = await file.read()
        saved = save_uploaded_image(content, file.filename)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except OSError as error:
        raise HTTPException(status_code=500, detail=f"Gagal menyimpan gambar: {error}") from error

    payload = build_images_payload()
    payload["uploaded"] = saved
    return payload


@app.delete("/api/images/{name}")
def remove_image(name: str, _: AuthToken) -> dict:
    try:
        result = delete_image_file(name)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    payload = build_images_payload()
    payload["deleted"] = result["deleted"]
    payload["renumbered"] = result["renumbered"]
    return payload


@app.post("/api/jobs/account-care")
def start_account_care(body: AccountCareRequest, _: AuthToken) -> dict:
    job = job_manager.create(
        "Account Care",
        lambda log: account_care.execute(
            body.caption,
            headless=body.headless,
            parallel=body.parallel,
            max_parallel=body.max_parallel,
            log=log,
        ),
    )
    return job.to_dict()


@app.post("/api/jobs/mass-comment")
def start_mass_comment(body: MassCommentRequest, _: AuthToken) -> dict:
    job = job_manager.create(
        "Mass Komentar",
        lambda log: mass_comment.execute(
            body.post_url,
            body.comments_content,
            headless=body.headless,
            single_account=body.single_account,
            parallel=body.parallel,
            max_parallel=body.max_parallel,
            log=log,
        ),
    )
    return job.to_dict()


@app.post("/api/jobs/mass-like")
def start_mass_like(body: PostUrlRequest, _: AuthToken) -> dict:
    job = job_manager.create(
        "Mass Like",
        lambda log: mass_like.execute(
            body.post_url,
            headless=body.headless,
            parallel=body.parallel,
            max_parallel=body.max_parallel,
            log=log,
        ),
    )
    return job.to_dict()


@app.post("/api/jobs/mass-follow")
def start_mass_follow(body: FollowRequest, _: AuthToken) -> dict:
    job = job_manager.create(
        "Mass Follow",
        lambda log: mass_follow.execute(
            body.target,
            headless=body.headless,
            parallel=body.parallel,
            max_parallel=body.max_parallel,
            log=log,
        ),
    )
    return job.to_dict()


@app.post("/api/jobs/mass-report")
def start_mass_report(body: MassReportRequest, _: AuthToken) -> dict:
    job = job_manager.create(
        "Mass Report",
        lambda log: mass_ekse.execute(
            body.target,
            headless=body.headless,
            parallel=body.parallel,
            max_parallel=body.max_parallel,
            log=log,
        ),
    )
    return job.to_dict()


@app.get("/api/jobs")
def list_jobs(_: AuthToken) -> dict:
    memory_jobs = {job.id: job.to_dict() for job in job_manager.list_jobs(limit=50)}

    if is_database_enabled():
        db_jobs, _ = list_job_history(limit=50)
        for row in db_jobs:
            if row["id"] not in memory_jobs:
                memory_jobs[row["id"]] = row

    jobs = sorted(
        memory_jobs.values(),
        key=lambda item: item.get("finished_at") or item.get("created_at") or "",
        reverse=True,
    )[:50]

    return {
        "jobs": jobs,
        "has_running_jobs": job_manager.has_running_jobs(),
        "database_enabled": is_database_enabled(),
    }


@app.delete("/api/jobs")
def clear_all_jobs(_: AuthToken) -> dict:
    try:
        cleared_memory = job_manager.clear_finished()
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    cleared_db = clear_all_job_history() if is_database_enabled() else 0
    return {
        "ok": True,
        "cleared_memory": cleared_memory,
        "cleared_database": cleared_db,
    }


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str, _: AuthToken) -> dict:
    try:
        removed_memory = job_manager.delete(job_id)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    removed_db = delete_job_history(job_id) if is_database_enabled() else False

    if not removed_memory and not removed_db:
        raise HTTPException(status_code=404, detail="Job log tidak ditemukan.")

    return {
        "ok": True,
        "deleted": job_id,
        "removed_memory": removed_memory,
        "removed_database": removed_db,
    }


@app.get("/api/jobs/history/summary")
def job_history_summary(
    _: AuthToken,
    date_value: str | None = Query(default=None, alias="date"),
    date_from: str | None = None,
    date_to: str | None = None,
    name: str | None = None,
) -> dict:
    if not is_database_enabled():
        raise HTTPException(
            status_code=503,
            detail="Database belum dikonfigurasi. Set DATABASE_URL di .env",
        )

    parsed_date = _parse_history_date(date_value, "date")
    parsed_from = _parse_history_date(date_from, "date_from")
    parsed_to = _parse_history_date(date_to, "date_to")

    if parsed_date and (parsed_from or parsed_to):
        raise HTTPException(
            status_code=400,
            detail="Gunakan parameter date saja, atau date_from/date_to — jangan keduanya.",
        )

    return get_job_history_summary(
        date_value=parsed_date,
        date_from=parsed_from,
        date_to=parsed_to,
        name=name,
    )


@app.get("/api/jobs/history")
def job_history_list(
    _: AuthToken,
    date_value: str | None = Query(default=None, alias="date"),
    date_from: str | None = None,
    date_to: str | None = None,
    name: str | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict:
    if not is_database_enabled():
        raise HTTPException(
            status_code=503,
            detail="Database belum dikonfigurasi. Set DATABASE_URL di .env",
        )

    parsed_date = _parse_history_date(date_value, "date")
    parsed_from = _parse_history_date(date_from, "date_from")
    parsed_to = _parse_history_date(date_to, "date_to")

    if parsed_date and (parsed_from or parsed_to):
        raise HTTPException(
            status_code=400,
            detail="Gunakan parameter date saja, atau date_from/date_to — jangan keduanya.",
        )

    if status and status not in {"completed", "failed"}:
        raise HTTPException(status_code=400, detail="status harus completed atau failed.")

    jobs, total = list_job_history(
        date_value=parsed_date,
        date_from=parsed_from,
        date_to=parsed_to,
        name=name,
        status=status,
        limit=limit,
        offset=offset,
    )
    return {
        "database_enabled": True,
        "timezone": "Asia/Jakarta",
        "total": total,
        "limit": limit,
        "offset": offset,
        "jobs": jobs,
    }


@app.get("/api/jobs/history/{job_id}")
def job_history_detail(job_id: str, _: AuthToken) -> dict:
    if not is_database_enabled():
        raise HTTPException(
            status_code=503,
            detail="Database belum dikonfigurasi. Set DATABASE_URL di .env",
        )

    job = get_job_history(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job history tidak ditemukan")
    return job


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, _: AuthToken) -> dict:
    job = job_manager.get(job_id)
    if job:
        return job.to_dict()

    if is_database_enabled():
        stored = get_job_history(job_id)
        if stored:
            return stored

    raise HTTPException(status_code=404, detail="Job tidak ditemukan")


frontend_dist = ROOT / "frontend" / "dist"
if IMAGE_SOURCE_DIR.exists():
    app.mount(
        "/image-source",
        StaticFiles(directory=str(IMAGE_SOURCE_DIR)),
        name="image-source",
    )
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
