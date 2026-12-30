---
name: golden-goose-live-model
description: Design, prepare, or verify a Golden Goose live model package, including promotion from a selected research run, pinned strategy and configuration, and offline execution checks. Use the existing deployment workflow when a release is explicitly in scope.
---

# Golden Goose Live Model

Start with [AGENTS.md](../../../AGENTS.md), then the relevant [HANDOFF.md](../../../HANDOFF.md) status and the [deployment runbook](../../../live_trading/deploy/README.md). Match the selected package and verified release to the task.

## 1. Establish the promotion input

- Identify the model, venue, instrument, variant, and intended execution role. For a promotion, read the selected completed research receipt and, for batches, the exact job and account. Record the run, resolved model settings and execution assumptions, inspection status, and approved differences for live. Distinguish historical selection evidence from untouched OOS evidence.
- Trace the selected entry and exit timing, feature availability and warm-up, filters, stop/TP and Max Hold, sizing and any add rules to the maintained research source. Where historical next-print replay and native orders differ, state the effect on timing, fills, and accounting. Resolve material behavior changes with the user before building around them.

## 2. Build the package and pins

- Keep the research strategy under `model_development/models/`. Put new live packages in `live_trading/live_model/<model>/<asset>/`, with a lowercase venue symbol. Use `strategy.py` and `contract.json`. If variants share decision flow, use one asset strategy and pinned `<variant>/model_config.json` files. Each submodel has a distinct registry ID. Each traded variant has its own allocation, journal, and external account configuration. A promotion moves the operational package out of paper while preserving research and historical journals. Start the live allocation with fresh state.
- Keep model decisions in the model policy. Reuse the package family's supported runtime, shared execution lifecycle, and venue adapter. A signal-only model uses its notifier and signal state. Record the effective rules, dependencies, source/configuration hashes, and explicit engine release pin in the contract using the current registry schema. Register the intended package in `live_trading/live_model/release.json`. Preserve historical pins and use an explicit new release when changing pinned engine code.

Before selecting checks, follow the [efficient release flow](../../../live_trading/deploy/README.md#efficient-release-default).
Freeze the complete executable scope before the first image build. Reuse
matching evidence and the existing receipt/log workflow; do not create another
checklist or repeat validation merely because the chat resumed.

## 3. Verify the authorized stage

- From the source root, use `utils.model_registry.verify_model(path_to_strategy)` to check one package and `live_trading.live_model.verify_release()` to check the whole registry. For registry wiring, use `load_model(submodel_id)` offline. Inspect the relevant tests before running them. Read [execution checks](references/execution-checks.md) for lifecycle tests, venue constraints, and rollout.
- Treat local package preparation as offline work. Broker preflight, testnet, GitHub publication, server build and deployment, state migration, Telegram delivery, and arming require authorization for the relevant operation. Report the selected evidence, files/IDs and pins, exact checks passed or blocked, behavior differences, and actual stage reached.


Follow AGENTS rolling documentation when closing a work unit. Load only the
relevant contract, model and evidence; keep current status in BRIEF/HANDOFF
and unfinished cross-session handoffs only in SESSION_LOG. Remove that entry
after verified completion. Keep pinned model/run/release evidence in place.
