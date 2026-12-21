"""Verify the running loopback stack and its isolated failure paths."""

from concurrent.futures import ThreadPoolExecutor
import json
import re
import subprocess
from time import monotonic, perf_counter, sleep

import httpx

from .bench import REQUEST
from .manage import PROJECT, RECEIPT, SECRETS, STAGING, STAGING_ADMIN, STAGING_DATABASE, checked, stage_psql, target, verify

HTTP = "http://127.0.0.1:8088"
COMPOSE = ("docker", "compose", "--env-file", "deploy/staging/staging.env.example", "-f", "compose.staging.yml", "-p", PROJECT)
MARKER = "phase9_private_question_marker"


def wait_ready(client):
    end = monotonic() + 25
    while monotonic() < end:
        try:
            if client.get(HTTP + "/api/ready").status_code == 200:
                return
        except httpx.HTTPError:
            pass
        sleep(0.5)
    raise RuntimeError("Staging readiness did not recover.")


def api_boundary(client):
    base = HTTP + "/api"
    html = client.get(HTTP + "/")
    asset = re.search(r'src="(/assets/[^\"]+\.js)"', html.text).group(1)
    assert html.status_code == 200 and client.get(HTTP + asset).status_code == 200
    assert client.get(base + "/health").json() == {"status": "ok"}
    assert client.get(base + "/ready").json() == {"status": "ready"}
    unknown = client.get(base + "/missing")
    assert unknown.status_code == 404 and unknown.json()

    def post(route, **kwargs):
        sleep(0.24)
        return client.post(base + route, **kwargs)

    retrieval = post("/retrieve", json={**REQUEST, "strategy": "fixed"})
    assert retrieval.status_code == 200
    hits = retrieval.json()["results"]
    assert len(hits) == 3 and all(item["document"]["academic_term"] == "Jul-Nov 2025" for item in hits)
    answer = post("/answer", json=REQUEST)
    result = answer.json()
    assert answer.status_code == 200 and result["status"] == "answered"
    assert answer.headers["x-ask-generation"] == result["provider"] == "deterministic-staging"
    assert answer.headers["x-request-id"] and result["usage"] is None
    citation, = result["citations"]
    assert citation["chunk_id"] == hits[0]["chunk_id"] and citation["evidence_id"] == "S1"
    assert citation["pages"] == hits[0]["pages"] and "[S1]" in result["answer"]
    abstain = post("/answer", json={"query": "Is there a policy for this synthetic programme?",
                                     "filters": {"programme": "Phase 9 missing programme fixture"}})
    assert abstain.status_code == 200 and abstain.json()["status"] == "insufficient_evidence"
    conflict = post("/answer", json={"query": "For B.Tech, what is the makeup rule after a missed NSS session in the historical ordinance?",
                                       "filters": {"programme": "B.Tech"}})
    assert conflict.status_code == 200 and conflict.json()["status"] == "conflicting_evidence"
    assert conflict.json()["generation_attempts"] == 0
    invalid = post("/answer", json={"query": MARKER, "unknown": True})
    assert invalid.status_code == 422
    malformed = post("/answer", headers={"content-type": "application/json"}, content=b"{")
    assert malformed.status_code == 422
    invalid_length = post("/answer", json={"query": "x" * 8193})
    assert invalid_length.status_code == 422
    oversized = post("/answer", json={"query": "x" * 25000})
    assert oversized.status_code == 413 and oversized.json()
    print("Nginx assets, JSON API routing, probes, three scoped hits, citation, abstention, conflict, 422 and 413 passed.")


