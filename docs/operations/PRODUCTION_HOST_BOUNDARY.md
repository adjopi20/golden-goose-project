# Production host boundary

On the production host, save the text below as `~/.codex/AGENTS.md` under the
operator account. Back up any existing file and merge this section at the top.
Start a new session and verify that it reads this boundary. The laptop
repository copy does not install this file automatically.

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
