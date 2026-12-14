# Mot de réveil « Hey Venom »

Le dépôt ne fournit pas encore de modèle `hey_venom.onnx` pré-entraîné : un mot
de réveil custom demande un petit entraînement. En attendant, le mode vocal
fonctionne en push-to-talk (appuie sur Entrée).

## Pourquoi openWakeWord

- Open source (Apache 2.0), tourne sur CPU.
- Modèles ONNX légers, adaptés à un flux audio 16 kHz.
- Pipeline d'entraînement documenté, avec génération d'exemples synthétiques.

## Entraîner un modèle

1. Installe les dépendances d'entraînement dans un environnement séparé :

   ```bash
   uv venv .venv-wake --python 3.12
   source .venv-wake/bin/activate
   uv pip install openwakeword piper-tts numpy scipy
   ```

2. Génère des exemples positifs « hey venom » avec Piper (plusieurs voix,
   vitesses et bruits de fond), et des négatifs avec des phrases courantes.
   Le notebook d'entraînement d'openWakeWord est le point de départ :
   <https://github.com/dscripka/openWakeWord#training-new-models>.

3. Entraîne un petit modèle (les modèles openWakeWord font quelques Mo), puis
   exporte-le en `.onnx`.

4. Configure le chemin :

   ```yaml
   voice:
     wakeword_model: ~/.local/share/venom/models/hey_venom.onnx
     wakeword_threshold: 0.5
   ```

5. Installe le runtime :

   ```bash
   uv sync --extra wake
   uv run venom doctor
   uv run venom voice
   ```

## Réglages

- **Seuil** : 0,5 est un bon départ. Monte à 0,6–0,7 si tu as des faux positifs ;
  descends à 0,4 si Venom ne se réveille pas.
- **Faux positifs** : évite un mot trop court. « Hey Venom » (3 syllabes) est
  plus robuste que « Venom » seul.
- **Bruit** : un micro proche de la bouche et un VAD correct valent mieux qu'un
  modèle surdimensionné.
- **Confidentialité** : tout reste local, aucun audio n'est envoyé au cloud.

## Alternative provisoire

Utilise un modèle openWakeWord existant (« hey jarvis », « alexa ») pour tester
le pipeline, puis remplace-le par ton modèle. La configuration ne change pas.
