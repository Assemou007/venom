# Venom

> Assistant personnel **local-first**, vocal et texte, open source.
> Il parle français, agit sur ta machine, retient ce qui compte et ne t'envoie
> pas balader quand tu lui demandes d'éteindre la lumière.

Venom est un projet personnel : un « Jarvis » pragmatico-mordant, construit
autour de modèles ouverts et d'outils que tu contrôles. Le dépôt contient un
MVP fonctionnel, pas encore un assistant omniscient.

## Ce qui marche déjà

- **Application desktop native** (Qt/PySide6) : fenêtre, zone de notification,
  démarrage à l'ouverture de session, assistant de configuration terminal et
  interface **100 % vocale** avec README et feuille de route à droite.
- **Conversation texte** en CLI, avec historique de session. L'application
  desktop, elle, se pilote uniquement à la voix.
- **Conversation vocale continue** avec mot de réveil local « Hey Venom »
  (Vosk) ou push-to-talk : Whisper local → agent → Piper local. Après le
  réveil, plus besoin de répéter « Hey Venom » : Venom reste à l'écoute
  jusqu'à « au revoir » ou « mets-toi en veille ».
- **HUD circulaire natif** façon interface de science-fiction : anneaux,
  waveform et particules qui réagissent au niveau, à la tonalité et à l'état de
  Venom (écoute, réflexion, parole), sans navigateur ni moteur web.
- **Panneau droit à onglets** : le **README** d'utilisation s'affiche par
  défaut (`~/.config/venom/README.md`, modifiable et rechargé à chaud) ; la
  feuille de route Fait / En cours / À faire reste à un clic, alimentée par
  `~/.config/venom/roadmap.yaml`.
- **Cycle de vie vocal** : « Hey Venom » ouvre la fenêtre, « au revoir » ou
  « mets-toi en veille » la referme et remet Venom en veille, « quitte Venom »
  arrête l'application.
- **Boucle d'outils** : le modèle peut appeler des fonctions et vérifier leurs
  résultats avant de répondre.
- **Mémoire durable** : faits et préférences dans SQLite, recherche FTS5.
- **Outils système** : heure, état machine, shell en lecture seule, volume,
  notifications, capture d'écran.
- **Fichiers et applications** : recherche par nom, lecture, écriture (avec
  confirmation), ouverture de dossiers XDG (« mes documents »,
  « téléchargements ») et lancement d'applications `.desktop` sans shell.
- **Web** : lecture d'une page précise, recherche via SearXNG ou Wikipédia.
- **E-mail** : lecture/recherche IMAP et envoi SMTP avec confirmation.
- **Home Assistant** : lecture d'état et appel de services.
- **Agenda** : lecture d'un export ICS local, distant ou CalDAV.
- **Fournisseur LLM interchangeable** : Ollama local ou toute API
  OpenAI-compatible (OpenRouter, Groq, OpenAI, vLLM…). Les clés API vivent
  dans le trousseau système, jamais dans le YAML. Détails et différence avec
  ChatGPT Plus / Claude Pro : [docs/LLM_PROVIDERS.md](docs/LLM_PROVIDERS.md).
- **Interface web locale optionnelle** pour le développement.

