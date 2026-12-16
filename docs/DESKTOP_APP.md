# Application desktop Venom

Venom n'est plus un serveur web à lancer à la main : c'est une **application
Qt native** installable, avec un mot de réveil qui ouvre la fenêtre, une
conversation vocale continue et un HUD circulaire dessiné en `QPainter`.
L'interface desktop est **100 % vocale** : plus de chat ni de saisie texte.

## Décisions

- **Qt/PySide6**, pas de navigateur ni de moteur Chromium.
- **Un seul processus** : fenêtre, agent, mémoire, voix et tray.
- **Cycle veille/quitter** :
  - « Hey Venom » → carillon, fenêtre, écoute ;
  - après chaque réponse → Venom réécoute sans redemander le mot de réveil ;
  - « au revoir », « mets-toi en veille », « bonne nuit » → réponse, fenêtre
    masquée, Venom continue d'écouter ;
  - « quitte Venom », « arrête-toi », « ferme Venom » → réponse puis arrêt ;
  - une nouvelle prise de parole réaffiche la fenêtre si elle était masquée ;
  - fermeture/Échap → masqué dans la zone de notification ;
  - menu du tray → afficher, parler, régler, redémarrer, quitter.
- **Panneau droit à onglets** :
  - **README** par défaut : mode d'emploi concis affiché depuis
    `~/.config/venom/README.md` (créé au premier lancement, modifiable,
    rechargé automatiquement toutes les 2 s) ;
  - **ROADMAP** : feuille de route alimentée par
    `~/.config/venom/roadmap.yaml`, statuts Fait / En cours / À faire,
    rechargement automatique.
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
│   ├── SidePanel
│   │   ├── ReadmePanel → README.md (onglet par défaut, rechargement à chaud)
│   │   └── RoadmapPanel → roadmap.yaml (rechargement à chaud)
│   ├── SettingsDialog (fournisseur, modèle, clé, voix, autostart)
│   └── Confirmation QMessageBox (via VoiceWorker)
├── VoiceWorker (QThread)
│   └── VoiceLoop (Vosk → Whisper → Agent → Piper)
├── Tray + autostart + instance unique (QLocalServer)
└── Runtime partagé (SQLite, outils, mémoire)
```

- `desktop/app.py` : QApplication, instance unique, tray, câblage, arrêt.
- `desktop/window.py` : fenêtre, HUD, panneau latéral, états, raccourcis.
- `desktop/hud.py` : animation 20 fps en veille / 30 fps actifs, couche
  statique en cache, niveau/tonalité, états.
- `desktop/side.py` : panneau droit à onglets README / ROADMAP et bouton ↻.
- `desktop/readme.py` : rendu Qt du README (titres, puces, `code`).
- `desktop/roadmap.py` : panneau Qt de la feuille de route.
- `desktop/voice.py` : `VoiceWorker`, signaux Qt, confirmation, préchargement
  Whisper/Piper, arrêt.
- `desktop/services.py` : `LockedAgent` (un seul tour à la fois).
- `desktop/settings.py` : réglages et écriture de la config.
- `roadmap.py` : lecture/écriture YAML et feuille de route par défaut.
- `readme.py` : README par défaut, lecture/écriture atomique et découpage en blocs.
- `voice/intents.py` : phrases de session strictes (pas de faux positif sur
  une question du type « comment quitter Venom ? »).
- `voice/loop.py` : conversation continue, intentions, push-to-talk, arrêt
  coopératif.

Le worker vocal publie des signaux Qt ; le HUD ne reçoit que des nombres et du
texte. Aucun audio brut ne quitte le processus.

## Installation et configuration

### Paquet

```bash
./packaging/build_deb.sh
sudo apt install ./dist/venom-assistant_0.5.0_amd64.deb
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
4. Whisper `base-fr/tiny/base/small/medium`, Piper on/off, Vosk on/off ;
5. téléchargement du modèle Vosk et de la voix Piper ;
6. autostart `~/.config/autostart/venom.desktop` ;
7. sauvegarde atomique de `~/.config/venom/config.yaml` en mode `600`.

Les sections e-mail, agenda, Home Assistant et outils déjà présentes sont
conservées lors d'une reconfiguration.

## Temps de démarrage et RAM

- Qt natif, pas de Chromium : le HUD reste fluide sur 4 cœurs. Son timer
  d'animation (20 fps en veille, 30 fps actifs) est arrêté quand la fenêtre
  est masquée, et le glow/les anneaux sont cachés dans un pixmap.
- Whisper (`base-fr` par défaut, modèle français) et Piper sont préchargés en
  arrière-plan au démarrage du worker vocal ; Vosk est chargé au démarrage.
- Piper synthétise la réponse phrase par phrase pour commencer à parler plus
  tôt.
- Le worker vocal démarre après la construction de la fenêtre ; l'interface
  reste utilisable pendant le chargement.
- L'agent est sérialisé par `LockedAgent` : la voix ne lance pas deux
  générations simultanées sur ce CPU.

## Tests

```bash
uv sync --extra dev --extra desktop --extra voice --extra wake
uv run pytest
```

- `tests/test_desktop.py` : rendu HUD, fenêtre, onglets README/route (offscreen).
- `tests/test_readme.py` : README par défaut, parsing Markdown, chemin XDG.
- `tests/test_voice_loop.py` : conversation continue, appels agent/TTS sans micro.
- `tests/test_roadmap.py` : lecture/écriture YAML et statuts.
- `tests/test_stt.py` : alias Whisper et découpage TTS.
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
