---
name: python-environment-check
description: Diagnose Python dependency or import failures by checking the exact interpreter and project runtime before changing environments or installing packages.
---

# Python Environment Check

Use this when a Python command fails to import a package, or when choosing an interpreter for a project script.

- Check the exact command and working directory that will run the task. Resolve `python` and `python3` with `command -v` or `type -a`, and inspect `sys.executable` from each candidate that matters.
- Check the repository's environment and run instructions before switching interpreters: nested environments such as `backend/venv`, local virtual environments, Conda, `uv`, tox, task wrappers, and project dependency files may select a different Python than the shell default. Also inspect the executable used by an already-running project process when it identifies the runtime.
- For Legendary Picks worktrees, use `backend/venv/bin/python`; if the worktree has no local environment, use the shared `/root/legendarypicks/backend/venv/bin/python`.
- Test imports with the same interpreter and invocation that will run the script. A failure from one Python only proves that the package is unavailable to that interpreter. It does not prove the package is absent from the host, repository, or another configured runtime.
- When the user identifies an environment or says a dependency is installed, verify that environment first. Do not repeat a failure from an unrelated interpreter as evidence against the user's statement.
- Report interpreter-specific findings precisely, including the executable path. For example: “PATH `python` cannot import NumPy; `/usr/bin/python3` imports NumPy 1.24.4.” Do not say “NumPy is missing” when only one interpreter was checked.
- Do not switch to an arbitrary system or tool-managed interpreter just to get past an import error. Use the project's verified runtime. If the shell default resolves to a tool-managed interpreter, do not mistake it for the repository's runtime. If the project runtime is unclear, inspect its instructions and environment before proceeding.
- Do not install packages, create environments, or modify interpreter configuration unless the user asked for that change.
