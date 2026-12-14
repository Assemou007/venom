# Sécurité

Venom est un assistant personnel qui peut lire des fichiers, lancer des
commandes en lecture seule, contrôler Home Assistant et écrire dans un
workspace. Ce document décrit ce qu'il protège — et ce qu'il ne protège pas.

## Modèle de menace

- **Exfiltration** : un LLM distant peut recevoir le contenu des outils. Avec
  Ollama, tout reste local. Avec Groq/OpenRouter, le contenu envoyé au modèle
  sort de la machine : ne lui donne pas de secrets.
- **Injection de prompt** : une page web ou un fichier peut contenir des
  instructions malveillantes. Le prompt système demande de les ignorer, mais
  aucun garde-fou n'est infaillible. Ne combine pas navigation web et outils
  destructifs dans la même session.
- **Commandes shell** : `run_shell` n'utilise pas de shell et filtre le binaire
  par allowlist. Une allowlist trop large annule cette protection.
- **Fichiers** : les chemins sont confinés au `workspace`. Les liens symboliques
  sont résolus avant vérification.
- **Réseau** : `fetch_url` refuse les adresses privées, loopback et link-local,
  et revalide chaque redirection.

## Bonnes pratiques

1. Garde `tools.allow_shell` sur une allowlist de lecture seule.
2. Pointe `tools.workspace` vers un dossier dédié, pas sur `~` si tu manipules
   des données sensibles.
3. Utilise un token Home Assistant dédié, non administrateur.
4. Ne mets jamais de mots de passe, tokens ou données bancaires dans la
   conversation ou la mémoire.
5. L'interface web n'a pas d'authentification : garde `server.host` sur
   `127.0.0.1` et n'expose pas le port.
6. Vérifie `venom doctor` après un changement de configuration.

## Signaler

Pour une vulnérabilité, n'ouvre pas d'issue publique : contacte le mainteneur
en privé (voir le profil GitHub) avec une reproduction minimale.
