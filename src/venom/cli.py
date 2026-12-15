"""Interface en ligne de commande de Venom."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
import threading
import time
import webbrowser
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from venom import __version__
from venom.config import Config, data_dir, init_config, load_config
from venom.events import EventBus
from venom.llm.base import LLMError, ToolCall
from venom.llm.ollama import OllamaLLM
from venom.memory.store import MemoryStore
from venom.runtime import build_runtime

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Venom — assistant personnel vocal et texte, local-first.",
)
console = Console()

CONFIG_OPTION = typer.Option(
    None,
    "--config",
    "-c",
    help="Chemin du fichier de configuration YAML.",
)


def _load(config: Path | None) -> Config:
    return load_config(config)


def _confirm(question: str) -> bool:
    return typer.confirm(f"Confirmation requise : {question}", default=False)


def _print_tool(call: ToolCall) -> None:
    arguments = json.dumps(call.arguments, ensure_ascii=False)
    console.print(f"[dim]⚙ {call.name} {arguments}[/dim]")


@app.command()
def chat(
    config: Path | None = CONFIG_OPTION,
    session: str = typer.Option("cli", help="Nom de la session de conversation."),
) -> None:
    """Conversation texte interactive."""
    cfg = _load(config)
    runtime = build_runtime(cfg)
    console.print("[dim]Préchauffage du modèle et du cache d'outils…[/dim]")
    try:
        runtime.agent.warmup()
    except LLMError as exc:
        console.print(f"[yellow]{escape(str(exc))}[/yellow]")
    source = cfg.source or "valeurs par défaut (lance `venom init` pour personnaliser)"
    console.print(
        Panel.fit(
            f"[bold magenta]{cfg.name}[/] v{__version__}\n"
            f"Modèle : [cyan]{cfg.llm.model}[/] ({cfg.llm.provider})\n"
            f"Config : {source}\n"
            "Tape [bold]/help[/] pour les commandes, [bold]/quit[/] pour quitter.",
            border_style="magenta",
        )
    )

    while True:
        try:
            text = console.input("[bold cyan]Vous[/] › ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\nÀ bientôt.")
            return
        if not text:
            continue
        if text.startswith("/"):
            command = text.lower()
            if command in {"/quit", "/exit"}:
                console.print("À bientôt.")
                return
            if command in {"/help", "/?"}:
                console.print(
                    "[bold]/reset[/]  efface l'historique de la session\n"
                    "[bold]/memory[/] liste les souvenirs\n"
                    "[bold]/tools[/]  liste les outils\n"
                    "[bold]/config[/] affiche la configuration active\n"
                    "[bold]/quit[/]   quitte"
                )
                continue
            if command == "/reset":
                runtime.agent.reset(session)
                console.print("Historique effacé.")
                continue
            if command == "/memory":
                facts = runtime.store.all_facts(limit=100)
                if not facts:
                    console.print("Aucun souvenir.")
                for fact in facts:
                    console.print(f"• [cyan]{escape(fact['key'])}[/] : {escape(fact['value'])}")
                continue
            if command == "/tools":
                table = Table(title="Outils disponibles")
                table.add_column("Nom", style="cyan")
                table.add_column("Description")
                for tool in runtime.tools.describe():
                    table.add_row(tool["name"], tool["description"])
                console.print(table)
                continue
            if command == "/config":
                console.print(f"Config : {cfg.source or '(défauts)'}")
                console.print(f"Modèle : {cfg.llm.model} via {cfg.llm.provider}")
                console.print(f"Mémoire : {runtime.store.path}")
                continue
            console.print(f"Commande inconnue : {escape(text)}")
            continue

        try:
            answer = runtime.agent.run(
                text,
                session=session,
                confirm=_confirm,
                on_tool=_print_tool,
            )
        except LLMError as exc:
            console.print(f"[red]{escape(str(exc))}[/red]")
            continue
        except KeyboardInterrupt:
            console.print("\nInterrompu.")
            continue
        console.print(f"[bold magenta]{cfg.name}[/] › {escape(answer)}")


@app.command()
def ask(
    question: list[str] = typer.Argument(..., help="Question ou instruction."),
    config: Path | None = CONFIG_OPTION,
    session: str = typer.Option("ask", help="Nom de la session."),
) -> None:
    """Pose une question unique et affiche la réponse (script-friendly)."""
    cfg = _load(config)
    text = " ".join(question).strip()
    if not text:
        console.print("[red]Question vide.[/red]")
        raise typer.Exit(1)
    runtime = build_runtime(cfg)
    try:
        answer = runtime.agent.run(
            text,
            session=session,
            confirm=lambda _question: False,
            on_tool=_print_tool,
        )
    except LLMError as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc
    console.print(answer)


@app.command()
def init(
    config: Path | None = CONFIG_OPTION,
    force: bool = typer.Option(False, "--force", help="Écrase la configuration existante."),
) -> None:
    """Crée un fichier de configuration commenté."""
    path, created = init_config(config, force=force)
    if created:
        console.print(f"[green]Configuration créée :[/] {path}")
        console.print("Modifie-la puis lance `venom doctor`.")
    else:
        console.print(f"Configuration existante : {path}")
        console.print("Utilise `--force` pour l'écraser.")


@app.command()
def doctor(config: Path | None = CONFIG_OPTION) -> None:
    """Vérifie les dépendances, le modèle, l'audio et les intégrations."""
    cfg = _load(config)
    checks: list[tuple[str, str, str, bool]] = []

    def add(name: str, status: str, detail: str, critical: bool = False) -> None:
        checks.append((name, status, detail, critical))

    version = sys.version_info
    python_ok = (3, 11) <= version[:2] < (3, 14)
    add(
        "Python",
        "ok" if python_ok else "fail",
        f"{version.major}.{version.minor}.{version.micro} (requis : 3.11 à 3.13)",
        critical=True,
    )

    if cfg.source:
        add("Configuration", "ok", cfg.source)
    else:
        add("Configuration", "warn", "valeurs par défaut — lance `venom init`")

    try:
        data_dir().mkdir(parents=True, exist_ok=True)
        probe = data_dir() / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        add("Dossier de données", "ok", str(data_dir()))
    except OSError as exc:
        add("Dossier de données", "fail", str(exc), critical=True)

    provider = cfg.llm.provider.lower().strip()
    if provider == "ollama":
        llm = OllamaLLM(cfg.llm)
        models = llm.list_models()
        if not models:
            add(
                "Ollama",
                "fail",
                f"injoignable sur {cfg.llm.base_url} — lance `ollama serve`",
                critical=True,
            )
        elif cfg.llm.model not in models:
            add(
                "Modèle LLM",
                "warn",
                f"`{cfg.llm.model}` absent — lance `ollama pull {cfg.llm.model}`",
            )
        else:
            add("Ollama + modèle", "ok", f"{cfg.llm.model} sur {cfg.llm.base_url}")
    else:
        key = os.environ.get(cfg.llm.api_key_env, "")
        add(
            "Fournisseur LLM",
            "ok" if key else "fail",
            f"{provider} / {cfg.llm.model}"
            + ("" if key else f" — clé `{cfg.llm.api_key_env}` manquante"),
            critical=not bool(key),
        )

    if importlib.util.find_spec("faster_whisper"):
        add("STT (faster-whisper)", "ok", f"modèle {cfg.stt.model} (téléchargé au 1er usage)")
    else:
        add("STT (faster-whisper)", "warn", "absent — `uv sync --extra voice`")

    from venom.voice.tts import voice_paths

    binary = shutil.which("piper") or str(Path(sys.executable).with_name("piper"))
    model_path, _ = voice_paths(cfg.tts.voice)
    if not Path(binary).is_file():
        add("TTS (Piper)", "warn", "binaire absent — `uv sync --extra voice`")
    elif not model_path.is_file():
        add("TTS (Piper)", "warn", f"voix absente — `venom voice-setup` ({model_path})")
    else:
        add("TTS (Piper)", "ok", f"{cfg.tts.voice} / {model_path}")

    try:
        from venom.voice.audio import audio_backend, input_devices

        backend = audio_backend()
        if backend == "none":
            add("Audio", "warn", "aucun backend (arecord/sounddevice)", critical=False)
        else:
            first_line = input_devices().splitlines()[0] if input_devices() else backend
            add("Audio", "ok", f"{backend} — {first_line}")
    except Exception as exc:  # pragma: no cover - dépend du système
        add("Audio", "warn", str(exc))

    wake_engine = cfg.voice.wake_engine.strip().lower()
    if wake_engine in {"", "off", "none", "disabled"}:
        add("Mot de réveil", "warn", "désactivé — mode push-to-talk")
    elif wake_engine == "vosk":
        from venom.voice.wake import default_vosk_model_path, vosk_model_ready

        wake_model = (
            Path(cfg.voice.wakeword_model).expanduser()
            if cfg.voice.wakeword_model
            else default_vosk_model_path()
        )
        wake_ok = vosk_model_ready(wake_model)
        wake_dep = importlib.util.find_spec("vosk") is not None
        detail = str(wake_model)
        if not wake_ok:
            detail += " — `venom wake-setup`"
        if not wake_dep:
            detail += " — `uv sync --extra wake`"
        add("Mot de réveil", "ok" if wake_ok and wake_dep else "warn", detail)
    elif wake_engine in {"openwakeword", "openwake", "oww"}:
        wake_model = (
            Path(cfg.voice.wakeword_model).expanduser()
            if cfg.voice.wakeword_model
            else None
        )
        wake_ok = bool(wake_model and wake_model.is_file())
        wake_dep = importlib.util.find_spec("openwakeword") is not None
        detail = str(wake_model) if wake_model else "modèle .onnx non configuré"
        if wake_model and not wake_ok:
            detail += " — fichier introuvable"
        if not wake_dep:
            detail += " — `uv sync --extra wake-oww`"
        add("Mot de réveil", "ok" if wake_ok and wake_dep else "warn", detail)
    else:
        add("Mot de réveil", "warn", f"moteur inconnu : {cfg.voice.wake_engine}")

    missing = [
        name
        for name in ("rg", "xdg-open", "notify-send")
        if shutil.which(name) is None
    ]
    audio_tool = shutil.which("wpctl") or shutil.which("pactl")
    if not audio_tool:
        missing.append("wpctl/pactl")
    add(
        "Outils système",
        "ok" if not missing else "warn",
        "OK" if not missing else "manquants : " + ", ".join(missing),
    )

    if cfg.tools.home_assistant.base_url:
        token = os.environ.get(cfg.tools.home_assistant.token_env, "")
        add(
            "Home Assistant",
            "ok" if token else "warn",
            cfg.tools.home_assistant.base_url
            + ("" if token else f" — `{cfg.tools.home_assistant.token_env}` manquant"),
        )
    else:
        add("Home Assistant", "warn", "non configuré")

    email_cfg = cfg.tools.email
    if email_cfg.address and (email_cfg.imap_host or email_cfg.smtp_host):
        servers = []
        if email_cfg.imap_host:
            servers.append(f"IMAP {email_cfg.imap_host}")
        if email_cfg.smtp_host:
            servers.append(f"SMTP {email_cfg.smtp_host}")
        has_password = bool(os.environ.get(email_cfg.password_env, "").strip())
        detail = f"{email_cfg.address} — " + " / ".join(servers)
        if not has_password:
            detail += f" — `{email_cfg.password_env}` manquant"
        add("E-mail", "ok" if has_password else "warn", detail)
    elif email_cfg.address or email_cfg.imap_host or email_cfg.smtp_host:
        add("E-mail", "warn", "adresse ou serveur IMAP/SMTP manquant")
    else:
        add("E-mail", "warn", "non configuré")

    calendar_cfg = cfg.tools.calendar
    if calendar_cfg.caldav_url:
        need_password = bool(calendar_cfg.username.strip())
        has_password = bool(os.environ.get(calendar_cfg.password_env, "").strip())
        detail = calendar_cfg.caldav_url
        status = "ok"
        if need_password and not has_password:
            status = "warn"
            detail += f" — `{calendar_cfg.password_env}` manquant"
        add("Agenda CalDAV", status, detail)
    elif calendar_cfg.ics_path:
        calendar_path = calendar_cfg.ics_path
        exists = calendar_path.startswith("http") or Path(calendar_path).expanduser().is_file()
        add("Agenda ICS", "ok" if exists else "warn", calendar_path)
    else:
        add("Agenda", "warn", "non configuré")

    try:
        store = MemoryStore(cfg.memory.path)
        stats = store.stats()
        add(
            "Mémoire",
            "ok",
            f"{stats['facts']} souvenirs, {stats['messages']} messages — {stats['path']}",
        )
    except Exception as exc:
        add("Mémoire", "fail", str(exc), critical=True)

    workspace = Path(cfg.tools.workspace).expanduser()
    add(
        "Workspace",
        "ok" if workspace.is_dir() else "warn",
        str(workspace),
    )

    table = Table(title="Diagnostic Venom")
    table.add_column("Vérification", style="bold")
    table.add_column("État")
    table.add_column("Détail")
    icons = {"ok": "[green]OK[/green]", "warn": "[yellow]![/yellow]", "fail": "[red]X[/red]"}
    for name, status, detail, _critical in checks:
        table.add_row(name, icons.get(status, status), escape(detail))
    console.print(table)

    criticals = [check for check in checks if check[3] and check[1] == "fail"]
    if criticals:
        console.print("[red]Corrige les erreurs critiques avant de lancer Venom.[/red]")
        raise typer.Exit(1)
    console.print("[green]Prêt.[/green] Lance `venom chat` ou `venom voice`.")


