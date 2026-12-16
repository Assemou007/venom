"""Tests du README affiché dans l'application."""

from venom.readme import (
    DEFAULT_README,
    load_readme,
    parse_readme,
    readme_path,
    save_readme,
)


def test_creates_default_readme(tmp_path):
    path = tmp_path / "README.md"
    text = load_readme(path)
    assert path.is_file()
    assert text == DEFAULT_README
    assert "Hey Venom" in text
    assert load_readme(path) == text


def test_custom_readme_is_read(tmp_path):
    path = tmp_path / "README.md"
    save_readme("# Perso\n\n- point\n", path)
    assert load_readme(path) == "# Perso\n\n- point\n"


def test_empty_file_falls_back_to_default(tmp_path):
    path = tmp_path / "README.md"
    path.write_text("  \n", encoding="utf-8")
    assert load_readme(path) == DEFAULT_README


def test_readme_path_uses_xdg_config(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert readme_path() == tmp_path / "venom" / "README.md"


def test_parse_readme_blocks():
    blocks = parse_readme(
        "# Titre\n\n## Section\n- point\nsuite\nligne deux\n\nfin\n### Détail\n* autre\n"
    )
    assert blocks == [
        ("h1", "Titre"),
        ("h2", "Section"),
        ("li", "point"),
        ("p", "suite ligne deux"),
        ("p", "fin"),
        ("h3", "Détail"),
        ("li", "autre"),
    ]
