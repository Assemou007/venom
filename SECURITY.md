# Sécurité

Venom est un assistant personnel qui peut lire des fichiers, lancer des
commandes en lecture seule, contrôler Home Assistant, lire/envoyer des e-mails
et écrire dans un workspace. Ce document décrit ce qu'il protège — et ce qu'il
ne protège pas.

## Modèle de menace

- **Exfiltration** : un LLM distant (OpenRouter, Groq, OpenAI, custom) reçoit
  le prompt système, l'historique, le message courant et les résultats des
  outils. Whisper, Vosk et Piper restent locaux : aucun audio n'est envoyé au
  réseau. Avec Ollama, tout reste sur la machine. En ligne, ne lui donne pas
  de secrets.
- **Clés API** : stockées dans le trousseau système via `keyring` et jamais
  écrites dans `config.yaml` (mode `600`). En cas de trousseau indisponible,
  Venom se replie sur la variable d'environnement `*_API_KEY`. Une clé passée
  en variable d'environnement peut être lue par un autre processus de la même
  session utilisateur.
- **Injection de prompt** : une page web, un fichier ou un e-mail peut contenir
  des instructions malveillantes. Le prompt système demande de les ignorer,
  mais aucun garde-fou n'est infaillible. Ne combine pas lecture de contenu
  non fiable et outils destructifs dans la même session.
- **E-mail** : `email_send` demande confirmation en `chat`/voix et dans la
  fenêtre desktop ; `ask` et le web l'annulent. Les identifiants viennent de
  `VENOM_EMAIL_PASSWORD`, jamais du YAML. Les pièces jointes ne sont pas lues.
- **CalDAV** : les identifiants viennent de `VENOM_CALDAV_PASSWORD`. Une URL
  CalDAV configurée peut pointer vers le réseau local, contrairement à
  `fetch_url`.
- **Home Assistant** : `ha_call_service` agit directement, sans confirmation
  générique. Ne l'utilise que sur demande explicite.
- **Commandes shell** : `run_shell` n'utilise pas de shell et filtre le binaire
  par allowlist. Une allowlist trop large annule cette protection.
- **Fichiers** : les chemins sont confinés au `workspace`. Les liens symboliques
  sont résolus avant vérification.
- **Réseau** : `fetch_url` refuse les adresses privées, loopback et link-local,
  et revalide chaque redirection.
- **Micro** : le mot de réveil Vosk, Whisper et Piper tournent localement ;
  aucun audio n'est envoyé au réseau. Le HUD ne reçoit que l'état, le niveau et
  la tonalité, jamais l'audio brut. Dans l'application desktop, le mot de
  réveil écoute en continu tant que Venom tourne, y compris lorsque la fenêtre
  est masquée en veille : le menu de la zone de notification « Quitter » ou la
  phrase « quitte Venom » arrête complètement l'application et libère le micro.
- **Actions destructives** : dans la fenêtre desktop, `write_file` et
  `email_send` demandent une confirmation modale qui bloque le thread appelant ;
  le serveur web et `ask` refusent. Le mode vocal sans fenêtre demande
  confirmation oralement/au terminal.
- **Autostart** : `venom setup` et la fenêtre Réglages créent
  `~/.config/autostart/venom.desktop` qui lance Venom à l'ouverture de session.
  Désactive-le dans Réglages ou supprime ce fichier pour ne pas démarrer
  automatiquement.

## Bonnes pratiques

1. Garde `tools.allow_shell` sur une allowlist de lecture seule.
2. Pointe `tools.workspace` vers un dossier dédié, pas sur `~` si tu manipules
   des données sensibles.
3. Utilise un token Home Assistant dédié, non administrateur.
4. Pour l'e-mail et CalDAV, utilise des mots de passe d'application dédiés et
   garde-les dans l'environnement ou `.env`.
5. Ne mets jamais de mots de passe, tokens ou données bancaires dans la
   conversation ou la mémoire.
6. L'interface web optionnelle (`venom serve`/`venom hud`) n'a pas
   d'authentification : garde `server.host` sur `127.0.0.1` et n'expose pas le
   port. Elle peut lire les e-mails et l'agenda via l'agent. L'application
   desktop n'ouvre aucun port réseau pour son interface.
7. Vérifie `venom doctor` après un changement de configuration.
8. En mode en ligne, préfère une clé API dédiée et révocable, avec un quota
   limité, plutôt qu'une clé de compte principal.

## Signaler

Pour une vulnérabilité, n'ouvre pas d'issue publique : contacte le mainteneur
en privé (voir le profil GitHub) avec une reproduction minimale.
