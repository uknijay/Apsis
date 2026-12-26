"""Private native services. No elevated privileges, TCP database or external gateway."""
import argparse
import datetime
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import plistlib
import shutil
import signal
import ssl
import subprocess
import sys
import time
import urllib.request

import psycopg
from psycopg.conninfo import make_conninfo

os.umask(0o077)
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HOME = (Path.home() / ".local/share/apsis").resolve()
HOME = Path(os.environ.get("APSIS_HOME", DEFAULT_HOME)).resolve()
if HOME.is_relative_to(ROOT) or HOME == Path.home() or HOME == Path("/"):
    raise SystemExit("Use a dedicated APSIS_HOME outside the source checkout.")
TEST_PORT = os.environ.get("APSIS_TEST_PORT")
if TEST_PORT is not None and (HOME == DEFAULT_HOME or not TEST_PORT.isdecimal()
                              or not 1024 <= int(TEST_PORT) <= 65535 or int(TEST_PORT) in (8443, 15904)):
    raise SystemExit("Tests require a separate APSIS_HOME and unused non-default port.")
PORT = int(TEST_PORT or 8443)
PRIVATE = HOME / "private"
SECRETS = PRIVATE / ".secrets"
PG = HOME / "pg"
PYTHON = HOME / "host-env/bin/python"
ORIGIN = f"https://localhost:{PORT}"
CERT = PRIVATE / "localhost.crt"
KEY = PRIVATE / "localhost.key"
DSN = make_conninfo(dbname="postgres", user="apsis", host=str(PG), port=55439)
MAC = sys.platform == "darwin"
DOMAIN = f"gui/{os.getuid()}"
RUNTIME = HOME / "run"
BROKER = "http://127.0.0.1:15904"
TOKEN = SECRETS / "colab/broker-token"


def pg(tool, *args, check=True):
    candidates = [Path(os.getenv("APSIS_PG_BIN", "/nonexistent"))]
    for prefix in ("/opt/homebrew/opt", "/usr/local/opt"):
        candidates.append(Path(prefix) / "postgresql@16/bin")
    candidates.append(Path("/usr/lib/postgresql/16/bin"))
    path = next((str(p / tool) for p in candidates if (p / tool).is_file()), shutil.which(tool))
    if not path:
        raise SystemExit(f"Install PostgreSQL 16 or set APSIS_PG_BIN. Missing {tool}.")
    return subprocess.run([path, *args], check=check, stdout=subprocess.DEVNULL).returncode


def database():
    if not (PG / "PG_VERSION").exists():
        pg("initdb", "-D", PG, "-U", "apsis", "-A", "trust", "--no-locale", "-E", "UTF8")
        with (PG / "postgresql.conf").open("a") as config:
            socket_dir = str(PG).replace("'", "''")
            config.write(f"\nlisten_addresses = ''\nunix_socket_directories = '{socket_dir}'\n"
                         "unix_socket_permissions = 0700\nport = 55439\n")
    if pg("pg_ctl", "-D", PG, "status", check=False):
        pg("pg_ctl", "-D", PG, "-l", HOME / "native-postgres.log", "-w", "start")
    with psycopg.connect(DSN, connect_timeout=4) as db:
        if db.execute("SHOW listen_addresses").fetchone()[0]:
            raise SystemExit("Refusing a network-accessible database.")


def certificate():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    if CERT.exists() or KEY.exists():
        if not CERT.is_file() or not KEY.is_file():
            raise SystemExit("Incomplete localhost certificate pair. Restore both files from backup.")
        return
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().issuer_name(name).subject_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"),
                            x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    KEY.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
    CERT.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def environment(service):
    env = {"PATH": os.environ["PATH"], "HOME": str(Path.home()), "LANG": "en_US.UTF-8",
           "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    if service == "companion":
        # Linux CLI credentials live in the user's desktop keyring.
        if not MAC:
            for key in ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME",
                        "XDG_DATA_HOME", "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY"):
                if key in os.environ:
                    env[key] = os.environ[key]
        env.update(APSIS_COLAB_STATE=str(SECRETS / "colab/sessions"),
                   APSIS_COLAB_CLI=str(PYTHON.with_name("colab")),
                   APSIS_COLAB_SSH_IDENTITY=str(SECRETS / "colab/identity"),
                   APSIS_COLAB_BROKER_TOKEN_FILE=str(TOKEN))
        if all((SECRETS / x).is_file() for x in ("colab/snapshot-key", "drive/client.json", "drive/token.json")):
            env.update(APSIS_COLAB_SNAPSHOT_KEY_FILE=str(SECRETS / "colab/snapshot-key"),
                       COLAB_DRIVE_CLIENT_SECRETS=str(SECRETS / "drive/client.json"),
                       COLAB_DRIVE_TOKEN=str(SECRETS / "drive/token.json"))
    else:
        env.update(DATABASE_URL=DSN, ORIGIN=ORIGIN, APSIS_SECRETS_DIR=str(SECRETS),
                   APSIS_COLAB_BROKER_URL=BROKER, APSIS_COLAB_BROKER_TOKEN_FILE=str(TOKEN))
        if TEST_PORT:
            env.pop("APSIS_COLAB_BROKER_URL")
            env.pop("APSIS_COLAB_BROKER_TOKEN_FILE")
            return env
        if service == "api":
            for suffix in ("CLIENT_ID", "OWNER_SUB"):
                path = SECRETS / ("google-oidc-" + suffix.lower().replace("_", "-"))
                if path.is_file():
                    env["GOOGLE_OIDC_" + suffix] = path.read_text().strip()
            env["GOOGLE_OIDC_CLIENT_SECRET_FILE"] = str(SECRETS / "google-oidc-client-secret")
            env["GOOGLE_OIDC_REDIRECT_URI"] = ORIGIN + "/api/v1/auth/google/callback"
    return env


