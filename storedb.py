import os, json, datetime as dt
from zoneinfo import ZoneInfo
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()
os.makedirs("data", exist_ok=True)
db = create_engine(os.getenv("DATABASE_URL") or "sqlite:///data/demo.db")
mongo = (
    MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=1200).visitpilot.turns
    if os.getenv("MONGO_URL")
    else None
)
slots = ["09:00–11:00", "11:00–13:00", "14:00–16:00", "16:00–18:00"]


def q(c, sql, **kw):
    return c.execute(text(sql), kw)


def rows(c, sql, **kw):
    return [dict(x) for x in q(c, sql, **kw).mappings()]


def visits(c):
    result = rows(
        c,
        """SELECT v.*,c.name,c.suppressed,s.tech,s.slot,w.position,w.preferred FROM visits v JOIN customers c ON c.id=v.id LEFT JOIN schedule s ON s.visit=v.id LEFT JOIN waiting_list w ON w.id=v.id ORDER BY v.id""",
    )
    for r in result:
        # PostgreSQL returns date objects, SQLite returns ISO strings.
        r["day"] = str(r["day"])
        r["details"] = json.loads(r["details"])
    return result


def seed(reset=False):
    with db.begin() as c:
        with open("schema.sql", encoding="utf-8") as schema_file:
            schema_sql = schema_file.read()
        for sql in schema_sql.strip().strip(";").split(";"):
            q(c, sql)
        if reset:
            for t in [
                "intake",
                "call_responses",
                "schedule",
                "waiting_list",
                "visits",
                "technicians",
                "customers",
            ]:
                q(c, "DELETE FROM " + t)
        if q(c, "SELECT count(*) FROM customers").scalar():
            return
        day = (
            dt.datetime.now(ZoneInfo("Asia/Kolkata")).date() + dt.timedelta(days=1)
        ).isoformat()
        techs = [
            ("T1", "Arjun Shah", "AC,Fridge"),
            ("T2", "Meera Joshi", "Washer,Dishwasher"),
            ("T3", "Kabir Rao", "AC,Fridge,Washer"),
        ]
        for i, n, s in techs:
            q(c, "INSERT INTO technicians VALUES(:i,:n,:s)", i=i, n=n, s=s)
        for j, n in enumerate(
            "Aarav Mehta|Diya Sharma|Rohan Patil|Anika Desai|Vihaan Rao|Isha Gupta|Neil Shah|Tara Jain|Aditya Sen|Mira Kapoor|Dev Joshi|Asha Roy|Nikhil Kale|Riya Bose".split(
                "|"
            )
        ):
            i = f"V{j + 1:02}"
            a = "AC Washer Fridge Fridge Dishwasher AC AC Washer Washer Fridge Washer Fridge AC Dishwasher".split()[
                j
            ]
            q(c, "INSERT INTO customers(id,name) VALUES(:i,:n)", i=i, n=n)
            q(
                c,
                "INSERT INTO visits(id,appliance,day,status,details,reason) VALUES(:i,:a,:d,:s,'{}',:r)",
                i=i,
                a=a,
                d=day,
                s="Booked" if j < 10 else "Waiting",
                r="Awaiting confirmation" if j < 10 else "Waiting for an offer",
            )
            if j < 10:
                assign(c, i, techs[j % 3][0], day, j // 3)
            else:
                q(
                    c,
                    "INSERT INTO waiting_list VALUES(:i,:p,:s)",
                    i=i,
                    p=j - 9,
                    s=[0, 1, 3, 3][j - 10],
                )


def assign(c, i, t, d, s):
    q(c, "DELETE FROM schedule WHERE visit=:i", i=i)
    q(c, "INSERT INTO schedule VALUES(:i,:t,:d,:s)", i=i, t=t, d=d, s=s)


def flush():
    if mongo is None:
        return
    with db.begin() as c:
        for r in rows(c, "SELECT * FROM call_responses WHERE synced=0"):
            mongo.replace_one({"_id": r["event"]}, json.loads(r["body"]), upsert=True)
            q(c, "UPDATE call_responses SET synced=1 WHERE event=:e", e=r["event"])


def options(c, v, target_day=None):
    day = target_day or v["day"]
    busy = {
        (r["tech"], r["slot"])
        for r in rows(
            c,
            "SELECT * FROM schedule WHERE visit<>:i AND day=:d",
            i=v["id"],
            d=day,
        )
    }
    return {
        str(s): [
            r["id"]
            for r in sorted(
                rows(c, "SELECT * FROM technicians ORDER BY id"),
                key=lambda r: r["id"] != v["tech"],
            )
            if v["appliance"] in r["skills"].split(",") and (r["id"], s) not in busy
        ]
        for s in range(4)
    }


def refill(c, t, s, day):
    if t is None or s is None:
        return None
    row_skills = q(c, "SELECT skills FROM technicians WHERE id=:t", t=t).scalar()
    if not row_skills:
        return None
    skills = row_skills.split(",")
    for v in sorted(visits(c), key=lambda x: x["position"] or 999999):
        if (
            v["status"] == "Waiting"
            and v["day"] == str(day)
            and v["preferred"] == s
            and v["appliance"] in skills
            and not v["suppressed"]
        ):
            assign(c, v["id"], t, day, s)
            q(
                c,
                "UPDATE visits SET status='Offered', reason='First eligible in queue. Acceptance pending.' WHERE id=:i",
                i=v["id"],
            )
            return v["id"]
