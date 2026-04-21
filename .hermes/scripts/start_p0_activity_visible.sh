#!/bin/zsh
set -euo pipefail
cd /Users/adam/Downloads/hermes-agent-observability-dashboard
mkdir -p .hermes/logs .hermes/prompts
PROMPT_FILE=.hermes/prompts/p0-activity-codex-prompt.txt
LOG_FILE=.hermes/logs/codex-p0-activity-live.log
cat > "$PROMPT_FILE" <<'EOF'
You are working in /Users/adam/Downloads/hermes-agent-observability-dashboard.
Continue P0 with step P0-2 only: refine primary/secondary current activity inference so the dashboard shows a more credible answer to "主模型/副模型正在做什么".

Constraints:
- Keep the project read-only toward Hermes data sources; do not modify anything outside this repo.
- Do not commit.
- Reuse the existing FastAPI + static web app structure.
- Focus on current activity inference and any minimal supporting UI/API/test changes needed for that slice only.
- Prefer deriving activity from recent message/tool/event patterns rather than crude counts only.
- Preserve privacy filtering; do not expose chain-of-thought or raw reasoning text.
- Add/adjust tests and run the relevant test suite before finishing.

Expected outcome:
- Better current_activity for primary and secondary work units / stream summaries.
- Clearer detail panel wording if needed.
- Tests pass.
EOF
: > "$LOG_FILE"
printf '\033]0;codex-p0-activity\007'
echo "[Hermes] Visible Codex run starting..."
echo "[Hermes] Repo: $(pwd)"
echo "[Hermes] Prompt: $PROMPT_FILE"
echo "[Hermes] Log: $LOG_FILE"
echo
script -q "$LOG_FILE" codex exec --full-auto "$(cat "$PROMPT_FILE")"
EXIT_CODE=$?
echo
echo "[Hermes] Codex exited with code: $EXIT_CODE"
exec /bin/zsh
