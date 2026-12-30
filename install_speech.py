"""Optional, checksum-verified multilingual Whisper base for long local replies."""
import hashlib
from pathlib import Path
import urllib.request

DEST=Path(__file__).resolve().parent/"models"/"ggml-base.bin"
SHA="60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe"

def verified(path):
    if not path.is_file():
        return False
    with path.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()==SHA

if __name__ == "__main__":
    if not verified(DEST):
        tmp=DEST.with_suffix(".partial")
        with urllib.request.urlopen("https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin",timeout=90) as response,tmp.open("wb") as out:
            while chunk:=response.read(1024*1024):
                out.write(chunk)
                if out.tell()%(16*1024*1024)==0:
                    print(out.tell()//1048576,"MiB downloaded",flush=True)
        if not verified(tmp):
            tmp.unlink(missing_ok=True)
            raise RuntimeError("Incomplete or unexpected model file. Vosk is still available.")
        tmp.replace(DEST)
    print("Whisper base verified. Restart Relay and choose local recognition.")
