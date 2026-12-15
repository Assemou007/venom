# Application desktop Venom

Venom n'est plus un serveur web à lancer à la main : c'est une **application
Qt native** installable, avec un mot de réveil qui ouvre la fenêtre et un HUD
circulaire dessiné en `QPainter`.

## Décisions

- **Qt/PySide6**, pas de navigateur ni de moteur Chromium.
- **Un seul processus** : fenêtre, agent, mémoire, voix et tray.
- **Cycle veille/quitter** :
  - « Hey Venom » → carillon, fenêtre, écoute ;
  - « au revoir », « bonne nuit », « tu peux partir » → réponse, fenêtre
    masquée, Venom continue d'écouter ;
  - « quitte Venom », « arrête-toi », « ferme Venom » → réponse puis arrêt ;
  - fermeture/Échap → masqué dans la zone de notification ;
  - menu du tray → afficher, parler, régler, redémarrer, quitter.
- **Modèle** : Ollama local ou API compatible OpenAI (OpenRouter, Groq,
  OpenAI, vLLM/custom). Whisper, Vosk et Piper restent locaux ; le cloud ne
  reçoit que le texte du LLM et les résultats d'outils.
- **Clés API** dans le trousseau système (`keyring`), jamais dans le YAML.
- **Installation** : `.deb` Ubuntu, entrée de menu, autostart XDG,
  désinstallation via `apt`.

## Architecture

```
QApplication
├── VenomWindow
│   ├── HudWidget (QPainter : anneaux, waveform, particules)
│   ├── ChatService → Agent (thread de chat)
│   ├── SettingsDialog (fournisseur, modèle, clé, voix, autostart)
│   └── ConfirmationBroker (QMessageBox depuis un thread)
├── VoiceWorker (QThread)
│   └── VoiceLoop (Vosk → Whisper → Agent → Piper)
├── Tray + autostart + instance unique (QLocalServer)
└── Runtime partagé (SQLite, outils, mémoire)
```

- `desktop/app.py` : QApplication, instance unique, tray, câblage, arrêt.
- `desktop/window.py` : fenêtre, chat, états, raccourcis.
- `desktop/hud.py` : animation 20 fps en veille / 30 fps actifs, couche
  statique en cache, niveau/tonalité, états.
- `desktop/voice.py` : `VoiceWorker`, signaux Qt, confirmation, arrêt.
- `desktop/services.py` : `LockedAgent`, `ChatService`,
  `ConfirmationBroker`.
- `desktop/settings.py` : réglages et écriture de la config.
- `voice/intents.py` : phrases de session strictes (pas de faux positif sur
  une question du type « comment quitter Venom ? »).
- `voice/loop.py` : intentions, push-to-talk, arrêt coopératif.

Le worker vocal publie des signaux Qt ; le HUD ne reçoit que des nombres et du
texte. Aucun audio brut ne quitte le processus.

## Installation et configuration

### Paquet

```bash
./packaging/build_deb.sh
sudo apt install ./dist/venom-assistant_0.2.1_amd64.deb
venom setup
```

Le `.deb` installe :

- `/opt/venom/` : bundle PyInstaller autonome (Python, Qt, Whisper, Vosk,
  Piper, espeak-ng) ;
- `/usr/bin/venom-app`, `/usr/bin/venom`, `/usr/bin/venom-setup` ;
- `/usr/share/applications/venom.desktop` et `venom-setup.desktop` ;
- `/usr/share/icons/hicolor/scalable/apps/venom.svg`.

Le bundle pèse environ 600 Mo décompressé. Les modèles Vosk/Piper/Whisper ne
sont pas dans le paquet : `venom setup` les télécharge dans
`~/.local/share/venom/`. Les données utilisateur (config, mémoire, modèles)
survivent à une désinstallation.

### `venom setup`

Assistant terminal unique, rejouable :

1. nom et prénom ;
2. Ollama local ou fournisseur en ligne (preset + URL + modèle listé) ;
3. clé API masquée → trousseau, avec repli `*_API_KEY` dans l'environnement ;
4. Whisper `tiny/base/small/medium`, Piper on/off, Vosk on/off ;
5. téléchargement du modèle Vosk et de la voix Piper ;
6. autostart `~/.config/autostart/venom.desktop` ;
7. sauvegarde atomique de `~/.config/venom/config.yaml` en mode `600`.

Les sections e-mail, agenda, Home Assistant et outils déjà présentes sont
conservées lors d'une reconfiguration.

## Temps de démarrage et RAM

- Qt natif, pas de Chromium : le HUD reste fluide sur 4 cœurs. Son timer
  d'animation (20 fps en veille, 30 fps actifs) est arrêté quand la fenêtre
  est masquée, et le glow/les anneaux sont cachés dans un pixmap.
- Whisper est chargé au premier tour vocal ; Vosk au démarrage du worker.
- Piper est chargé en Python à la première synthèse, puis réutilisé.
- Le worker vocal démarre après la construction de la fenêtre ; l'interface
  reste utilisable pendant le chargement.
- L'agent partagé est sérialisé : voix et chat ne lancent pas deux générations
  simultanées sur ce CPU.

## Tests

```bash
uv sync --extra dev --extra desktop --extra voice --extra wake
uv run pytest
```

- `tests/test_desktop.py` : rendu HUD, fenêtre, signaux (offscreen).
- `tests/test_voice_loop.py` : intentions, appels agent/TTS sans micro.
- `tests/test_wake.py` : normalisation Vosk, variantes du réveil, locale numérique.
- `tests/test_intents.py` : phrases de session.
- `tests/test_llm_catalog.py` : presets, listes de modèles, clé keyring, repli sans outils.
- `tests/test_config_save.py` : permissions, round-trip, autostart.

Vérification visuelle headless :

```bash
QT_QPA_PLATFORM=offscreen \
VENOM_DESKTOP_SCREENSHOT=/tmp/venom.png \
VENOM_DESKTOP_AUTOCLOSE_MS=2500 \
uv run venom-app --no-voice
```

## Dépannage

- `Expecting property name enclosed in double quotes` dans `venom.log` :
  Vosk a formaté ses nombres avec la locale de la session (`0,985` au lieu de
  `0.985`). `force_c_numeric_locale()` dans `voice/wake.py` force
  `LC_NUMERIC=C` avant chaque reconnaissance ; ne pas la retirer. QT peut
  réimposer `fr_FR` au démarrage, d'où l'appel dans `_recognizer()`.
- Erreur 400 « tool calling is not supported » : le modèle choisi n'expose
  pas les outils. `venom setup` privilégie désormais `openai/gpt-oss-20b` chez
  Groq et signale les modèles sans outils ; à défaut, Venom retente la requête
  sans outils (date, web, Home Assistant et agenda sont alors indisponibles).

## Limites connues

- Pas encore de streaming ni de barge-in : Venom n'écoute pas pendant qu'il
  parle.
- Le tray dépend de l'environnement GNOME/Wayland (extension AppIndicator).
  Sans tray, la fermeture de fenêtre quitte l'application ; la relance
  `venom-app` réaffiche l'instance unique.
- Une clé dans le trousseau peut demander un déverrouillage à l'ouverture de
  session ; sinon utiliser la variable d'environnement correspondante.
- Le bundle PyInstaller est spécifique à `amd64` et à la glibc de la machine
  de build ; pour une autre architecture ou une Ubuntu plus ancienne,
  reconstruis le paquet sur la cible ou dans un conteneur adapté.
