"""Create two real LangSmith runs against isolated mock state, without altering the campaign."""

import os, uuid
from dotenv import load_dotenv

load_dotenv()
from langsmith import traceable
from langchain_core.tracers.langchain import wait_for_all_tracers
from workflow import graph
from language import Facts
from pydantic import ValidationError


@traceable(name="Relay • successful confirmation")
def success():
    import datetime as dt
    from speech_fields import today_ist

    tomorrow = (today_ist() + dt.timedelta(days=1)).isoformat()
    visit = {
        "id": "V01",
        "appliance": "AC",
        "day": tomorrow,
        "position": None,
        "slot": 0,
        "details": {},
    }
    for msg in ["1", "Not cooling, near mall, 9 to 11", "yes"]:
        result = graph.invoke(
            dict(v=visit, hi=False, fixture=True, msg=msg, free={"0": ["T1"]}),
            config={"configurable": {"thread_id": uuid.uuid4().hex}},
        )
        visit = result["v"]
    assert result["status"] == "Confirmed"
    return result


@traceable(name="Relay • invalid model output (fault injection)")
def failure(payload):
    return Facts.model_validate(payload)


if __name__ == "__main__":
    live = os.getenv("LANGSMITH_TRACING", "").lower() == "true" and os.getenv(
        "LANGSMITH_API_KEY"
    )
    print(
        "LangSmith enabled"
        if live
        else "Local rehearsal only. Set LANGSMITH_TRACING and LANGSMITH_API_KEY to upload."
    )
    print(success()["status"])
    try:
        failure({"slot": 99})
    except ValidationError as e:
        print("Expected validation failure:", e)
    wait_for_all_tracers()
