---
name: golden-goose-model-development
description: "Design or develop a Golden Goose research strategy from a title, trading premise, or paper. Use for research hypotheses, explicitly approved model creation, and design work for Observe, Backtest, or Evaluation."
---

# Golden Goose model development

## Decide what the user has authorized

- A title, initial premise, request to design a strategy, or request to study a paper starts a **design discussion in chat**. Read the relevant project sources and answer in chat. Keep the proposed model folder, rules file, strategy code, and research runs untouched at this stage.
- Treat a premise as a model only when the user explicitly asks to make it one, for example “jadikan ini model” or “buat model ini di model development.” Agreement with a premise or an iteration idea alone is insufficient. An explicit request in the opening message can already authorize model creation.
- On an explicit model creation request, create or extend the canonical model folder and its maintained rules document. Implement the strategy in the existing or single new strategy script when the user requests an implemented model and the material decisions are defined. A request for a specification can be completed with the rules document.
- Keep model creation, execution of a market-data run, selection of a checkpoint, Phase 3 sizing application, and paper/live promotion within their separately stated scopes. Run an authorized phase when explicitly requested. Model development is research and does not authorize server actions, orders, services, commits, or pushes.

## Locate the maintained rules and code

Start with [AGENTS.md](../../../AGENTS.md), then the relevant [HANDOFF.md](../../../HANDOFF.md) status and the [Model Development session contract](../../../docs/sessions/model-dev.md). Use the [model index](../../../model_development/models/README.md) and the relevant [canonical research protocol sections](../../../docs/research_protocol/README.md). Check maintained interfaces when historical notes differ from current code.

## Design the premise

- State the market behavior, plausible mechanism, objective setup boundary, comparison baseline, and the result that would weaken or falsify the premise. Specify the observation window, measurement, direction, and opportunity counting where they affect the question.
- Check whether the idea extends an existing family. Identify the reusable data and indicators, then state the instrument or universe, venue/product, timeframe, source availability, and important gaps or assumptions. Ask only about choices that materially change the premise, causal mechanics, or evidence.
- When asked to use research literature, read the primary paper and cite it. Identify whether the intended design replicates the paper or adapts an idea, what the authors measured, and any changes in instruments, timing, data, construction, or assumptions. Mark inaccessible evidence, and distinguish published findings from a Golden Goose hypothesis.
- An observation-only premise can use event outcomes with defined horizons. Add trading rules only when the user wants a trading decision flow. For a tradable design, state qualification, invalidation or no-entry rules, eligibility and fill timing, exit and position policy, and sizing if in scope. Preserve alternatives as proposed values until selected. Include a simple control and the evidence that will guide the next decision.

## Keep one maintained model implementation

- One folder per strategy family under model_development/models/<strategy_name>/ in the main repo. Prefer one strategy.py for the decision flow and one maintained strategy Markdown file, normally RULES.md. Use an existing family and its maintained document when extending it. Keep setup, filters, timing, entry, exit, and strategy-specific feature or calibration decisions together.
- A model is a resolved strategy decision flow. Related submodels can share the script. Parameter-only variants are config or grid values. Resolve each run's effective settings and validate supported combinations. A model-local helper is justified only by a distinct responsibility. Reuse existing shared data, indicators, execution, accounting, and evaluation rather than creating per-model runners or experiment copies.
- For candle-based logic, use utils/closed_candle_context.py and declare the base, indicator calculation, and evaluation timeframes separately. Decisions use only completed and available inputs. Keep feature availability, decision, eligibility, and fill times distinct. Require sufficient causal warm-up and coverage. Use the shared replay method for fill chronology and mark unsupported execution behavior clearly.
- Retain current rules and all research iterations in the same rules document. Record a model-local ITER-001 sequence with its parent, date, change, hypothesis, input and code/config identity, evidence or not-run status, and decision. Only user-selected iterations become sequential CHECKPOINT-001 entries. Keep their evidence and original IDs. A checkpoint records a research milestone.

## Apply the requested phase

- **Phase 1** enters through model_development/phase_1/observe.py. Explore the declared development sample. Trade-level Observe uses fixed monetary risk with declared fees and no compounding. Outcome-driven asset, timeframe, threshold, filter, direction, exit, or sizing choices are Selection. The internal default is rolling eight months train, two months validation, advancing two months. Fit on train only and account for outcome overlap. Use untouched historical data or new data after freeze for final OOS. Inspected or repeatedly tuned history remains development evidence.
- **Phase 2** enters through model_development/phase_2/backtest.py. Replay the same decision rules with evolving equity, explicit costs and capital constraints. Use supported model interfaces and independent accounts for independent variants unless an explicit allocation policy is in scope. Fixed-risk results or a resized closed ledger alone do not establish geometric execution results.
- **Phase 3** enters through model_development/phase_3/evaluate.py. Reuse existing Monte Carlo, Kelly, sizing, or regime components with explicit inputs and a selected completed run when the task supports it. Freeze and replay a changed sizing or regime-based strategy policy in Phase 2 before claiming geometric results. No phase starts the next automatically.
- Preserve each run and its source, config, version, coverage, assumptions, and completion status. Use the shared runner's artifact contract, typically trades.parquet and run.json, with Phase 2 equity_curve.png under the supported compact contract. Report gross and net together. A partial exit belongs to one logical trade, blocked setups have no P&L, and open positions at end of data are censored unless a genuine strategy exit already occurred. Preserve genuine tail events and report any separate sensitivity as such.
- Before reporting an implementation complete, use focused offline checks for its relevant contract, such as availability, future invariance, fill and fee accounting, position blocking, and output provenance. Distinguish a design, a tested implementation, and observed market evidence. Keep generated scripts and reports to the approved scope.


Follow AGENTS rolling documentation when closing a work unit. Load only the
relevant contract, model and evidence; keep current status in BRIEF/HANDOFF
and unfinished cross-session handoffs only in SESSION_LOG. Remove that entry
after verified completion. Keep pinned model/run/release evidence in place.
