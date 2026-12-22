"""Publish a complete library by atomically switching between two disk slots."""
import hashlib
import json
import os
from pathlib import Path
from typing import NamedTuple

import faiss
import numpy as np


class Snapshot(NamedTuple):
    items: dict
    chunks: list
    index: object


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def write(path, data):
    with path.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def load(directory: Path):
    manifest = directory / "current.json"
    if not manifest.exists():
        if any((directory / slot).exists() for slot in ("0", "1")):
            raise RuntimeError("Missing data/current.json. Check the library before restarting.")
        return Snapshot({}, [], None)
    try:
        meta = json.loads(manifest.read_bytes())
        if meta == {"empty": True}:
            return Snapshot({}, [], None)
        if meta["slot"] not in ("0", "1"):
            raise ValueError("Invalid slot")

        def read(name):
            data = (directory / meta["slot"] / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != meta["checksums"][name]:
                raise ValueError(f"Damaged {name}")
            return data

        items = json.loads(read("items.json"))
        chunks = [(key, n, text, set(tokens))
                  for key, n, text, tokens in json.loads(read("chunks.json"))]
        raw = read("vectors.faiss")
        index = faiss.deserialize_index(np.frombuffer(raw, dtype=np.uint8)) if raw else None
        if (index.ntotal if index else 0) != len(chunks) or any(row[0] not in items for row in chunks):
            raise ValueError("Invalid chunk mapping")
        return Snapshot(items, chunks, index)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
        raise RuntimeError("Cannot restore library. Check data/ or restore a backup.") from exc


def commit(directory: Path, snapshot: Snapshot):
    manifest = directory / "current.json"
    directory.mkdir(parents=True, exist_ok=True)
    pending = directory / "current.tmp"
    if not manifest.exists():
        write(pending, encode({"empty": True}))
        pending.replace(manifest)
    active = json.loads(manifest.read_bytes()).get("slot", "1")
    slot = "0" if active == "1" else "1"
    target = directory / slot
    target.mkdir(parents=True, exist_ok=True)
    checksums = {}

    def store(name, data):
        write(target / name, data)
        checksums[name] = hashlib.sha256(data).hexdigest()

    store("items.json", encode(snapshot.items))
    store("chunks.json", encode([(key, n, text, sorted(tokens))
                                 for key, n, text, tokens in snapshot.chunks]))
    store("vectors.faiss", faiss.serialize_index(snapshot.index).tobytes() if snapshot.index is not None else b"")
    write(pending, encode(dict(slot=slot, checksums=checksums)))
    pending.replace(manifest)
