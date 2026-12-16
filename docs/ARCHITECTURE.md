# Architecture

## Vue d'ensemble

Venom est un pipeline synchrone, volontairement simple à lire :

```
Desktop Qt / CLI / Web optionnel
      │
      ▼
   Agent.run()  ──> LLM.chat() ──> outil ? ──> ToolRegistry.execute()
      │                ▲                              │
      │                └──────── résultat ───────────┘
      ├── MemoryStore (historique + faits)
      └── prompt système stable + contexte du tour
```

Le LLM ne voit que les schémas des outils enregistrés. Il décide de les
appeler ; le registre exécute, renvoie une chaîne de caractères, et la boucle
recommence jusqu'à une réponse finale ou `llm.max_tool_rounds`.

## Modules

| Module | Rôle |
|---|---|
| `config.py` | Dataclasses, YAML, `.env`, chemins XDG, sauvegarde atomique |
| `llm/` | Interface `LLM`, Ollama, API OpenAI-compatible, presets et catalogue |
| `secrets.py` | Clés API dans le trousseau système (`keyring`) |
| `autostart.py` | Entrée XDG d'ouverture de session |
| `agent/` | Prompt stable, contexte du tour et boucle d'outils |
| `tools/` | Registre, schémas JSON, outils concrets (système, fichiers, applications, web, e-mail, ICS/CalDAV) |
| `memory/` | SQLite, messages par session, faits + FTS5 |
| `voice/` | Micro, VAD simple, Whisper, Piper, mot de réveil Vosk/openWakeWord, intentions, mesures audio |
| `desktop/` | Application Qt : fenêtre, HUD QPainter, README et feuille de route, réglages, worker vocal, tray |
| `events.py` | Bus thread-safe : états et niveaux audio vers le HUD web optionnel |
| `server/` | FastAPI optionnel, `/api/chat`, WebSocket `/api/events`, HUD canvas |
| `cli.py` | Commandes Typer/Rich, dont `venom setup` |

## Cycle d'un tour vocal

1. `VoskWakeWord.wait()` écoute en continu des blocs de 30 ms et reconnaît
   « Hey Venom » dans une grammaire fermée (ou `record_until_silence()` en
   push-to-talk). Un carillon confirme le réveil.
2. `record_until_silence()` calibre le bruit ambiant (~0,4 s), attend la parole,
   puis coupe après `voice.silence_ms` de silence.
