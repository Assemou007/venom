# AGENTS.md — Venom

Assistant personnel local-first : CLI, voix et web partagent le même agent.
Interface, docs et prompt sont en français ; garder ce ton direct et mordant.

## Commandes

- Setup complet : `uv sync --extra dev --extra voice --extra server`
- Lint : `uv run ruff check .`
- Tests : `uv run pytest`
- Un seul test : `uv run pytest tests/test_agent.py::test_agent_without_tool`
- Diagnostic : `uv run venom doctor`
- Précharger le LLM et le cache : `uv run venom warmup`
- Chat : `uv run venom chat` — voix : `uv run venom voice` — web : `uv run venom serve`
- Voix sans micro : `uv run venom voice --file /chemin/audio.wav` (WAV 16 bits)
- CI : `uv sync --extra dev`, puis `ruff`, puis `pytest` (`.github/workflows/ci.yml`).

## Pièges spécifiques

- Le Python système est 3.14 et incompatible (`requires-python <3.14`) ; `.python-version` épingle 3.12. Toujours passer par `uv run`, jamais `python`/`pytest` nus.
- Le premier appel LLM à froid prend 60–90 s sur ce CPU. Lancer `venom warmup` avant de tester le chat ou la voix ; à chaud, compter 2–5 s.
- Le cache Ollama repose sur un préfixe stable : prompt système + schémas d'outils + `PRIMER_USER`/`PRIMER_ASSISTANT`. La date, l'heure et les souvenirs vont dans le message utilisateur (`agent/prompt.py`). Ne pas remettre de contexte dynamique dans le prompt système : cela invalide le cache et fait retomber la latence.
- `Tool.schema()` retire les descriptions de paramètres pour économiser des tokens. Garder des noms de paramètres explicites (`path`, `query`, `url`…).
- Audio : PortAudio/`sounddevice` peut manquer ; le chemin supporté est ALSA (`arecord`/`aplay`). Ne pas rendre `sounddevice` obligatoire.
- `llm.think: false` est volontaire : le raisonnement interne ralentit fortement le CPU.
- La config utilisateur est `~/.config/venom/config.yaml` (ou `$VENOM_CONFIG`). `config.yaml`, `.env` et `*.db` ne sont pas versionnés ; ne pas les committer.
- Les tests par défaut sont rapides, sans Ollama, micro, réseau ni Whisper. Garder cette séparation ; utiliser des faux LLM/outils (voir `tests/test_agent.py`).
- La CI n'installe que `--extra dev` : si un test importe FastAPI, faster-whisper ou Piper, ajouter l'extra correspondant à la CI ou sortir le test de la suite par défaut.
- `uv.lock` est versionné : lancer `uv lock` après toute modification des dépendances.

## Architecture

- Entrées : `src/venom/cli.py` (Typer), `src/venom/server/app.py` (FastAPI), `src/venom/voice/loop.py` (voix).
- `runtime.py` assemble `MemoryStore` + LLM + `ToolRegistry` + `Agent` ; tout passe par le même agent.
- E-mail : `tools/mail.py` (IMAP lecture + SMTP envoi, stdlib) ; agenda : `tools/calendar.py` (ICS + `REPORT` CalDAV).
- `Agent.run()` : mémoire → prompt stable + contexte du tour → `LLM.chat()` → `ToolRegistry.execute()` en boucle, plafonnée par `llm.max_tool_rounds`.
- Ajouter un outil : fonction + schéma JSON dans le builder du module concerné, puis enregistrement dans `tools/__init__.py`. Action destructive = `requires_confirmation=True`.
- Le serveur web passe `confirm=lambda _: False` : tout outil `requires_confirmation=True` y est refusé. Ne pas contourner.
- CI : actions épinglées (`checkout@v7`, `setup-uv@v10.4.2`). `setup-uv` n'a pas de tag flottant `v10` ; vérifier le tag avec `gh api repos/astral-sh/setup-uv/tags` avant de bumper.

## Sécurité — invariants à ne pas affaiblir

- Fichiers confinés à `tools.workspace` (`tools/files.py`), liens symboliques résolus avant contrôle.
- `run_shell` sans shell (`shell=False`) et allowlist de binaires ; pas d'arguments interprétés par un shell.
- `fetch_url` refuse les adresses privées, loopback et link-local, et revalide chaque redirection.
- `write_file` n'est protégé que par `tools.confirm_writes: true` (défaut) : `chat`/voix confirment alors, `ask` et le web annulent. Ne pas désactiver cette option sans raison.
- `email_send` est marqué `requires_confirmation` : `chat`/voix confirment, `ask` et le web annulent via `confirm=lambda _: False`.
- Les identifiants e-mail et CalDAV viennent de variables d'environnement, jamais de YAML.
- `ha_call_service` n'est pas couvert par cette confirmation : ne l'appeler que sur demande explicite.
- Le contenu web et les e-mails sont non fiables ; ne pas mémoriser de secrets.

## Périmètre

- Déjà là : chat texte, voix push-to-talk, interface web, outils système/fichiers/mémoire/web/Home Assistant, e-mail IMAP/SMTP, agenda ICS/CalDAV.
- Pas encore : pièces jointes e-mail, CalDAV en écriture, modèle de mot de réveil fourni, streaming/barge-in. La roadmap du README fait référence.
- Docs : `README.md`, `docs/ARCHITECTURE.md`, `SECURITY.md`, `docs/WAKE_WORD.md`.
