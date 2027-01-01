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
from collections.abc import Callable
from pathlib import Path

from . import product
from .files import cache_dir, move, which

# bge-small-en-v1.5 (MIT) in the form that the ONNX runtime reads, at one revision, each file checked against its digest
SOURCE = "https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/resolve/aa8f8b060edb00e03bfdd08813a2949946c8ba55/"
FILES = {"model_optimized.onnx": "51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431",
         "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"}   # gitleaks:allow, a public digest
PACKAGES = Path(__file__).with_name("meaning.txt")   # without what these name, which only serves to train or download models
NEWEST_PYTHON = (3, 14)   # that they are made for
DOWNLOAD = "about 105 MB"
IDLE = 600        # seconds without a search until the model leaves memory, about 150 MB
AT_ONCE = 8
NOW = 24          # notes read during a search; more of them are read in the background
MOST_TEXT = 4000  # characters of a note; the model takes in about this much
NEAR = 0.56       # anything less near is no answer; chosen on questions of our own, not on the blind set of the accuracy check

_lock = threading.RLock()
_model = None
_timer: threading.Timer | None = None
_reading: set[str] = set()   # files of vectors that a thread is filling
_said = ""


def folder() -> Path:
    return cache_dir() / "meaning"


def _packages() -> Path | None:
    """The folder of the packages that fit this Python and this version of the program."""
    with contextlib.suppress(OSError):
        wanted, name = _record().read_text(encoding="utf-8").split()
        if wanted == _digest(PACKAGES) and (folder() / name).is_dir():
            return folder() / name
    return None


def _record() -> Path:
    return folder() / f"{sys.implementation.cache_tag}-{platform.machine().lower()}.txt"


def _digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def ready() -> bool:
    return _packages() is not None and all((folder() / name).is_file() for name in FILES)


class Model:
    def __init__(self) -> None:
        if str(packages := _packages()) not in sys.path:
            sys.path.append(str(packages))   # last, so that it never stands in front of anything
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
    path = _vectors_file(data_dir)
    os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))
    db = sqlite3.connect(path, timeout=10)
    try:
        db.execute("PRAGMA secure_delete = ON")   # something of a text can be guessed from its vector
        db.execute("CREATE TABLE IF NOT EXISTS vectors(sha TEXT PRIMARY KEY, vector BLOB NOT NULL)")
        with db:
            yield db
    finally:
        db.close()


def _mended(data_dir: Path, work: Callable):
    """work(), once more with a new file of vectors when the old one turns out to be damaged."""
    try:
        return work()
    except sqlite3.DatabaseError as exc:
        if type(exc) is not sqlite3.DatabaseError:   # the kinds below it are about a busy file or a full disk
            raise
        _vectors_file(data_dir).unlink(missing_ok=True)
        return work()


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


def _known(store) -> dict[str, bytes]:
    """What is kept about the notes, without those that are gone."""
    there = store.digests()
    with _vectors(store.cfg.data_dir) as db:
        known = dict(db.execute("SELECT sha, vector FROM vectors"))
        if there and (gone := known.keys() - there):
            db.executemany("DELETE FROM vectors WHERE sha = ?", [(sha,) for sha in gone])
    return known


def _texts(store, rows: list[tuple], known: dict) -> list[tuple[str, str]]:
    left = {sha: rowid for rowid, sha, _ in rows if sha not in known}
    return [(sha, text) for sha, rowid in left.items() if (text := store.text(rowid, sha, MOST_TEXT)) is not None]


def read_all(store, progress: Callable[[int, int], None] = lambda done, all_: None) -> int:
    """Read every note the model has not read yet, and forget those that are gone. Returns how many notes there are."""
    def work() -> int:
        rows = store.candidates(None)
        left = _texts(store, rows, _known(store))
        _read(store.cfg.data_dir, left, lambda done: progress(done, len(left)))
        return len(rows)

    return _mended(store.cfg.data_dir, work)


def nearest(store, query: str, namespaces: list[str], limit: int, type_: str | None, include_superseded: bool) -> list[dict]:
    """The notes nearest in meaning, best first, in the form that the word search gives them."""
    rows = store.candidates(namespaces, type_, include_superseded)
    if not rows or not query.strip():
        return []
    data_dir = store.cfg.data_dir
    left = _texts(store, rows, known := _known(store))
    if left:
        _read(data_dir, left[:NOW])
        if left[NOW:]:
            _read_later(data_dir, left[NOW:])
        known = _known(store)
    rows = [row for row in rows if row[1] in known]
    if not rows:
        return []
    with _lock:
        model = _loaded()
        asked = model.vectors([query[:MOST_TEXT]])[0]
    near = model.np.frombuffer(b"".join(known[sha] for _, sha, _ in rows), dtype=model.np.float32).reshape(len(rows), -1) @ asked
    best = [rows[i] for i in model.np.argsort(-near, kind="stable")[:limit] if near[i] >= NEAR]
    found = [{**hit, "snippet": store.opening(rowid, sha)} for rowid, sha, hit in best]
    return [hit for hit in found if hit["snippet"] is not None]   # None: the note went away during the search


