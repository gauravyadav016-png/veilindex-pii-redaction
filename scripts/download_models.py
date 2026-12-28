"""One-time setup: fetch the pinned models. The only file that uses the network."""
import hashlib
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

os.environ["VEILINDEX_ONLINE"] = "1"
for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):  # the command line that starts this script sets them
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import veilindex  # noqa: F401  (switches library telemetry off)
from huggingface_hub import snapshot_download

MODELS = Path(__file__).resolve().parent.parent / "models"
DETECTOR = "https://github.com/gauravyadav016-png/veilindex-pii-redaction/releases/download/v1.0.0/ner_transformer.zip"
SHA256 = "bfd0b49c7f48300ce62cbb5380e352b5f9dfa78a81902ffb2f4e8d0977c7ccdb"

if not (MODELS / "bge-small-en-v1.5" / "model.safetensors").exists():
    print("downloading the search model (130 MB)", flush=True)
    snapshot_download("BAAI/bge-small-en-v1.5", revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
                      local_dir=MODELS / "bge-small-en-v1.5", allow_patterns=["*.json", "*.txt", "model.safetensors", "1_Pooling/*"])
if not (MODELS / "ner_transformer" / "config.json").exists():
    print("downloading the detector (240 MB)", flush=True)
    z = MODELS / "ner_transformer.zip"
    for attempt in range(1, 5):  # large downloads are sometimes cut off
        try:
            urllib.request.urlretrieve(DETECTOR, z)
            break
        except OSError as e:
            print(f"attempt {attempt} of 4 stopped: {e}", flush=True)
    else:
        sys.exit("The detector could not be downloaded. Check the connection and run this again.")
    with z.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA256:
            sys.exit(f"The downloaded detector is damaged. Delete {z} and try again.")
    part = MODELS / "ner_transformer.part"  # renamed when complete, so a stopped unpack is not mistaken for a model
    with zipfile.ZipFile(z) as f:
        f.extractall(part)
    part.rename(MODELS / "ner_transformer")
    z.unlink()
print("models ready")
