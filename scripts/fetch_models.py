"""Optional offline Vosk assets. Download known model packages and verify each file."""
from pathlib import Path
import hashlib
import json
import shutil
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((ROOT / "scripts/model-manifest.json").read_text(encoding="utf-8"))


def valid(root, entries):
    return all((root / rel).is_file() and
               hashlib.sha256((root / rel).read_bytes()).hexdigest() == digest
               for rel, digest in entries.items())


def main():
    model_dir = ROOT / "models"
    model_dir.mkdir(exist_ok=True)
    for model, entries in MANIFEST.items():
        target = model_dir / model
        if valid(target, entries):
            print(model, "already verified")
            continue
        if target.exists():
            raise SystemExit(f"Existing incomplete or modified {target}. Move it aside to retry; no files removed.")
        with tempfile.TemporaryDirectory(prefix="relay-model-") as tmp:
            temp = Path(tmp)
            archive = temp / "model.zip"
            print("Downloading", model, flush=True)
            with urllib.request.urlopen(f"https://alphacephei.com/vosk/models/{model}.zip", timeout=120) as response, archive.open("wb") as output:
                shutil.copyfileobj(response, output)
            staged = temp / model
            staged.mkdir()
            with zipfile.ZipFile(archive) as zipped:
                # Extract only the known members, never arbitrary archive paths.
                for rel, digest in entries.items():
                    member = f"{model}/{rel}"
                    dst = staged / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    with zipped.open(member) as src, dst.open("wb") as out:
                        shutil.copyfileobj(src, out)
                    if hashlib.sha256(dst.read_bytes()).hexdigest() != digest:
                        raise RuntimeError(f"Unexpected model file: {member}")
            shutil.copytree(staged, target)
        print(model, "verified")
    print("Offline Vosk models ready. Restart Relay.")


if __name__ == "__main__":
    main()
