"""Tests de la feuille de route persistée."""

from __future__ import annotations

from venom.roadmap import DEFAULT_ROADMAP, RoadmapItem, load_roadmap, save_roadmap


def test_creates_default_file(tmp_path):
    path = tmp_path / "roadmap.yaml"
    items = load_roadmap(path)
    assert path.is_file()
    assert len(items) == len(DEFAULT_ROADMAP)
    assert any(item.status == "done" for item in items)
    assert any(item.status == "todo" for item in items)


def test_roundtrip_and_status_validation(tmp_path):
    path = tmp_path / "roadmap.yaml"
    save_roadmap(
        [
            RoadmapItem("Conversation continue", "done", "Sans mot de réveil."),
            RoadmapItem("Streaming", "inconnu", "À venir."),
        ],
        path,
    )
    items = load_roadmap(path)
    assert items[0].label == "Conversation continue"
    assert items[0].status == "done"
    assert items[1].status == "todo"


def test_invalid_yaml_falls_back_to_default(tmp_path):
    path = tmp_path / "roadmap.yaml"
    path.write_text("items: [unclosed", encoding="utf-8")
    items = load_roadmap(path)
    assert len(items) == len(DEFAULT_ROADMAP)
