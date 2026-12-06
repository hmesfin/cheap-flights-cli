#!/usr/bin/env bash
# Entry point for Windows Task Scheduler (via wsl.exe) or cron.
# Re-checks every tracked search; `schedule` itself skips non-[scheduler] days.
set -euo pipefail
cd "$(dirname "$0")/.."
exec "$HOME/.local/bin/uv" run python -m flight_tickets.cli schedule >> data/schedule.log 2>&1
