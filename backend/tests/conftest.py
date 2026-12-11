import atexit
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["ENV"] = "development"
os.environ["ADMIN_EMAIL"] = "t@example.com"
os.environ["ADMIN_PASSWORD"] = "TestPassw0rd!"
os.environ["ANTHROPIC_API_KEY"] = ""


def _start_temp_server() -> None:
    """No MYSQL_HOST given: boot a throwaway MariaDB/MySQL on a free port (needs mariadbd or mysqld on PATH)."""
    exe = shutil.which("mariadbd") or shutil.which("mysqld")
    if not exe:
        raise RuntimeError("Set MYSQL_HOST/MYSQL_USER/MYSQL_PASSWORD to a MySQL 8 server, or install mariadb-server for tests")
    data = Path(_tmp) / "mysql"
    if "mariadbd" in exe:
        subprocess.run(["mariadb-install-db", "--user=root", f"--datadir={data}", "--auth-root-authentication-method=normal"],
                       check=True, capture_output=True)
    else:
        subprocess.run([exe, "--initialize-insecure", "--user=root", f"--datadir={data}"], check=True, capture_output=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen([exe, "--user=root", f"--datadir={data}", f"--port={port}", "--bind-address=127.0.0.1",
                             f"--socket={_tmp}/my.sock", f"--pid-file={_tmp}/my.pid", "--skip-grant-tables" if "mariadbd" in exe else "--skip-networking=0",
                             "--character-set-server=utf8mb4", "--collation-server=utf8mb4_unicode_ci"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    atexit.register(proc.terminate)
    import pymysql
    for _ in range(60):
        try:
            c = pymysql.connect(host="127.0.0.1", port=port, user="root")
            c.cursor().execute("CREATE DATABASE IF NOT EXISTS instaveda_test CHARACTER SET utf8mb4")
            c.close()
            break
        except Exception:
            time.sleep(0.5)
    else:
        raise RuntimeError("temporary MySQL server did not start")
    os.environ.update(MYSQL_HOST="127.0.0.1", MYSQL_PORT=str(port), MYSQL_USER="root", MYSQL_PASSWORD="", MYSQL_DATABASE="instaveda_test")


if not os.environ.get("MYSQL_HOST"):
    _start_temp_server()

import pytest
from fastapi.testclient import TestClient

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def auth(client):
    r = client.post("/api/auth/login", json={"email": "t@example.com", "password": "TestPassw0rd!"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}
