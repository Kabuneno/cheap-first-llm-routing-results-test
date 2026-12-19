"""Paths, durable append-only files, hashing, small helpers. Every result file lives on Google Drive."""
import hashlib, json, os, threading, time, shutil, zipfile
from datetime import datetime, timezone

ROOT = os.environ.get("FRC_ROOT", "/content/drive/MyDrive/router_final_run")   # results live on Drive
PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))               # package folder (code + data)
DATA = os.path.join(PKG, "data")
_lock = threading.Lock()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def out(*parts):
    p = os.path.join(ROOT, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def append(path, rec):
    """Append one JSON line and force it to disk (Drive) before returning: a crash never loses a paid call."""
    line = json.dumps(rec, ensure_ascii=False, default=str) + "\n"
    with _lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line); f.flush(); os.fsync(f.fileno())


def load(path):
    """Read a JSONL file; a half-written last line (crash mid-write) is skipped, never fatal."""
    if not os.path.exists(path):
        return []
    out_ = []
    with open(path, encoding="utf-8") as f:
        for i, l in enumerate(f):
            if l.strip():
                try:
                    out_.append(json.loads(l))
                except json.JSONDecodeError:
                    print(f"[warn] {os.path.basename(path)} line {i + 1} unreadable (partial write) - skipped")
    return out_


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=str); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_data(name):
    return [json.loads(l) for l in open(os.path.join(DATA, name), encoding="utf-8") if l.strip()]


def snapshot(label):
    """Zip every result file into ROOT/snapshots (a second copy on Drive) and return the zip path."""
    os.makedirs(os.path.join(ROOT, "snapshots"), exist_ok=True)
    zp = os.path.join(ROOT, "snapshots", f"{time.strftime('%Y%m%d-%H%M%S')}_{label}.zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for dp, _, fs in os.walk(ROOT):
            if "snapshots" in dp:
                continue
            for f in fs:
                if not f.endswith(".tmp"):
                    full = os.path.join(dp, f); z.write(full, os.path.relpath(full, ROOT))
    return zp


def download(label):
    """Snapshot to Drive, copy to /content and trigger a browser download (if the tab is open)."""
    zp = snapshot(label)
    local = os.path.join("/content", os.path.basename(zp))
    try:
        shutil.copy2(zp, local)
        from google.colab import files
        files.download(local)
        print(f"downloaded {os.path.basename(zp)} (also kept on Drive: {zp})")
    except Exception as e:
        print(f"[warn] browser download not possible ({e}); the snapshot is safe on Drive: {zp}")
    return zp


def periodic_snapshots(every_min=30):
    """Background thread: a Drive snapshot every N minutes during long stages."""
    stop = threading.Event()
    def loop():
        while not stop.wait(every_min * 60):
            try:
                print(f"[{now()}] periodic snapshot -> {snapshot('auto')}", flush=True)
            except Exception as e:
                print("[warn] periodic snapshot failed (will retry):", e, flush=True)
    threading.Thread(target=loop, daemon=True).start()
    return stop
