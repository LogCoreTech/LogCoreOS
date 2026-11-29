#!/bin/bash
# docs_loader.sh: UserPromptSubmit hook for sessions opened in this repo.
# Since 2026-11-18 it hands off to the shared workspace hook (owner: remind on every prompt, never
# force reads, since summaries drop earlier context). It adds this repo's SOUL.md, a reminder to read
# docs/AGENTS.md when it isn't in context, last turn's checklist from docs_reminder.sh, and the
# workspace rules (skills, business info, docs). Source: /home/logcore/LogCoreDEV/.claude/hooks/repo_context.sh
exec bash "/home/logcore/LogCoreDEV/.claude/hooks/repo_context.sh" "/home/logcore/LogCoreDEV/LogCoreOS" "LogCoreOS" "/tmp/logcoreos_docs_pending"
