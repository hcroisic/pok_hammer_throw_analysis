#!/usr/bin/env bash
# PreToolUse (Bash) : refuse quelques commandes destructrices.
# Filet de sécurité contre les erreurs, pas une protection contre un attaquant :
# les règles deny de settings.json restent la première barrière.

if ! command -v jq >/dev/null 2>&1; then
  echo "Bloqué : jq est introuvable, les garde-fous ne peuvent pas s'exécuter. Installe jq." >&2
  exit 2
fi

CMD=$(jq -r '.tool_input.command // empty')
DANGER='rm -rf (/|~)( |$)|git push (-f|--force)|git reset --hard|git clean|drop (table|database)'
DANGER+='|chmod -R 777|curl[^|]*\| *(ba)?sh|wget[^|]*\| *(ba)?sh'
DANGER+='|rm -rf? +(\./)?data(/|( |$))'     # data/ contient les vidéos tournées : irremplaçables

if printf '%s' "$CMD" | grep -Eiq "$DANGER"; then
  echo "Bloqué par guard-bash.sh : commande jugée dangereuse. Propose une alternative" \
       "sûre ou demande à l'utilisateur de la lancer lui-même." >&2
  exit 2
fi
# Mode APPRENDRE : aucune écriture dans le pipeline via Bash.
# La règle ask sur Edit ne voit pas touch, >, tee, sed -i, etc.
if printf '%s' "$CMD" | grep -q 'hammer/pipeline' && \
   printf '%s' "$CMD" | grep -Eq '(^|[;&| ])(touch|tee|cp|mv|rm|truncate|dd|install|sed +-i|perl +-i)( |$)|>'; then
  echo "Bloqué par guard-bash.sh : apps/api/src/hammer/pipeline/ est en mode APPRENDRE." \
       "N'y écris pas via Bash : explique ou propose le code à l'étudiant." >&2
  exit 2
fi
exit 0
