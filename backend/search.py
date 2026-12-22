import re
from threading import Lock

from . import storage
from datetime import datetime, timezone
from uuid import uuid4

import faiss
import numpy as np
from langchain_text_splitters import RecursiveCharacterTextSplitter

splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
STOP = set("what how is are a an the to for in my of on and do does did when where who why was were can you tell me about".split())


def terms(text):
    return set(re.findall(r"\w+", text.casefold())) - STOP


def unit(vectors):
    matrix = np.ascontiguousarray(vectors, dtype="float32")
    faiss.normalize_L2(matrix)
    return matrix


class Library:
    def __init__(self, directory=None):
        self.directory = directory
        self._writer = Lock()
        self._state = storage.load(directory) if directory else storage.Snapshot({}, [], None)

    @property
    def items(self):
        return self._state.items

    def _publish(self, updated):
        if self.directory:
            storage.commit(self.directory, updated)
        self._state = updated

    def save(self, source, content, parts=None, vectors=None):
        key = uuid4().hex
        item = dict(id=key, type=source.type, url=source.content if source.type == "url" else None,
                    title=source.title or content.splitlines()[0][:80], content=content,
                    created_at=datetime.now(timezone.utc).isoformat(), chunks=0)
        if parts is not None:
            return self.attach(item, parts, vectors)
        with self._writer:
            items, chunks, index = self._state
            self._publish(storage.Snapshot({**items, key: item}, chunks, index))
        return item

    def attach(self, item, parts, vectors):
        key = item["id"]
        item = {**item, "chunks": len(parts)}
        matrix = unit(vectors)
        if len(parts) != len(matrix):
            raise ValueError("Missing embeddings")
        additions = [(key, i, part, terms(part + " " + item["title"]))
                     for i, part in enumerate(parts, 1)]
        with self._writer:
            items, chunks, previous = self._state
            if key in items and items[key]["chunks"]:
                return items[key]
            index = faiss.clone_index(previous) if previous is not None else faiss.IndexFlatIP(matrix.shape[1])
            index.add(matrix)
            updated = storage.Snapshot({**items, key: item}, chunks + additions, index)
            self._publish(updated)
        return item

    def retrieve(self, question, vector, k=5, threshold=0.30):
        items, chunks, index = self._state
        if index is None:
            return []
        scores, ids = index.search(unit([vector]), len(chunks))
        words = terms(question)
        hits = []
        for cosine, idx in zip(scores[0], ids[0]):
            key, number, text, tokens = chunks[idx]
            coverage = len(words & tokens) / max(1, len(words))
            score = .68 * float(cosine) + .32 * coverage
            if score >= threshold:
                hits.append(dict(item_id=key, title=items[key]["title"], chunk=number,
                                 snippet=text, score=round(score, 4)))
        return sorted(hits, key=lambda h: -h["score"])[:k]
