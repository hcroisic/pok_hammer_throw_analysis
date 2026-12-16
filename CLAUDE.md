@AGENTS.md

## Spécifique à Claude Code
- Pour toute modification touchant plus de 3 fichiers, commence en mode plan.
- Avant de dire qu'une tâche est terminée : `make check`, puis le sous-agent `code-reviewer` sur le diff.
- Pour un ticket front, en plus : `make e2e`, puis le sous-agent `ui-reviewer` (captures
  `make screenshots`, qu'il lit lui-même). Chromium s'installe une fois avec `make e2e-setup`.
- Quand tu compactes, conserve le ticket en cours, la liste des fichiers modifiés et les commandes de test.
