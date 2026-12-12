#!/usr/bin/env python3
"""Garde-installations : hook PreToolUse pour Claude Code.

Repère toute commande ou écriture de fichier qui installe ou exécute du code
tiers (paquet, skill, plugin, serveur MCP, script téléchargé, hook) et oblige
Claude Code à demander l'accord de l'utilisateur avant de continuer.

- Bibliothèque standard Python uniquement (json, os, re, sys).
- Aucun accès réseau, aucun fichier écrit, aucun journal.
- Lit l'appel d'outil sur l'entrée standard, répond en JSON sur la sortie.
"""

import json
import re
import sys

# ---------------------------------------------------------------------------
# Commandes shell (outils Bash et PowerShell)
# Chaque règle : (libellé affiché, expression régulière, insensible à la casse)
# ---------------------------------------------------------------------------
_W = r"(?:^|[\s;&|(`])"  # début de mot de commande

COMMAND_RULES = [
    ("paquet npm / pnpm / yarn / bun",
     _W + r"(?:npm|pnpm|yarn|bun)(?:\.cmd)?\s+(?:[\w-]+\s+)*?(?:install|i|add|ci|link|global\s+add)\b"),
    ("exécution npx / pnpm dlx / bunx / yarn dlx",
     _W + r"(?:npx|bunx|pnpx)(?:\.cmd)?\s|" + _W + r"(?:pnpm|yarn)\s+dlx\b|" + _W + r"npm\s+(?:exec|x)\b"),
    ("paquet Python (pip / uv / pipx / conda)",
     _W + r"(?:pip3?|python3?\s+-m\s+pip|py\s+(?:-\d[\d.]*\s+)?-m\s+pip|uv\s+pip)\s+install\b|"
     + _W + r"uv\s+(?:add|tool\s+install|sync)\b|" + _W + r"uvx\s|"
     + _W + r"pipx\s+(?:install|run|inject)\b|" + _W + r"(?:conda|mamba|micromamba)\s+install\b"),
    ("logiciel Windows (winget / choco / scoop / msiexec)",
     _W + r"(?:winget|choco|scoop)(?:\.exe)?\s+install\b|" + _W + r"msiexec\b|"
     + _W + r"Add-AppxPackage\b|" + _W + r"Install-(?:Module|Package|Script)\b"),
    ("autre gestionnaire de paquets (cargo / go / gem / brew / apt / dotnet)",
     _W + r"cargo\s+(?:install|binstall)\b|" + _W + r"go\s+(?:install|get)\b|"
     + _W + r"gem\s+install\b|" + _W + r"brew\s+install\b|"
     + _W + r"(?:apt|apt-get|dnf|yum|pacman|snap)\s+(?:install|-S)\b|"
     + _W + r"dotnet\s+tool\s+install\b"),
    ("plugin, marketplace ou serveur MCP Claude",
     _W + r"claude(?:\.exe)?\s+(?:plugins?\s+(?:install|i|marketplace\s+add|enable)|mcp\s+add(?:-json|-from-claude-desktop)?)\b|"
     + r"/plugin\s+(?:install|marketplace\s+add)\b"),
    ("script téléchargé puis exécuté",
     r"(?:curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^\n]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b|"
     + r"(?:curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^\n]*\|\s*(?:iex|Invoke-Expression|python3?|node|pwsh|powershell)\b|"
     + r"\b(?:iex|Invoke-Expression)\b[^\n]*(?:DownloadString|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)|"
     + r"(?:ba)?sh\s+<\(\s*(?:curl|wget)\b"),
    ("récupération de code d'un dépôt (git clone / degit / gh repo clone)",
     _W + r"git\s+clone\b|" + _W + r"(?:degit|tiged)\s|" + _W + r"gh\s+repo\s+clone\b"),
    ("tâche planifiée ou service système",
     _W + r"schtasks(?:\.exe)?\s+/create\b|" + _W + r"Register-ScheduledTask\b|"
     + _W + r"New-Service\b|" + _W + r"sc(?:\.exe)?\s+create\b|" + _W + r"crontab\b|"
     + _W + r"systemctl\s+(?:enable|link)\b|" + _W + r"launchctl\s+(?:load|bootstrap)\b"),
    ("réglages, skills ou hooks de Claude modifiés par commande",
     r"[\\/]\.claude[\\/](?:skills|plugins|hooks|agents|commands)\b[^\n]*|"
     + r"[\\/]\.claude[\\/]settings(?:\.local)?\.json|"
     + r"\.mcp\.json|claude_desktop_config\.json"),
]

