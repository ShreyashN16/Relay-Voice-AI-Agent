from pathlib import Path
import launch
import webbrowser
for name in ("desktop-native.json","desktop-db.json","desktop.json"):
    url=launch.existing(Path("data")/name)
    if url:
        webbrowser.open(url+"database.html")
        break
else:
    print("Start Relay first, then use OPEN_DATABASES.bat.")
    raise SystemExit(1)
