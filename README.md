# garde-installations

Un plugin pour Claude Code qui protège ton environnement : **aucun code tiers n'est installé sans audit complet et sans ton accord**, et tes projets sont vérifiés aux étapes clés.

Il réunit deux pièces qui se complètent :

- **Un hook** (`hooks/garde_installations.py`) qui intercepte les commandes et les écritures de fichiers qui installent ou exécutent du code venu d'ailleurs, et oblige Claude Code à te demander l'accord. C'est lui qui rend le contrôle obligatoire.
- **Un skill** (`skills/garde-installations/SKILL.md`) qui dit à Claude comment auditer : lire chaque fichier, puis te rendre un rapport en six points (données personnelles, portes dérobées, frais cachés, tokens, consignes qui changent son comportement, fiabilité de la source) avec un verdict.

## Ce que le hook surveille

| Catégorie | Exemples |
|---|---|
| Paquets | `npm/pnpm/yarn/bun install`, `pip install`, `uv add`, `pipx`, `conda`, `winget/choco/scoop install`, `Install-Module`, `cargo/go/gem/brew/apt install` |
| Exécution ponctuelle | `npx`, `uvx`, `pnpm dlx`, `bunx` |
| Claude | `claude plugin install`, `claude plugin marketplace add`, `claude mcp add` |
| Scripts téléchargés | `curl … \| sh`, `irm … \| iex`, `iex (…DownloadString…)` |
| Code récupéré | `git clone`, `gh repo clone`, `degit` |
| Persistance | `schtasks /create`, `Register-ScheduledTask`, services, `crontab` |
| Fichiers sensibles | écriture dans `~/.claude/skills`, `plugins`, `hooks`, `agents`, `commands`, `settings.json`, `~/.claude/CLAUDE.md`, `.mcp.json`, `claude_desktop_config.json` |

Les lectures (`ls`, `cat`, `pip list`, `npm test`…) ne déclenchent rien. Quand une action est repérée, Claude Code t'affiche une demande d'accord qui commence par `GARDE-INSTALLATIONS`. **Réponds non tant que Claude ne t'a pas présenté le rapport d'audit.**

## Vérifier la sécurité de tes projets

Le skill rappelle à Claude de vérifier tes projets aux moments qui comptent : avant un commit sensible, avant une publication, après l'ajout d'une dépendance. Il s'appuie sur la commande intégrée `/security-review` dans un dépôt git, et sur une liste de contrôle (secrets, injections, réseau, accès, dépendances, données privées dans ce qui part en public).

## Installation

Prérequis : Claude Code v2.1.295 ou plus récent, et **Python 3** accessible par la commande `python` (sous macOS ou Linux, remplace `python` par `python3` dans `hooks/hooks.json`).

**Comme plugin**, avec Claude Code en terminal :

```
/plugin marketplace add Jab-pnj/garde-installations
/plugin install garde-installations@garde-installations
```

Puis ouvre une nouvelle session. Pour vérifier : demande à Claude de lancer `pip install requests`, la demande d'accord `GARDE-INSTALLATIONS` doit apparaître (réponds non).

**Tester le hook** avant de l'installer :

```
python tests/test_garde.py
```

## Ce que fait le code, et ce qu'il ne fait pas

- Le hook n'utilise que la bibliothèque standard de Python (`json`, `re`, `sys`). Il ne fait aucun appel réseau, n'écrit aucun fichier, ne tient aucun journal. Il lit l'appel d'outil, et répond soit rien, soit « demande l'accord ».
- Il ne consomme aucun token : c'est une simple comparaison de texte, sans appel à un modèle.
- Il ne bloque jamais seul : il te laisse toujours la décision.
- Si Python est introuvable ou que le script plante, le hook bloque l'action (`onFailure: block`) plutôt que de la laisser passer.
- Le skill ne contient que des instructions en texte. Il interdit à Claude d'envoyer du code à un scanner en ligne et de lancer des sous-agents.

## Limites

- Le hook reconnaît les commandes d'installation courantes, pas toutes les formes possibles. Reste attentif.
- Les connecteurs ajoutés sur claude.ai et les extensions de navigateur ne passent pas par Claude Code : le skill te guide pour les évaluer, mais rien ne les intercepte.
- Les sessions cloud (claude.ai/code) ne chargent pas les plugins de ton PC.
- Un audit par lecture peut manquer une faille subtile. En cas de doute, n'installe pas.

## Licence

MIT