@app.command("voice-setup")
def voice_setup(config: Path | None = CONFIG_OPTION) -> None:
    """Télécharge la voix Piper française (≈ 61 Mo)."""
    cfg = _load(config)
    from venom.voice.tts import download_voice

    try:
        model, config_path = download_voice(
            cfg.tts.voice, progress=lambda message: console.print(message)
        )
    except Exception as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc
    console.print(f"[green]Voix prête :[/] {model}")
    console.print(f"Config : {config_path}")


@app.command()
def speak(
    text: list[str] = typer.Argument(..., help="Texte à prononcer."),
    config: Path | None = CONFIG_OPTION,
) -> None:
    """Synthétise et joue un texte avec la voix configurée."""
    cfg = _load(config)
    from venom.voice.tts import TTSError, build_tts

    tts = build_tts(cfg.tts)
    if tts is None:
        console.print("TTS désactivé (`tts.engine: none`).")
        return
    try:
        tts.speak(" ".join(text))
    except TTSError as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc


@app.command()
def voice(
    config: Path | None = CONFIG_OPTION,
    once: bool = typer.Option(False, "--once", help="Un seul tour puis quitte."),
    file: Path | None = typer.Option(
        None, "--file", help="Teste le pipeline sur un WAV, sans micro."
    ),
) -> None:
    """Mode vocal : mot de réveil Vosk, ou push-to-talk si désactivé."""
    cfg = _load(config)
    try:
        from venom.voice.audio import audio_backend
        from venom.voice.loop import VoiceLoop
        from venom.voice.stt import WhisperSTT
        from venom.voice.tts import build_tts
        from venom.voice.wake import WakeError, build_wake_word
    except ImportError as exc:
        console.print(
            f"[red]Dépendances voix manquantes : {escape(str(exc))}[/red]\n"
            "Lance `uv sync --extra voice --extra wake`."
        )
        raise typer.Exit(1) from exc

    if file is None and audio_backend() == "none":
        console.print("[red]Aucun micro détecté (arecord ou sounddevice).[/red]")
        raise typer.Exit(1)

    runtime = build_runtime(cfg)
    stt = WhisperSTT(cfg.stt)
    tts = build_tts(cfg.tts)
    console.print("[dim]Préchauffage du modèle et du cache d'outils…[/dim]")
    try:
        runtime.agent.warmup()
    except LLMError as exc:
        console.print(f"[yellow]{escape(str(exc))}[/yellow]")
    wake = None
    if file is None and cfg.voice.wake_engine.strip().lower() not in {
        "",
        "off",
        "none",
        "disabled",
    }:
        try:
            wake = build_wake_word(cfg.voice)
        except WakeError as exc:
            console.print(f"[yellow]Mot de réveil indisponible : {escape(str(exc))}[/yellow]")
            console.print("[dim]Passage en push-to-talk.[/dim]")
    loop = VoiceLoop(cfg, runtime.agent, stt, tts, wake)
    if file is not None:
        loop.run_file(str(file))
        return
    loop.run(once=once)


