"""Inspect a live native session. No customer or credential values are printed."""
import json
import sys
import time
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request
from launch import existing, ROOT


def main():
    url = existing(ROOT/"data"/"desktop-native.json")
    if not url:
        print("Start START_WITH_DATABASES.bat first and wait for Relay ready.")
        return 1
    failures = []
    def check(name, ok):
        print("PASS" if ok else "CHECK",name,flush=True)
        if not ok:
            failures.append(name)

    opener = build_opener(ProxyHandler({}))
    def fetch(path,body=None,content_type="application/json"):
        req=Request(url+"api/"+path,data=body,headers={"Content-Type":content_type})
        with opener.open(req,timeout=75) as response:
            return json.load(response)

    print("Relay desktop",url)
    state=fetch("database-evidence")
    check("PostgreSQL query",state["sql_engine"]=="PostgreSQL")
    check("MongoDB query",state["mongo_status"]=="Connected")
    check("No duplicate technician slots",state["duplicates"]==0)
    check("No pending document writes",state["pending"]==0)
    print("Response rows:",state["response_count"],"MongoDB archive:",state["document_count"])
    for filename in ("SQL.json","MongoDB.json"):
        path=ROOT/"live"/filename
        check("Live folder "+filename,path.is_file() and time.time()-path.stat().st_mtime < 15)
    inputs=fetch("inputs")
    print("Windows microphone inputs detected:",len(inputs.get("devices",[])))
    audio=fetch("transcribe?local=true",(ROOT/"docs"/"mock-speech.wav").read_bytes(),"audio/wav")
    check("Offline English recognition returned words for bundled audio",bool(audio.get("text")))
    print("Sample transcript from",audio.get("provider"),":",audio.get("text",""))
    print("Expected sample: my air conditioner is leaking near City Mall. Check words manually.")
    results=fetch("evaluate",b"{}")
    check("Eight isolated assignment scenarios",len(results)==8 and all(r["passed"] for r in results))
    print("Test your physical mic and speaker in Voice check. Cloud accounts use CHECK_SERVICES.bat.")
    return int(bool(failures))

if __name__=="__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print("Runtime check interrupted:",type(e).__name__,"Check the Relay console.")
        sys.exit(1)
