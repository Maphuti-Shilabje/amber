import os
import tempfile
import numpy as np
import pytest

# Use a temporary database for tests
temp_db = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
os.environ["AMBER_DB_PATH"] = temp_db.name

from backend.db import init_db, upsert_item, get_item, touch_item, delete_item, list_items, save_embedding, get_all_items
from backend.search import search_fts, hybrid_search, embed_text
from backend.config import EMBEDDING_MODEL
from fastapi.testclient import TestClient
from backend.app import app


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    init_db()
    yield
    if os.path.exists(temp_db.name):
        os.remove(temp_db.name)


def test_upsert_and_get():
    item_id = "test-1"
    upsert_item(
        item_id=item_id,
        item_type="command",
        title="Create Python venv",
        payload="python -m venv .venv && source .venv/bin/activate",
        context="Ubuntu 24.04",
        notes="Standard virtual environment activation command",
        tags="python,venv,virtualenv"
    )
    
    item = get_item(item_id)
    assert item is not None
    assert item["title"] == "Create Python venv"
    assert "source .venv/bin/activate" in item["payload"]
    assert item["use_count"] == 0


def test_fts_search():
    # Test exact and keyword matching
    results = search_fts("venv")
    assert len(results) >= 1
    assert results[0][0] == "test-1"

    # Test prefix matching
    results_prefix = search_fts("virt")
    assert len(results_prefix) >= 1


def _fake_topic_embed(text: str) -> np.ndarray:
    """Deterministic orthogonal topic vectors so hybrid vector tests run 100% offline."""
    low = text.lower()
    vec = np.zeros(384, dtype=np.float32)
    if any(k in low for k in ("python", "venv", "environment", "virtualenv")):
        vec[0] = 1.0
    elif any(k in low for k in ("coffee", "blueberry", "roaster", "beans", "ethiopian")):
        vec[1] = 1.0
    else:
        vec[2] = 1.0
    return vec


def test_hybrid_search_with_embeddings(monkeypatch):
    monkeypatch.setattr("backend.search.embed_text", _fake_topic_embed)

    # Insert another item for coffee site test
    coffee_id = "coffee-1"
    upsert_item(
        item_id=coffee_id,
        item_type="bookmark",
        title="Onyx Coffee Lab",
        payload="https://onyxcoffeelab.com",
        context="Roastery",
        source_url="https://onyxcoffeelab.com",
        notes="Artisan Ethiopian beans with blueberry notes and clean acidity",
        tags="coffee,roastery,ethiopian"
    )

    # Embed both items
    item1 = get_item("test-1")
    vec1 = _fake_topic_embed(f"{item1['title']}\n{item1['payload']}\n{item1['notes']}")
    save_embedding("test-1", EMBEDDING_MODEL, vec1.tobytes())

    item2 = get_item(coffee_id)
    vec2 = _fake_topic_embed(f"{item2['title']}\n{item2['payload']}\n{item2['notes']}")
    save_embedding(coffee_id, EMBEDDING_MODEL, vec2.tobytes())

    # Search for semantic query without direct keyword match in title
    results = hybrid_search("isolated python environment setup")
    assert len(results) > 0
    assert results[0]["id"] == "test-1"

    # Search for coffee query
    coffee_results = hybrid_search("blueberry roaster beans")
    assert len(coffee_results) > 0
    assert coffee_results[0]["id"] == "coffee-1"


def test_touch_and_delete():
    assert touch_item("test-1") is True
    item = get_item("test-1")
    assert item["use_count"] == 1

    assert delete_item("test-1") is True
    assert get_item("test-1") is None


def test_non_matching_query_returns_empty(monkeypatch):
    monkeypatch.setattr("backend.search.embed_text", _fake_topic_embed)
    # Searching for non-existent unrelated terms must return 0 results
    results = hybrid_search("quantum astronaut telescope moon")
    assert len(results) == 0

    results_oov = hybrid_search("xyzabc123nonexistent")
    assert len(results_oov) == 0


def test_export_and_import_api():
    client = TestClient(app)
    # Ensure export endpoint succeeds (defaults to v2, supports v1)
    res = client.get("/api/export")
    assert res.status_code == 200
    data = res.json()
    assert "items" in data
    assert data["version"] == 2
    assert data["total_items"] >= 0

    res_v1 = client.get("/api/export?version=1")
    assert res_v1.status_code == 200
    assert res_v1.json()["version"] == 1

    # Test importing a new item
    import_payload = {
        "version": 1,
        "items": [
            {
                "id": "imported-1",
                "type": "command",
                "title": "Imported Command",
                "payload": "echo 'amber import'",
                "notes": "Testing import flow",
                "tags": "test,import",
                "use_count": 5
            }
        ]
    }
    import_res = client.post("/api/import", json=import_payload)
    assert import_res.status_code == 200
    assert import_res.json()["imported"] == 1

    # Verify item was inserted and use_count was preserved
    imported_item = get_item("imported-1")
    assert imported_item is not None
    assert imported_item["title"] == "Imported Command"
    assert imported_item["use_count"] == 5

    # Export again to verify it now includes the imported item
    res2 = client.get("/api/export")
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["total_items"] >= 1
    ids = [i["id"] for i in data2["items"]]
    assert "imported-1" in ids


def test_smart_ingest_auto_inference():
    client = TestClient(app)
    
    # 1. URL / Bookmark auto-detection
    url_res = client.post("/api/ingest", json={
        "payload": "https://news.ycombinator.com/item?id=12345"
    })
    assert url_res.status_code == 200
    url_data = url_res.json()
    assert url_data["type"] == "bookmark"
    assert "news.ycombinator.com" in url_data["title"]
    item = get_item(url_data["id"])
    assert item["type"] == "bookmark"
    assert item["source_url"] == "https://news.ycombinator.com/item?id=12345"

    # 2. CLI Command auto-detection
    cmd_res = client.post("/api/ingest", json={
        "payload": "docker system prune -a --volumes -f"
    })
    assert cmd_res.status_code == 200
    cmd_data = cmd_res.json()
    assert cmd_data["type"] == "command"
    assert "docker system prune" in cmd_data["title"]

    # 3. Code Snippet auto-detection
    snippet_code = "def process_stream(data):\n    return [x.strip() for x in data]"
    snippet_res = client.post("/api/ingest", json={
        "payload": snippet_code
    })
    assert snippet_res.status_code == 200
    assert snippet_res.json()["type"] == "snippet"

    # 4. Highlight / Quote auto-detection
    quote_res = client.post("/api/ingest", json={
        "payload": '"Simplicity is prerequisite for reliability."'
    })
    assert quote_res.status_code == 200
    assert quote_res.json()["type"] == "highlight"


def test_scrape_endpoint():
    client = TestClient(app)

    # 404 for missing item
    res_404 = client.post("/api/items/non-existent-id/scrape")
    assert res_404.status_code == 404

    # 400 for item without valid URL
    item_id = "no-url-cmd"
    upsert_item(
        item_id=item_id,
        item_type="command",
        title="echo test",
        payload="echo 'hello world'"
    )
    res_400 = client.post(f"/api/items/{item_id}/scrape")
    assert res_400.status_code == 400

    # 200 for valid item with URL
    url_id = "bookmark-for-scrape"
    upsert_item(
        item_id=url_id,
        item_type="bookmark",
        title="Astral Docs",
        payload="https://docs.astral.sh",
        source_url="https://docs.astral.sh"
    )
    res_200 = client.post(f"/api/items/{url_id}/scrape")
    assert res_200.status_code == 200
    assert res_200.json()["status"] == "ok"



