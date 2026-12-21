"""Prepare, back up, restore and verify the separate staging database."""

import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess

from psycopg.conninfo import conninfo_to_dict

from apps.api.app.core.config import Settings
from apps.api.app.retrieval.database import retrieval_connection
from apps.api.app.retrieval.embeddings import MODEL_ARTIFACTS, resolve_checkpoint
from scripts.documents import sha256
from .inventory import AGGREGATES_SQL, CONTENT_SQL, VERSIONS_SQL, source_inventory

ROOT = Path("data/processed/phase9")
SECRETS = ROOT / "secrets"
BACKUP = ROOT / "retrieval.dump"
RECEIPT = ROOT / "backup.json"
PROJECT = "ask-iiitdm-staging"
VOLUME = "ask-iiitdm-staging_staging_pgdata"
SOURCE = "ask-iiitdm-db-1"
STAGING = "ask-iiitdm-staging-db-1"
STAGING_DATABASE = "ask_iiitdm_staging"
STAGING_ADMIN = "staging_admin"
DB_IMAGE = "sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30"


def checked(command, **kwargs):
    completed = subprocess.run(command, check=False, stderr=subprocess.PIPE, **kwargs)
    if completed.returncode:
        # Child diagnostics can include connection parameters or SQL literals.
        raise RuntimeError(f"{command[0]} exited with status {completed.returncode} during staging operations.")
    return completed.stdout


def stage_psql(sql):
    return checked([
        "docker", "exec", "-i", STAGING, "psql", "-XqAt", "-v", "ON_ERROR_STOP=1",
        "-U", STAGING_ADMIN, "-d", STAGING_DATABASE,
    ], input=sql.encode("utf-8"), stdout=subprocess.PIPE)


def assert_container(name, project, volume, *, staging=False):
    info, = json.loads(checked(["docker", "inspect", name], stdout=subprocess.PIPE))
    labels = info["Config"]["Labels"]
    mounts = [m for m in info["Mounts"] if m["Destination"] == "/var/lib/postgresql/data"]
    if (info["Name"] != f"/{name}" or labels.get("com.docker.compose.project") != project or
            labels.get("com.docker.compose.service") != "db" or not info["State"]["Running"] or
            len(mounts) != 1 or mounts[0]["Type"] != "volume" or mounts[0]["Name"] != volume):
        raise RuntimeError("Database container or volume identity differs from the expected target.")
    port = info["HostConfig"]["PortBindings"] or {}
    if staging and (port or info["Image"] != DB_IMAGE or info["HostConfig"]["NetworkMode"] != f"{PROJECT}_private"):
        raise RuntimeError("Staging database image or network failed its isolation checks.")
    if not staging and port.get("5432/tcp") != [{"HostIp": "127.0.0.1", "HostPort": "5432"}]:
        raise RuntimeError("Source database port differs from the verified loopback endpoint.")
    return info["Id"]


