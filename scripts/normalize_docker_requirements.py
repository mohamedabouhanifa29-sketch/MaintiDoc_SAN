"""Convertit le pip freeze Windows UTF-16 en UTF-8 compatible Docker."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
source = ROOT / "requirements.txt"
raw = source.read_bytes()
if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
    content = raw.decode("utf-16")
elif b"\x00" in raw[:256]:
    content = raw.decode("utf-16-le")
else:
    content = raw.decode("utf-8-sig")
lines = [line.strip() for line in content.splitlines() if line.strip()]
filtered = [line for line in lines if not line.lower().startswith(
    ("torch==", "torchvision==")
)]
target = ROOT / "requirements.docker.txt"
target.write_text("\n".join(filtered) + "\n", encoding="utf-8")
print("requirements.txt bytes:", len(raw), "NUL:", raw.count(b"\x00"))
print("requirements.docker.txt:", len(filtered), "lignes UTF-8")
print("Torch est installe depuis l'index CPU.")