@app.command("wake-setup")
def wake_setup(config: Path | None = CONFIG_OPTION) -> None:
    """Télécharge le modèle Vosk français (≈ 66 Mo)."""
    _load(config)
    from venom.voice.wake import install_vosk_model

    try:
        path = install_vosk_model(progress=lambda message: console.print(message))
    except Exception as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc
    console.print(f"[green]Mot de réveil prêt :[/] {path}")
    console.print("Lance `venom voice` ou `venom hud`.")


@app.command("wake-test")
def wake_test(
    config: Path | None = CONFIG_OPTION,
    file: Path | None = typer.Option(None, "--file", help="WAV 16 bits à tester."),
    mic: bool = typer.Option(False, "--mic", help="Écoute le micro."),
) -> None:
    """Teste la détection de « Hey Venom » sur un WAV ou au micro."""
    cfg = _load(config)
    if mic and file is not None:
        console.print("[red]Choisis `--file` ou `--mic`, pas les deux.[/red]")
        raise typer.Exit(1)
    if not mic and file is None:
        console.print("[red]Indique `--file` ou `--mic`.[/red]")
        raise typer.Exit(1)

    from venom.voice.wake import WakeError, build_wake_word

    try:
        wake = build_wake_word(cfg.voice)
    except WakeError as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc
    if wake is None:
        console.print("[red]Mot de réveil désactivé dans la configuration.[/red]")
        raise typer.Exit(1)

    try:
        if mic:
            console.print("Dis « Hey Venom »…")
            matched = wake.wait()
            transcripts: list[str] = []
        else:
            assert file is not None
            matched, transcripts = wake.detect_file(file)
    except Exception as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc

    for text in transcripts:
        console.print(f"[dim]Transcription : {escape(text)}[/dim]")
    if matched:
        console.print("[green]Mot de réveil détecté.[/green]")
        return
    console.print("[yellow]Aucun mot de réveil détecté.[/yellow]")
    raise typer.Exit(1)


