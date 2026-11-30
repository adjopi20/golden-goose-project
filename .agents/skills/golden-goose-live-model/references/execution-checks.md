# Live execution checks

Apply the checks that match the selected model and execution adapter. For current broker and rollout details, use the source checkout's `AGENTS.md`, `live_trading/deploy/README.md`, and `live_trading/monitoring/README.md`.

## Design and offline regression

| Area | Verify |
| --- | --- |
| Signal causality | Only admitted, fresh events can open a position. Test close-of-window boundary, warm-up, stale/repaired feed, restart and replay. Feed failure pauses entries while reconciliation and exits continue. |
| Account and sizing | Native UID, venue/product, symbol ownership, position mode, margin and leverage, tick/step sizes and notional constraints match the contract. One writer per account and symbol. Respect journal equity and actual collateral/margin limits. Skip an order if venue minimum quantity would exceed the risk budget. |
| Order identity | Persist intent and deterministic client ID before sending. Reconcile lost ACK, timeout, malformed reply, and restart by known ID plus fills and signed exposure. A missing query alone leaves the order unresolved. Keep definitive rejection and unresolved state distinct, including structured venue reasons. |
| Native protection | For the documented Binance USD-M one-way guarded replacement, verify the quantity-based reduce-only guard before canceling the old close-position stop. Recheck exposure and verify the new close-position stop before removing the guard. Preserve a confirmed protector through failures and time exits. Record a risk lock only after the final stop is verified. |
| Fill and exit races | Exercise long and short, partial entry/exit, stop firing during cancel or replacement, add fill during cancel, lost ACK, and restart mid-transition. Block adds while protection is transitioning. Reconcile residual exposure, native stop coverage, exit deadline, and leftover orders before accepting another entry. |
| Accounting and recovery | Use actual reconciled fills, fees, funding, and signed position for P&L. Verify restart with the original journal, no duplicate submission, and distinct alerts for unresolved orders and definitive stop replacement rejection. |

Use the closest known-good package as reference. Burst HYPEUSDT demonstrates a single traded asset package, Quiet HYPEUSDT shows shared strategy with pinned variants, and BTC MVRV shows a signal-only package. Match the test suite to the route. Start with `tests/test_shared_engine.py` for engine pin checks, `tests/test_burst_live_execution.py` or `tests/test_quiet_live_execution.py` for those lifecycles, and `tests/test_futures_execution.py` for the shared Futures executor. A passing paper or synthetic test establishes behavior in that tested environment.

## Release and activation when requested

1. Review the exact source-only release tree using an explicit path allowlist. Keep credentials, account settings, journals, data, caches, run outputs, and logs outside Git. Publish the verified source commit to GitHub before building on Biznet. Build and tag the image from that same commit, and check the isolated image and resolved Compose configuration.
2. Use the package's maintained read-only broker preflight for account mode, native UID, symbol ownership, filters, collateral, and existing positions/orders. Use testnet for new order semantics when available and record the environment. Keep disarmed smoke state separate from the actual journal.
3. For a cutover, reconcile broker position and working protection against the journal, preserve the intended state and mounts, and avoid two armed versions on the same account and symbol. Keep the independent notifier running. Use the package's recovery instructions for an unresolved guarded-stop transition before switching or rolling back.
