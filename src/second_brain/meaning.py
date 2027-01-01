"""Search by meaning: a small language model finds notes that share no words with the question.

Off until the user turns it on, because it is a download of its own. The model runs on this computer, so no note and no
question leaves it. Nothing here is loaded before a search needs it, and it is dropped again when searches stop. What it
knows about a note is kept beside the download and can always be made again.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable, Iterable
from pathlib import Path

from . import product
from .files import cache_dir, which

# bge-small-en-v1.5 (MIT) in the form that the ONNX runtime reads, at one revision, each file checked against its digest
SOURCE = "https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/resolve/aa8f8b060edb00e03bfdd08813a2949946c8ba55/"
FILES = {"model_optimized.onnx": "51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431",
         "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"}
# without the packages they name, which only serve to train or download models
PACKAGES = ("onnxruntime==1.32.0", "tokenizers==0.23.3", "numpy>=2.2,<3")
DOWNLOAD = "about 115 MB"
IDLE = 600        # seconds without a search until the model leaves memory, about 150 MB
AT_ONCE = 8
NOW = 24          # notes read during a search; more of them are read in the background
MOST_TEXT = 4000  # characters of a note; the model takes in about this much

_lock = threading.RLock()
_model = None
_timer: threading.Timer | None = None
_reading: set[str] = set()   # files of vectors that a thread is filling
_said = ""


def folder() -> Path:
    return cache_dir() / "meaning"


def _packages() -> Path:
    return folder() / f"{sys.implementation.cache_tag}-{platform.machine().lower()}"   # they fit one Python only


def ready() -> bool:
    return (_packages() / "onnxruntime").is_dir() and all((folder() / name).is_file() for name in FILES)


class Model:
    def __init__(self) -> None:
        if str(_packages()) not in sys.path:
            sys.path.append(str(_packages()))   # last, so that it never stands in front of anything
        import numpy
        import onnxruntime
        from tokenizers import Tokenizer

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads, options.enable_cpu_mem_arena = 2, False   # a guest on this computer
        self.np = numpy
        self.session = onnxruntime.InferenceSession(str(folder() / "model_optimized.onnx"), options, providers=["CPUExecutionProvider"])
        self.words = Tokenizer.from_file(str(folder() / "tokenizer.json"))
        self.words.enable_truncation(512)
        self.words.enable_padding()

    def vectors(self, texts: list[str]):
        """One row for each text, of length 1, so that the product of two says how near they are in meaning."""
        np, parts = self.np, self.words.encode_batch(texts)
        given = {"input_ids": [p.ids for p in parts], "attention_mask": [p.attention_mask for p in parts],
                 "token_type_ids": [p.type_ids for p in parts]}
        out = self.session.run(None, {name: np.array(rows, dtype=np.int64) for name, rows in given.items()})[0][:, 0]
        return (out / np.linalg.norm(out, axis=1, keepdims=True)).astype(np.float32)


def _loaded() -> Model:
    """The model, kept for the next search for a while. Call it with the lock held."""
    global _model, _timer
    if _model is None:
        _model = Model()
    if _timer:
        _timer.cancel()
    _timer = threading.Timer(IDLE, _drop)
    _timer.daemon = True
    _timer.start()
    return _model


def _drop() -> None:
    global _model
    with _lock:
        _model = None


def _vectors_file(data_dir: Path) -> Path:
    return folder() / f"notes-{hashlib.sha256(str(data_dir).encode()).hexdigest()[:16]}.db"


@contextlib.contextmanager
def _vectors(data_dir: Path):
    """What the model made of each note, by the digest of the note's file: a changed note is simply a new one."""
    db = sqlite3.connect(_vectors_file(data_dir), timeout=10)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS vectors(sha TEXT PRIMARY KEY, vector BLOB NOT NULL)")
        with db:
            yield db
    finally:
        db.close()


def _read(data_dir: Path, texts: list[tuple[str, str]], progress: Callable[[int], None] = lambda done: None) -> None:
    """Let the model read notes, given as (digest, text), and keep what comes of it."""
    for start in range(0, len(texts), AT_ONCE):
        part = texts[start:start + AT_ONCE]
        with _lock:
            rows = _loaded().vectors([text for _, text in part])
        with _vectors(data_dir) as db:
            db.executemany("INSERT OR IGNORE INTO vectors VALUES (?,?)", [(sha, row.tobytes()) for (sha, _), row in zip(part, rows, strict=True)])
        progress(min(start + AT_ONCE, len(texts)))


def _read_later(data_dir: Path, texts: list[tuple[str, str]]) -> None:
    key = str(data_dir)
    with _lock:
        if key in _reading:
            return
        _reading.add(key)

    def work() -> None:
        try:
            _read(data_dir, texts)
        except Exception as exc:
            _report(exc)
        finally:
            _reading.discard(key)

    threading.Thread(target=work, name="meaning-read", daemon=True).start()


def _missing(data_dir: Path, shas: Iterable[str]) -> list[str]:
    with _vectors(data_dir) as db:
        known = {sha for sha, in db.execute("SELECT sha FROM vectors")}
    return [sha for sha in dict.fromkeys(shas) if sha not in known]


