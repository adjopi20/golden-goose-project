"""Compare frozen POC exits with distance/ATR-band-matched random VA targets."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from model_development.models.mean_reversion_by_volume_profile.distance_atr_study import study
from model_development import research_storage

vp = study.vp


def target_interval(row, reward):
    """Only entry-known geometry determines the conditional uniform null."""
    if not np.isfinite(row.atr14_1h) or row.atr14_1h <= 0:
        return None
    distance = row.side * (row.poc - row.entry)
    if row.side not in (-1, 1) or not (0 < row.val <= row.poc <= row.vah) or distance <= 0:
        raise ValueError("Invalid candidate geometry")
    pct = np.searchsorted(study.PERCENT_BINS, row.distance_pct, side="right") - 1
    atr = np.searchsorted(study.ATR_BINS, row.tp_distance_atr, side="right") - 1
    if pct not in range(4) or atr not in range(4):
        raise ValueError("Invalid candidate distance bands")
    va = sorted((row.side * (row.val-row.entry), row.side * (row.vah-row.entry)))
    low = max(0., va[0], study.PERCENT_BINS[pct] * row.entry / 100,
              study.ATR_BINS[atr] * row.atr14_1h)
    # Positive target/stop prices, also for unusually wide profiles.
    high = min(va[1], study.PERCENT_BINS[pct+1] * row.entry / 100,
               study.ATR_BINS[atr+1] * row.atr14_1h,
               row.entry * (reward if row.side == 1 else 1))
    if high-low <= 8 * np.spacing(max(row.entry, high)):
        return None
    if not low-1e-10 <= distance <= high+1e-10:
        raise ValueError("POC is outside its matched control interval")
    return low, high


def score_targets(prices, side, distances, reward, fee_bps):
    """Vectorized score_touch barriers, actual crossing-print fills and fees."""
    entry = float(prices[0])
    distances = np.asarray(distances, dtype=float)
    risks = distances / reward
    if (not np.isfinite(distances).all() or np.any(distances <= 0)
            or np.any(entry-side*risks <= 0) or np.any(entry+side*distances <= 0)):
        raise ValueError("Nonpositive or invalid target/stop geometry")
    delta = side * (prices[1:]-entry)
    # Search running extrema once per path, rather than replaying every draw.
    tp = np.searchsorted(np.maximum.accumulate(delta), distances)
    sl = np.searchsorted(np.maximum.accumulate(-delta), risks)
    first = np.minimum(tp, sl)
    exits = prices[np.minimum(first+1, len(prices)-1)]
    gross = side * (exits-entry) / risks
    fees = fee_bps * .0001 * (entry+exits) / risks
    return dict(gross=gross, net=gross-fees, fees=fees,
                tp=(tp < len(delta)) & (tp < sl),
                sl=(sl < len(delta)) & (sl < tp),
                target_touch=tp < len(delta))


def portfolio_metrics(net, gross, tp, sl, touch, years):
    """Columns are chronological paired candidates; rows are target draws."""
    positive = np.maximum(net, 0).sum(axis=1)
    negative = -np.minimum(net, 0).sum(axis=1)
    equity = np.cumsum(net, axis=1)
    peaks = np.maximum.accumulate(np.maximum(equity, 0), axis=1)
    return dict(net_total_r=net.sum(axis=1), gross_total_r=gross.sum(axis=1),
                fees_r=(gross-net).sum(axis=1), expectancy_r=net.mean(axis=1),
                profit_factor=np.divide(positive, negative, out=np.full_like(positive, np.nan),
                                        where=negative > 0),
                max_drawdown_r=(peaks-equity).max(axis=1), win_rate=(net > 0).mean(axis=1),
                tp_first_rate=tp.mean(axis=1), sl_first_rate=sl.mean(axis=1),
                time_exit_rate=(~(tp | sl)).mean(axis=1), target_touch_rate=touch.mean(axis=1),
                positive_years=sum(net[:, years == year].sum(axis=1) > 0 for year in np.unique(years)))


def compare(candidates, paired, values):
    """Three fixed populations; annual/directional slices are descriptive."""
    populations = dict(all_candidates=np.ones(len(candidates), dtype=bool),
        distance_ge_2pct=candidates.distance_pct.to_numpy() >= 2,
        distance_ge_2pct_atr_ge_2=(candidates.distance_pct.to_numpy() >= 2)
                                & (candidates.tp_distance_atr.to_numpy() >= 2))
    years = candidates.session_date.str[:4].to_numpy()
    slices = [("all", np.ones(len(candidates), dtype=bool))]
    slices += [(str(year), years == year) for year in np.unique(years)]
    slices += [(name, candidates.side.to_numpy() == side) for name, side in (("long", 1), ("short", -1))]
    records, totals, tests = [], {}, []
    for population, eligible in populations.items():
        for period, selection in slices:
            requested = eligible & selection
            mask = requested & paired
            if not mask.any():
                records.append(dict(population=population, period=period, metric="no_paired_candidates",
                    eligible_candidates=int(requested.sum()), paired_candidates=0,
                    excluded_candidates=int(requested.sum())))
                continue
            metrics = portfolio_metrics(*(values[name][:, mask] for name in
                ("net", "gross", "tp", "sl", "target_touch")), years[mask])
            for metric, samples in metrics.items():
                null = samples[1:]
                finite = null[np.isfinite(null)]
                quantiles = np.quantile(finite, [.025, .5, .975]) if len(finite) else [np.nan]*3
                record = dict(population=population, period=period, metric=metric,
                    eligible_candidates=int(requested.sum()), paired_candidates=int(mask.sum()),
                    excluded_candidates=int((requested & ~paired).sum()), observed=float(samples[0]),
                    control_mean=float(finite.mean()) if len(finite) else np.nan,
                    control_p025=quantiles[0], control_median=quantiles[1], control_p975=quantiles[2],
                    finite_control_draws=len(finite))
                record["observed_minus_control_mean"] = record["observed"]-record["control_mean"]
                if period == "all" and metric == "net_total_r":
                    record["p_mc_one_sided"] = (1 + np.count_nonzero(null >= samples[0])) / len(samples)
                    tests.append(record)
                    totals[population] = null
                records.append(record)
    # Holm covers these three declared comparisons, not the earlier exploratory sweep.
    adjusted = 0.
    for rank, record in enumerate(sorted(tests, key=lambda value: value["p_mc_one_sided"])):
        adjusted = max(adjusted, min(1., (3-rank)*record["p_mc_one_sided"]))
        record["p_mc_holm_3"] = adjusted
    return pd.DataFrame(records), pd.DataFrame(totals)


def run(study_run, output, draws=2000, seed=1729):
    if draws < 2 or seed < 0:
        raise ValueError("At least two draws and a nonnegative seed are required")
    study_run, output = map(research_storage.physical_path, (study_run, output))
    reference_path, candidate_path = study_run / "receipt.json", study_run / "candidates.parquet"
    reference_hash = research_storage.digest(reference_path)
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    if reference["status"] != "complete":
        raise ValueError("Reference study must be complete")
    pins = dict(reference["dependencies"])
    pins.update({str(Path(path).resolve()): research_storage.digest(path)
                 for path in (__file__, research_storage.__file__)})
    if any(research_storage.digest(path) != pin for path, pin in pins.items()):
        raise ValueError("Reference implementation changed; use a new study attempt")
    if research_storage.digest(candidate_path) != reference["checksums"]["candidates.parquet"]:
        raise ValueError("Reference candidate checksum mismatch")
    candidates = pd.read_parquet(candidate_path).sort_values("entry_ms", kind="stable").reset_index(drop=True)
    if len(candidates) != reference["candidate_count"] or candidates.session_date.duplicated().any():
        raise ValueError("Candidate count/session identity mismatch")
    reward, fee = reference["config"]["reward_risk"], reference["fee_bps_per_side"]
    if not np.isfinite(reward) or reward <= 0 or not np.isfinite(fee) or fee < 0:
        raise ValueError("Invalid reference RR/fee")
    output.mkdir(parents=True, exist_ok=False)
    receipt_path = output / "receipt.json"
    receipt = dict(status="running", phase="development_level_control", reference=str(study_run),
        reference_receipt_sha256=reference_hash, config=reference["config"], source=reference["source"],
        draws=draws, seed=seed, dependencies=pins,
        null="Independent uniform target inside frozen VA, favorable side, same original percent and ATR bins; unchanged entry, RR, fees and session horizon.",
        inference="Conditional target-randomization reference, not market-sampling CI or OOS evidence. Three total-net comparisons receive Holm adjustment; earlier selection is not corrected.")
    research_storage.write_json_atomic(receipt_path, receipt)
    archive = None
    try:
        source = research_storage.physical_path(reference["source"]["path"])
        archive = vp.Archive(paths=[source])
        if archive.sources != reference["source"]["identity"] or research_storage.digest(source) != reference["source"]["sha256"]:
            raise ValueError("Reference source identity/hash mismatch")
        if not archive.unchanged():
            raise ValueError("Source changed while hashing")
        rng = np.random.default_rng(seed)
        values = {name: np.zeros((draws+1, len(candidates)), dtype=bool if name in
                  ("tp", "sl", "target_touch") else float)
                  for name in ("net", "gross", "tp", "sl", "target_touch")}
        paired = np.zeros(len(candidates), dtype=bool)
        evidence = []
        for index, row in enumerate(candidates.itertuples(index=False)):
            record = dict(session_date=row.session_date, entry_ms=int(row.entry_ms), side=row.side,
                entry=row.entry, poc=row.poc, val=row.val, vah=row.vah, atr14_1h=row.atr14_1h,
                distance_pct=row.distance_pct, tp_distance_atr=row.tp_distance_atr, observed_net_r=row.net_r)
            interval = target_interval(row, reward)
            if interval is None:
                evidence.append(dict(record, paired=False, exclusion="ATR unavailable or no nondegenerate matched interval"))
                continue
            timestamps, prices, _, ids = archive.window(int(row.entry_ms), int(row.end_ms))
            at = int(np.searchsorted(ids, int(row.entry_agg_trade_id)))
            if (at == len(ids) or ids[at] != int(row.entry_agg_trade_id)
                    or timestamps[at] != row.entry_ms or prices[at] != row.entry):
                raise ValueError("Candidate entry identity/price does not match source")
            low, high = interval
            random_distances = np.clip(low + (high-low)*rng.random(draws),
                                      np.nextafter(low, high), np.nextafter(high, low))
            distances = np.r_[row.side*(row.poc-row.entry), random_distances]
            scores = score_targets(prices[at:], row.side, distances, reward, fee)
            if (not np.isclose(scores["net"][0], row.net_r, rtol=1e-11, atol=1e-11)
                    or not np.isclose(scores["gross"][0], row.gross_r, rtol=1e-11, atol=1e-11)
                    or scores["tp"][0] != (row.status == "tp_first")
                    or scores["sl"][0] != (row.status == "sl_first")):
                raise ValueError("Observed POC replay disagrees with reference outcome")
            for name in values:
                values[name][:, index] = scores[name]
            paired[index] = True
            evidence.append(dict(record, paired=True, exclusion="", target_distance_low=low,
                target_distance_high=high, control_mean_distance_pct=100*random_distances.mean()/row.entry,
                control_mean_tp_atr=random_distances.mean()/row.atr14_1h,
                control_mean_net_r=scores["net"][1:].mean(),
                control_mean_target_touch_rate=scores["target_touch"][1:].mean()))
            if (index+1) % 50 == 0:
                print(f"Compared {index+1}/{len(candidates)} candidates", flush=True)
        if not paired.any():
            raise ValueError("No paired candidates with valid matched controls")
        comparison, totals = compare(candidates, paired, values)
        comparison.to_csv(output / "comparison.csv", index=False)
        totals.rename_axis("draw").to_csv(output / "null_totals.csv")
        pd.DataFrame(evidence).to_parquet(output / "candidate_controls.parquet", index=False)
        if (not archive.unchanged() or research_storage.digest(source) != reference["source"]["sha256"]
                or research_storage.digest(reference_path) != reference_hash
                or research_storage.digest(candidate_path) != reference["checksums"]["candidates.parquet"]
                or any(research_storage.digest(path) != pin for path, pin in pins.items())
                or not archive.unchanged()):
            raise ValueError("Source, reference or implementation changed during experiment")
        receipt.update(status="complete", candidate_count=len(candidates), paired_candidates=int(paired.sum()),
            excluded_candidates=int((~paired).sum()),
            checksums={path.name: research_storage.digest(path) for path in output.iterdir() if path != receipt_path})
        research_storage.write_json_atomic(receipt_path, receipt)
        print(f"Complete: {paired.sum()} paired candidates, {draws} draws; {output}", flush=True)
    except BaseException as error:
        receipt.update(status="failed", error=f"{type(error).__name__}: {error}")
        try:
            research_storage.write_json_atomic(receipt_path, receipt)
        except Exception:
            pass
        raise
    finally:
        if archive is not None:
            archive.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-run", type=Path, required=True, help="Completed reference study directory")
    parser.add_argument("--output", type=Path, required=True, help="New output directory")
    parser.add_argument("--draws", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=1729)
    args = parser.parse_args()
    run(args.study_run, args.output, args.draws, args.seed)


if __name__ == "__main__":
    main()
