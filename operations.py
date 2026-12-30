"""Local mock intake, isolated checks and read-only database snapshots."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import unicodedata
import uuid
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator
import storedb as st
from speech_fields import today_ist

ROOT = Path(__file__).resolve().parent
run_lock = threading.Lock()
export_status = {"state": "Waiting for first snapshot"}
live_dir = ROOT / "live" / ("sqlite" if st.db.dialect.name == "sqlite" else "")


class Customer(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    appliance: Literal["AC", "Fridge", "Washer", "Dishwasher"]
    slot: int = Field(ge=0, le=3, strict=True)
    queue: bool = False
    request_id: uuid.UUID

    @field_validator("name")
    @classmethod
    def valid_name(cls, value):
        value = " ".join(unicodedata.normalize("NFC", value).split())
        if sum(ch.isalpha() for ch in value) < 2 or any(
            not (ch.isalpha() or unicodedata.category(ch).startswith("M") or ch in " .’-'" ) for ch in value
        ):
            raise ValueError("Enter a fictional name using letters")
        return value


def tomorrow():
    return (today_ist() + dt.timedelta(days=1)).isoformat()


def intake(x, lock):
    key = "C" + x.request_id.hex
    with lock, st.db.begin() as c:
        if st.db.dialect.name == "postgresql":
            st.q(c, "LOCK TABLE schedule IN SHARE ROW EXCLUSIVE MODE")
        existing = st.q(c,"SELECT visit,request FROM intake WHERE token=:t",t=key).first()
        if existing:
            if existing.request != x.model_dump_json():
                raise HTTPException(409, "This request already has different details.")
            return {"id":existing.visit}
        day = tomorrow()
        choices = st.options(c,dict(id=key, tech=None, appliance=x.appliance),day)
        available = choices[str(x.slot)]
        if not available and not x.queue:
            raise HTTPException(409,"Slot just filled. Choose another time or join the waiting list.")
        visit = "C" + uuid.uuid4().hex[:8].upper()
        st.q(c,"INSERT INTO customers(id,name) VALUES(:i,:n)",i=visit,n=x.name)
        st.q(c,"INSERT INTO visits(id,appliance,day,status,details,reason) VALUES(:i,:a,:d,:s,'{}',:r)",
             i=visit,a=x.appliance,d=day,s="Waiting" if x.queue else "Booked",
             r="Waiting for an offer" if x.queue else "Awaiting confirmation")
        if x.queue:
            position = st.q(c,"SELECT COALESCE(MAX(position),0)+1 FROM waiting_list").scalar_one()
            st.q(c,"INSERT INTO waiting_list VALUES(:i,:p,:s)",i=visit,p=position,s=x.slot)
        else:
            st.assign(c,visit,available[0],day,x.slot)
        st.q(c,"INSERT INTO intake VALUES(:t,:i,:r)",t=key,i=visit,r=x.model_dump_json())
        return {"id":visit}


def write_snapshot(folder, name, obj):
    temp = folder / (name + ".tmp")
    temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    temp.replace(folder / name)


def export_once(folder):
    folder.mkdir(parents=True,exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).isoformat()
    engine = st.db.dialect.name
    with st.db.begin() as c:
        sql = {table: st.rows(c,"SELECT * FROM "+table+" ORDER BY 1") for table in
               ("customers","technicians","visits","waiting_list","schedule","call_responses")}
        for row in sql["call_responses"]:
            row["body"]=json.loads(row["body"])
        for row in sql["visits"]:
            row["details"]=json.loads(row["details"])
    write_snapshot(folder,"SQL.json",dict(read_at=stamp,engine=engine,tables=sql))
    mongo = "Not configured"
    turns = []
    if st.mongo is not None:
        try:
            turns=list(st.mongo.find({}).sort("at",-1).limit(100))
            mongo="Connected"
        except Exception:
            mongo="Unavailable"
    write_snapshot(folder,"MongoDB.json",dict(read_at=stamp,status=mongo,collection="visitpilot.turns",latest_100=turns))
    export_status.update(state="Updated",at=stamp,folder=str(folder.relative_to(ROOT)) if folder.is_relative_to(ROOT) else folder.name,sql=engine,mongo=mongo)


def export_loop(stop):
    while not stop.is_set():
        try:
            export_once(live_dir)
        except Exception as exc:
            export_status.update(state="Snapshot failed ("+type(exc).__name__+")")
        stop.wait(2)


def register(app, lock):
    @app.post("/api/customers")
    def create_customer(x: Customer):
        return intake(x,lock)

    @app.get("/api/availability")
    def availability(appliance: Literal["AC","Fridge","Washer","Dishwasher"]):
        day=tomorrow()
        with st.db.begin() as c:
            slots=st.options(c,dict(id="",tech=None,appliance=appliance),day)
        return dict(day=day,counts=[len(slots[str(i)]) for i in range(4)])

    @app.get("/api/live-status")
    def status():
        return export_status.copy()

    @app.post("/api/evaluate")
    def evaluate():
        if not run_lock.acquire(False):
            raise HTTPException(409,"Checks already running")
        try:
            job=subprocess.run([sys.executable,str(ROOT/"scenario_check.py")],capture_output=True,
                               timeout=60,encoding="utf-8",errors="replace")
            if job.returncode:
                raise HTTPException(503,"Evaluation failed to run. Run scenario_check.py in the project terminal.")
            return json.loads(job.stdout.splitlines()[-1])
        except subprocess.TimeoutExpired:
            raise HTTPException(504,"Checks timed out")
        finally:
            run_lock.release()