COMMANDS = {
    "companion": ["providers.colab.host_broker"],
    "worker": ["services.controller.worker"],
    "api": ["uvicorn", "services.control.main:app", "--host", "127.0.0.1", "--port", str(PORT),
            "--ssl-keyfile", str(KEY), "--ssl-certfile", str(CERT), "--no-access-log",
            "--no-proxy-headers", "--ws-max-size", "1048576", "--ws-max-queue", "8",
            "--ws-per-message-deflate", "false"],
}


def label(service):
    suffix = "" if HOME == DEFAULT_HOME else "." + hashlib.sha256(os.fsencode(HOME)).hexdigest()[:20]
    return "local.apsis.native." + service + suffix


def running(service):
    if MAC:
        status = subprocess.run(["launchctl", "print", DOMAIN + "/" + label(service)],
                                capture_output=True, text=True)
        return status.returncode == 0 and "\n\tstate = running" in status.stdout
    pidfile = RUNTIME / (service + ".pid")
    if not pidfile.exists():
        return False
    pid = int(pidfile.read_text())
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\x00")
        return command[:3] == [os.fsencode(PYTHON), b"-m", COMMANDS[service][0].encode()]
    except (FileNotFoundError, PermissionError):
        return False


def launch(service):
    if running(service):
        return
    args = [str(PYTHON), "-m", *COMMANDS[service]]
    log = HOME / ("native-" + service + ".log")
    if MAC:
        config = RUNTIME / (service + ".plist")
        config.write_bytes(plistlib.dumps(dict(Label=label(service), ProgramArguments=args,
            EnvironmentVariables=environment(service), WorkingDirectory=str(ROOT),
            RunAtLoad=True, Umask=0o077, StandardErrorPath=str(log), StandardOutPath=str(log))))
        subprocess.run(["launchctl", "bootout", DOMAIN + "/" + label(service)], capture_output=True)
        subprocess.run(["launchctl", "bootstrap", DOMAIN, config], check=True)
    else:
        with log.open("ab") as stream:
            proc = subprocess.Popen(args, cwd=ROOT, env=environment(service), stdin=subprocess.DEVNULL,
                                    stdout=stream, stderr=stream, start_new_session=True)
        (RUNTIME / (service + ".pid")).write_text(str(proc.pid))


def stop():
    if PG.exists() and not pg("pg_ctl", "-D", PG, "status", check=False):
        with psycopg.connect(DSN) as db:
            if db.execute("SELECT to_regclass('workstation')").fetchone()[0] and db.execute(
                    "SELECT 1 FROM workstation WHERE operation IS NOT NULL OR state IN "
                    "('starting','ready','stopping','saving','unknown') LIMIT 1").fetchone():
                raise SystemExit("Save and stop running desktops in Apsis first.")
    for service in reversed(COMMANDS):
        if MAC:
            subprocess.run(["launchctl", "bootout", DOMAIN + "/" + label(service)], capture_output=True)
        elif running(service):
            os.kill(int((RUNTIME / (service + ".pid")).read_text()), signal.SIGTERM)
        for _ in range(100):
            if not running(service):
                break
            time.sleep(.1)
        else:
            raise SystemExit(f"Waiting for {service} to exit. Retry shortly.")
    if PG.exists() and not pg("pg_ctl", "-D", PG, "status", check=False):
        pg("pg_ctl", "-D", PG, "-m", "fast", "-w", "stop")


def wait_ready(service):
    if service == "api":
        url = ORIGIN + "/api/v1/auth/config"
        headers = {}
        context = ssl.create_default_context(cafile=str(CERT))
    else:
        url = BROKER + "/health"
        headers = {"Authorization": "Bearer " + TOKEN.read_text().strip()}
        context = None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=context))
    for _ in range(80):
        try:
            with opener.open(urllib.request.Request(url, headers=headers), timeout=2) as response:
                data = json.load(response)
                if running(service) and ("google_enabled" in data if service == "api" else data.get("ready")):
                    return
        except (OSError, ValueError):
            pass
        time.sleep(.25)
    raise SystemExit(f"{service} unavailable. Check {HOME}/native-{service}.log")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "stop", "status"], nargs="?", default="start")
    action = parser.parse_args().action
    if TEST_PORT and ((SECRETS / "colab").exists() or (SECRETS / "drive").exists()):
        raise SystemExit("Test mode requires a disposable home without cloud credentials.")
    RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (RUNTIME / "control.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action == "status":
            print("postgres:", "running" if PG.exists() and not pg("pg_ctl", "-D", PG, "status", check=False) else "stopped")
            for service in COMMANDS:
                print(service + ":", "running" if running(service) else "stopped")
            return
        if action == "stop":
            stop()
            return
        if not (SECRETS / "owner").is_file() or not (ROOT / "apps/web/dist/index.html").exists():
            raise SystemExit("Run ./setup first. Restore missing credentials from backup.")
        database()
        certificate()
        if not TEST_PORT and TOKEN.is_file() and (SECRETS / "colab/identity").is_file() and PYTHON.with_name("colab").exists():
            launch("companion")
            wait_ready("companion")
        launch("api")
        wait_ready("api")
        launch("worker")
        time.sleep(.5)
        if not running("worker"):
            raise SystemExit(f"Worker unavailable. Check {HOME}/native-worker.log")
        print(ORIGIN)


if __name__ == "__main__":
    main()
