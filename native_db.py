"""Native, loopback-only database services for the fictional Relay campaign."""
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import time
import urllib.request
import zipfile
from urllib.parse import quote

HOST = "127.0.0.1"
PG_URL = "https://get.enterprisedb.com/postgresql/postgresql-16.16-1-windows-x64-binaries.zip"
MONGO_URL = "https://fastdl.mongodb.org/windows/mongodb-windows-x86_64-7.0.50.zip"
WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""


def free_port():
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def available_bin(name, directory):
    if directory:
        path = Path(directory) / (name + EXE)
        if path.is_file():
            return path.parent
    found = shutil.which(name)
    return Path(found).parent if found else None


def locate(name, env, install_root, url, home):
    custom = os.getenv(env)
    if custom:
        path = Path(custom) / (name + EXE)
        if not path.is_file():
            raise RuntimeError(f"{env} does not contain {name}{EXE}")
        return path.parent
    local = home / install_root
    candidates = sorted(local.rglob(name + EXE)) if local.exists() else []
    if candidates:
        return candidates[0].parent
    found = available_bin(name, None)
    if found:
        return found
    if WINDOWS:
        for root in {os.getenv("ProgramFiles", r"C:\Program Files"), os.getenv("ProgramW6432", r"C:\Program Files")}:
            pattern = "PostgreSQL/*/bin/" if name == "postgres" else "MongoDB/Server/*/bin/"
            found = sorted(Path(root).glob(pattern + name + EXE), reverse=True)
            if found:
                return found[0].parent
    else:
        raise RuntimeError(f"Install {name} or set {env} to its bin directory.")
    print(f"First-time download of {name}. This can take several minutes.", flush=True)
    local.parent.mkdir(parents=True, exist_ok=True)
    archive = local.with_suffix(".zip.part")
    staging = local.with_name(local.name + ".partial")
    # Only extract official fixed-URL ZIPs and reject paths outside staging.
    try:
        with urllib.request.urlopen(url, timeout=60) as response, archive.open("wb") as out:
            total = int(response.headers.get("Content-Length") or 0)
            transferred = last = 0
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
                transferred += len(chunk)
                if transferred - last >= 32 * 1024 * 1024:
                    print(f"  {transferred//1048576} MB" + (f" / {total//1048576} MB" if total else ""),flush=True)
                    last = transferred
            if total and transferred != total:
                raise RuntimeError("Incomplete database download. Run the launcher again.")
        shutil.rmtree(staging,ignore_errors=True)
        staging.mkdir()
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                target = (staging/item.filename).resolve()
                if not target.is_relative_to(staging.resolve()):
                    raise RuntimeError("Unsafe archive path")
            z.extractall(staging)
        if not list(staging.rglob(name + EXE)):
            raise RuntimeError(f"{name} binary missing from archive")
        staging.rename(local)
        archive.unlink()
    except Exception as exc:
        raise RuntimeError(f"{name} setup failed ({type(exc).__name__}). See NATIVE_DATABASES.md for manual setup.") from exc
    return sorted(local.rglob(name + EXE))[0].parent