@app.command()
def hud(
    config: Path | None = CONFIG_OPTION,
    open_browser: bool = typer.Option(
        True, "--open/--no-open", help="Ouvre le HUD dans le navigateur."
    ),
    once: bool = typer.Option(False, "--once", help="Un seul tour vocal puis quitte."),
) -> None:
    """Lance le HUD circulaire et l'écoute vocale dans le même processus."""
    cfg = _load(config)
    try:
        import uvicorn

        from venom.server.app import create_app
        from venom.voice.audio import audio_backend
        from venom.voice.loop import VoiceLoop
        from venom.voice.stt import WhisperSTT
        from venom.voice.tts import build_tts
        from venom.voice.wake import WakeError, build_wake_word
    except ImportError as exc:
        console.print(f"[red]Dépendances manquantes : {escape(str(exc))}[/red]")
        console.print("Lance `uv sync --extra voice --extra wake --extra server`.")
        raise typer.Exit(1) from exc

    if audio_backend() == "none":
        console.print("[red]Aucun micro détecté (arecord ou sounddevice).[/red]")
        raise typer.Exit(1)

    events = EventBus()
    server_app = create_app(cfg=cfg, events=events, voice=True)

    wake = None
    if cfg.voice.wake_engine.strip().lower() not in {"", "off", "none", "disabled"}:
        try:
            wake = build_wake_word(cfg.voice)
        except WakeError as exc:
            console.print(f"[yellow]Mot de réveil indisponible : {escape(str(exc))}[/yellow]")
            console.print("[dim]Le HUD reste utilisable, mais la voix passera par Entrée.[/dim]")

    def voice_worker() -> None:
        try:
            stt = WhisperSTT(cfg.stt)
            tts = build_tts(cfg.tts)
            VoiceLoop(
                cfg,
                server_app.state.runtime.agent,
                stt,
                tts,
                wake,
                events,
            ).run(once=once)
        except Exception as exc:  # noqa: BLE001 - affiché dans le HUD
            events.state("error", str(exc))
            console.print(f"[red]Erreur vocale : {escape(str(exc))}[/red]")

    threading.Thread(target=voice_worker, daemon=True).start()

    url_host = (
        "127.0.0.1"
        if cfg.server.host in {"", "0.0.0.0", "::"}
        else cfg.server.host
    )
    url = f"http://{url_host}:{cfg.server.port}"
    console.print(f"[green]HUD :[/] {url}")
    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        uvicorn.run(
            server_app,
            host=cfg.server.host,
            port=cfg.server.port,
            log_level="warning",
        )
    except KeyboardInterrupt:
        pass


