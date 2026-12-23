"""Prepare secrets, restore isolated beta Postgres from Phase 9 dump, and verify read-only role."""

import argparse
import csv
from hashlib import sha256 as digest_bytes
import json
import os
from pathlib import Path
import re
import secrets
import subprocess

from apps.api.app.core.config import GroqSettings
from deploy.staging.inventory import AGGREGATES_SQL, CONTENT_SQL, VERSIONS_SQL
from scripts.documents import sha256

ROOT = Path("data/processed/phase11-beta")
SECRETS = ROOT / "secrets"
BACKUP = Path("data/processed/phase9/retrieval.dump")
RECEIPT = Path("data/processed/phase9/backup.json")
PROJECT = "ask-iiitdm-beta"
VOLUME = "ask-iiitdm-beta_beta_pgdata"
DB_CONTAINER = "ask-iiitdm-beta-db-1"
DB_NAME = "ask_iiitdm_beta"
DB_ADMIN = "beta_admin"
DB_READER = "beta_reader"
DB_IMAGE = "sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30"


def checked(command, **kwargs):
    completed = subprocess.run(command, check=False, stderr=subprocess.PIPE, **kwargs)
    if completed.returncode:
        raise RuntimeError(f"{command[0]} exited with status {completed.returncode} during beta operations.")
    return completed.stdout


def beta_psql(sql: str):
    return checked([
        "docker", "exec", "-i", DB_CONTAINER, "psql", "-XqAt", "-v", "ON_ERROR_STOP=1",
        "-U", DB_ADMIN, "-d", DB_NAME,
    ], input=sql.encode("utf-8"), stdout=subprocess.PIPE)


def assert_db():
    info, = json.loads(checked(["docker", "inspect", DB_CONTAINER], stdout=subprocess.PIPE))
    labels = info["Config"]["Labels"]
    mounts = [m for m in info["Mounts"] if m["Destination"] == "/var/lib/postgresql/data"]
    if (
        info["Name"] != f"/{DB_CONTAINER}"
        or labels.get("com.docker.compose.project") != PROJECT
        or labels.get("com.docker.compose.service") != "db"
        or not info["State"]["Running"]
        or len(mounts) != 1
        or mounts[0]["Type"] != "volume"
        or mounts[0]["Name"] != VOLUME
    ):
        raise RuntimeError("Beta DB container or volume identity differs from expected target.")
    port = info["HostConfig"]["PortBindings"] or {}
    if port or info["Image"] != DB_IMAGE or info["HostConfig"]["NetworkMode"] != f"{PROJECT}_private":
        raise RuntimeError("Beta DB must stay unexposed on the private internal network.")


def prepare():
    SECRETS.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "nt":
        identity = checked(["whoami", "/user", "/fo", "csv", "/nh"], stdout=subprocess.PIPE)
        _, sid = next(csv.reader(identity.decode().splitlines()))
        if not re.fullmatch(r"S-1-[0-9-]+", sid):
            raise RuntimeError("Cannot determine current Windows account SID.")
        checked(["icacls", str(SECRETS), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F"], stdout=subprocess.PIPE)
    for name in ("admin", "reader"):
        target = SECRETS / name
        if not target.exists():
            with target.open("x", encoding="ascii") as out:
                out.write(secrets.token_hex(32) + "\n")
            if os.name != "nt":
                target.chmod(0o444)
        if not re.fullmatch(r"[a-f0-9]{64}", target.read_text(encoding="ascii").strip()):
            raise RuntimeError(f"Beta secret {name} has unexpected format.")
    groq_target = SECRETS / "groq_api_key"
    if not groq_target.exists():
        cfg = GroqSettings()
        if cfg.groq_api_key is None or not cfg.groq_api_key.get_secret_value().strip():
            raise RuntimeError("GROQ_API_KEY is missing from .env.")
        key = cfg.groq_api_key.get_secret_value().strip()
        if key.startswith("REPLACE_"):
            raise RuntimeError("GROQ_API_KEY in .env is a placeholder.")
        with groq_target.open("x", encoding="utf-8") as out:
            out.write(key + "\n")
        if os.name != "nt":
            groq_target.chmod(0o444)
    print("Prepared isolated beta DB secrets and Groq secret file (values not printed).")


def verify():
    receipt = json.loads(RECEIPT.read_bytes())
    assert_db()
    versions = json.loads(beta_psql(f"SELECT row_to_json(v) FROM ({VERSIONS_SQL}) v;"))
    if versions["database"] != DB_NAME or versions["role"] != DB_ADMIN:
        raise RuntimeError("Beta DB identity mismatch.")
    if versions["postgres"] != receipt["versions"]["postgres"] or versions["pgvector"] != receipt["versions"]["pgvector"]:
        raise RuntimeError("Beta Postgres/pgvector version differs from source receipt.")
    reads = beta_psql(f"BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n{AGGREGATES_SQL};\n{CONTENT_SQL};\nCOMMIT;")
    aggregates, _, content = reads.partition(b"\n")
    content_hash = digest_bytes(content).hexdigest()
    if json.loads(aggregates) != receipt["aggregates"] or content_hash != receipt["vector_and_provenance_sha256"]:
        raise RuntimeError("Restored beta inventory or content hash mismatch.")
    print(json.dumps({
        "versions": versions,
        "aggregates": json.loads(aggregates),
        "vector_and_provenance_sha256": content_hash,
    }, indent=2))


def restore():
    receipt = json.loads(RECEIPT.read_bytes())
    assert_db()
    if sha256(BACKUP) != receipt["backup_sha256"]:
        raise RuntimeError("Phase 9 logical backup checksum mismatch.")
    vacant = beta_psql(
        f"SELECT to_regnamespace('retrieval') IS NULL AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{DB_READER}');"
    )
    if vacant.strip() != b"t":
        raise RuntimeError("Refusing to restore over an existing beta schema or serving role.")
    beta_psql("CREATE EXTENSION IF NOT EXISTS vector;")
    with BACKUP.open("rb") as inp:
        checked([
            "docker", "exec", "-i", DB_CONTAINER, "pg_restore", "--exit-on-error", "--single-transaction",
            "--no-owner", "--no-privileges", "-U", DB_ADMIN, "-d", DB_NAME,
        ], stdin=inp)
    verify()
    password = (SECRETS / "reader").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[a-f0-9]{64}", password):
        raise RuntimeError("Beta reader password has unexpected format.")
    beta_psql(f"""
        BEGIN;
        SET LOCAL log_min_error_statement = 'panic';
        SET LOCAL log_statement = 'none';
        CREATE ROLE {DB_READER} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION PASSWORD '{password}';
        REVOKE ALL ON DATABASE {DB_NAME} FROM PUBLIC;
        REVOKE CREATE ON SCHEMA public FROM PUBLIC;
        GRANT CONNECT ON DATABASE {DB_NAME} TO {DB_READER};
        GRANT USAGE ON SCHEMA retrieval TO {DB_READER};
        GRANT SELECT ON retrieval.active_snapshots, retrieval.snapshots, retrieval.snapshot_chunks,
            retrieval.chunks, retrieval.snapshot_documents, retrieval.embeddings TO {DB_READER};
        ALTER ROLE {DB_READER} SET default_transaction_read_only = on;
        COMMIT;
    """)
    print("Restored beta database, verified content receipt, and installed read-only beta_reader role.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "restore", "verify"))
    args = parser.parse_args()
    {"prepare": prepare, "restore": restore, "verify": verify}[args.action]()


if __name__ == "__main__":
    main()
