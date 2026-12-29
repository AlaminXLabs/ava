def test_own_index_search_and_deduplicate(tmp_path, monkeypatch):
    from ava import localsearch
    monkeypatch.setattr(localsearch, "HOME", tmp_path)
    monkeypatch.setattr(localsearch, "DB", tmp_path / "search.db")
    assert localsearch.add_page("https://example.org/a", "বাংলা Python Guide", "Python দিয়ে প্রোগ্রামিং শেখা")
    assert not localsearch.add_page("https://example.org/a", "বাংলা Python Guide", "Python দিয়ে প্রোগ্রামিং শেখা")
    rows = localsearch.search("Python")
    assert rows and rows[0][0] == "https://example.org/a"
    assert "Python" in rows[0][1]


def test_web_search_uses_only_local_index(monkeypatch):
    from ava.tools import web
    from ava import localsearch
    monkeypatch.setattr(localsearch, "search", lambda query, limit: [
        ("https://example.org", "Example", "A local indexed result", "2026-12-28")
    ])
    result = web.run({"action": "search", "query": "example"})
    assert "AVA SEARCH" in result
    assert "https://example.org" in result
    assert "duckduckgo" not in result.lower()


def test_web_open_does_not_save_by_default(monkeypatch):
    from ava.tools import web
    from ava import localsearch
    saved = []
    monkeypatch.setattr(web, "_fetch", lambda url: ("<html><title>Example</title><body>Hello</body></html>", url))
    monkeypatch.setattr(localsearch, "add_page", lambda *args: saved.append(args) or True)
    result = web.run({"action": "open", "url": "https://example.org"})
    assert "Hello" in result
    assert not saved


def test_web_open_can_explicitly_save(monkeypatch):
    from ava.tools import web
    from ava import localsearch
    saved = []
    monkeypatch.setattr(web, "_fetch", lambda url: ("<html><title>Example</title><body>Hello</body></html>", url))
    monkeypatch.setattr(localsearch, "add_page", lambda *args: saved.append(args) or True)
    result = web.run({"action": "open", "url": "https://example.org", "save": True})
    assert "saved to AVA's local index" in result
    assert saved


def test_research_default_is_ava_only():
    from ava.core.settings import NEW_DEFAULTS
    assert NEW_DEFAULTS["research"]["providers"] == ["ava-local-index"]


def test_migrates_legacy_fts_virtual_idx_without_altering_it(tmp_path, monkeypatch):
    import sqlite3
    from ava import localsearch
    monkeypatch.setattr(localsearch, "HOME", tmp_path)
    monkeypatch.setattr(localsearch, "DB", tmp_path / "search.db")
    c = sqlite3.connect(str(localsearch.DB))
    c.execute("create virtual table idx using fts5(url unindexed, title, body, fetched unindexed, tokenize='unicode61')")
    c.execute("insert into idx(url,title,body,fetched) values(?,?,?,?)", (
        "https://legacy.example/python", "Legacy Python Guide", "Python legacy knowledge", "2026-12-27 10:00:00"
    ))
    c.commit()
    c.close()

    assert "1 pages indexed" in localsearch.stats()
    rows = localsearch.search("Python")
    assert rows and rows[0][0] == "https://legacy.example/python"

    c = sqlite3.connect(str(localsearch.DB))
    legacy_type = c.execute("select type from sqlite_master where name='idx'").fetchone()[0]
    legacy_count = c.execute("select count(*) from idx").fetchone()[0]
    c.close()
    assert legacy_type == "table"
    assert legacy_count == 1


def test_rule_based_knowledge_extraction_is_source_linked(tmp_path, monkeypatch):
    from ava import localsearch, knowledge_extractor
    monkeypatch.setattr(localsearch, "HOME", tmp_path)
    monkeypatch.setattr(localsearch, "DB", tmp_path / "search.db")
    localsearch.add_page("https://example.org/guide", "Example Guide", "Python is a programming language used for many kinds of software development. It supports modules and reusable functions.")
    result = knowledge_extractor.extract()
    assert result["added"] >= 1
    rows = knowledge_extractor.search("Python")
    assert rows and rows[0][1] == "https://example.org/guide"


def test_smartfetch_does_not_persist_by_default(monkeypatch):
    from ava import smartfetch, localsearch
    monkeypatch.setattr(localsearch, "index_url", lambda url, store=True: (url, False, "Title", "A page body"))
    result = smartfetch.fetch("https://example.org", save=False)
    assert result["text"] == "A page body"
    assert result["saved"] is False


def test_search_api_refuses_non_loopback_bind():
    from ava import search_api
    import pytest
    with pytest.raises(ValueError):
        search_api.serve("0.0.0.0", 8765)


def test_duplicate_content_report(tmp_path, monkeypatch):
    from ava import localsearch
    monkeypatch.setattr(localsearch, "HOME", tmp_path)
    monkeypatch.setattr(localsearch, "DB", tmp_path / "search.db")
    localsearch.add_page("https://example.org/a", "Same", "Identical body text for duplicate detection.")
    localsearch.add_page("https://example.org/b", "Same", "Identical body text for duplicate detection.")
    assert localsearch.duplicates()