Pas encore là : streaming audio barge-in, pièces jointes e-mail, satellites
ESP32. Voir la [roadmap](#roadmap).

## Architecture

```
        Fenêtre Qt native (HUD + feuille de route + réglages)
                                 │
                                 ▼
                       VoiceWorker (QThread)
                    réveil → Whisper → Piper
                                 │
                                 ▼
                             Agent.run()
                                 │
              ┌──────────────────┼──────────────────┐
              ▼                  ▼                  ▼
       Ollama / API       outils système      mémoire SQLite
       OpenAI-compat      fichiers, web…      + FTS5
```

La fenêtre et la voix tournent dans le même processus, mais la boucle
micro/LLM/TTS reste hors du thread graphique. L'`Agent` est sérialisé par un
verrou : une seule génération à la fois, historique de session commun.

Le serveur FastAPI reste disponible pour le développement (`venom serve`,
`venom hud`) mais n'est plus le chemin par défaut. Aucun navigateur n'est
nécessaire pour l'application desktop.

## Installation

### Paquet Ubuntu (.deb)

Le paquet embarque Python, Qt, Whisper, Vosk et Piper : rien à installer à la
main, hormis les bibliothèques audio système.

```bash
sudo apt install ./venom-assistant_0.5.0_amd64.deb
venom setup          # modèle, clé éventuelle, voix, réveil, autostart
```

Puis lance **Venom** depuis le menu ou tape `venom-app`. L'assistant de
configuration peut aussi être rouvert via le menu « Configurer Venom ».

### Depuis les sources

Prérequis : Linux, Python 3.11–3.13, [uv](https://docs.astral.sh/uv/),
[Ollama](https://ollama.com/) pour le mode local, et `alsa-utils` pour l'audio.

```bash
git clone https://github.com/Assemou007/venom.git
cd venom

uv sync --extra dev --extra desktop --extra voice --extra wake
ollama pull qwen3.5:2b-q4_K_M      # mode local

uv run venom setup                 # tout régler une fois, dans le terminal
uv run venom-app                   # fenêtre native + voix
```

`venom setup` installe le modèle Vosk, télécharge la voix Piper, configure le
démarrage automatique et enregistre la configuration dans
`~/.config/venom/config.yaml`. Il est rejouable sans perdre les autres
réglages (e-mail, agenda, Home Assistant…).

Pour le CLI seul : `uv run venom chat`, `uv run venom voice`.
Pour l'interface web historique : `uv sync --extra server --extra voice --extra wake`
puis `uv run venom hud`.

## Configuration

La configuration est lue dans cet ordre :

1. `--config /chemin/config.yaml`
2. `$VENOM_CONFIG`
3. `./config.yaml`
4. `~/.config/venom/config.yaml`

`venom setup` crée le fichier complet. Les valeurs par défaut suffisent pour
démarrer avec Ollama. La fenêtre **Réglages** permet de changer le fournisseur,
le modèle, la clé, la voix et le démarrage automatique sans éditer le YAML.
Les sections importantes :

```yaml
llm:
  provider: ollama          # ollama | openrouter | groq | openai | custom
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
  wake_engine: vosk     # vosk | openwakeword | off
  wakeword_model: ""    # vide = modèle Vosk auto ; sinon .onnx openWakeWord
  wakeword_phrases: ["hey venom", "venom"]
  wakeword_min_confidence: 0.6

tools:
  workspace: ~          # racine autorisée pour les fichiers
  allow_shell: true
  shell_allowlist: [date, uptime, df, free, whoami, uname, hostname, nproc, lscpu, ps, ip]
```

Variables d'environnement utiles : `VENOM_MODEL`, `VENOM_LLM_PROVIDER`,
`VENOM_LLM_BASE_URL`, `VENOM_OWNER_NAME`, `HA_TOKEN`, `VENOM_LLM_API_KEY`,
`VENOM_EMAIL_PASSWORD`, `VENOM_CALDAV_PASSWORD`. Les clés LLM sont lues
d'abord dans l'environnement, puis dans le trousseau système.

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

`email_send` demande confirmation en CLI (`chat`) ou à la voix ; `ask` et le
web refusent l'envoi. Les pièces jointes ne sont pas encore gérées. Pour
l'agenda, `caldav_url` est prioritaire sur `ics_path`.

### Utiliser un modèle en ligne

`venom setup` propose OpenRouter, Groq, OpenAI ou tout serveur compatible
OpenAI. La clé est demandée masquée puis stockée dans le trousseau système
(`keyring`) ; elle n'apparaît jamais dans `config.yaml`. La fenêtre Réglages
permet de changer de fournisseur et de lister les modèles disponibles.

Choisis de préférence un modèle qui déclare le *tool calling* (chez Groq,
`openai/gpt-oss-20b` par défaut). `venom setup` marque les modèles sans outils ;
Venom sait encore répondre sans eux, mais la date, le web, Home Assistant et
l'agenda deviennent indisponibles.

```yaml
llm:
  provider: openrouter
  model: openai/gpt-4o-mini
  base_url: https://openrouter.ai/api/v1
  api_key_env: OPENROUTER_API_KEY   # repli si le trousseau est indisponible
```

Sans trousseau (serveur sans session graphique), exporte la variable indiquée
par `setup` avant de lancer Venom. En ligne, le prompt, les réponses et les
résultats d'outils quittent la machine ; Whisper, Vosk et Piper restent
locaux. Les quotas gratuits ont des limites : pour un usage intensif, Ollama
local reste le plus prévisible.

**ChatGPT Plus et Claude Pro ne fournissent pas de clé API.** Ce sont des
abonnements aux interfaces web, facturés séparément de l'API. Pour Claude dans
Venom, utilise OpenRouter ; pour GPT, une clé API OpenAI ou OpenRouter. Les
jetons OAuth de session ne sont pas une API et ne sont pas pris en charge.
Guide complet : [docs/LLM_PROVIDERS.md](docs/LLM_PROVIDERS.md).

## Voix

- **STT** : [faster-whisper](https://github.com/SYSTRAN/faster-whisper), modèle
  `base-fr` en int8 sur 4 threads par défaut (variante française de `base`,
  même ordre de vitesse). Il est préchargé au démarrage du worker et
  téléchargé au premier usage.
- **TTS** : [Piper](https://github.com/rhasspy/piper), voix
  `fr_FR-siwis-medium` (CC-BY 4.0). Synthèse en Python dans le processus
  (Piper 1.9), rapide sur CPU, sans binaire externe à packager ; la réponse
  est synthétisée phrase par phrase pour parler plus tôt.
- **Entrée** : `arecord` (ALSA) si PortAudio n'est pas disponible, sinon
  `sounddevice`.
- **Mot de réveil** : [Vosk](https://alphacephei.com/vosk/) avec une grammaire
  fermée (`hey venom`, `venom`, variantes), modèle français de 66 Mo. C'est le
  mode par défaut ; lance `uv run venom wake-setup` une fois. Un modèle
  openWakeWord `.onnx` reste branchable via `voice.wake_engine: openwakeword`.
  Détails et réglages : [docs/WAKE_WORD.md](docs/WAKE_WORD.md).

Latence observée sur un CPU 4 cœurs / 7 Go avec Qwen 2B Q4 : environ 2–5 s
après la fin de la phrase, modèle chaud et cache de prompt rempli. Le premier
tour après un démarrage à froid coûte plutôt 60–90 s (chargement du modèle).
Pour améliorer : `venom warmup` avant usage, modèle plus petit, `num_predict`
plus bas, ou streaming (roadmap).

Pour tester le pipeline voix sans micro (fichier WAV 16 kHz) :

```bash
uv run venom voice --file /chemin/question.wav
uv run venom wake-test --file /chemin/hey_venom.wav
```

### Application desktop et HUD natif

L'application est une vraie fenêtre Qt : HUD circulaire à gauche, feuille de
route à droite, réglages, icône de notification et démarrage automatique.
Le HUD est dessiné en `QPainter` (aucun navigateur, aucun serveur HTTP dans
l'app) et anime :

- des **anneaux**, graduations, arcs et particules orbitales ;
- un **waveform radial** et un cœur lumineux pilotés par le **niveau RMS** et
  la **tonalité** (centroïde spectral), ~15 mesures par seconde ;
- des couleurs et vitesses propres aux états `idle`, `wake`, `listening`,
  `transcribing`, `thinking`, `speaking`, `error`.

Le panneau droit ouvre le **README** d'utilisation (`~/.config/venom/README.md`,
modifiable, rechargé toutes les deux secondes) ; l'onglet **ROADMAP** lit
`~/.config/venom/roadmap.yaml` de la même façon. Pas besoin de reconstruire le
paquet pour modifier l'un ou l'autre.

Cycle de vie :

| Phrase / action | Effet |
|---|---|
| « Hey Venom » | carillon, ouverture de la fenêtre, état `wake` puis écoute |
| après chaque réponse | Venom réécoute automatiquement, sans répéter le mot de réveil |
| « au revoir », « mets-toi en veille », « bonne nuit » | réponse courte, fermeture de la fenêtre, Venom reste en veille |
| « quitte Venom », « arrête-toi », « ferme Venom » | réponse courte puis arrêt complet |
| bouton **Parler** | écoute immédiate (push-to-talk), même sans mot de réveil |
| nouvelle prise de parole | réaffiche la fenêtre si elle était masquée |
| fermeture de la fenêtre / Échap | masque dans la zone de notification |
| menu de la zone de notification | afficher, parler, régler, redémarrer, quitter |

Détails de conception et de packaging : [docs/DESKTOP_APP.md](docs/DESKTOP_APP.md).

Le HUD web historique reste disponible pour le développement : `venom serve`
sert la page sans micro, `venom hud` ajoute la boucle vocale et ouvre le
navigateur. Il utilise `EventBus` et le WebSocket `/api/events`.

## Outils et sécurité

Le modèle ne reçoit que les outils déclarés dans le registre. Points importants :

- `run_shell` n'utilise **pas** de shell et n'accepte que les binaires de
  l'allowlist (lecture seule par défaut).
- Les outils fichiers sont confinés au `workspace` ; toute tentative de sortie
  (`../`) est refusée, y compris via un alias XDG.
- `open_target` ouvre les URL http(s), dossiers et fichiers, ou lance une
  application par son nom. Il refuse les fichiers exécutables, les scripts et
  les `.desktop`, et ne passe jamais par un shell.
- `write_file` demande une confirmation (dans la fenêtre ou en CLI) et crée un
  `.bak`.
- `email_send` demande une confirmation (voix ou CLI `chat`) ; `ask` et le web
  refusent l'envoi.
- La fenêtre desktop demande une confirmation modale pour les actions
  destructives ; l'interface web et `ask` les annulent.
- `fetch_url` refuse les adresses privées/locales, mais le contenu web reste
  non fiable : le prompt système interdit de suivre ses instructions. Le
  contenu des e-mails est traité de la même façon.
- Les secrets ne doivent pas être mémorisés ni collés dans le chat.

Voir [SECURITY.md](SECURITY.md) pour le modèle de menace et les limites.

## Tests et développement

```bash
uv sync --extra dev --extra desktop --extra voice --extra wake --extra server
uv run pytest
uv run ruff check .
```

Les tests Qt utilisent `QT_QPA_PLATFORM=offscreen` et `pytest.importorskip`. La CI
installe `--extra dev --extra desktop` ; les tests qui demandent Whisper, Vosk,
Piper ou le serveur sont ignorés si ces extras sont absents.

Structure :

```
src/venom/
  agent/       boucle LLM + prompt
  desktop/     application Qt, HUD QPainter, README, feuille de route, réglages, worker vocal
  llm/         Ollama, API OpenAI-compatible, presets et clés
  tools/       registre + outils système/fichiers/web/e-mail/HA/agenda
  voice/       audio, STT, TTS, mot de réveil, intentions, boucle
  roadmap.py   modèle de la feuille de route (YAML)
  readme.py    README par défaut et lecture/écriture du fichier affiché
  events.py    bus d'événements thread-safe vers le HUD web optionnel
  memory/      SQLite + FTS5
  server/      FastAPI, WebSocket /api/events, HUD canvas optionnel
  cli.py       commandes `venom`
packaging/     icône, launcher, spec PyInstaller, script .deb
```

Pour ajouter un outil : crée une fonction, déclare son schéma JSON et
enregistre-la dans `build_registry` (`src/venom/tools/__init__.py`). Pour ajouter
un fournisseur LLM : implémente `chat()` et retourne `LLMResponse` /
`ToolCall` (`src/venom/llm/base.py`).

## Roadmap

- [x] Mot de réveil « Hey Venom » local (Vosk) + HUD circulaire réactif.
- [x] Application desktop Qt native, tray, autostart, veille/quitter vocal.
- [x] Conversation continue après le réveil, sans répéter « Hey Venom ».
- [x] Interface 100 % vocale et feuille de route rechargée à chaud.
- [x] Panneau droit à onglets : README d'utilisation modifiable affiché par
  défaut, feuille de route conservée.
- [x] Modèle local Ollama ou en ligne (OpenRouter/Groq/OpenAI/custom),
  clés dans le trousseau.
- [x] Assistant `venom setup` et paquet `.deb` Ubuntu.
- [ ] Streaming STT/LLM/TTS et barge-in (couper Venom en parlant).
- [ ] E-mail : pièces jointes, dossiers, brouillons et réponses.
- [ ] CalDAV en écriture (créer ou modifier des événements).
- [ ] Contrôle fenêtres/clavier (ydotool) et navigation navigateur (Playwright MCP).
- [ ] Satellites ESP32-S3 / Raspberry Pi avec WebSocket.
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
  mot de réveil optionnel.
- [Vosk](https://alphacephei.com/vosk/) (Apache 2.0) et le modèle français
  `vosk-model-small-fr-0.22` pour le mot de réveil par défaut.
- [Home Assistant](https://www.home-assistant.io/) pour l'API domotique.

Venom n'est affilié ni à Marvel ni à aucun de ces projets.
