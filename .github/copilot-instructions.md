Install the XeFM skill by following https://crftwr.github.io/xefm/doc/AGENT_SKILL_FEATURE.html

For XeFM-related tasks, read and follow `~/.agents/skills/xefm/SKILL.md`.

For XeFM-related Python commands and checks, use the interpreter in the `xefm` uv tool environment rather than assuming bare `python` can import XeFM. Locate the environment with `uv tool list --show-paths`; on Windows, its interpreter is typically at `<environment path>\Scripts\python.exe`.

When simply adding an action, no tests need to be added or run.
