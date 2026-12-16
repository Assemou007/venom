from venom.config import Config
from venom.tools.base import Tool, ToolRegistry
from venom.tools.files import build_file_tools
from venom.tools.system import build_system_tools


def registry_for(tmp_path):
    cfg = Config()
    cfg.tools.workspace = str(tmp_path)
    registry = ToolRegistry()
    for tool in build_file_tools(cfg.tools):
        registry.register(tool)
    for tool in build_system_tools(cfg.tools):
        registry.register(tool)
    return cfg, registry


def test_workspace_traversal_is_blocked(tmp_path):
    _cfg, registry = registry_for(tmp_path)
    result = registry.execute("read_file", {"path": "../etc/passwd"})
    assert "hors du workspace" in result


def test_read_and_write_inside_workspace(tmp_path):
    _cfg, registry = registry_for(tmp_path)
    assert "Fichier écrit" in registry.execute(
        "write_file",
        {"path": "notes/test.txt", "content": "bonjour"},
        confirm=lambda _question: True,
    )
    assert registry.execute("read_file", {"path": "notes/test.txt"}) == "bonjour"
    assert "test.txt" in registry.execute("list_files", {"path": "notes"})


def test_find_files_by_name_prefers_matching_names(tmp_path):
    _cfg, registry = registry_for(tmp_path)
    archives = tmp_path / "Archives"
    archives.mkdir()
    (archives / "facture-2025.pdf").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("une facture", encoding="utf-8")
    result = registry.execute("find_files", {"query": "facture"})
    assert "facture-2025.pdf" in result
    assert "Archives" in result
    assert "notes.txt" not in result
    assert "Aucun fichier" in registry.execute("find_files", {"query": "introuvable-xyz"})


def test_read_file_through_xdg_alias(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    (home / ".config").mkdir()
    (home / ".config" / "user-dirs.dirs").write_text(
        'XDG_DOCUMENTS_DIR="$HOME/Docs"\n', encoding="utf-8"
    )
    docs = home / "Docs"
    docs.mkdir()
    (docs / "notes.txt").write_text("bonjour", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    cfg = Config()
    cfg.tools.workspace = str(home)
    registry = ToolRegistry()
    for tool in build_file_tools(cfg.tools):
        registry.register(tool)
    assert registry.execute("read_file", {"path": "mes documents/notes.txt"}) == "bonjour"


def test_shell_allowlist(tmp_path):
    cfg, registry = registry_for(tmp_path)
    cfg.tools.allow_shell = True
    result = registry.execute("run_shell", {"command": "rm -rf /"})
    assert "non autorisée" in result

    result = registry.execute("run_shell", {"command": "date +%Y"})
    assert result.isdigit()


def test_confirmation_refusal(tmp_path):
    _cfg, registry = registry_for(tmp_path)
    result = registry.execute(
        "write_file",
        {"path": "refuse.txt", "content": "non"},
        confirm=lambda _question: False,
    )
    assert "Action annulée" in result
    assert not (tmp_path / "refuse.txt").exists()


def test_unknown_tool(tmp_path):
    _cfg, registry = registry_for(tmp_path)
    result = registry.execute("does_not_exist", {})
    assert "Outil inconnu" in result


def test_confirmation_tool_metadata():
    tool = Tool(
        name="danger",
        description="test",
        parameters={"type": "object", "properties": {}},
        func=lambda: "ok",
        requires_confirmation=True,
    )
    assert tool.schema()["function"]["name"] == "danger"