@app.command()
def serve(
    config: Path | None = CONFIG_OPTION,
    host: str | None = typer.Option(None, help="Adresse d'écoute."),
    port: int | None = typer.Option(None, help="Port d'écoute."),
) -> None:
    """Lance le HUD et le serveur web, sans micro (chat texte)."""
    cfg = _load(config)
    try:
        import uvicorn
    except ImportError as exc:
        console.print("[red]FastAPI/uvicorn manquants : `uv sync --extra server`[/red]")
        raise typer.Exit(1) from exc

    if cfg.source:
        os.environ["VENOM_CONFIG"] = str(Path(cfg.source).resolve())
    console.print(f"Interface web : http://{host or cfg.server.host}:{port or cfg.server.port}")
    uvicorn.run(
        "venom.server.app:create_app",
        factory=True,
        host=host or cfg.server.host,
        port=port or cfg.server.port,
    )


@app.command()
def models(config: Path | None = CONFIG_OPTION) -> None:
    """Liste les modèles Ollama disponibles localement."""
    cfg = _load(config)
    if cfg.llm.provider.lower() != "ollama":
        console.print("Cette commande concerne le fournisseur Ollama.")
        return
    llm = OllamaLLM(cfg.llm)
    names = llm.list_models()
    if not names:
        console.print("[red]Ollama injoignable ou aucun modèle installé.[/red]")
        raise typer.Exit(1)
    table = Table(title="Modèles Ollama")
    table.add_column("Nom", style="cyan")
    for name in names:
        table.add_row(name)
    console.print(table)


@app.command()
def warmup(config: Path | None = CONFIG_OPTION) -> None:
    """Charge le modèle et remplit le cache de prompt Ollama."""
    cfg = _load(config)
    runtime = build_runtime(cfg)
    started = time.perf_counter()
    try:
        runtime.agent.warmup()
    except LLMError as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc
    elapsed = time.perf_counter() - started
    console.print(f"[green]Modèle prêt en {elapsed:.1f} s.[/green]")


@app.command()
def version() -> None:
    """Affiche la version."""
    console.print(f"Venom {__version__}")


if __name__ == "__main__":
    app()
