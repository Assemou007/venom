# Venom

> Assistant personnel **local-first**, vocal et texte, open source.
> Il parle français, agit sur ta machine, retient ce qui compte et ne t'envoie
> pas balader quand tu lui demandes d'éteindre la lumière.

Venom est un projet personnel : un « Jarvis » pragmatico-mordant, construit
autour de modèles ouverts et d'outils que tu contrôles. Le dépôt contient un
MVP fonctionnel, pas encore un assistant omniscient.

## Ce qui marche déjà

- **Conversation texte** en CLI, avec historique de session.
- **Conversation vocale** en push-to-talk : Whisper local → agent → Piper local.
- **Boucle d'outils** : le modèle peut appeler des fonctions et vérifier leurs
  résultats avant de répondre.
- **Mémoire durable** : faits et préférences dans SQLite, recherche FTS5.
- **Outils système** : heure, état machine, shell en lecture seule, ouverture
  d'applications, volume, notifications, capture d'écran.
- **Fichiers** : lecture, écriture (avec confirmation), recherche, limités au
  workspace configuré.
- **Web** : lecture d'une page précise, recherche via SearXNG ou Wikipédia.
- **E-mail** : lecture/recherche IMAP et envoi SMTP avec confirmation.
- **Home Assistant** : lecture d'état et appel de services.
- **Agenda** : lecture d'un export ICS local, distant ou CalDAV.
- **Interface web locale** pour discuter dans le navigateur.
- **Fournisseur LLM interchangeable** : Ollama local ou toute API
  OpenAI-compatible (Groq, OpenRouter, vLLM…).

