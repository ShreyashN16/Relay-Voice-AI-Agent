"""Desktop entry point. Own the listening socket before opening any browser."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
COMPOSE = ["docker", "compose", "-f", "compose.yaml", "-f", "desktop.yaml"]


def reserve_port():
    for port in (*range(8046, 8066), 0):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((HOST, port))
            return sock
        except OSError:
            sock.close()
            if not port:
                raise


def compose_port(service, internal):
    result = subprocess.check_output(
        [*COMPOSE, "port", service, str(internal)], text=True, timeout=20
    ).strip()
    host, port = result.rsplit(":", 1)
    if host != HOST or not 0 < int(port) <= 65535:
        raise RuntimeError("Unexpected Docker port mapping for " + service)
    return int(port)


def databases():
    print("Checking Docker Desktop and Compose...", flush=True)
    try:
        subprocess.run(["docker","info","--format","{{.ServerVersion}}"],check=True,timeout=25)
        subprocess.run([*COMPOSE,"version"],check=True,timeout=15)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Start Docker Desktop in Linux container mode, wait for the engine, then retry. Docker Compose v2 is required.") from exc
    try:
        subprocess.run([*COMPOSE,"up","-d","postgres","mongo"],check=True)
        pg = compose_port("postgres",5432)
        mg = compose_port("mongo",27017)
    except subprocess.SubprocessError as exc:
        raise RuntimeError("Compose failed. Check the Docker output above and the image downloads.") from exc
    os.environ.update(
        DATABASE_URL=f"postgresql+psycopg://pilot:mock_only@{HOST}:{pg}/pilot",
        MONGO_URL=f"mongodb://{HOST}:{mg}/?directConnection=true",
    )
    print(f"Database ports on localhost: PostgreSQL {pg}, MongoDB {mg}", flush=True)


def check_storage():
    import storedb as st
    if st.db.dialect.name == "sqlite" and st.mongo is None:
        return "SQLite"
    for attempt in range(30):
        try:
            stage = "SQL"
            with st.db.connect() as conn:
                st.q(conn,"SELECT 1").scalar_one()
            if st.mongo is not None:
                stage = "MongoDB"
                st.mongo.database.command("ping")
            return st.db.dialect.name + (" + MongoDB" if st.mongo is not None else "")
        except Exception as exc:
            if attempt == 29:
                raise RuntimeError(f"{stage} readiness failed ({type(exc).__name__}). Check the database logs and credentials.") from exc
            if attempt % 5 == 0:
                print("Waiting for", stage, flush=True)
            time.sleep(1)


def show(url):
    print("Relay ready. Open " + url, flush=True)
    if os.getenv("RELAY_NO_BROWSER") != "1":
        webbrowser.open(url)


def existing(path):
    try:
        record=json.loads(path.read_text())
        port=int(record["port"])
        url=f"http://{HOST}:{port}/"
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url+"api/desktop-id", timeout=1) as r:
            if r.read(100).decode()==record["instance"]:
                return url
    except (OSError,ValueError,KeyError,TypeError):
        pass


def main():
    from contextlib import nullcontext
    from native_db import native_databases
    os.chdir(ROOT)
    os.environ["RELAY_DESKTOP"]="1"
    native="--databases" in sys.argv
    docker="--docker" in sys.argv
    path=Path("data")/("desktop-native.json" if native else "desktop-db.json" if docker else "desktop.json")
    previous=existing(path)
    if previous:
        print("Reopening the running Relay session.")
        show(previous)
        return
    if docker:
        databases()
    with native_databases(ROOT) if native else nullcontext():
        mode=check_storage()
        print("Storage verified:",mode,flush=True)
        serve(path)


def serve(path):
    import uvicorn
    with reserve_port() as listener:
        port=listener.getsockname()[1]
        os.environ["RELAY_PORT"]=str(port)
        if port!=8046:
            print(f"Port 8046 is busy. Using {port} without stopping the other process.",flush=True)
        instance=secrets.token_hex(16)
        os.environ["RELAY_INSTANCE"]=instance
        from main import app

        server=uvicorn.Server(uvicorn.Config(app,host=HOST,port=port,workers=1))

        def ready():
            while not server.started:
                if server.should_exit:
                    return
                time.sleep(.05)
            path.write_text(json.dumps(dict(port=port,instance=instance)))
            show(f"http://{HOST}:{port}/")
            try:
                import local_voice
                with local_voice.lock:
                    local_voice.model(False)
            except Exception as exc:
                print("Offline recognition unavailable:",type(exc).__name__)

        threading.Thread(target=ready,daemon=True).start()
        server.run(sockets=[listener])


if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print("Relay startup failed:",str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__,flush=True)
        sys.exit(1)
