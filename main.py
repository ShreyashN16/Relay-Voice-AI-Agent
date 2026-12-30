from fastapi import Body
import os, datetime as dt, time, json, threading, uuid
from typing import Literal
import providers, local_voice
from workflow import calling, detail
from fastapi import FastAPI, HTTPException, Response, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from langgraph.types import Command
import storedb as st
from workflow import graph

from contextlib import asynccontextmanager
import operations
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from workflow import node_log

@asynccontextmanager
async def lifespan(app):
    stop = threading.Event()
    worker = None
    if os.getenv("RELAY_DESKTOP") == "1":
        worker = threading.Thread(target=operations.export_loop, args=(stop,), daemon=True)
        worker.start()
    try:
        yield
    finally:
        stop.set()
        if worker:
            worker.join(timeout=3)
        # Release the native context while the extension is still loaded.
        with local_voice.whisper_lock:
            local_voice.whisper_engine.cache_clear()


app = FastAPI(title="Relay Dispatch", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost","127.0.0.1","testserver","app"])

@app.middleware("http")
async def local_request(request, call_next):
    origin = request.headers.get("origin")
    if request.method == "POST" and (
        request.headers.get("sec-fetch-site") == "cross-site" or
        (origin and origin != f"{request.url.scheme}://{request.headers.get('host')}")
    ):
        return JSONResponse({"detail":"Open Relay on localhost to perform this action."},403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Cache-Control"]="no-store"
    return response

import winmic
from speech_fields import meaningful, parse_day_offset, today_ist

app.include_router(winmic.router)
lock = threading.RLock()
st.seed()
operations.register(app,lock)


def sync():
    try:
        st.flush()
    except Exception as e:
        print("Mongo sync queued:", type(e).__name__)


class Input(BaseModel):
    msg: str = Field(min_length=1, max_length=900)
    event: str = Field(
        default_factory=lambda: uuid.uuid4().hex, pattern="^[a-zA-Z0-9-]{1,80}$"
    )
    spoken: bool = False
    demo: bool = False
    hi: bool = False
    resolve: Literal["cancel", "hold", "reopen"] | None = None


@app.get("/api/state")
def state():
    with st.db.begin() as c:
        logs = st.rows(c, "SELECT body,synced FROM call_responses ORDER BY created")
        return dict(
            visits=st.visits(c),
            techs=st.rows(c, "SELECT * FROM technicians ORDER BY id"),
            slots=st.slots,
            logs=[json.loads(l["body"]) for l in logs],
            mongo=st.mongo is not None,
            pending=sum(not l["synced"] for l in logs),
            pg=st.db.dialect.name == "postgresql",
            live=bool(providers.key("Groq") or providers.key("Gemini")),
            providers=providers.info(),
            offline=local_voice.installed(),
            stt=bool(providers.key("Groq") or providers.key("Gnani")),
            voice=providers.available("Gnani", "speaker"),
        )


def replay_event(raw, visit, p):
    saved = json.loads(raw)
    expected = "Operator • " + p.resolve if p.resolve else p.msg
    if saved["visit"] != visit or saved["input"] != expected or saved.get("resolution") != p.resolve:
        raise HTTPException(409,"That event ID belongs to another action.")
    return saved


def process(i, p, fixture=False):
    if not p.resolve and not meaningful(p.msg):
        raise HTTPException(
            422, "No spoken words in this turn. Current visit unchanged."
        )
    start = time.monotonic()
    prepared = None
    if (
        not fixture
        and not p.resolve
        and (providers.key("Groq") or providers.key("Gemini"))
    ):
        # Interpret speech outside the schedule transaction. Discard stale turns.
        with st.db.begin() as read:
            previous = st.q(
                read, "SELECT body FROM call_responses WHERE event=:e", e=p.event
            ).scalar()
            if previous:
                return replay_event(previous,i,p)
            snapshot = next((r for r in st.visits(read) if r["id"] == i), None)
        if (
            snapshot
            and not snapshot["suppressed"]
            and not snapshot["thread"]
            and snapshot["status"] not in ["Cancelled", "Waiting", "Held"]
        ):
            import copy

            turn_input = dict(
                spoken=p.spoken,
                v=copy.deepcopy(snapshot),
                msg=p.msg,
                hi=p.hi,
                fixture=False,
            )
            turn_input["v"]["details"]["original"] = snapshot["slot"]
            turn_input["v"]["details"]["original_day"] = snapshot["day"]
            if not calling(turn_input):
                prepared = detail(turn_input)
    with lock, st.db.begin() as c:
        if st.db.dialect.name == "postgresql":
            st.q(c, "LOCK TABLE schedule IN SHARE ROW EXCLUSIVE MODE")
        old = st.q(
            c, "SELECT body FROM call_responses WHERE event=:e", e=p.event
        ).scalar()
        if old:
            return replay_event(old,i,p)
        v = next((r for r in st.visits(c) if r["id"] == i), None)
        if not v:
            raise HTTPException(404, "Unknown visit")
        if prepared and v != snapshot:
            raise HTTPException(
                409, "Visit changed. Refresh and repeat the last reply."
            )
        before = v["status"]
        text = p.msg.lower().strip(" .!?।")
        if v.get("tech") and (any(q in text for q in ("who","technician","कौन","kaun")) or (prepared and prepared.get("question_hint"))):
            v["technician_name"] = st.q(c,"SELECT name FROM technicians WHERE id=:t",t=v["tech"]).scalar()
        if any(key in text for key in ("repeat","again","फिर","what did you say","दोबारा","dobara","pardon","sorry")):
            last_msg = st.q(c,"SELECT body FROM call_responses WHERE visit=:i ORDER BY created DESC LIMIT 1",i=i).scalar()
            v["previous_reply"] = json.loads(last_msg)["reply"] if last_msg else None
        if p.resolve:
            if not v["thread"] or (
                p.resolve == "reopen" and (v["suppressed"] or before == "Urgent")
            ):
                raise HTTPException(409, "Resolve offline or hold")
            tid = v["thread"]
            payload = Command(resume=p.resolve)
        else:
            if (
                v["suppressed"]
                or v["thread"]
                or before in ["Cancelled", "Waiting", "Held"]
            ):
                raise HTTPException(
                    409, "This visit is closed or needs operator review"
                )
            tid = uuid.uuid4().hex
            v["details"]["original"] = v["slot"]
            v["details"]["original_day"] = v["day"]
            # Check requested target day before computing technician availability.
            target_day = v["details"].get("target_day") or v["day"]
            prep_offset = (
                prepared.get("facts", {}).get("day_offset")
                if isinstance(prepared, dict) and prepared.get("facts")
                else None
            )
            rule_offset = (
                prep_offset
                if prep_offset is not None
                else parse_day_offset(p.msg, v["day"])
            )
            if rule_offset is not None and (
                rule_offset >= 2
                or v["details"].get("intent") == "reschedule"
                or v["details"].get("ask") == "slot"
            ):
                target_day = (today_ist() + dt.timedelta(days=rule_offset)).isoformat()
            payload = dict(
                spoken=p.spoken,
                v=v,
                msg=p.msg,
                hi=p.hi,
                fixture=fixture,
                free=st.options(c, v, target_day=target_day),
                prepared=prepared,
            )
        nodes = []
        node_log.set(nodes)
        s = graph.invoke(
            payload,
            config={
                "configurable": {"thread_id": tid},
                "metadata": {"visit": i, "fixture": fixture},
                "run_name": "VisitPilot " + i,
            },
        )
        v = s["v"]
        status = s["status"]
        offer = None
        if status == "Cancelled":
            st.q(c, "DELETE FROM schedule WHERE visit=:i", i=i)
        if "target" in s:
            slot = s["target"]
            booked_day = s.get("target_day") or v["day"]
            tech = st.options(c, v, target_day=booked_day)[str(slot)][0]
            st.assign(c, i, tech, booked_day, slot)
            if booked_day != v["day"]:
                st.q(c, "UPDATE visits SET day=:d WHERE id=:i", d=booked_day, i=i)
        if status == "Cancelled" or (
            "target" in s
            and (
                v["slot"] != s["target"]
                or (s.get("target_day") or v["day"]) != v["day"]
            )
        ):
            if v["tech"] is not None and v["slot"] is not None:
                offer = st.refill(c, v["tech"], v["slot"], v["day"])
        pending = bool(s.get("__interrupt__"))
        if p.resolve and "questions" in v["details"]:
            current_details=st.q(c,"SELECT details FROM visits WHERE id=:i",i=i).scalar_one()
            v["details"]["questions"]=json.loads(current_details).get("questions",[])
        st.q(
            c, "UPDATE customers SET suppressed=:b WHERE id=:i", i=i, b=v["suppressed"]
        )
        st.q(
            c,
            "UPDATE visits SET status=:s,details=:d,reason=:r,thread=:t,attempts=attempts+:a WHERE id=:i",
            i=i,
            s=status,
            d=json.dumps(v["details"]),
            r=s["reason"],
            t=tid if pending else None,
            a=int(p.msg.strip(" .!।").lower() == "no answer"),
        )
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        log = dict(
            event=p.event,
            nodes=nodes,
            resolution=p.resolve,
            mode="fixture" if fixture else "operator" if p.resolve else "speech" if p.spoken else "text",
            thread=tid,
            visit=i,
            at=now,
            input=p.msg if not p.resolve else "Operator • " + p.resolve,
            reply=s["reply"],
            previous=before,
            status=status,
            extraction=s.get("facts", {}),
            details=v["details"],
            reason=s["reason"],
            human_required=bool(pending or s.get("followup")),
            followup=bool(s.get("followup")),
            question_hint=s.get("question_hint"),
            blocking_handoff=pending,
            offer=offer,
            source=s.get("source"),
            engine=s.get("engine", "Policy"),
            ms=round((time.monotonic() - start) * 1000),
        )
        st.q(
            c,
            "INSERT INTO call_responses(event,visit,created,body) VALUES(:e,:i,:n,:b)",
            e=p.event,
            i=i,
            n=now,
            b=json.dumps(log, ensure_ascii=False),
        )
        return log


@app.post("/api/turn/{i}")
def turn(i: str, p: Input, bg: BackgroundTasks, compact: bool = False):
    r = process(i, p, fixture=p.demo)
    bg.add_task(sync)
    if compact:
        with st.db.begin() as c:
            return {"result": r, "visits": st.visits(c), "providers": providers.info()}
    return r


@app.post("/api/questions/{visit}/{qid}/resolve")
def close_question(visit: str, qid: str):
    with lock, st.db.begin() as c:
        row=st.q(c,"SELECT details FROM visits WHERE id=:i",i=visit).scalar()
        if not row:
            raise HTTPException(404,"Visit not found")
        details=json.loads(row)
        items=details.get("questions",[])
        if not any(x["id"]==qid for x in items):
            raise HTTPException(404,"This question was already closed or reset.")
        details["questions"]=[x for x in items if x["id"]!=qid]
        st.q(c,"UPDATE visits SET details=:d WHERE id=:i",i=visit,d=json.dumps(details))
        return {"closed":True}


@app.post("/api/reset")
def reset():
    with lock:
        with st.db.begin() as c:
            if st.mongo is not None and st.q(c,"SELECT count(*) FROM call_responses WHERE synced=0").scalar_one():
                if os.getenv("RELAY_DESKTOP")=="1":
                    raise HTTPException(409,"Sync pending MongoDB events before resetting.")
        st.seed(True)


SCENARIOS = [
    ["7"],
    ["no answer"],
    ["1", "Actually, I will not be home"],
    ["3", "Come sometime after lunch, maybe"],
    ["3", "9 to 11"],
    ["1", "There is a burning smell"],
    ["1", "How much will the repair cost?"],
    ["Do not call me again"],
    ["1", "लीक है, मंदिर के पास, 2 से 4", "हाँ"],
    ["2"],
]


@app.post("/api/campaign")
def campaign(bg: BackgroundTasks):
    with lock:
        current = state()
        if current["logs"] or len(current["visits"]) != 14:
            raise HTTPException(409, "Reset the sandbox first")
        for j, script in enumerate(SCENARIOS):
            for m in script:
                process(f"V{j + 1:02}", Input(msg=m, hi=j == 8), True)
        bg.add_task(sync)
        return state()


class Speech(BaseModel):
    text: str = Field(max_length=650)
    hi: bool = False


@app.post("/api/speak")
def speak(p: Speech):
    if not providers.available("Gnani", "speaker"):
        raise HTTPException(503, "Browser voice active")
    try:
        return Response(providers.synthesize(p.text, p.hi), media_type="audio/wav")
    except Exception:
        raise HTTPException(502, "Speech failed. See Voice check.")


@app.get("/api/health")
def health():
    return providers.info()


@app.post("/api/sync")
def retry():
    sync()


@app.post("/api/transcribe")
def transcribe(
    audio: bytes = Body(media_type="audio/wav"), hi: bool = False, local: bool = False
):
    if len(audio) > 1000000 or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise HTTPException(422, "Expected short WAV")
    try:
        import wave, io

        try:
            with wave.open(io.BytesIO(audio), "rb") as wav:
                if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (
                    1,
                    2,
                    16000,
                ) or wav.getnframes() > 16000 * 25:
                    raise ValueError
                samples = wav.readframes(wav.getnframes())
                if len(samples) != wav.getnframes() * 2 or not samples:
                    raise ValueError
                if not any(samples):
                    return {"text": "", "provider": "Silent input"}
        except (EOFError, wave.Error, ValueError):
            raise HTTPException(422, "Expected mono 16 kHz PCM WAV")
        return providers.recognize(audio, hi, local)
    except RuntimeError:
        raise HTTPException(502, "Transcription failed. Check provider status.")


@app.get("/api/database-evidence")
def database_evidence():
    """Read directly from the two databases. No arbitrary SQL from the browser."""
    with st.db.begin() as c:
        pg = st.db.dialect.name == "postgresql"
        sql = st.rows(c, "SELECT id,appliance,day,status,reason FROM visits ORDER BY id")
        customers = st.rows(c, "SELECT id,name,suppressed FROM customers ORDER BY id")
        technicians = st.rows(c, "SELECT id,name,skills FROM technicians ORDER BY id")
        waiting = st.rows(c, "SELECT w.id,w.position,w.preferred,v.status FROM waiting_list w JOIN visits v ON v.id=w.id ORDER BY w.position")
        responses = st.rows(c, "SELECT visit,created,body,synced FROM call_responses ORDER BY created DESC LIMIT 12")
        events = [dict(visit=x["visit"], created=x["created"], synced=bool(x["synced"]), **{k:json.loads(x["body"]).get(k) for k in ("input","status","reason")}) for x in responses]
        schedule = st.rows(c, "SELECT s.tech, t.name, s.day, s.slot, s.visit, v.status FROM schedule s JOIN technicians t ON t.id=s.tech JOIN visits v ON v.id=s.visit ORDER BY s.day,s.tech,s.slot")
        pending = st.q(c,"SELECT count(*) FROM call_responses WHERE synced=0").scalar_one()
        count = st.q(c,"SELECT count(*) FROM call_responses").scalar_one()
        duplicates = st.q(c,"SELECT count(*) FROM (SELECT tech,day,slot FROM schedule GROUP BY tech,day,slot HAVING count(*)>1) AS d").scalar_one()
        version = st.q(c,"SELECT version()" if pg else "SELECT sqlite_version()").scalar_one()
    documents=[]
    human_documents=[]
    mongo_status="Not configured"
    human_count=None
    document_count=None
    if st.mongo is not None:
        try:
            st.mongo.database.command("ping")
            documents=list(st.mongo.find({},{"_id":0}).sort("at",-1).limit(8))
            human_documents=list(st.mongo.find({"human_required":True},{"_id":0}).sort("at",-1).limit(8))
            human_count=st.mongo.count_documents({"human_required":True})
            document_count=st.mongo.count_documents({})
            mongo_status="Connected"
        except Exception as exc:
            mongo_status="Unavailable ("+type(exc).__name__+")"
    return dict(sql_engine="PostgreSQL" if pg else "SQLite",version=version,visits=sql,customers=customers,technicians=technicians,waiting=waiting,events=events,schedule=schedule,slots=st.slots,duplicates=duplicates,
                pending=pending,response_count=count,mongo_status=mongo_status,documents=documents,human_documents=human_documents,human_count=human_count,document_count=document_count)


app.mount("/", StaticFiles(directory="static", html=True))
