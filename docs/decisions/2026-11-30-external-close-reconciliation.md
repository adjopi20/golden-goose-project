# External Futures close reconciliation

## Decision

An active Futures lifecycle may close from complete Binance trade evidence even
when the closing order was not submitted by the engine. The engine records each
such fill in the execution journal and in `fill_provenance` with
`execution_origin=external` and `cause=unclassified`. It does not classify the
cause as manual action, defect, liquidation, or another process.

Finalization requires journal-bound UID, matching position mode, two signed
flatness and zero-order checks, terminal known orders, and complete bounded
trade history. The first reconciled fill anchors exchange time. All known
receipts must be present unchanged. Unknown receipts must have no engine-owned
native order or cross-lifecycle identity. The signed quantity path must
retain its direction until the last receipt takes it to zero.

Signed Binance income corroborates external P&L and commissions. The expected
lane-equity delta must match those receipts, funding enters normal accounting,
and the signed wallet must remain stable across the transaction. Dedicated
accounting also uses its absolute wallet baseline. The two HYPE portfolios
have no absolute wallet baseline in their journals. An independent account-wide
historical wallet replay needs separately verified baseline evidence.

Receipt, provenance, funding, closure, and adoption audit commit atomically.
An incomplete or ambiguous case keeps ownership pending with a safe diagnostic.
External adoption uses signed reads, preserves original receipts, and records
`external` / `unclassified` in the trade closure projection.

## Reason

Previously, the broker audit archived unknown venue fills as `unattributed`, but
the executor only synchronized fills for known order IDs. A flat venue therefore
left the execution ledger unbalanced and the lifecycle permanently active. That
was safe against invented accounting, but it prevented subsequent lifecycles.

## Rejected alternatives

- Treat venue flatness alone as closure: this loses fill price, P&L, fee and
  quantity evidence.
- Guess that every unknown fill was manual: the venue receipt proves order
  ownership is external to the engine, but does not prove the cause.
- Reset or directly repair production SQLite: this destroys auditability and
  does not fix later occurrences.

## Impact

Existing journals gain a companion `fill_provenance` table when opened. The
original `fills` payload remains the canonical Binance receipt. Engine-owned
fills retain existing behavior. Engine v16 and all six model package contracts
pin the changed executor, state schema and runtime sources.

## Rollout gate

After approval, build the exact published commit. For each HYPE lane, verify
UID, position mode, flatness, both order inventories, full trade/income
evidence, and journal identity using signed reads. Rehearse on a consistent
journal backup. Start the first replacement worker in manage-only with one
writer. Confirm once-only adoption, closure, exact P&L/fees/funding, neutral
provenance, alerts recovering and eligibility for the next lifecycle. Then
repeat for the second lane and observe several cycles before normal admission.
Rollback swaps to the prior exact image with the same config and journal.
Preserve the additive table and already committed accounting during rollback.

## Rollout result — 2026-11-30

The exact published commit `3e72ed8` built on the VPS with 211 offline
conformance tests passing. Consistent copies of both production journals
reconciled in isolated rehearsal with signed reads: Stable adopted one external
fill and Tail adopted two. Each copy closed without touching the live journal.

Stable and then Tail were switched with one writer per journal, first under
`--manage-only`. Each production journal closed once and recorded
`external_close_reconciled`, `trade_closed`, and the expected provenance.
SQLite integrity checks passed. Signed venue checks showed both accounts flat
with no standard or algo orders. After healthy heartbeats and cleared worker
errors, normal admission was restored one worker at a time. Both run v16 with
their original journal and account. The other five Futures workers remain on
v15. No test order was sent; actual future order lifecycle remains subject to
ordinary production monitoring.