def prepare():
    checkpoint = resolve_checkpoint()
    SECRETS.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "nt":
        identity = checked(["whoami", "/user", "/fo", "csv", "/nh"], stdout=subprocess.PIPE)
        _, sid = next(csv.reader(identity.decode().splitlines()))
        if not re.fullmatch(r"S-1-[0-9-]+", sid):
            raise RuntimeError("Cannot determine the current Windows account for secret ACLs.")
        checked(["icacls", str(SECRETS), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F"], stdout=subprocess.PIPE)
    for name in ("admin", "reader"):
        target = SECRETS / name
        if not target.exists():
            with target.open("x", encoding="ascii") as output:
                output.write(secrets.token_hex(32) + "\n")
            if os.name != "nt":
                # The private parent directory guards the local path. Compose bind-mounts the file.
                target.chmod(0o444)
        if not re.fullmatch(r"[a-f0-9]{64}", target.read_text(encoding="ascii").strip()):
            raise RuntimeError("A staging secret has unexpected content.")
    mount = ROOT / "model-cache" / checkpoint.parent.parent.name / "snapshots" / checkpoint.name
    for path, expected in MODEL_ARTIFACTS.items():
        target = mount / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            with (checkpoint / path).open("rb") as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
        if sha256(target) != expected:
            raise RuntimeError(f"Staged BGE artifact failed its pin: {path}")
    print(f"Staged {len(MODEL_ARTIFACTS)} verified BGE artifacts and separate staging secrets.")


def backup():
    dsn = conninfo_to_dict(Settings().database_url.get_secret_value())
    if dsn.get("host") != "127.0.0.1" or dsn.get("port", "5432") != "5432":
        raise RuntimeError("Source DATABASE_URL must name the original loopback binding.")
    source_id = assert_container(SOURCE, "ask-iiitdm", "ask-iiitdm_postgres_data")
    if BACKUP.exists() or RECEIPT.exists():
        raise RuntimeError("Backup or receipt already exists. Preserve the existing artifact before taking a new backup.")
    with retrieval_connection() as connection:
        before = source_inventory(connection)
        identity = checked(["docker", "exec", SOURCE, "sh", "-ec",
            'exec psql -XqAt -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT system_identifier::text FROM pg_control_system()"'],
            stdout=subprocess.PIPE).decode().strip()
        if identity != before["versions"]["system_id"] or dsn.get("dbname") != before["versions"]["database"]:
            raise RuntimeError("Original container and source connection identity disagree.")
        ROOT.mkdir(parents=True, exist_ok=True)
        with BACKUP.open("xb") as output:
            checked(["docker", "exec", "-e", "PGOPTIONS=-c default_transaction_read_only=on", SOURCE, "sh", "-ec",
                'exec pg_dump --format=custom --schema=retrieval --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
                stdout=output)
        if source_inventory(connection) != before:
            raise RuntimeError("Source inventory changed during the backup window.")
    receipt = {**before, "created_utc": datetime.now(timezone.utc).isoformat(), "source_container": source_id,
               "source_volume": "ask-iiitdm_postgres_data", "backup_sha256": sha256(BACKUP),
               "backup_bytes": BACKUP.stat().st_size, "format": "pg_dump custom, retrieval schema only"}
    with RECEIPT.open("x", encoding="utf-8") as output:
        json.dump(receipt, output, indent=2)
    print(json.dumps(receipt, indent=2))


def target(receipt):
    assert_container(STAGING, PROJECT, VOLUME, staging=True)
    versions = json.loads(stage_psql(f"SELECT row_to_json(v) FROM ({VERSIONS_SQL}) v;"))
    if (versions["database"] != STAGING_DATABASE or versions["role"] != STAGING_ADMIN or
            versions["system_id"] == receipt["versions"]["system_id"] or
            versions["postgres"] != receipt["versions"]["postgres"]):
        raise RuntimeError("Restore target is not an isolated compatible staging database.")
    return versions


def verify():
    receipt = json.loads(RECEIPT.read_bytes())
    versions = target(receipt)
    if versions["pgvector"] != receipt["versions"]["pgvector"]:
        raise RuntimeError("Staging pgvector version differs from the source.")
    # Capture bytes directly from psql inside the Linux container.
    reads = stage_psql(f"BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n{AGGREGATES_SQL};\n{CONTENT_SQL};\nCOMMIT;")
    aggregates, _, content = reads.partition(b"\n")
    from hashlib import sha256 as digest
    content_hash = digest(content).hexdigest()
    if json.loads(aggregates) != receipt["aggregates"] or content_hash != receipt["vector_and_provenance_sha256"]:
        raise RuntimeError("Restored inventory or full vector/provenance content does not match the source receipt.")
    print(json.dumps({"versions": versions, "aggregates": json.loads(aggregates),
                      "vector_and_provenance_sha256": content_hash}, indent=2))


def restore():
    receipt = json.loads(RECEIPT.read_bytes())
    target(receipt)
    if sha256(BACKUP) != receipt["backup_sha256"]:
        raise RuntimeError("Logical backup checksum mismatch.")
    vacant = stage_psql("SELECT to_regnamespace('retrieval') IS NULL AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'staging_reader');")
    if vacant.strip() != b"t":
        raise RuntimeError("Refusing to restore over an existing staging schema or serving role.")
    stage_psql("CREATE EXTENSION IF NOT EXISTS vector;")
    with BACKUP.open("rb") as input_file:
        checked(["docker", "exec", "-i", STAGING, "pg_restore", "--exit-on-error", "--single-transaction",
                 "--no-owner", "--no-privileges", "-U", STAGING_ADMIN, "-d", STAGING_DATABASE], stdin=input_file)
    verify()
    password = (SECRETS / "reader").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[a-f0-9]{64}", password):
        raise RuntimeError("Staging reader password has unexpected content.")
    stage_psql(f"""
        BEGIN;
        SET LOCAL log_min_error_statement = 'panic';
        SET LOCAL log_statement = 'none';
        CREATE ROLE staging_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION PASSWORD '{password}';
        REVOKE ALL ON DATABASE ask_iiitdm_staging FROM PUBLIC;
        REVOKE CREATE ON SCHEMA public FROM PUBLIC;
        GRANT CONNECT ON DATABASE ask_iiitdm_staging TO staging_reader;
        GRANT USAGE ON SCHEMA retrieval TO staging_reader;
        GRANT SELECT ON retrieval.active_snapshots, retrieval.snapshots, retrieval.snapshot_chunks,
            retrieval.chunks, retrieval.snapshot_documents, retrieval.embeddings TO staging_reader;
        ALTER ROLE staging_reader SET default_transaction_read_only = on;
        COMMIT;
    """)
    print("Restored and verified the isolated staging copy. Serving role grants are installed.")


def integration():
    """Run the seven existing opt-ins with a separate, short-lived test container."""
    target(json.loads(RECEIPT.read_bytes()))
    code = """
import os
from pathlib import Path
import pytest
password = Path('/run/secrets/test_admin').read_text(encoding='ascii').strip()
os.environ['DATABASE_URL'] = f'postgresql://staging_admin:{password}@db:5432/ask_iiitdm_staging'
raise SystemExit(pytest.main(['-q', '-rs', '-o', 'cache_dir=/tmp/pytest_cache', '-k', 'test_live_ or test_cached_real_model',
    'apps/api/tests/test_retrieval_live.py', 'apps/api/tests/test_bm25.py', 'apps/api/tests/test_exact_identifiers.py']))
"""
    mounts = {
        Path("apps/api/tests"): "/srv/ask/apps/api/tests",
        Path("scripts"): "/srv/ask/scripts",
        Path("data/manifest.json"): "/srv/ask/data/manifest.json",
        Path("data/coverage_limitations.json"): "/srv/ask/data/coverage_limitations.json",
        ROOT / "model-cache": "/srv/ask/data/processed/model-cache",
        SECRETS / "admin": "/run/secrets/test_admin",
    }
    command = ["docker", "run", "--rm", "--network", f"{PROJECT}_private", "--read-only",
               "--tmpfs", "/tmp:size=128m,mode=1777", "--cpus", "2.5", "--memory", "3g",
               "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--env", "ASK_IIITDM_LIVE_DB=1",
               "--env", "ASK_IIITDM_LIVE_MODEL=1", "--env", "ASK_IIITDM_LIVE_GROQ=0"]
    for source, destination in mounts.items():
        command.extend(["--mount", f"type=bind,src={source.resolve()},dst={destination},readonly"])
    command.extend(["--entrypoint", "python", "ask-iiitdm-staging-api:phase9-r1", "-c", code])
    checked(command)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "backup", "restore", "verify", "integration"))
    args = parser.parse_args()
    actions = {"prepare": prepare, "backup": backup, "restore": restore, "verify": verify, "integration": integration}
    actions[args.action]()


if __name__ == "__main__":
    main()
