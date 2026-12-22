from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.ai import Answer
from backend.search import Library, splitter


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(main, "library", Library())
    monkeypatch.setattr(main.ai, "embed", AsyncMock(side_effect=lambda texts: [[1., 0.] for _ in texts]))
    monkeypatch.setattr(main.ai, "generate", AsyncMock(return_value=Answer(answer="Friday", sources=[1])))
    with TestClient(main.app) as client:
        yield client


def test_flow(api):
    assert api.post("/query", json={"question":"When?"}).json()["sources"] == []
    note = {"type":"note", "content":"Launch on Friday"}
    item = api.post("/ingest", json=note).json()
    assert api.get("/items").json() == [item]
    answer = api.post("/query", json={"question":"When is launch?"}).json()
    assert answer["answer"] == "Friday"
    source, = answer["sources"]
    assert (source["chunk"], source["snippet"], source["item_id"]) == (1, note["content"], item["id"])
    main.ai.generate.return_value = Answer(answer="Bogus", sources=[2])
    assert not api.post("/query", json={"question":"When?"}).json()["sources"]


def test_validation(api):
    for value in ["", "   "]:
        assert api.post("/query", json={"question":value}).json()["error"]["code"] == "validation"
    for url in ["file:///etc/passwd","http://127.0.0.1","http://[::1]/","https://192.168.0.1"]:
        assert api.post("/ingest", json={"type":"url","content":url}).status_code == 422
    assert api.get("/items").json() == []


def test_url(api, monkeypatch):
    monkeypatch.setattr(main, "extract_page", AsyncMock(return_value="Article text"))
    item = api.post("/ingest", json={"type":"url","content":"https://example.org"}).json()
    assert item["content"] == "Article text" and item["url"] == "https://example.org"


def test_overlap_and_threshold(api):
    parts = splitter.split_text("x"*1600)
    assert [len(s) for s in parts] == [1000,750]
    api.post("/ingest", json={"type":"note","content":"zebra"})
    assert main.library.retrieve("moon", [0,1]) == []
    assert main.library.retrieve("zebra", [0,1])[0]["score"] == .32
    assert main.library.retrieve("moon", [8,0])[0]["score"] == .68


def test_pending_note_survives_failure_and_restart(api, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "library", Library(tmp_path))
    note = {"type": "note", "content": "Note 1: Black Holes"}
    item = api.post("/ingest?defer_index=true", json=note).json()
    main.ai.embed.assert_not_called()
    path = f"/items/{item['id']}/index"
    main.ai.embed.side_effect = main.HTTPException(503, "Offline")
    assert api.post(path).status_code == 503
    main.library = Library(tmp_path)
    assert api.get("/items").json() == [item]
    assert item["chunks"] == 0
    main.ai.embed.side_effect = lambda texts: [[1., 0.]]
    assert api.post(path).json()["chunks"] == 1
    assert api.post(path).json()["chunks"] == 1
    assert len(Library(tmp_path).retrieve("Black Holes", [1., 0.])) == 1


def test_wikipedia_headers(monkeypatch):
    from backend.content import request_headers, URL
    page = URL("https://en.wikipedia.org/wiki/Periodic_table")
    assert request_headers(page)["User-Agent"].startswith("FolioKnowledgeInbox/")
    monkeypatch.setenv("WIKIPEDIA_CONTACT", "https://example.org/folio")
    assert "example.org/folio" in request_headers(page)["User-Agent"]
    assert "example.org/folio" not in request_headers(URL("https://en.wikipedia.org.example.net"))["User-Agent"]


def test_long_article(api, monkeypatch):
    text = "Hydrogen and helium are chemical elements. " * 2200
    monkeypatch.setattr(main, "extract_page", AsyncMock(return_value=text))
    response = api.post("/ingest", json={"type":"url","content":"https://en.wikipedia.org/wiki/Periodic_table"})
    assert response.status_code == 201
    assert response.json()["content"] == text
    assert main.ai.embed.call_count > 1
    assert all(len(call.args[0]) <= 64 for call in main.ai.embed.call_args_list)