def test_smartfetch_clamps_max_chars_and_reports_truncation(monkeypatch):
    from ava import smartfetch, localsearch
    monkeypatch.setattr(localsearch, "index_url", lambda url, store=True: (url, False, "Title", "x" * 1000))
    result = smartfetch.fetch("https://example.org", save=False, max_chars="600")
    assert len(result["text"]) == 600
    assert result["truncated"] is True


def test_index_tool_exposes_fetch_and_duplicates(monkeypatch):
    from ava.tools import index
    from ava import smartfetch, localsearch
    monkeypatch.setattr(smartfetch, "fetch", lambda url, save=False: {"url": url, "title": "T", "saved": save, "text": "Body"})
    assert "Body" in index.run({"action": "fetch", "url": "https://example.org"})
    monkeypatch.setattr(localsearch, "duplicates", lambda limit=30: [])
    assert "no identical-content" in index.run({"action": "duplicates"})


def test_search_api_routes_fetch_and_bad_limit(monkeypatch):
    from ava.search_api import Handler
    # Exercise handler logic with a minimal fake request/response object.
    from urllib.parse import urlparse
    class Fake:
        path = "/search?q=python&limit=nope"
        headers = {}
        def _send(self, status, data): self.result = (status, data); return self.result
    fake = Fake()
    Handler.do_GET(fake)
    assert fake.result[0] == 400


def test_knowledge_search_ranks_newer_versioned_docs_and_deduplicates(tmp_path, monkeypatch):
    from ava import localsearch, knowledge_extractor
    monkeypatch.setattr(localsearch, "HOME", tmp_path)
    monkeypatch.setattr(localsearch, "DB", tmp_path / "search.db")
    old = "Python is a programming language used for many kinds of software development."
    new = "Python is a programming language used for many kinds of software development."
    localsearch.add_page("https://docs.example/python/2.7/", "Python 2.7 Guide", old)
    localsearch.add_page("https://docs.example/python/3.15/", "Python 3.15 Guide", new)
    knowledge_extractor.extract()
    rows = knowledge_extractor.search("Python programming", 10)
    assert rows
    assert rows[0][1] == "https://docs.example/python/3.15/"
    assert len([r for r in rows if r[0] == old]) == 1


def test_search_api_duplicates_route(monkeypatch):
    from ava.search_api import Handler
    class Fake:
        path = "/duplicates?limit=5"
        headers = {}
        def _send(self, status, data): self.result = (status, data); return self.result
    monkeypatch.setattr("ava.search_api.localsearch.duplicates", lambda limit: [("hash", 2, "https://a\nhttps://b")])
    fake = Fake()
    Handler.do_GET(fake)
    assert fake.result[0] == 200
    assert fake.result[1]["groups"][0]["urls"] == ["https://a", "https://b"]


def test_index_tool_is_registered_for_agent_web_toolset():
    from ava import tools, toolsets
    mod = tools.REGISTRY.get("index")
    assert mod is not None
    assert toolsets.toolset_of("index", mod) == "web"
    assert toolsets.usable("index", mod)[0]


def test_index_fetch_and_duplicates_are_allowed_actions():
    from ava.tools import index
    assert index.check({"action": "fetch"})[0] == "safe"
    assert index.check({"action": "duplicates"})[0] == "safe"



def test_jsonl_export_import_roundtrip(tmp_path, monkeypatch):
    from ava import localsearch
    monkeypatch.setattr(localsearch, "HOME", tmp_path / "home")
    monkeypatch.setattr(localsearch, "DB", tmp_path / "home" / "search.db")
    localsearch.add_page("https://example.org/a", "A title", "A useful Python page body.")
    archive = tmp_path / "backup.jsonl"
    assert localsearch.export_jsonl(archive) == 1
    # Import into a separate database, as if restoring on another device.
    monkeypatch.setattr(localsearch, "HOME", tmp_path / "restore")
    monkeypatch.setattr(localsearch, "DB", tmp_path / "restore" / "search.db")
    result = localsearch.import_jsonl(archive)
    assert result["added"] == 1
    assert localsearch.search("Python")


def test_import_rejects_oversized_backup(tmp_path):
    from ava import localsearch
    import pytest
    path = tmp_path / "large.jsonl"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="50 MB"):
        localsearch.import_jsonl(path, max_bytes=0)


def test_remove_page_also_removes_knowledge(tmp_path, monkeypatch):
    from ava import localsearch, knowledge_extractor
    monkeypatch.setattr(localsearch, "HOME", tmp_path)
    monkeypatch.setattr(localsearch, "DB", tmp_path / "search.db")
    url = "https://example.org/python"
    localsearch.add_page(url, "Python guide", "Python is useful for many software projects.")
    knowledge_extractor.extract()
    assert localsearch.remove_page(url)
    assert not localsearch.search("Python")
    assert not knowledge_extractor.search("Python")


def test_rebuild_fts_preserves_search_results(tmp_path, monkeypatch):
    from ava import localsearch
    monkeypatch.setattr(localsearch, "HOME", tmp_path)
    monkeypatch.setattr(localsearch, "DB", tmp_path / "search.db")
    localsearch.add_page("https://example.org/python", "Python guide", "Python indexing test content.")
    assert localsearch.rebuild_fts() == 1
    assert localsearch.search("Python")


def test_index_tool_requires_approval_for_remove():
    from ava.tools import index
    assert index.check({"action": "remove"})[0] == "ask"