def search(store, query: str, namespaces: list[str], limit: int, type_: str | None, include_superseded: bool, by_words: list[dict]) -> list[dict]:
    """Both kinds of search in turn: a note with every word of the query, else the nearest in meaning, comes first. Words alone
    when this kind cannot run."""
    if not ready():
        _report(f"its files are missing; get them again with: {product.COMMAND} meaning on")
        return by_words
    try:
        near = _mended(store.cfg.data_dir, lambda: nearest(store, query, namespaces, limit, type_, include_superseded))
    except Exception as exc:
        _report(exc)
        return by_words
    first, second = (by_words, near) if by_words and store.has_every_word(by_words[0]["id"], query) else (near, by_words)
    found: dict[str, dict] = {}
    words = {hit["id"]: hit for hit in by_words}   # its snippet shows the words that fit
    for i in range(limit):
        for hit in (*first[i:i + 1], *second[i:i + 1]):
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

def unfit() -> str:
    """Why this computer cannot have it, or an empty string."""
    mine = ".".join(map(str, sys.version_info[:2]))
    if sys.version_info[:2] > NEWEST_PYTHON:
        newest = ".".join(map(str, NEWEST_PYTHON))
        return (f"it needs Python 3.11 to {newest}, and this program runs on Python {mine}. Close your AI tools, run this and try again: "
                f"uv tool install --python {newest} --force {product.PACKAGE}")
    if sys.platform == "darwin" and platform.machine() == "x86_64":
        return "it needs a Mac with an Apple chip, and this one has an Intel processor"
    return ""


def install(out: Callable[[str], None]) -> None:
    """Download what is missing or damaged, and try it. Raises OSError or RuntimeError with words for the user."""
    folder().mkdir(mode=0o700, parents=True, exist_ok=True)
    if _packages() is None:
        out("Downloading the program parts from PyPI...")
        _install_packages()
    for name, digest in FILES.items():
        path = folder() / name
        if not path.is_file() or _digest(path) != digest:
            out(f"Downloading {name} from Hugging Face...")
            _download(SOURCE + name, path, digest)
    try:
        with _lock:
            _loaded().vectors(["hello"])
    except Exception as exc:
        hint = ("; if Microsoft's Visual C++ runtime is missing here, install it from https://aka.ms/vs/17/release/vc_redist.x64.exe and try again"
                if sys.platform == "win32" and isinstance(exc, ImportError) else "")
        raise RuntimeError(f"the language model does not start on this computer ({type(exc).__name__}: {exc}){hint}") from exc


def _install_packages() -> None:
    """Into a new folder each time: Windows does not let go of a library that an AI tool has loaded."""
    uv = which("uv")
    tool = [uv, "pip", "install", "--quiet", "--python", sys.executable] if uv else [sys.executable, "-P", "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    old = [path for path in folder().glob("packages-*") if path.is_dir()]
    target = Path(tempfile.mkdtemp(prefix="packages-", dir=folder()))
    try:
        # from our own folder, so that no file of the project that someone stands in has a say
        done = subprocess.run([*tool, "--target", str(target), "--no-deps", "--only-binary", ":all:", "--require-hashes", "-r", str(PACKAGES)],
                              cwd=target, capture_output=True, encoding="utf-8", errors="replace", env={k: v for k, v in os.environ.items() if k != "PIP_USER"})
        if done.returncode:
            why = (done.stderr or done.stdout).strip().splitlines()
            raise RuntimeError("the program parts could not be installed on this computer" + (f": {' '.join(why)[-400:]}" if why else ""))
        part = _record().with_suffix(".part")
        part.write_text(f"{_digest(PACKAGES)} {target.name}\n", encoding="utf-8")
        move(part, _record())
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    for path in old:
        if not any(path.name in record.read_text(encoding="utf-8") for record in folder().glob("*.txt")):   # another Python may use it
            shutil.rmtree(path, ignore_errors=True)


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
        move(part, path)
    finally:
        part.unlink(missing_ok=True)


def remove() -> bool:
    """Delete the download and everything made with it. False when something is still in use."""
    _drop()
    for record in folder().glob("*.txt"):   # first, so that what may be left is not taken for a whole download
        record.unlink(missing_ok=True)
    shutil.rmtree(folder(), ignore_errors=True)
    return not folder().exists()