# Pour la dernière règle : on ne signale que si la commande écrit (copie,
# déplacement, redirection, téléchargement) et pas une simple lecture.
_WRITE_VERBS = re.compile(
    r"(?:^|[\s;&|(`])(?:cp|mv|copy|xcopy|robocopy|move|ln|mklink|tee|unzip|tar|"
    r"Expand-Archive|Copy-Item|Move-Item|New-Item|Set-Content|Add-Content|Out-File|"
    r"sed\s+-i|curl|wget|iwr|Invoke-WebRequest|git\s+clone)\b|>{1,2}",
    re.IGNORECASE,
)

COMPILED = [(label, re.compile(rx, re.IGNORECASE)) for label, rx in COMMAND_RULES]
SETTINGS_LABEL = COMMAND_RULES[-1][0]

# ---------------------------------------------------------------------------
# Écritures de fichiers (outils Write, Edit, MultiEdit, NotebookEdit)
# ---------------------------------------------------------------------------
PATH_RULES = [
    ("ajout ou modification d'un skill", re.compile(r"/\.claude/skills/", re.I)),
    ("ajout ou modification d'un plugin", re.compile(r"/\.claude/plugins/", re.I)),
    ("ajout ou modification d'un hook", re.compile(r"/\.claude/hooks/|/hooks/hooks\.json$", re.I)),
    ("ajout d'un sous-agent ou d'une commande", re.compile(r"/\.claude/(?:agents|commands)/", re.I)),
    ("réglages de Claude Code (permissions, hooks, MCP)",
     re.compile(r"/\.claude/settings(?:\.local)?\.json$|/\.claude\.json$|/managed-settings\.json$", re.I)),
    ("configuration de serveurs MCP", re.compile(r"(?:^|/)\.mcp\.json$|claude_desktop_config\.json$", re.I)),
    ("consignes globales de Claude (CLAUDE.md personnel)", re.compile(r"/\.claude/CLAUDE\.md$", re.I)),
    ("manifeste de plugin", re.compile(r"/\.claude-plugin/(?:plugin|marketplace)\.json$", re.I)),
]

REMINDER = (
    "Règle de l'utilisateur : aucune installation ni exécution de code tiers sans "
    "contrôle ligne par ligne et accord explicite. Avant d'approuver, Claude doit "
    "avoir lu chaque fichier concerné et présenté le rapport du skill "
    "« garde-installations » (données personnelles, portes dérobées, frais cachés, "
    "hausse de tokens, consignes qui changent son comportement). "
    "Sans ce rapport, refuser."
)


def _norm_path(p):
    return p.replace("\\", "/")


def check_command(cmd):
    found = []
    for label, rx in COMPILED:
        if not rx.search(cmd):
            continue
        if label == SETTINGS_LABEL and not _WRITE_VERBS.search(cmd):
            continue
        found.append(label)
    return found


def check_path(path):
    p = _norm_path(path)
    return [label for label, rx in PATH_RULES if rx.search(p)]


def analyse(event):
    tool = event.get("tool_name", "")
    data = event.get("tool_input") or {}
    if tool in ("Bash", "PowerShell"):
        return check_command(str(data.get("command", "")))
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path = data.get("file_path") or data.get("notebook_path") or ""
        return check_path(str(path))
    return []


def main():
    try:
        event = json.load(sys.stdin)
    except Exception:
        # Entrée illisible : on ne bloque pas tout Claude Code, on laisse
        # le circuit normal des permissions décider.
        return 0
    found = analyse(event)
    if not found:
        return 0
    reason = "GARDE-INSTALLATIONS : " + " ; ".join(found) + ". " + REMINDER
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": reason,
            }
        },
        sys.stdout,
        ensure_ascii=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
