import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from backend import storage
from backend.search import Library


def add(library, text, vector):
    source = SimpleNamespace(title="", type="note", content=text)
    return library.save(source, text, [text], [vector])


def test_restart(tmp_path):
    library = Library(tmp_path)
    first = add(library, "coffee", [1, 0])
    second = add(library, "tea", [0, 1])
    restored = Library(tmp_path)
    assert list(restored.items.values()) == [first, second]
    hit, = restored.retrieve("tea", [0, 1])
    assert hit["item_id"] == second["id"]
    assert hit["chunk"] == 1 and hit["snippet"] == "tea"
    add(restored, "water", [1, 1])
    assert len(Library(tmp_path).items) == 3


def test_failed_save(tmp_path, monkeypatch):
    library = Library(tmp_path)
    first = add(library, "coffee", [1, 0])
    def fail(*args):
        raise OSError("Disk full")
    monkeypatch.setattr(storage.Path, "replace", fail)
    with pytest.raises(OSError):
        add(library, "tea", [0, 1])
    assert library.items == Library(tmp_path).items == {first["id"]: first}


def test_damaged_index(tmp_path):
    add(Library(tmp_path), "coffee", [1, 0])
    slot = json.loads((tmp_path / "current.json").read_bytes())["slot"]
    (tmp_path / slot / "vectors.faiss").write_bytes(b"broken")
    with pytest.raises(RuntimeError, match="Cannot restore"):
        Library(tmp_path)


def test_parallel_saves(tmp_path):
    library = Library(tmp_path)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda n: add(library, str(n), [1, 0]), range(4)))
    assert len(Library(tmp_path).items) == 4
