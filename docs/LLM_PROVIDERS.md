# Fournisseurs LLM, clés API et abonnements

Venom sépare deux choses :

- le **LLM** qui réfléchit et choisit les outils (local ou en ligne) ;
- la **voix** (Vosk, Whisper, Piper), toujours locale.

En ligne, seul le LLM sort de la machine : le prompt, les réponses et les
résultats d'outils transitent par le fournisseur choisi. Le micro et l'audio ne
sont jamais envoyés.

## Ce que Venom sait utiliser

| Fournisseur | Clé | Modèles | Remarques |
| --- | --- | --- | --- |
| **Ollama** | aucune | Qwen, Llama, Mistral, Gemma… | 100 % local, gratuit, plus lent sur CPU 4 cœurs |
| **OpenRouter** | `OPENROUTER_API_KEY` | GPT, Claude, Gemini, Llama, Qwen… | Une seule clé pour presque tout ; paiement à l'usage |
| **OpenAI** | `OPENAI_API_KEY` | GPT | Facturation API séparée de ChatGPT Plus |
| **Groq** | `GROQ_API_KEY` | modèles ouverts (Llama, GPT-OSS, Qwen) | Très rapide ; choisir un modèle avec *tool calling* |
| **Compatible OpenAI** | `VENOM_LLM_API_KEY` (ou aucune) | vLLM, LM Studio, LiteLLM… | Toute API `/v1/chat/completions` |

Claude n'a pas d'adaptateur natif dans Venom : l'API Anthropic n'est pas
compatible OpenAI. Pour utiliser Claude, passe par **OpenRouter**. Un
adaptateur Anthropic natif pourra être ajouté plus tard.

## ChatGPT Plus et Claude Pro ne donnent pas de clé API

C'est la confusion la plus courante :

- **ChatGPT Plus** (≈ 20 $/mois) est un abonnement à l'interface ChatGPT.
  L'API OpenAI est un produit distinct, facturé au token sur
  `platform.openai.com`. Un abonnement Plus ne fournit ni clé ni crédit API.
- **Claude Pro** est un abonnement à `claude.ai`. L'API Anthropic est facturée
  séparément sur `console.anthropic.com`. Claude Pro ne donne pas de clé API.

Les jetons OAuth récupérés dans le navigateur (session ChatGPT ou Claude) ne
sont pas une API publique. Les réutiliser est fragile, contraire aux conditions
d'utilisation et casserait à chaque changement côté fournisseur. Venom ne le
fait pas et ne promet pas d'OAuth pour ces abonnements.

Pour un usage programmatique, il faut donc :

1. une **clé API** OpenAI / Anthropic / Groq / OpenRouter ; ou
2. **OpenRouter**, qui centralise l'accès à GPT et Claude avec une seule clé ;
3. un modèle **local Ollama** si le coût ou la confidentialité prime.

## Configurer une clé dans Venom

### Application desktop

1. Ouvre **Réglages** (icône de l'app ou menu du tray).
2. Choisis le **Fournisseur**, vérifie l'**URL** et le **Modèle**.
3. Colle la **Clé API**, puis **Lister** pour vérifier que le fournisseur
   répond et proposer ses modèles.
4. Enregistre : Venom propose de redémarrer pour appliquer.

La clé part dans le trousseau système (GNOME Keyring, KWallet…) sous le service
`venom`. Elle n'est jamais écrite dans `config.yaml`. Sans trousseau, exporte la
variable d'environnement du fournisseur avant de lancer Venom.

### Ligne de commande

```bash
uv run venom setup          # guide interactif, clé masquée
uv run venom doctor         # vérifie la clé, l'URL et le modèle
```

Ou à la main dans `~/.config/venom/config.yaml`, sans jamais y mettre la clé :

```yaml
llm:
  provider: openrouter
  model: openai/gpt-4o-mini
  base_url: https://openrouter.ai/api/v1
  api_key_env: OPENROUTER_API_KEY
```

Puis, si le trousseau n'est pas disponible :

```bash
export OPENROUTER_API_KEY=sk-or-...
```

## Choisir un modèle

- **Voix rapide sur CPU** : Ollama avec un modèle 2–4 B quantifié Q4, ou Groq
  pour une latence réseau faible.
- **Outils fiables** : privilégie un modèle qui déclare le *tool calling*
  (`openai/gpt-oss-20b` chez Groq, GPT-4o-mini/GPT-4.1-mini chez OpenAI, les
  modèles récents chez OpenRouter).
- **Confidentialité** : Ollama local, ou un fournisseur dont la politique de
  rétention te convient.
- **Coût** : une clé API est facturée au token ; les abonnements ChatGPT Plus
  et Claude Pro ne réduisent pas cette facture.

Le fichier `config.example.yaml` et `venom setup` restent la référence pour les
valeurs par défaut.
