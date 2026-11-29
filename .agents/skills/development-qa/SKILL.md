---
name: development-qa
description: Review and verify Golden Goose code changes before merge or release. Use for patch QA, regression testing, implementation review, or a readiness assessment of a development checkout.
---

# Golden Goose development QA

Read [AGENTS.md](../../../AGENTS.md) and applicable nested guidance. Identify the baseline and intended change, review the diff and affected callers, then verify the normal entry point against the requested behavior. Use the repository's existing test tools and workflow runners.

1. Check correctness, compatibility, state consistency, and error paths in the changed scope. For research code, inspect data availability and look-ahead where relevant, and keep observation, backtest, and evaluation independently selected. For execution code, verify the affected order lifecycle, including retry, restart, old inputs, and shared-account boundaries where relevant.
2. Start with the smallest regression that can fail on the original defect and pass with the patch. Run adjacent tests where a shared contract changes. Use synthetic or sanitized fixtures for live account behavior. For release-sensitive changes, check affected model contracts, source hashes, and manifest or image pins. Read the relevant [deployment runbook](../../../live_trading/deploy/README.md) for those checks.
3. Lead with actionable findings, ordered by impact. Give a file and line, the trigger, and the consequence. Report which tests ran and which could not run. Give a readiness verdict bounded by the evidence. Passing local QA verifies the tested behavior in that environment.

For review-only requests, report findings at the requested scope. Apply fixes when the user authorizes implementation. Keep QA checks local or in the authorized test environment.