def read_all(store, progress: Callable[[int, int], None] = lambda done, all_: None) -> int:
    """Read every note the model has not read yet, and forget those that are gone. Returns how many notes there are."""
    data_dir, rows = store.cfg.data_dir, store.candidates(None)
    by_sha = {sha: rowid for rowid, sha, _ in rows}
    with _vectors(data_dir) as db:
        gone = [(sha,) for sha, in db.execute("SELECT sha FROM vectors") if sha not in by_sha]
        db.executemany("DELETE FROM vectors WHERE sha = ?", gone)
    left = _missing(data_dir, by_sha)
    _read(data_dir, [(sha, store.text(by_sha[sha], MOST_TEXT)) for sha in left], lambda done: progress(done, len(left)))
    return len(rows)


def nearest(store, query: str, namespaces: list[str], limit: int, type_: str | None, include_superseded: bool) -> list[dict]:
    """The notes nearest in meaning, best first, in the form that the word search gives them."""
    rows = store.candidates(namespaces, type_, include_superseded)
    if not rows or not query.strip():
        return []
    data_dir, by_sha = store.cfg.data_dir, {sha: rowid for rowid, sha, _ in rows}
    left = [(sha, store.text(by_sha[sha], MOST_TEXT)) for sha in _missing(data_dir, by_sha)]
    _read(data_dir, left[:NOW])
    if left[NOW:]:
        _read_later(data_dir, left[NOW:])
    with _vectors(data_dir) as db:
        known = dict(db.execute("SELECT sha, vector FROM vectors"))
    rows = [row for row in rows if row[1] in known]
    if not rows:
        return []
    with _lock:
        model = _loaded()
        asked = model.vectors([query[:MOST_TEXT]])[0]
    table = model.np.frombuffer(b"".join(known[sha] for _, sha, _ in rows), dtype=model.np.float32).reshape(len(rows), -1)
    best = model.np.argsort(-(table @ asked), kind="stable")[:limit]
    return [{**rows[i][2], "snippet": store.opening(rows[i][0])} for i in best]


def search(store, query: str, namespaces: list[str], limit: int, type_: str | None, include_superseded: bool, by_words: list[dict]) -> list[dict]:
    """Both kinds of search in turn, the nearest in meaning first. Words alone when this kind cannot run."""
    if not ready():
        _report(f"its files are missing; get them again with: {product.COMMAND} meaning on")
        return by_words
    try:
        near = nearest(store, query, namespaces, limit, type_, include_superseded)
    except Exception as exc:
        _report(exc)
        return by_words
    found: dict[str, dict] = {}
    words = {hit["id"]: hit for hit in by_words}   # its snippet shows the words that fit
    for i in range(limit):
        for hit in (*near[i:i + 1], *by_words[i:i + 1]):
            found.setdefault(hit["id"], words.get(hit["id"], hit))
    return list(found.values())[:limit]


def _report(problem) -> None:
    global _said
    text = f"{type(problem).__name__}: {problem}" if isinstance(problem, Exception) else problem
    if text != _said:   # once, not at every search
        _said = text
        with contextlib.suppress(OSError, ValueError):
            print(f"{product.NAME}: search by meaning did not run, {text}", file=sys.stderr, flush=True)


# --- turning it on and off ------------------------------------------------------------------

def install(out: Callable[[str], None]) -> None:
    """Download what is missing. Raises OSError or RuntimeError with words for the user."""
    folder().mkdir(mode=0o700, parents=True, exist_ok=True)
    if not (_packages() / "onnxruntime").is_dir():
        out("Downloading the program parts from PyPI...")
        _install_packages()
    for name, digest in FILES.items():
        if not (folder() / name).is_file():
            out(f"Downloading {name} from Hugging Face...")
            _download(SOURCE + name, folder() / name, digest)


def _install_packages() -> None:
    uv = which("uv")
    tool = [uv, "pip", "install", "--quiet", "--python", sys.executable] if uv else [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    target = Path(tempfile.mkdtemp(prefix="packages-", dir=folder()))
    try:
        done = subprocess.run([*tool, "--target", str(target), "--no-deps", "--only-binary", ":all:", *PACKAGES],
                              capture_output=True, encoding="utf-8", errors="replace", env={k: v for k, v in os.environ.items() if k != "PIP_USER"})
        if done.returncode:
            why = (done.stderr or done.stdout).strip().splitlines()
            raise RuntimeError("the program parts could not be installed on this computer" + (f": {' '.join(why)[-400:]}" if why else ""))
        shutil.rmtree(_packages(), ignore_errors=True)
        os.replace(target, _packages())
    finally:
        shutil.rmtree(target, ignore_errors=True)


def _download(address: str, path: Path, digest: str) -> None:
    import urllib.request

    request = urllib.request.Request(address, headers={"User-Agent": product.NAME})
    part = path.with_name(f"{path.name}.{os.getpid()}.part")
    try:
        sha = hashlib.sha256()
        with urllib.request.urlopen(request, timeout=60) as answer, part.open("wb") as f:
            while piece := answer.read(1 << 20):
                sha.update(piece)
                f.write(piece)
        if sha.hexdigest() != digest:
            raise RuntimeError(f"{path.name} did not arrive as expected, so it is not used; try again later")
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


def remove() -> bool:
    """Delete the download and everything made with it. False when something is still in use."""
    _drop()
    shutil.rmtree(folder(), ignore_errors=True)
    return not folder().exists()
