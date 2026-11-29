---
name: production-audit
description: Audit deployed Golden Goose services and live incidents using read-only production evidence. Use for VPS health, alert triage, deployed revision discrepancies, and production incident diagnosis.
---

# Golden Goose production audit

Read [AGENTS.md](../../../AGENTS.md) and the relevant section of the [deployment runbook](../../../live_trading/deploy/README.md). For live execution incidents, use `docs/operations/LIVE_EXECUTION_LESSONS.md` when available in the reviewed source. If this checkout lacks the record or differs from production, check the matching release before attributing behavior to deployed code.

1. Identify the service, time window, deployed image and source revision. Report the check time and distinguish the running revision from the local checkout.
2. Collect targeted read-only evidence. Prefer selected container fields, bounded logs, existing audit records, and read-only database access. Keep credentials, signed URLs, and raw account payloads out of tool output and the report.
3. Trace the affected path end to end. For a live order, check the persisted intent, client ID, native order and fills, position, protective orders, and account peers when relevant. For a data or delivery incident, check freshness, backlog, and downstream success separately. A heartbeat alone establishes process liveness.
4. State what the evidence confirms, what remains unknown, and the smallest corrective change with a way to verify it. If access or retention limits the diagnosis, name the missing evidence and its impact on the conclusion.

Finish an audit with findings and a plan. Track any separately authorized patch or rollout as a separate phase. Audit access is read-only for production services, orders, state, and broker checkpoints.