@contextmanager
def exclusive(path):
    """OS releases this lock if the launcher crashes."""
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a+b") as fp:
        if fp.tell()==0:
            fp.write(b"0");fp.flush()
        fp.seek(0)
        try:
            if WINDOWS:
                import msvcrt
                msvcrt.locking(fp.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Native databases are being started or used from this folder. Wait for Relay ready in the other terminal.") from exc
        yield


def wait_ready(child, call, name, log):
    for attempt in range(60):
        if child.poll() is not None:
            raise RuntimeError(f"{name} exited ({child.returncode}). Check {log}. Windows may need the Microsoft Visual C++ x64 runtime.")
        try:
            call()
            return
        except Exception:
            if attempt % 10 == 0:
                print("Waiting for", name, flush=True)
            time.sleep(.5)
    raise RuntimeError(f"{name} did not become ready. Check {log}.")


@contextmanager
def native_databases(root):
    import psycopg
    from pymongo import MongoClient
    home = Path(os.getenv("RELAY_NATIVE_HOME") or root/"data"/"native").resolve()
    with exclusive(home/"launch.lock"):
        pg_bin = locate("postgres","PG_BIN","postgres-bin",PG_URL,home)
        mg_bin = locate("mongod","MONGO_BIN","mongo-bin",MONGO_URL,home)
        pgdata, mgdata = home/"postgres-data", home/"mongo-data"
        pglog, mglog = home/"postgres.log",home/"mongo.log"
        password_file=home/"postgres-password.txt"
        if not password_file.exists():
            if (pgdata/"PG_VERSION").exists():
                raise RuntimeError("Native PostgreSQL password file missing. Restore it before continuing.")
            password_file.write_text(secrets.token_hex(24),encoding="ascii")
        password=password_file.read_text().strip()
        if not (pgdata/"PG_VERSION").exists():
            print("Initializing PostgreSQL data directory...",flush=True)
            with pglog.open("wb") as out:
                result=subprocess.run([str(pg_bin/("initdb"+EXE)),"-D",str(pgdata),"-U","relay","--auth=scram-sha-256","--pwfile",str(password_file),"--encoding=UTF8","--locale=C"],stdout=out,stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError(f"PostgreSQL initialization failed. See {pglog}.")
        mgdata.mkdir(exist_ok=True)
        pgport=free_port()
        mgport=free_port()
        while pgport==mgport:
            mgport=free_port()
        pguri=f"postgresql://relay:{quote(password,safe='')}@{HOST}:{pgport}/postgres"
        mguri=f"mongodb://{HOST}:{mgport}/?directConnection=true"
        pg=mg=None
        flags=subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0
        def start(command,log):
            with log.open("ab") as out:
                try:
                    return subprocess.Popen(command,stdout=out,stderr=subprocess.STDOUT,creationflags=flags,start_new_session=not WINDOWS)
                except OSError as exc:
                    raise RuntimeError(f"Cannot start {Path(command[0]).name}: {exc}. See NATIVE_DATABASES.md for runtime prerequisites.") from exc
        try:
            pg=start([str(pg_bin/("postgres"+EXE)),"-D",str(pgdata),"-h",HOST,"-p",str(pgport),"-c","unix_socket_directories="],pglog)
            mg=start([str(mg_bin/("mongod"+EXE)),"--dbpath",str(mgdata),"--bind_ip",HOST,"--port",str(mgport),*([] if WINDOWS else ["--nounixsocket"])],mglog)
            def check_pg():
                with psycopg.connect(pguri,connect_timeout=2) as conn:
                    conn.execute("SELECT 1")
            def check_mg():
                with MongoClient(mguri,serverSelectionTimeoutMS=700) as client:
                    client.admin.command("ping")
            wait_ready(pg,check_pg,"PostgreSQL",pglog)
            wait_ready(mg,check_mg,"MongoDB",mglog)
            os.environ.update(DATABASE_URL=pguri.replace("postgresql://","postgresql+psycopg://",1),MONGO_URL=mguri)
            print(f"Native PostgreSQL on {pgport}, MongoDB on {mgport}. No Docker.",flush=True)
            yield
        finally:
            if mg and mg.poll() is None:
                try:
                    with MongoClient(mguri,serverSelectionTimeoutMS=1000,socketTimeoutMS=3000) as client:
                        client.admin.command("shutdown",force=True)
                except Exception:
                    pass
            if pg and pg.poll() is None:
                try:
                    subprocess.run([str(pg_bin/("pg_ctl"+EXE)),"stop","-D",str(pgdata),"-m","fast","-w","-t","15"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)
                except (OSError,subprocess.SubprocessError):
                    pass
            for child in (pg,mg):
                if child:
                    try:
                        child.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        child.terminate()
                        try:
                            child.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            child.kill()
                            child.wait()
