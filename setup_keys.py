"""Configure keys locally, without sending them anywhere or printing them."""

from getpass import getpass
from pathlib import Path
from shutil import copyfile
from dotenv import set_key
import os

os.chdir(Path(__file__).resolve().parent)
if not Path(".env").is_file():
    copyfile(".env.example", ".env")
print(
    "Enter full keys from each provider. Input stays hidden. Enter skips a key or keeps its existing value."
)
for provider in ["GNANI", "GROQ", "GEMINI", "LANGSMITH"]:
    while True:
        key = getpass(provider + " API key: ").strip()
        if not key:
            break
        if (
            len(key) < 16
            or "..." in key
            or "…" in key
            or "*" in key
            or any(c.isspace() for c in key)
        ):
            print(
                "That appears to be a masked or incomplete key. Copy the full value or press Enter to skip."
            )
            continue
        set_key(".env", provider + "_API_KEY", key)
        if provider == "LANGSMITH":
            set_key(".env", "LANGSMITH_TRACING", "true")
        break
print("Saved locally in .env. Restart the app to load changes. Keep this file private.")
