"""A separate temporary SQLite campaign, including independent checkpoints."""
import json, os, tempfile, sys, shutil
from pathlib import Path

def run():
    root = Path(__file__).resolve().parent
    sandbox = Path(tempfile.mkdtemp(prefix="relay-eval-"))
    os.chdir(sandbox)
    (sandbox/"data").mkdir()
    (sandbox/"static").mkdir()
    shutil.copy(root/"schema.sql",sandbox/"schema.sql")
    os.environ.update(DATABASE_URL="sqlite:///data/eval.db",MONGO_URL="",LANGSMITH_TRACING="false",
        LANGCHAIN_TRACING_V2="false",PYTHON_DOTENV_DISABLED="1",RELAY_DESKTOP="0",
        GROQ_API_KEY="",GNANI_API_KEY="",GEMINI_API_KEY="")
    import main
    cases=[]
    expected=["Invalid","Retry","Clarify","Clarify","Alternatives","Urgent","Follow-up","Opted out"]
    for index,target in enumerate(expected):
        main.reset()
        visit=f"V{index+1:02}"
        script=main.SCENARIOS[index]
        for msg in script:
            result=main.process(visit,main.Input(msg=msg),True)
        report=main.database_evidence()
        actual="Follow-up" if result.get("followup") and not result.get("blocking_handoff") else result["status"]
        passed=(actual==target and report["response_count"]==len(script)
                and not report["duplicates"] and (index<5 or result["human_required"]))
        cases.append(dict(input=script[-1],expected=target,actual=actual,
            reason=result["reason"],events=report["response_count"],passed=passed))
    main.st.db.dispose()
    import workflow
    workflow.checkpoint_db.close()
    os.chdir(root)
    shutil.rmtree(sandbox,ignore_errors=True)
    print(json.dumps(cases,ensure_ascii=True))

if __name__=="__main__":
    run()
