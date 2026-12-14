"""Serverless hosting (ADR-0034): one request carries a whole check, and the API says what it accepts.

On a scale-to-zero host (the Vercel container demo) an instance is only guaranteed to run while a
request is in flight, and the next request may land on a different instance. So:

* ``POST /api/v1/check?wait=true`` holds the request open and returns the finished check (200) in the
  same shape as ``GET /api/v1/check/{id}``; if the check outlives ``PRISM_MAX_WAIT_SECONDS`` it falls
  back to the ordinary 202 + poll contract. Without ``wait`` nothing changes.
* ``/health`` publishes the upload limits the frontend must enforce *before* uploading (a host may cap
  the body below what the app would accept) and where the API docs live, if anywhere.
"""
import time

from conftest import make_client

from app.schemas import JobStatusResponse


def _files(paper: bytes, ref: bytes):
    return [("file", ("paper.txt", paper, "text/plain")), ("references", ("ref.txt", ref, "text/plain"))]


def _unique(text: bytes) -> bytes:
    # The runner caches results by content hash; a nonce keeps a test's patched matcher in play.
    return f"Nonce-{time.time_ns()}. ".encode() + text


# ── ?wait=true ────────────────────────────────────────────────────────────────

def test_wait_returns_the_finished_check_in_one_request(client, sample_paper, sample_ref):
    r = client.post("/api/v1/check?wait=true", files=_files(sample_paper, sample_ref),
                    data={"use_academic": "false"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "done", body
    assert body["result"]["overall"]["verbatim_pct"] > 0
    JobStatusResponse.model_validate(body)
    # Same job, same bytes as the polling contract — a client may use either.
    polled = client.get(f"/api/v1/check/{body['job_id']}")
    assert polled.status_code == 200
    assert polled.json() == body


def test_wait_returns_a_job_error_inline_and_user_safe(client, sample_ref):
    files = [("file", ("scan.pdf", b"%PDF-1.4 not really a pdf", "application/pdf")),
             ("references", ("ref.txt", sample_ref, "text/plain"))]
    r = client.post("/api/v1/check?wait=true", files=files, data={"use_academic": "false"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "error"
    assert "no readable text" in body["error"].lower()
    assert body["result"] is None


def test_wait_falls_back_to_202_when_the_check_outlives_the_budget(sample_paper, sample_ref):
    with make_client(max_wait_seconds=0.05) as c:
        runner = c.app.state.runner
        real_check = runner.matcher.check

        def slow_check(*a, **k):
            time.sleep(0.6)
            return real_check(*a, **k)

        runner.matcher.check = slow_check
        r = c.post("/api/v1/check?wait=true", files=_files(_unique(sample_paper), sample_ref),
                   data={"use_academic": "false"})
        assert r.status_code == 202, r.text
        job_id = r.json()["job_id"]
        # The job was not abandoned when the wait gave up: it still finishes and can be polled.
        deadline = time.time() + 60
        while time.time() < deadline:
            d = c.get(f"/api/v1/check/{job_id}").json()
            if d["status"] in ("done", "error"):
                break
            time.sleep(0.1)
        assert d["status"] == "done", d


def test_wait_is_ignored_when_the_budget_is_zero(sample_paper, sample_ref):
    with make_client(max_wait_seconds=0) as c:
        r = c.post("/api/v1/check?wait=true", files=_files(sample_paper, sample_ref),
                   data={"use_academic": "false"})
        assert r.status_code == 202


def test_without_wait_the_contract_is_unchanged(client, sample_paper, sample_ref):
    r = client.post("/api/v1/check", files=_files(sample_paper, sample_ref), data={"use_academic": "false"})
    assert r.status_code == 202
    assert r.json()["status_url"].startswith("/api/v1/check/")


def test_wait_still_refuses_when_the_queue_is_full(sample_paper, sample_ref):
    with make_client(max_pending_jobs=0) as c:
        r = c.post("/api/v1/check?wait=true", files=_files(sample_paper, sample_ref),
                   data={"use_academic": "false"})
        assert r.status_code == 503
        assert r.headers.get("Retry-After")


def test_openapi_documents_the_synchronous_answer(client):
    op = client.get("/openapi.json").json()["paths"]["/api/v1/check"]["post"]
    assert any(p["name"] == "wait" for p in op.get("parameters", []))
    assert "200" in op["responses"] and "202" in op["responses"]


# ── /health publishes limits and the docs location ────────────────────────────

def test_health_publishes_the_upload_limits(sample_paper):
    with make_client(max_file_bytes=4 * 1024 * 1024, max_request_bytes=4 * 1024 * 1024,
                     max_reference_files=7, max_wait_seconds=120) as c:
        lim = c.get("/health").json()["limits"]
    assert lim == {"max_file_bytes": 4 * 1024 * 1024, "max_request_bytes": 4 * 1024 * 1024,
                   "max_reference_files": 7, "max_wait_seconds": 120.0}


def test_docs_are_on_outside_prod_and_advertised(client):
    assert client.get("/health").json()["docs_url"] == "/docs"
    assert client.get("/docs").status_code == 200


def test_docs_are_off_in_prod_by_default_and_health_says_so():
    with make_client(env="prod") as c:
        assert c.get("/health").json()["docs_url"] is None
        assert c.get("/docs").status_code == 404


def test_docs_can_be_opted_into_in_prod():
    with make_client(env="prod", docs_enabled=True) as c:
        assert c.get("/health").json()["docs_url"] == "/docs"
        assert c.get("/docs").status_code == 200
        assert c.get("/openapi.json").status_code == 200
