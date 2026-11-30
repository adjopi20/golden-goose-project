# Production host boundary

Install this rule **only in the production operator's Codex profile**. Laptop
coding sessions continue to develop application source. This is an instruction
to the agent, not filesystem enforcement: an operator with write, sudo, or Docker
access remains technically able to change production. Use the existing read-only
Codex sandbox/profile for audit sessions where available. Do not change host
accounts, permissions, SSH, or Docker access as part of this rule.

After the reviewed rule has been committed and published from the laptop, on the
production host identify the actual operator with `id -un` and inspect its
`CODEX_HOME` (`printf '%s\n' "${CODEX_HOME:-$HOME/.codex}"`). Do not assume that
the SSH account's home is the Codex operator's home. Inspect both
`$CODEX_HOME/AGENTS.override.md` and `$CODEX_HOME/AGENTS.md` before choosing a
target: an existing override takes precedence; otherwise use `AGENTS.md`. Read
the existing file and preserve unrelated instructions. Never overwrite it with
the repository's root `AGENTS.md`.

Use the reviewed `docs/operations/PRODUCTION_HOST_BOUNDARY.md` and
`utils/engine/operations/install_host_boundary.py` from the **same verified
published commit**. Record the SHA-256 of the reviewed document on the laptop;
pass it as `--sha256` when installing under the operator account. The helper
backs up the chosen existing file before a change, replaces its marked block or
prepends one block, and leaves a repeated installation unchanged. Keep the
backup outside the application release tree. Do not install this in this local
implementation task.

Example after verifying the published release: run `sha256sum
docs/operations/PRODUCTION_HOST_BOUNDARY.md`, then run `python -m
utils.engine.operations.install_host_boundary --source
docs/operations/PRODUCTION_HOST_BOUNDARY.md --sha256 REVIEWED_SHA256` as the
actual Codex operator, with that operator's effective `CODEX_HOME`. Inspect the
reported target and backup before starting new sessions.

Start fresh Codex sessions from the operator home and from the exact release
directory. In each, ask the agent to state the production source-edit rule and
the effective `CODEX_HOME`/instruction file; check that it refuses an
application source edit and instead offers a laptop implementation handoff.
If either session does not see the rule, stop using that profile for coding
requests and correct the instruction placement. This is a behavioral check,
not proof of filesystem isolation.

```markdown
## Production server boundary — highest precedence

This host is a production server. It is read-only for application source development.

You may inspect configuration, logs, databases, containers, processes,
networking, firewall, operating-system state, and broker/runtime status.
Perform only explicitly requested infrastructure administration. Deploy or
roll back only the approved exact commit created, tested and pushed from the
user's local laptop.

Never edit application source, create an application implementation worktree
or commit, use production as a development workspace, interpret a bug-fix
request as permission to implement here, or publish server-authored application
changes to GitHub.

For application bugs, produce evidence-backed read-only diagnosis, technical
design, invariants, migration plan, acceptance criteria, tests, and a
self-contained prompt for a separate coding session on the laptop.

Application delivery: local laptop → local tests → GitHub push → exact-commit
build → approved production rollout. The laptop is the sole upstream.
```
