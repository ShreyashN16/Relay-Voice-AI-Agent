# Docker-free Windows database demo

## Start
1. Close the earlier Relay server with Ctrl+C in its console.
2. Double-click START_WITH_DATABASES.bat in this folder as a normal Windows user.
3. Python 3.12 x64 is required. The launcher finds existing PostgreSQL and MongoDB binaries using PG_BIN / MONGO_BIN, PATH or their usual Program Files directories.
4. If missing, it downloads official PostgreSQL 16.16 and MongoDB 7.0.50 Windows x64 ZIPs, about 1 GB combined. Allow several GB of disk space, internet access and time. It extracts them under data/native. No Docker, VM, Windows services or admin installation is requested by the launcher.
5. Wait for "Storage verified: postgresql + MongoDB" and "Relay ready". It picks free ports automatically. Both DB servers are restricted to localhost. This is mock-only, unauthenticated locally accessible tooling (MongoDB has no authentication).

## Show live persistence
Open Call Studio and click Live databases (or OPEN_DATABASES.bat). Keep both tabs side by side. Confirm a visit, report a burning smell on another visit, and cancel a third. Observe:
- PostgreSQL: visit state, technician schedule, response rows and synchronized flag. Hover over the PostgreSQL heading for the actual server version.
- MongoDB: persisted nested turn documents, extracted fields and decision reasons. The escalation checkbox queries the latest eight matching escalation documents; the escalation count includes archived campaigns.
- Zero duplicate technician/day/slot groups. The SQL unique constraint, not the UI, enforces exclusivity.
- Pending SQL events increase if Mongo fails; the existing Sync action retries them.
- Close with Ctrl+C, reopen with the same launcher and verify a record persists. Do not reset between these steps.

The inspector is not a mock animation. It calls /api/database-evidence, which queries SQL and MongoDB independently. Refresh every two seconds can be paused. SQL rows refer to the current campaign, while Mongo includes archived campaigns.

## Troubleshooting
- First-time download blocked? Download PostgreSQL Windows x64 binaries from https://www.enterprisedb.com/download-postgresql-binaries and MongoDB Community Server Windows x64 ZIP from https://www.mongodb.com/try/download/community. Extract each and set PG_BIN and MONGO_BIN to their respective bin directories in PowerShell:
  ```powershell
  $env:PG_BIN = 'C:\path\to\pgsql\bin'
  $env:MONGO_BIN = 'C:\path\to\mongodb\bin'
  .\START_WITH_DATABASES.bat
  ```
  Use compatible PostgreSQL 16 and MongoDB 7.0 binaries for data already initialized by this version.
- If executables fail with missing DLLs, install the Microsoft Visual C++ x64 Redistributable from https://aka.ms/vs/17/release/vc_redist.x64.exe.
- Check data/native/postgres.log and data/native/mongo.log for errors. Do not delete either database directory.
- Native data is separate from existing SQLite files and Docker volumes. It seeds fresh mock records on initial launch. No data migration is performed.
- The launcher normally shuts down both processes on Ctrl+C. Avoid force-closing the console.
- For independent verification, PostgreSQL runs as user relay, database postgres; use the port printed at startup and the private password in data/native/postgres-password.txt. With a PostgreSQL client (psql or pgAdmin), connect to 127.0.0.1 and run docs/schedule.sql. A MongoDB client such as Compass can connect to mongodb://127.0.0.1:<printed Mongo port> and inspect visitpilot.turns; docs/human.js contains the escalation query. Do not expose credentials on screen.
- START_WINDOWS.bat remains available for offline SQLite-only rehearsals. That mode is not the full database requirement. Do not claim it is PostgreSQL or MongoDB.
