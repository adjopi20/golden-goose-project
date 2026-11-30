# Live performance review

Use the maintained Phase 2 backtest runner. Each review pins the actual production
image, strategy/configuration identities and warmup state for its interval.
production-before-20261130.json captures seven configurations before ADD retirement
and ETH fixed 1% sizing. Historical replay uses these captured policies.

Before running, obtain public market coverage and chronological filter warmup or a
matching checkpoint. Split intervals on deployed policy changes. Confirm the Phase 2
resolved model settings match the selected snapshot. Unsupported venue/admission
behavior must be recorded as a gap. Preserve original receipts and source pins.

Compare setup decisions first, including rejected and skipped setups, then compare
eligible intentions with fills, costs and exit decisions. Join by allocation and
setup/session identity. Store raw journals and output artifacts outside Git.
Live replay is pending November feed and the relevant warmup state.
