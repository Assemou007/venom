# Mot de réveil « Hey Venom »

Venom écoute en continu un mot de réveil **local**, sans cloud : dis
« Hey Venom » et il passe en écoute. Le moteur par défaut est
[Vosk](https://alphacephei.com/vosk/), un petit modèle français d'environ
66 Mo qui tourne sur CPU.

## Installation

```bash
# Avec le paquet .deb : tout est déjà embarqué
venom setup

# Depuis les sources : voix + mot de réveil + application desktop
uv sync --extra desktop --extra voice --extra wake

# Ou séparément : télécharge le modèle Vosk français
uv run venom wake-setup

# Vérifie que tout est prêt
uv run venom doctor
```

Le modèle est installé dans :

```
~/.local/share/venom/models/vosk-model-small-fr-0.22/
```

Il n'est pas versionné dans le dépôt.

## Utilisation

```bash
# Application desktop : fenêtre Qt + écoute en continu
uv run venom-app

# Boucle vocale dans le terminal, sans fenêtre
uv run venom voice

# HUD circulaire web historique (optionnel)
uv run venom hud
```

Au démarrage, Venom attend « Hey Venom », joue un petit carillon, ouvre la
fenêtre, passe en écoute, transcrit, réfléchit, puis parle. Le HUD natif ou web
affiche l'état et réagit au niveau et à la tonalité de la voix.

Phrases de session :

- « au revoir », « bonne nuit », « tu peux partir » : Venom répond, masque la
  fenêtre et reste en veille, prêt pour le prochain « Hey Venom » ;
- « quitte Venom », « arrête-toi », « ferme Venom » : Venom répond puis arrête
  complètement l'application et libère le micro.

Le bouton **Parler** de la fenêtre (ou le menu du tray) déclenche une écoute
immédiate sans mot de réveil.

Pour tester sans parler devant le micro :

```bash
# WAV PCM 16 bits, mono ou stéréo
uv run venom wake-test --file /chemin/hey_venom.wav

# Test au micro
uv run venom wake-test --mic
```

## Configuration

```yaml
voice:
  wake_engine: vosk          # vosk | openwakeword | off
  wakeword_model: ""         # vide = modèle Vosk auto
  wakeword_phrases: ["hey venom", "venom"]
  wakeword_min_confidence: 0.6
```

- `wakeword_phrases` : phrases qui déclenchent le réveil. « Venom » seul est
  conservé par défaut, comme « Jarvis » dans Iron Man : plus naturel, un peu
  plus sensible aux faux positifs.
- `wakeword_min_confidence` : confiance minimale des mots reconnus par Vosk.
  Monte à 0,7–0,8 si tu as des déclenchements parasites ; descends à 0,4–0,5
  si Venom ne se réveille pas.
- `wakeword_model` : chemin vers un modèle Vosk alternatif (par exemple le
  modèle français complet, plus lourd et plus précis).
- `wake_engine: off` : désactive le réveil et repasse en push-to-talk
  (bouton **Parler** dans la fenêtre, ou Entrée dans le terminal).

## Comment ça marche

Vosk tourne en continu sur des blocs de 30 ms à 16 kHz. Au lieu de transcrire
tout le français, il utilise une **grammaire fermée** :

```
hey venom, venom, he venom, et venom, venin, [unk]
```

Cette contrainte est essentielle : sans elle, « Hey Venom » peut être transcrit
« avenant ». Avec elle, Vosk ne peut produire que ces phrases (ou `[unk]`), ce
qui réduit fortement les faux positifs. Les variantes `he`/`et` et `venin`
couvrent les erreurs fréquentes du modèle ; une petite distance d'édition
tolère une lettre d'écart sur les mots longs.

Le déclenchement arrive à la fin de l'énoncé, quand Vosk détecte un silence.
Compte environ 0,5 à 1 seconde entre la fin de « Hey Venom » et le carillon.

## Réglages et limites

- **Micro** : un micro proche de la bouche vaut mieux qu'un modèle plus gros.
  Évite les haut-parleurs forts pendant l'écoute.
- **Bruit ambiant** : télévision, musique et conversations peuvent déclencher
  « Venom ». Retire `"venom"` de `wakeword_phrases` pour exiger « Hey Venom ».
- **Pas de barge-in** : Venom n'écoute pas pendant qu'il parle. Il faut
  attendre la fin de sa réponse avant de le réveiller à nouveau.
- **Un seul processus audio** : ne lance pas `venom-app`, `venom voice` et
  `venom hud` en même temps sur le même micro. L'instance unique de
  l'application desktop réaffiche la fenêtre existante si tu la relances.
- **Modèle** : le petit modèle français privilégie la vitesse. Le modèle
  complet (`vosk-model-fr-0.22`, plus gros) peut être configuré via
  `wakeword_model` si tu as la RAM.
- **Confidentialité** : l'audio ne quitte jamais la machine.

## openWakeWord (optionnel)

Un modèle `.onnx` custom reste possible si tu en as un :

```bash
uv sync --extra wake-oww
```

```yaml
voice:
  wake_engine: openwakeword
  wakeword_model: ~/.local/share/venom/models/hey_venom.onnx
  wakeword_threshold: 0.5
```

L'entraînement d'un modèle custom demande un environnement séparé, Piper pour
générer des exemples positifs et négatifs, puis le notebook d'openWakeWord :
<https://github.com/dscripka/openWakeWord#training-new-models>. Ce n'est pas
nécessaire pour le mode Vosk.

## Dépannage

| Symptôme | Piste |
|---|---|
| `uv sync --extra wake` échoue | Vérifie Python 3.11–3.13 et la connexion PyPI. |
| `Modèle Vosk introuvable` | Lance `uv run venom wake-setup`. |
| Rien ne se passe au micro | `venom wake-test --mic`, puis vérifie `arecord -l` et le volume d'entrée. |
| Beaucoup de faux positifs | Monte `wakeword_min_confidence`, retire `"venom"` des phrases. |
| « Hey Venom » n'est pas reconnu | Baisse la confiance à 0,5, parle un peu plus lentement, teste avec `wake-test --file`. |
| Le HUD web reste muet | Lance `venom hud`, pas seulement `venom serve` : le serveur seul ne démarre pas la boucle vocale. Pour l'app normale, lance `venom-app`. |
| « Au revoir » quitte complètement | Vérifie que tu n'as pas dit une phrase de la liste « quitte Venom » ; « au revoir » seul masque la fenêtre et garde Venom en veille. |
