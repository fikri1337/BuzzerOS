from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api.auth import create_token, require_auth, revoke_token, verify_password
from contextlib import asynccontextmanager

from api.jobs import job_manager
from api.system_metrics import get_system_metrics, start_cpu_sampler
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
    delete_account,
    get_account_detail,
    list_existing_akun_numbers,
    save_account,
    suggest_next_account_name,
    update_account_proxy,
)
from src.fingerprint import short_user_agent
from src.paths import IMAGE_SOURCE_DIR, PROXIES_DIR, ROOT, SESSIONS_DIR
from src.proxy_loader import format_proxy_display
from src.live_session import get_live_cache, verify_accounts_live
from src.runner import preflight_check
from src.instagram_urls import normalize_post_url
from src.proxy_setup import (
    assign_proxies,
    check_proxies,
    download_free_proxies,
    get_pool_status,
)

@asynccontextmanager
async def lifespan(_app: FastAPI):
    start_cpu_sampler()
    yield


app = FastAPI(title="BuzzerOS API", version="1.1.0", lifespan=lifespan)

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
    headless: bool = False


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


class AddAccountRequest(BaseModel):
    name: str = Field(min_length=1)
    session_json: str = Field(min_length=1)
    proxy: str | None = None


class UpdateAccountRequest(BaseModel):
    proxy: str | None = None


class ProxyCheckRequest(BaseModel):
    limit: int = Field(default=80, ge=1, le=300)
    only_unchecked: bool = True


class ProxyAssignItem(BaseModel):
    proxy_id: int = Field(ge=1)
    account: str = Field(min_length=1)


class ProxyAssignRequest(BaseModel):
    assignments: list[ProxyAssignItem] = Field(min_length=1)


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
    return {"status": "ok", "service": "buzzeros"}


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
        "paths": {
            "sessions": str(SESSIONS_DIR),
            "images": str(IMAGE_SOURCE_DIR),
            "proxies": str(PROXIES_DIR),
        },
    }


@app.get("/api/accounts")
def get_accounts(_: AuthToken) -> dict:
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
        return save_account(body.name, body.session_json, body.proxy)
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
        return update_account_proxy(name, body.proxy)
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
        deferred_slots = list_deferred_worker_slots(accounts, comment_entries)
        assignments = plan_mass_comments(accounts, body.content)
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
            deferred_slots = list_deferred_worker_slots(accounts, comment_entries)
        except FileNotFoundError:
            deferred_slots = []

    return {
        "entries": [{"slot": slot, "comment": comment} for slot, comment in comment_entries],
        "map": {str(k): v for k, v in parse_comments_text(body.content).items()},
        "count": len(comment_entries),
        "active_count": active_count,
        "assignment_error": assignment_error,
        "assignments": assignments_payload,
        "deferred_slots": deferred_slots,
        "worker_mode": True,
    }


@app.get("/api/images")
def get_images(_: AuthToken) -> dict:
    try:
        images = list_images()
    except FileNotFoundError:
        images = []
    return {"images": [image.name for image in images]}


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


@app.get("/api/proxy-setup/pool")
def proxy_setup_pool(_: AuthToken) -> dict:
    return get_pool_status()


@app.post("/api/proxy-setup/download")
def proxy_setup_download(_: AuthToken) -> dict:
    try:
        return download_free_proxies()
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@app.post("/api/proxy-setup/check")
def proxy_setup_check(body: ProxyCheckRequest, _: AuthToken) -> dict:
    try:
        return check_proxies(limit=body.limit, only_unchecked=body.only_unchecked)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/proxy-setup/assign")
def proxy_setup_assign(body: ProxyAssignRequest, _: AuthToken) -> dict:
    try:
        return assign_proxies(
            [{"proxy_id": item.proxy_id, "account": item.account} for item in body.assignments]
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/instagram/normalize-url")
def instagram_normalize_url(url: str, _: AuthToken) -> dict:
    try:
        canonical = normalize_post_url(url)
        return {"input": url, "canonical": canonical, "changed": canonical != url.strip()}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/jobs")
def list_jobs(_: AuthToken) -> dict:
    return {
        "jobs": [job.to_dict() for job in job_manager.list_jobs()],
        "has_running_jobs": job_manager.has_running_jobs(),
    }


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, _: AuthToken) -> dict:
    job = job_manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan")
    return job.to_dict()


@app.get("/api/system/metrics")
def system_metrics(_: AuthToken) -> dict:
    return get_system_metrics()


frontend_dist = ROOT / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