def isolation():
    web, api, db = json.loads(checked([
        "docker", "inspect", f"{PROJECT}-web-1", f"{PROJECT}-api-1", STAGING,
    ], stdout=subprocess.PIPE))
    private, = json.loads(checked(["docker", "network", "inspect", PROJECT + "_private"], stdout=subprocess.PIPE))
    assert private["Internal"]
    assert set(api["NetworkSettings"]["Networks"]) == set(db["NetworkSettings"]["Networks"]) == {PROJECT + "_private"}
    assert not api["HostConfig"]["PortBindings"] and not db["HostConfig"]["PortBindings"]
    assert web["HostConfig"]["PortBindings"] == {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8088"}]}
    for item in (web, api, db):
        assert item["HostConfig"]["Memory"] and item["HostConfig"]["NanoCpus"]
        assert not any(variable.split("=", 1)[0] in {"GROQ_API_KEY", "DATABASE_URL", "POSTGRES_PASSWORD"}
                       for variable in item["Config"]["Env"])
    assert api["Config"]["User"] == "10001:10001" and web["Config"]["User"] == "nginx"
    assert all(not mount["RW"] for mount in api["Mounts"])
    assert {m["Destination"] for m in api["Mounts"]} == {"/run/secrets/staging_reader_password", "/srv/ask/data/processed/model-cache"}
    assert not any(m["Destination"].startswith("/run/secrets/") for m in web["Mounts"])

    checks = """
import os
from pathlib import Path
from psycopg.errors import InsufficientPrivilege
from deploy.staging.app import connect_stage
assert os.getuid() == 10001
assert not Path('/srv/ask/.env').exists()
assert not Path('/run/secrets/staging_admin_password').exists()
assert all(row.split()[1] != '00000000' for row in Path('/proc/net/route').read_text().splitlines()[1:])
with connect_stage() as conn:
    assert conn.execute('SELECT count(*) AS n FROM retrieval.chunks').fetchone()['n'] == 2322
    assert conn.execute('SHOW default_transaction_read_only').fetchone()['default_transaction_read_only'] == 'on'
    conn.execute('SET default_transaction_read_only = off')
    for statement in ('UPDATE retrieval.chunks SET token_count = 1 WHERE false',
                      'CREATE TABLE retrieval.phase9_grant_check(n int)',
                      'CREATE TABLE public.phase9_grant_check(n int)',
                      'CREATE TEMP TABLE phase9_grant_check(n int)'):
        conn.execute('BEGIN')
        try:
            conn.execute(statement)
        except InsufficientPrivilege:
            pass
        else:
            raise RuntimeError('Unexpected permission')
        finally:
            conn.execute('ROLLBACK')
"""
    checked(["docker", "exec", "-i", f"{PROJECT}-api-1", "python", "-"], input=checks.encode())
    print("Loopback, unpublished API and DB, internal network, non-root API, secret separation and four privilege denials passed.")


def concurrent_timeout(client):
    lock = subprocess.Popen([
        "docker", "exec", "-e", "PGAPPNAME=phase9-lock-probe", STAGING,
        "psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-U", STAGING_ADMIN, "-d", STAGING_DATABASE,
        "-c", "BEGIN; LOCK TABLE retrieval.chunks IN ACCESS EXCLUSIVE MODE; SELECT pg_sleep(10); ROLLBACK;",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        for _ in range(15):
            locked = stage_psql("SELECT EXISTS (SELECT FROM pg_locks WHERE relation = 'retrieval.chunks'::regclass AND mode='AccessExclusiveLock' AND granted);")
            if locked.strip() == b"t":
                break
            sleep(0.2)
        else:
            raise RuntimeError("Staging-only diagnostic lock was not acquired.")

        def ask(_):
            start = perf_counter()
            response = client.post(HTTP + "/api/answer", json=REQUEST)
            return response.status_code, response.json()["detail"], round(perf_counter() - start, 2)

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(ask, range(6)))
        assert all(row[0] == 503 for row in results)
        refused = [row for row in results if row[1] == "Staging API is busy."]
        timed = [row for row in results if row[1] == "Retrieval dependencies are unavailable."]
        assert len(refused) == 3 and len(timed) == 3 and min(row[2] for row in timed) >= 4.5
        print("Six requests under staging-only lock:", results)
    finally:
        if lock.wait(timeout=15) != 0:
            raise RuntimeError("Staging-only timeout probe failed.")


def database_recovery(client):
    target(json.loads(RECEIPT.read_bytes()))
    checked([*COMPOSE, "stop", "db"])
    try:
        assert client.get(HTTP + "/api/health").status_code == 200
        assert client.get(HTTP + "/api/ready").status_code == 503
        result = client.post(HTTP + "/api/answer", json=REQUEST)
        assert result.status_code == 503 and result.json()["detail"] == "Retrieval dependencies are unavailable."
    finally:
        checked([*COMPOSE, "start", "db"])
        wait_ready(client)
    assert client.post(HTTP + "/api/answer", json=REQUEST).json()["status"] == "answered"
    verify()


def logs():
    evidence = {}
    secret_bytes = [path.read_bytes().strip() for path in (SECRETS / "admin", SECRETS / "reader")]
    for service in ("web", "api", "db"):
        container = f"{PROJECT}-{service}-1"
        result = subprocess.run(["docker", "logs", container], capture_output=True, check=True)
        raw = result.stdout + result.stderr
        assert MARKER.encode() not in raw and REQUEST["query"].encode() not in raw
        assert all(secret not in raw for secret in secret_bytes)
        assert b"Staging fixture: the service admitted" not in raw
        records = [json.loads(line) for line in raw.splitlines() if line.startswith(b'{"event":')]
        evidence[service] = records
    api_by_id = {row["request_id"]: row for row in evidence["api"]}
    assert any(row["request_id"] in api_by_id and row["http_status"] == 200 for row in evidence["web"])
    assert any(row.get("answer_status") == "answered" and row.get("provider_usage") is None for row in evidence["api"])
    assert any(row.get("error") == "concurrency_limit" for row in evidence["api"])
    print("Edge/API request IDs correlate. Logs contain numeric telemetry and no inspected request or secret content.")


def main():
    target(json.loads(RECEIPT.read_bytes()))
    with httpx.Client(timeout=25, trust_env=False) as client:
        wait_ready(client)
        isolation()
        api_boundary(client)
        sleep(2)
        concurrent_timeout(client)
        database_recovery(client)
        logs()


if __name__ == "__main__":
    main()