3. `WhisperSTT.transcribe()` transcrit en français (modèle local).
4. `Agent.run()` ajoute le message utilisateur à la mémoire (préfixé par la
   date, l'heure et les souvenirs), puis boucle LLM/outils.
5. La réponse est stockée, affichée, puis synthétisée par Piper phrase par
   phrase (en Python) et jouée.
6. La boucle réécoute immédiatement, sans redemander le mot de réveil. Les
   phrases de session complètes (« au revoir », « mets-toi en veille »,
   « quitte Venom ») sont interceptées avant l'agent par `voice/intents.py`
   et émettent une action vers la fenêtre.

Whisper et Piper sont préchargés en arrière-plan au démarrage du worker. Le
premier chargement du LLM reste lent (téléchargement/chargement en RAM) ;
`llm.keep_alive` garde ensuite le modèle chaud.

## Application desktop

Le chemin par défaut est `venom-app` (Qt/PySide6) :

- `VoiceWorker` (QThread) exécute `VoiceLoop` et convertit ses événements en
  signaux Qt (`state_changed`, `audio_frame`, `transcript_ready`,
  `answer_ready`, `action_requested`, `confirm_requested`).
- `HudWidget.paintEvent()` redessine le cercle à partir de l'état, du niveau
  et de la tonalité lissés ; aucun WebSocket n'est nécessaire.
- `SidePanel` (panneau droit) ouvre par défaut le README d'utilisation
  (`~/.config/venom/README.md`), avec un onglet `RoadmapPanel` qui lit
  `~/.config/venom/roadmap.yaml` ; les deux se rechargent toutes les 2 s quand
  le fichier change. L'interface desktop reste vocale uniquement.
- `LockedAgent` sérialise les générations pour éviter deux tours simultanés.
- `VoiceWorker` gère la confirmation modale dans le thread graphique pour les
  outils destructifs, puis débloque la boucle vocale.
- `VoiceLoop` accepte un `confirm_callback`, un `action_callback` et un mode
  non-terminal. Après le réveil, il reste en conversation jusqu'à
  « au revoir » ou « mets-toi en veille ».
- L'instance unique passe par `QLocalServer` : relancer `venom-app` réaffiche
  la fenêtre existante.

## Événements et HUD web optionnel

Le serveur web reste un mode secondaire de développement. La boucle vocale et
le serveur tournent dans le même processus mais sur des threads différents.
`EventBus` sert de frontière :

```
voice/loop.py ──state()/audio()──> EventBus ──call_soon_threadsafe──> WebSocket
                                                                       │
                                                              /api/events
                                                                       ▼
                                                              HUD canvas
```

- **État** : `idle`, `wake`, `listening`, `transcribing`, `thinking`,
  `speaking`, `error`, avec un libellé pour le HUD.
- **Audio** : `level` (RMS normalisé) et `tone` (centroïde spectral 90–4000 Hz),
  calculés dans `voice/features.py` et publiés au plus toutes les 66 ms.
- Pendant la synthèse, `PiperTTS.speak(on_frame=...)` joue le WAV dans un thread
  et publie les niveaux au rythme de la lecture : le cercle suit les mots.
- Le HUD ne reçoit que des nombres et du texte, jamais l'audio brut.

Le serveur ne fait que diffuser : `venom serve` affiche le HUD sans micro,
`venom hud` ajoute la boucle vocale. Un client peut se reconnecter ; l'état
courant lui est envoyé à l'ouverture du WebSocket. L'application desktop
n'utilise pas ce chemin : elle consomme directement les signaux Qt.

## Cache de prompt

Le prompt système et les schémas d'outils sont **stables** d'un tour à l'autre.
La date, l'heure et les souvenirs changeants sont placés dans le message
utilisateur. Ollama peut ainsi réutiliser le cache de préfixe : après un
`venom warmup`, le coût d'évaluation du prompt tombe de plusieurs dizaines de
secondes à quelques dixièmes de seconde sur CPU.

Un petit échange fixe (`PRIMER_USER` / `PRIMER_ASSISTANT`) est inséré après le
prompt système pour compléter ce préfixe caché. Les descriptions de paramètres
des outils sont retirées des schémas envoyés au modèle : les noms de paramètres
suffisent et chaque token compte.

## Ajouter un outil

```python
from venom.tools.base import Tool

def build_meteo_tools(cfg) -> list[Tool]:
    def meteo(ville: str) -> str:
        return f"Il fait beau à {ville} (exemple)."

    return [
        Tool(
            name="meteo",
            description="Donne la météo d'une ville.",
            parameters={
                "type": "object",
                "properties": {"ville": {"type": "string"}},
                "required": ["ville"],
            },
            func=meteo,
        )
    ]
```

Puis dans `venom/tools/__init__.py`, ajoute les outils au registre. Pour une
action destructive, mets `requires_confirmation=True` et explique clairement la
portée dans la description.

## Ajouter un fournisseur LLM

Implémente le protocole `LLM` :

```python
class MonLLM:
    def chat(self, messages, tools=None) -> LLMResponse:
        ...
```

`messages` contient des `Message` (rôle, contenu, tool calls éventuels).
`tools` est une liste de schémas OpenAI `{"type": "function", ...}`. Retourne
`LLMResponse(content=..., tool_calls=[ToolCall(...)])`.

## Mémoire

- `messages` : historique par session, tronqué à `memory.history_limit`.
- `facts` : clé/valeur durable, injecté dans le contexte du tour.
- `facts_fts` : index FTS5 ; si SQLite n'a pas FTS5, la recherche retombe sur
  `LIKE`.

Les résultats d'outils ne sont pas rejoués dans l'historique : seule la réponse
finale est conservée. C'est un compromis pour garder un contexte court et
lisible ; un historique complet de traces pourra être ajouté plus tard.

## Sécurité

- Le shell est exécuté sans shell (`shell=False`) et filtré par allowlist.
- Les chemins fichiers sont résolus puis vérifiés contre le workspace, y
  compris les alias XDG (`mes documents`, `téléchargements`).
- `open_target` refuse les exécutables, scripts et fichiers `.desktop` ; le
  lanceur d'applications ne passe pas par un shell et se rabat sur `gio launch`
  ou un `Exec` nettoyé de ses codes de champ.
- Le web refuse les IP privées, loopback, link-local et les redirections vers
  ces adresses.
- Les écritures demandent confirmation en `chat`/voix ; `ask` et le web refusent.
- Les envois d'e-mail demandent confirmation en `chat`/voix ; `ask` et le web refusent.
- Le prompt système considère le contenu web et les e-mails comme non fiables.

Aucun de ces garde-fous n'est parfait face à un modèle compromis ou à une
injection de prompt sophistiquée. Pour un usage domestique, garde
`allow_shell` limité et ne donne pas de token Home Assistant admin.

## Performance

Cibles sur un CPU 4 cœurs / 7 Go :

| Étape | Ordre de grandeur |
|---|---|
| Mot de réveil Vosk (fin d'énoncé + silence) | 0,5–1 s |
| VAD / découpe de phrase | < 100 ms |
| Whisper `base` int8, phrase de 4 s | 1–2 s |
| LLM 2B Q4, réponse courte, cache chaud | 2–5 s |
| LLM 2B Q4, premier tour à froid | 60–90 s |
| Piper, phrase courte | 0,2–0,8 s |

Le streaming et le barge-in sont les prochains gros gains perceptibles.
