#!/usr/bin/env bash
# Tell the agent when the instructions and code it is about to read are stale, or
# when the checkout has never been set up. Silent when all is well, including on a
# feature branch that is only a few merges behind.
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
timeout 8 git fetch --quiet origin main 2>/dev/null
behind=$(git rev-list --count HEAD..origin/main 2>/dev/null || echo 0)
if [ "$behind" -ge 10 ]; then
  echo "This checkout ($(git branch --show-current)) is $behind commits behind origin/main, so its AGENTS.md, docs and code are out of date."
  echo "For new work: git worktree add -b <type>/<issue>-<slug> .claude/worktrees/<slug> origin/main, then run scripts/setup there and read that AGENTS.md."
fi
[ -x backend/.venv/bin/ruff ] || echo "This checkout has no backend venv yet: run scripts/setup before scripts/check."
exit 0
