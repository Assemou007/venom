from venom.memory.store import MemoryStore


def make_store(tmp_path):
    return MemoryStore(tmp_path / "memory.db")


def test_facts_crud(tmp_path):
    store = make_store(tmp_path)
    store.set_fact("musique", "jazz et électro")
    store.set_fact("ville", "Paris")

    assert store.get_fact("musique") == "jazz et électro"
    assert len(store.all_facts()) == 2

    store.set_fact("musique", "rock progressif")
    assert store.get_fact("musique") == "rock progressif"

    results = store.search_facts("rock")
    assert results and results[0]["key"] == "musique"

    assert store.delete_fact("ville") is True
    assert store.delete_fact("ville") is False


def test_history_order_and_limit(tmp_path):
    store = make_store(tmp_path)
    store.add_message("s", "user", "un")
    store.add_message("s", "assistant", "deux")
    store.add_message("s", "user", "trois")

    history = store.history("s", limit=2)
    assert [item["content"] for item in history] == ["deux", "trois"]

    assert store.clear_session("s") == 3
    assert store.history("s") == []


def test_stats(tmp_path):
    store = make_store(tmp_path)
    store.add_message("a", "user", "hello")
    store.set_fact("langue", "français")
    stats = store.stats()
    assert stats["messages"] == 1
    assert stats["facts"] == 1
    assert stats["sessions"] == 1