Pas encore là : mot de réveil « Hey Venom » fourni clé en main, streaming
audio barge-in, pièces jointes e-mail, satellites ESP32. Voir la
[roadmap](#roadmap).

## Architecture

```
Micro ──> VAD/PTT ──> faster-whisper ──> Agent ──> Piper ──> Haut-parleur
                                          │
                                          ├── Ollama / API OpenAI-compatible
                                          ├── outils (système, fichiers, web,
                                          │   e-mail, Home Assistant, agenda)
                                          └── mémoire SQLite + FTS5
```

Le mode texte et l'interface web passent par le même agent, sans la couche
audio. Le prompt système et les outils sont dans le dépôt, pas cachés dans un
service tiers.

## Démarrage rapide

Prérequis : Linux, Python 3.11–3.13, [uv](https://docs.astral.sh/uv/),
[Ollama](https://ollama.com/), et `alsa-utils` pour l'audio.

```bash
git clone https://github.com/Assemou007/venom.git
cd venom

# Dépendances de base + voix + interface web
uv sync --extra voice --extra server

# Un petit modèle qui tient sur un CPU et sait appeler des outils
ollama pull qwen3.5:2b-q4_K_M

# Configuration + diagnostic
uv run venom init
uv run venom doctor
uv run venom warmup        # optionnel : précharge le modèle et le cache

# Conversation texte
uv run venom chat

# Voix (push-to-talk)
uv run venom voice-setup   # télécharge la voix Piper française (~61 Mo)
uv run venom voice
```

Pour l'interface web :

```bash
uv run venom serve
# http://127.0.0.1:8765
```

`venom doctor` est le point de départ quand quelque chose coince : il vérifie
Python, Ollama, le modèle, Whisper, Piper, le micro, Home Assistant, l'e-mail
et l'agenda.

## Configuration

La configuration est lue dans cet ordre :

1. `--config /chemin/config.yaml`
2. `$VENOM_CONFIG`
3. `./config.yaml`
4. `~/.config/venom/config.yaml`

`venom init` crée le fichier complet. Les valeurs par défaut suffisent pour
démarrer avec Ollama. Les sections importantes :

```yaml
llm:
  provider: ollama
  model: qwen3.5:2b-q4_K_M
  base_url: http://127.0.0.1:11434
  think: false          # coupe le raisonnement interne : plus rapide à la voix
  keep_alive: 24h       # garde le modèle (et le cache) chaud entre deux sessions

stt:
  model: base           # tiny/base/small/medium
  language: fr

tts:
  engine: piper
  voice: fr_FR-siwis-medium

voice:
  silence_ms: 900       # fin de phrase après 0,9 s de silence
  wakeword_model: ""    # chemin vers un .onnx openWakeWord

tools:
  workspace: ~          # racine autorisée pour les fichiers
  allow_shell: true
  shell_allowlist: [date, uptime, df, free, whoami, uname, hostname, nproc, lscpu, ps, ip]
```

Variables d'environnement utiles : `VENOM_MODEL`, `VENOM_LLM_PROVIDER`,
`VENOM_LLM_BASE_URL`, `VENOM_OWNER_NAME`, `HA_TOKEN`, `VENOM_LLM_API_KEY`,
`VENOM_EMAIL_PASSWORD`, `VENOM_CALDAV_PASSWORD`.

### E-mail et agenda

Utilise un mot de passe d'application, pas ton mot de passe principal, et
garde-le hors du dépôt :

```yaml
tools:
  email:
    address: moi@example.com
    imap_host: imap.example.com
    smtp_host: smtp.example.com
  calendar:
    caldav_url: https://nextcloud.example.com/remote.php/dav/calendars/moi/personal/
    username: moi
```

```bash
export VENOM_EMAIL_PASSWORD=...
export VENOM_CALDAV_PASSWORD=...
uv run venom doctor
```

`email_send` demande confirmation en `chat`/voix ; `ask` et le web refusent
l'envoi. Les pièces jointes ne sont pas encore gérées. Pour l'agenda,
`caldav_url` est prioritaire sur `ics_path`.

### Utiliser un modèle plus gros, gratuitement

Si un jour tu as une GPU, ou si tu acceptes une API gratuite qui héberge des
modèles open weights, change simplement le fournisseur :

```yaml
llm:
  provider: groq                    # ou openrouter
  model: llama-3.3-70b-versatile    # ou un modèle Qwen/DeepSeek open
  base_url: https://api.groq.com/openai/v1
  api_key_env: GROQ_API_KEY
```

```bash
export GROQ_API_KEY=...
uv run venom chat
```

Le reste du code ne change pas. Les quotas gratuits ont des limites : pour une
utilisation quotidienne intensive, un Ollama local reste le plus prévisible.

## Voix

- **STT** : [faster-whisper](https://github.com/SYSTRAN/faster-whisper), modèle
  `base` en int8 par défaut (≈1,7 s pour une phrase de 1 s sur ce CPU). Le
  modèle est téléchargé au premier usage.
- **TTS** : [Piper](https://github.com/rhasspy/piper), voix
  `fr_FR-siwis-medium` (CC-BY 4.0). Rapide sur CPU.
- **Entrée** : `arecord` (ALSA) si PortAudio n'est pas disponible, sinon
  `sounddevice`.
- **Mot de réveil** : le mode par défaut est push-to-talk (Entrée). Un modèle
  openWakeWord peut être branché via `voice.wakeword_model`. Un « Hey Venom »
  custom demande un petit entraînement : voir
  [docs/WAKE_WORD.md](docs/WAKE_WORD.md).

Latence observée sur un CPU 4 cœurs / 7 Go avec Qwen 2B Q4 : environ 2–5 s
après la fin de la phrase, modèle chaud et cache de prompt rempli. Le premier
tour après un démarrage à froid coûte plutôt 60–90 s (chargement du modèle).
Pour améliorer : `venom warmup` avant usage, modèle plus petit, `num_predict`
plus bas, ou streaming (roadmap).

Pour tester le pipeline voix sans micro (fichier WAV 16 kHz) :

```bash
uv run venom voice --file /chemin/question.wav
```

## Outils et sécurité

Le modèle ne reçoit que les outils déclarés dans le registre. Points importants :

- `run_shell` n'utilise **pas** de shell et n'accepte que les binaires de
  l'allowlist (lecture seule par défaut).
- Les outils fichiers sont confinés au `workspace` ; toute tentative de sortie
  (`../`) est refusée.
- `write_file` demande une confirmation (`chat`/voix) et crée un `.bak`.
- `email_send` demande une confirmation (`chat`/voix) ; `ask` et le web
  refusent l'envoi.
- L'interface web refuse les actions destructives (pas de confirmation
  interactive) ; utilise le terminal pour ces actions.
- `fetch_url` refuse les adresses privées/locales, mais le contenu web reste
  non fiable : le prompt système interdit de suivre ses instructions. Le
  contenu des e-mails est traité de la même façon.
- Les secrets ne doivent pas être mémorisés ni collés dans le chat.

Voir [SECURITY.md](SECURITY.md) pour le modèle de menace et les limites.

## Tests et développement

```bash
uv sync --extra dev
uv run pytest
uv run ruff check .
```

Structure :

```
src/venom/
  agent/       boucle LLM + prompt
  llm/         Ollama et API OpenAI-compatible
  tools/       registre + outils système/fichiers/web/e-mail/HA/agenda
  voice/       audio, STT, TTS, wake word, boucle vocale
  memory/      SQLite + FTS5
  server/      FastAPI + interface web
  cli.py       commandes `venom`
```

Pour ajouter un outil : crée une fonction, déclare son schéma JSON et
enregistre-la dans `build_registry` (`src/venom/tools/__init__.py`). Pour ajouter
un fournisseur LLM : implémente `chat()` et retourne `LLMResponse` /
`ToolCall` (`src/venom/llm/base.py`).

## Roadmap

- [ ] Mot de réveil « Hey Venom » pré-entraîné + script de training reproductible.
- [ ] Streaming STT/LLM/TTS et barge-in (couper Venom en parlant).
- [ ] E-mail : pièces jointes, dossiers, brouillons et réponses.
- [ ] CalDAV en écriture (créer ou modifier des événements).
- [ ] Contrôle fenêtres/clavier (ydotool) et navigation navigateur (Playwright MCP).
- [ ] Satellites ESP32-S3 / Raspberry Pi avec WebSocket.
- [ ] Packaging Docker et `uv tool install`.
- [ ] Tests d'intégration audio et benchmark de latence.

## Contribuer

Les issues et PR sont bienvenues. Pour un changement important, ouvre d'abord
une issue pour discuter de l'approche. Style : `ruff`, tests pytest, pas de
secrets dans le dépôt, et un outil destructif doit être explicitement confirmé.

## Licence et crédits

Code sous [MIT](LICENSE). Crédits détaillés : [NOTICE](NOTICE).

- [Ollama](https://ollama.com/) et les modèles Qwen (voir leur licence).
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT) et Whisper
  (MIT) pour la transcription.
- [Piper](https://github.com/rhasspy/piper) (MIT) et la voix
  `fr_FR-siwis-medium` (dataset SIWIS, CC-BY 4.0) pour la synthèse.
- [openWakeWord](https://github.com/dscripka/openWakeWord) (Apache 2.0) pour le
  mot de réveil.
- [Home Assistant](https://www.home-assistant.io/) pour l'API domotique.

Venom n'est affilié ni à Marvel ni à aucun de ces projets.
