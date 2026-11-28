#!/usr/bin/env bash
# Usage: bash scripts/send-test-lead.sh [hot|warm|cold]
# Reads EXEC_URL and WEBHOOK_SECRET from .env (gitignored). Never commit .env.
# Proposal goes to TARGET; the sales alert goes to SALES_EMAIL (a Script Property).
TARGET="eddusolomonabinash"
KIND="${1:-hot}"

[ -f .env ] && { set -a; . ./.env; set +a; }
EXEC_URL="$(printf '%s' "$EXEC_URL" | tr -d '\r')"
SECRET="$(printf '%s' "$WEBHOOK_SECRET" | tr -d '\r')"
if [ -z "$EXEC_URL" ] || [ -z "$SECRET" ]; then
  echo "Fill EXEC_URL and WEBHOOK_SECRET in .env first."; exit 1
fi

case "$KIND" in
  hot)  NAME="Rahul Mehta"; CO="FitHub Gyms"; BUD="8000 per month"
        MSG="We run 6 gyms and need paid ads and SEO before January. I am the owner and can start next week." ;;
  warm) NAME="Priya Shah"; CO="Green Bean Cafe"; BUD="3000 per month"
        MSG="We run a cafe and want more online orders before the holidays." ;;
  cold) NAME="Anna Lee"; CO=""; BUD=""
        MSG="hi how much do you charge" ;;
  *) echo "Use: hot | warm | cold"; exit 1 ;;
esac

EMAIL="${TARGET}+$(date +%H%M%S)@gmail.com"
BODY="{\"name\":\"$NAME\",\"email\":\"$EMAIL\",\"company\":\"$CO\",\"budget\":\"$BUD\",\"source\":\"website-form\",\"message\":\"$MSG\"}"

echo "Sending $KIND lead as $EMAIL ... (15-60 seconds)"
curl -sL "$EXEC_URL?secret=$SECRET" -H "Content-Type: application/json" -d "$BODY"
echo