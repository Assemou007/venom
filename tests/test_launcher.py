"""Tests du lanceur d'applications et de l'ouverture de cibles XDG."""

from pathlib import Path

from venom.tools import launcher
from venom.tools.launcher import DesktopApp, _parse_entry, find_apps, open_target


def _desktop(directory: Path, name: str, body: str) -> Path:
    path = directory / f"{name}.desktop"
    path.write_text(
        "[Desktop Entry]\nType=Application\n" + body,
        encoding="utf-8",
    )
    return path


def test_desktop_entry_parsing_prefers_french_names(tmp_path):
    path = _desktop(
        tmp_path,
        "calc",
        "Name=Calculator\nName[fr]=Calculatrice\n"
        "GenericName[fr]=Calculatrice\nKeywords=calc;math;\n"
        "Exec=/usr/bin/true %U\n",
    )
    app = _parse_entry(path, "calc")
    assert app is not None
    assert app.name == "Calculatrice"
    assert app.generic == "Calculatrice"
    assert app.keywords == ("calc", "math")
    assert find_apps("calculatrice", apps=[app]) == [app]


def test_hidden_or_non_application_entries_are_ignored(tmp_path):
    hidden = _desktop(tmp_path, "hidden", "Name=Caché\nNoDisplay=true\nExec=/usr/bin/true\n")
    link = _desktop(tmp_path, "link", "Name=Lien\nType=Link\nExec=/usr/bin/true\n")
    assert _parse_entry(hidden, "hidden") is None
    assert _parse_entry(link, "link") is None


def test_english_desktop_names_match_french_synonyms(tmp_path):
    path = _desktop(
        tmp_path,
        "files",
        "Name=Files\nKeywords=folder;manager;nautilus;\nExec=/usr/bin/true\n",
    )
    app = _parse_entry(path, "files")
    assert app is not None
    assert find_apps("fichiers", apps=[app]) == [app]


def test_name_match_beats_desktop_id_match(tmp_path):
    chrome = DesktopApp(
        desktop_id="google-chrome",
        name="Google Chrome",
        generic="Navigateur Web",
        keywords=(),
        exec_line="/usr/bin/true",
        path=tmp_path / "chrome.desktop",
    )
    webapp = DesktopApp(
        desktop_id="chrome-abcdef-Default",
        name="GitHub",
        generic="",
        keywords=(),
        exec_line="/usr/bin/true",
        path=tmp_path / "github.desktop",
    )
    assert find_apps("chrome", apps=[chrome, webapp])[0] is chrome


def test_launch_strips_field_codes_without_shell(monkeypatch, tmp_path):
    app = DesktopApp(
        desktop_id="calc",
        name="Calculatrice",
        generic="",
        keywords=(),
        exec_line="env FOO=1 /usr/bin/true --flag %U",
        path=tmp_path / "calc.desktop",
    )
    calls: list[list[str]] = []
    monkeypatch.setattr(launcher.shutil, "which", lambda _name: None)
    monkeypatch.setattr(launcher, "_spawn", lambda argv: calls.append(argv) or True)
    assert "lancée" in launcher.launch_application(app)
    assert calls == [["/usr/bin/true", "--flag"]]


def test_launch_refuses_shell_command(monkeypatch, tmp_path):
    app = DesktopApp(
        desktop_id="bad",
        name="Mauvais",
        generic="",
        keywords=(),
        exec_line="sh -c 'touch /tmp/venom-pwned'",
        path=tmp_path / "bad.desktop",
    )
    monkeypatch.setattr(launcher.shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        launcher, "_spawn", lambda _argv: (_ for _ in ()).throw(AssertionError("ne doit pas lancer"))
    )
    assert "sans shell" in launcher.launch_application(app)


def test_open_target_rejects_non_http_scheme():
    assert "http" in open_target("ftp://example.com/fichier")


def test_open_target_refuses_executable(tmp_path):
    script = tmp_path / "script.sh"
    script.write_text("#!/bin/sh\ntrue\n", encoding="utf-8")
    script.chmod(0o755)
    assert "refusée" in open_target(str(script))


def test_open_target_resolves_xdg_alias(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    config = home / ".config"
    config.mkdir()
    (config / "user-dirs.dirs").write_text(
        'XDG_DOCUMENTS_DIR="$HOME/Docs"\n', encoding="utf-8"
    )
    docs = home / "Docs"
    docs.mkdir()
    opened: list[list[str]] = []
    monkeypatch.setattr(launcher.shutil, "which", lambda _name: "/usr/bin/xdg-open")
    monkeypatch.setattr(launcher, "_spawn", lambda argv: opened.append(argv) or True)
    assert "Ouvert" in open_target("mes documents")
    assert opened == [["xdg-open", str(docs)]]
