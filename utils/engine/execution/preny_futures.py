"""One USD-M lifecycle for paper and live; fills come only from its venue adapter."""
from datetime import date, datetime, time as clock, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
import hashlib
import json
import time
from zoneinfo import ZoneInfo

from utils.engine.contracts import canonical_json, validate_intention
from utils.engine.adapters.binance_execution import VenueError, execution_diagnostic, submission_deadline
from utils.engine.adapters.binance_futures_readonly import PreflightError, background_reads
from utils.engine.adapters.binance_rest_budget import RestDeferred, RestReadThrottled
from utils.engine.execution.futures_preflight import number, one, positive, quantity_rules

TERMINAL = {'FILLED', 'CANCELED', 'EXPIRED', 'EXPIRED_IN_MATCH', 'REJECTED', 'FINISHED'}
STATES = TERMINAL | {'NEW', 'PARTIALLY_FILLED', 'TRIGGERING', 'TRIGGERED'}
NY = ZoneInfo('America/New_York')


class ExternalReconciliationError(ValueError):
    # Messages are fixed local codes, never venue-provided text.
    def diagnostic(self, *, phase, outcome):
        code = str(self)
        retryable = code in {
            "external_known_order_unresolved", "external_history_missing_known_fills",
            "external_history_request_limit", "external_history_saturated",
            "external_open_symbol_orders", "external_income_does_not_match_fills",
            "external_wallet_snapshot_mismatch", "external_wallet_changed",
        }
        return dict(execution_diagnostic(self, operation="reconcile", phase=phase, outcome=outcome),
                    error_code=code, error_class="external_reconciliation_pending" if retryable
                    else "external_evidence_validation", retryability=retryable)


def millis(day, hour, minute=0):
    return int(datetime.combine(day, clock(hour, minute), NY).timestamp() * 1000)


def rounded(value, step, *, up=False):
    return (value / step).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR) * step


def order_id(session_id, role):
    return 'ggp-' + hashlib.sha256(session_id.encode()).hexdigest()[:20] + '-' + role.lower()


def plan_order(p, spec, quote, *, equity, available, leverage, max_notional):
    """Round down entry to an exact 10% split; never enlarge the risk budget."""
    rules = quantity_rules(spec)
    sign = 1 if p['direction'] == 'long' else -1
    entry = positive(quote['askPrice'] if sign == 1 else quote['bidPrice'])
    stop = rounded(positive(p['initial_stop']), rules['tick_size'], up=sign == -1)
    if stop <= 0 or sign * (entry - stop) <= 0:
        raise ValueError('POC is not behind executable entry')
    equity, available, leverage = positive(equity), number(available), positive(leverage)
    budget = equity * positive(p['risk_fraction'])
    cap = min(equity * 5, positive(max_notional))
    qty = rounded(min(budget / abs(entry - stop), cap / entry, rules['max_qty'],
                      available * leverage / entry), 10 * rules['step'])
    partial = qty / 10
    if qty <= 0 or min(partial, qty - partial) < rules['min_qty'] or qty * entry < rules['min_notional']:
        raise ValueError('Venue quantity/TP split cannot fit the existing risk and margin budget')
    if qty * abs(entry - stop) > budget or qty * entry > cap:
        raise ValueError('Rounded plan exceeds risk/notional budget')
    return dict(entry_reference=str(entry), stop=str(stop), quantity=str(qty), tp1_quantity=str(partial),
                tick_size=str(rules['tick_size']), quantity_step=str(rules['step']),
                min_qty=str(rules['min_qty']), equity=str(equity), risk_budget=str(budget),
                planned_price_risk=str(qty * abs(entry - stop)), notional=str(qty * entry),
                force_exit_ms=p['force_exit_timestamp_ms'], direction=p['direction'])


class FuturesExecutor:
    def __init__(self, store, venue, config):
        self.s, self.v, self.c = store, venue, config
        self.symbol = config['symbol']
        self.execution_mode = config.get('execution_mode','live')
        if self.execution_mode not in ('paper','live') or getattr(venue,'execution_mode','live') != self.execution_mode:
            raise ValueError('Execution mode/venue adapter mismatch')
        if getattr(store,'execution_mode','live') != self.execution_mode:
            raise ValueError('Execution mode/account journal mismatch')

    def block(self, reason):
        with self.s.transaction():
            self.s.set_meta('entries_blocked', reason)
            self.s.audit('attention_required', dict(reason=reason))

    def offer(self, raw, now_ms):
        p = validate_intention(raw)
        if (p['environment'], p['venue'], p['product'], p['instrument_id'], p['contract_version'],
            p['model_id'], p['model_version'], p['account_id'], p['allocation_id']) != (
                'server-paper' if self.execution_mode=='paper' else 'server-live', 'binance', 'futures', self.symbol, 'TF-PRENY-ETH-001',
                'trend_following_preny_profile_15m', 'trend_following_preny_profile_15m_v1',
                self.c['allocation_id'], self.c['allocation_id']):
            raise ValueError('Wrong live intention identity')
        day = date.fromisoformat(p['session_id'])
        if (not millis(day, 9, 30) <= p['feature_as_of_ms'] <= p['expires_timestamp_ms'] <= millis(day, 12)
                or p['force_exit_timestamp_ms'] != millis(day + timedelta(days=1), 8, 59)
                or p['exit_policy'] != 'initial_stop_or_time' or p['risk_fraction'] not in (.0025, .005)
                or p['feature_as_of_ms'] % 900000):
            raise ValueError('Intention timing/risk/exit differs from frozen contract')
        old = self.s.db.execute('SELECT * FROM sessions WHERE session=?', (p['session_id'],)).fetchone()
        if old:
            if old['intention'] != canonical_json(p): raise ValueError('Conflicting session intention')
            return 'duplicate'
        reason = None
        state = 'PENDING'
        if not self.v.armed:
            state, reason = 'DISARMED', 'real_execution_off'
        elif not self.c['accept_new_entries']:
            state, reason = 'SKIPPED', 'new_entries_paused'
        elif p['signal_timestamp_ms'] > now_ms or now_ms > p['expires_timestamp_ms']:
            state, reason = 'SKIPPED', 'future_or_expired_intention'
        elif self.s.active() or self.s.meta('entries_blocked'):
            state, reason = 'SKIPPED', 'active_position_or_review_block'
        with self.s.transaction():
            self.s.db.execute('INSERT INTO sessions VALUES (?,?,?,?,?,?)',
                              (p['session_id'], p['intention_id'], canonical_json(p), None, state, reason))
            self.s.audit('intention_received', dict(id=p['intention_id'], state=state, reason=reason,
                         feature_as_of_ms=p['feature_as_of_ms'], signal_timestamp_ms=p['signal_timestamp_ms'],
                         eligible_timestamp_ms=p['eligible_timestamp_ms'], poll_started_at_ms=now_ms))
        return state

    def position(self):
        rows = self.v.read('/fapi/v3/positionRisk')
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError('Invalid positions response')
        found = [r for r in rows if r['symbol'] == self.symbol and number(r['positionAmt'], signed=True)]
        if len(found) > 1 or any(r.get('positionSide') != 'BOTH' for r in found):
            raise ValueError('Unexpected hedge/multiple ETH position')
        other = any(r['symbol'] != self.symbol and number(r['positionAmt'], signed=True) for r in rows)
        return (number(found[0]['positionAmt'], signed=True) if found else Decimal(0)), other

    def wallet(self):
        account = self.v.read('/fapi/v3/account')
        asset = one(account.get('assets'), 'asset', 'USDC')
        return number(asset['walletBalance'], signed=True), number(asset['availableBalance'])

    def entry_guard(self, now_ms):
        cfg = self.v.read('/fapi/v1/accountConfig')
        if cfg.get('canTrade') is not True or cfg.get('dualSidePosition') is not False or cfg.get('multiAssetsMargin') is not False:
            raise ValueError('Account must permit trading in one-way/single-asset mode')
        amount, other = self.position()
        if amount or other or self.v.read('/fapi/v1/openOrders') or self.v.read('/fapi/v1/openAlgoOrders'):
            raise ValueError('Dedicated Futures account is not flat/order-free')
        self.v.load_credentials()
        key_hash = hashlib.sha256(self.v._key.encode()).hexdigest()
        if self.s.meta('key_hash', key_hash) != key_hash:
            raise ValueError('API identity changed; reviewed key rotation required')
        wallet, available = self.wallet()
        if self.s.meta('initial_wallet') is None:
            if available < positive(self.c['initial_equity']):
                raise ValueError('Insufficient USDC for initial allocation')
            with self.s.transaction():
                self.s.set_meta('key_hash', key_hash)
                self.s.set_meta('initial_wallet', wallet)
                self.s.set_meta('funding_start_ms', now_ms)
        self.accounting(now_ms)
        settings = one(self.v.read('/fapi/v1/symbolConfig', symbol=self.symbol), 'symbol', self.symbol)
        if settings.get('marginType') not in ('CROSSED', 'ISOLATED') or type(settings.get('leverage')) is not int:
            raise ValueError('Unknown margin/leverage configuration')
        spec = one(self.v.get('/fapi/v1/exchangeInfo').get('symbols'), 'symbol', self.symbol)
        if (spec.get('status'), spec.get('contractType'), spec.get('marginAsset')) != ('TRADING', 'PERPETUAL', 'USDC'):
            raise ValueError('Unavailable or changed contract')
        if any(r.get('filterType') == 'POSITION_RISK_CONTROL' and r.get('positionControlSide') != 'NONE' for r in spec['filters']):
            raise ValueError('Exchange position restriction active; review before entry')
        return spec, available, settings

    def quote(self, now_ms):
        q = self.v.get('/fapi/v1/ticker/bookTicker', symbol=self.symbol)
        observed = int(time.time() * 1000) + (self.v.offset or 0)
        if q.get('symbol') != self.symbol or type(q.get('time')) is not int or not -1000 <= observed - q['time'] <= 10000:
            raise ValueError('Stale/wrong/future quote')
        if positive(q['bidPrice']) > positive(q['askPrice']): raise ValueError('Crossed quote')
        return q

    def _prepare(self, session, role, params):
        cid = params.get('clientAlgoId', params.get('newClientOrderId'))
        old = self.s.db.execute('SELECT * FROM orders WHERE client_id=?', (cid,)).fetchone()
        if old and (old['params'] != canonical_json(params) or old['role'] != role):
            raise ValueError('Conflicting durable order template')
        if not old:
            with self.s.transaction():
                self.s.db.execute('INSERT INTO orders(client_id,session_id,role,params,state) VALUES (?,?,?,?,?)',
                                  (cid, session, role, canonical_json(params), 'PREPARED'))
                self.s.audit('order_prepared', dict(client_id=cid, session=session, role=role))
        return cid

    def _validate_response(self, r, row):
        p = json.loads(row['params'])
        stop = row['role'] == 'STOP'
        if not isinstance(r, dict) or (r.get('symbol'), r.get('side'), r.get('positionSide')) != (
                self.symbol, p['side'], 'BOTH'):
            raise ValueError('Exchange order identity/side mismatch')
        if r.get('clientAlgoId' if stop else 'clientOrderId') != row['client_id']:
            raise ValueError('Exchange client ID mismatch')
        state = r.get('algoStatus' if stop else 'status')
        if state not in STATES: raise ValueError('Unknown native order status')
        native_id = str(r.get('algoId' if stop else 'orderId', ''))
        if not native_id.isdigit() or int(native_id) <= 0: raise ValueError('Missing native order ID')
        if stop:
            if (r.get('orderType'), r.get('workingType'), r.get('closePosition')) != ('STOP_MARKET', 'CONTRACT_PRICE', True):
                raise ValueError('Native stop protection differs from request')
            if r.get('priceProtect') is not False: raise ValueError('Unreviewed native price-protection delay')
            if number(r['triggerPrice']) != number(p['triggerPrice']): raise ValueError('Native stop price mismatch')
        else:
            if r.get('type') != p['type'] or number(r['origQty']) != number(p['quantity']):
                raise ValueError('Native order type/quantity mismatch')
            if row['role'] != 'ENTRY' and r.get('reduceOnly') is not True:
                raise ValueError('Native exit is not reduce-only')
            if row['role'] == 'TP1' and (number(r['price']) != number(p['price']) or r.get('timeInForce') != 'GTC'):
                raise ValueError('Native TP price/TIF mismatch')
            if number(r['executedQty']) > number(p['quantity']): raise ValueError('Overfilled order')
        return state

    def _accept(self, row, response, *, source='query', request_duration_ms=None):
        state = self._validate_response(response, row)
        with self.s.transaction():
            prior = json.loads(row['response']) if row['response'] else None
            if prior and row['role'] != 'STOP' and number(response['executedQty']) < number(prior['executedQty']):
                raise ValueError('Native cumulative execution moved backward')
            self.s.db.execute('UPDATE orders SET state=?,response=?,error=NULL WHERE client_id=?',
                              (state, canonical_json(response), row['client_id']))
            changed = not prior or state != row['state'] or any(
                response.get(k) != prior.get(k) for k in ('executedQty', 'actualOrderId'))
            if source == 'submit' or changed:
                self.s.audit('order_observed', dict(client_id=row['client_id'], role=row['role'], state=state,
                             observation_source=source, request_duration_ms=request_duration_ms,
                             server_offset_ms=self.v.offset,
                             native_times={k: response[k] for k in ('time', 'updateTime', 'createTime', 'triggerTime', 'workingTime') if k in response},
                             executed_quantity=response.get('executedQty')))

    def drive(self, cid):
        row = self.s.db.execute('SELECT * FROM orders WHERE client_id=?', (cid,)).fetchone()
        if row['state'] == 'PREPARED':
            deadline = None
            if row['role'] == 'ENTRY':
                source = self.s.db.execute('SELECT intention FROM sessions WHERE session=?', (row['session_id'],)).fetchone()
                deadline = json.loads(source[0])['expires_timestamp_ms']
                if int(time.time()*1000) > deadline:
                    with self.s.transaction():
                        self.s.db.execute("UPDATE orders SET state='REJECTED',error='entry_expired_before_send' WHERE client_id=?", (cid,))
                    return self.s.db.execute('SELECT * FROM orders WHERE client_id=?', (cid,)).fetchone()
            elif row['role'] == 'ADD':
                deadline = json.loads(self.s.meta('position_addition_plan'))['expires_ms']
            elif row['role'] == 'CLOSE' and self.s.execution_mode == 'live':
                amount, _ = self.position()
                if not amount:
                    self.cancel(row)
                    return self.s.db.execute('SELECT * FROM orders WHERE client_id=?', (cid,)).fetchone()
            # A crash after this commit is UNKNOWN, even if the HTTP call never began.
            with self.s.transaction():
                self.s.db.execute("UPDATE orders SET state='SENDING' WHERE client_id=?", (cid,))
                self.s.audit('order_send_started', dict(client_id=cid, role=row['role'], server_offset_ms=self.v.offset))
            started = time.perf_counter_ns()
            try:
                with submission_deadline(deadline):
                    response = self.v.submit(row['role'], json.loads(row['params']))
                duration = (time.perf_counter_ns() - started) / 1000000
                self._accept(row, response, source='submit', request_duration_ms=duration)
            except RestReadThrottled:
                raise  # Only a pre-transmission deferral can undo SENDING.
            except RestDeferred:
                with self.s.transaction():
                    if row['role'] in ('ENTRY', 'ADD'):
                        # No HTTP happened. Release the slot and reprice/recheck the
                        # original setup/ADD trigger on the next eligible cycle.
                        self.s.db.execute('DELETE FROM orders WHERE client_id=? AND state=?', (cid, 'SENDING'))
                        if row['role'] == 'ENTRY':
                            self.s.db.execute("UPDATE sessions SET plan=NULL,state='PENDING' WHERE session=?",
                                              (row['session_id'],))
                    else:
                        self.s.db.execute("UPDATE orders SET state='PREPARED' WHERE client_id=?", (cid,))
                    self.s.audit('order_send_deferred', dict(client_id=cid, role=row['role']))
                raise
            except VenueError as e:
                with self.s.transaction():
                    self.s.db.execute('UPDATE orders SET state=?,error=? WHERE client_id=?',
                                      ('UNKNOWN' if e.uncertain else 'REJECTED', 'venue_submission_failed', cid))
                    self.s.audit('order_submit_error', dict(client_id=cid, role=row['role'],
                                 request_duration_ms=(time.perf_counter_ns()-started)/1000000,
                                 venue_code=e.code, uncertain=e.uncertain,
                                 **execution_diagnostic(e, operation="submit", phase=row["role"],
                                                        outcome="unknown" if e.uncertain else "rejected"),
                                 server_offset_ms=self.v.offset))
            except (ValueError, TypeError, KeyError) as error:
                with self.s.transaction():
                    self.s.db.execute("UPDATE orders SET state='UNKNOWN',error='invalid_submit_response' WHERE client_id=?", (cid,))
                    self.s.audit('order_submit_error', dict(client_id=cid, role=row['role'],
                                 request_duration_ms=(time.perf_counter_ns()-started)/1000000,
                                 uncertain=True, error='invalid_submit_response', server_offset_ms=self.v.offset,
                                 **execution_diagnostic(error, operation='submit', phase=row['role'], outcome='unknown')))
        else:
            # Query, never re-POST SENDING/UNKNOWN/ACKed orders.
            try:
                started = time.perf_counter_ns()
                reader = getattr(self, 'private_order_reader', None)
                response = None
                if (reader and row['role'] in ('ENTRY', 'ADD', 'CLOSE') and row['response']
                        and not row['cancel_pending'] and row['state'] in ('NEW', 'PARTIALLY_FILLED', 'FILLED')):
                    response = reader.filled_order(json.loads(row['response']), time.time_ns() // 1_000_000)
                r = response if response is not None else self.v.query(cid, stop=row['role'] == 'STOP', symbol=self.symbol)
                if r is not None:
                    self._accept(row, r, source='private_stream' if response is not None else 'query',
                                 request_duration_ms=(time.perf_counter_ns()-started)/1000000)
                elif row['state'] not in TERMINAL:
                    with self.s.transaction():
                        self.s.db.execute("UPDATE orders SET state='UNKNOWN',error='native_order_not_found' WHERE client_id=?", (cid,))
            except (VenueError, PreflightError) as e:
                with self.s.transaction():
                    self.s.db.execute('UPDATE orders SET error=? WHERE client_id=?', ('venue_query_failed', cid))
                    self.s.audit('order_query_error', execution_diagnostic(
                        e, operation='query', phase=row['role'], outcome='reconciliation_pending'))
            except (ValueError, TypeError, KeyError) as error:
                with self.s.transaction():
                    self.s.db.execute("UPDATE orders SET state='UNKNOWN',error='invalid_query_response' WHERE client_id=?", (cid,))
                    self.s.audit('order_query_error', execution_diagnostic(
                        error, operation='query', phase=row['role'], outcome='reconciliation_pending'))
        return self.s.db.execute('SELECT * FROM orders WHERE client_id=?', (cid,)).fetchone()

    def cancel(self, row):
        if row['state'] == 'PREPARED':
            # PREPARED proves no HTTP submission began. Never drive it while canceling.
            with self.s.transaction():
                self.s.db.execute("UPDATE orders SET state='CANCELED',cancel_pending=0 WHERE client_id=?", (row['client_id'],))
            return True
        if row['state'] in TERMINAL:
            if row['cancel_pending']:
                with self.s.transaction(): self.s.db.execute('UPDATE orders SET cancel_pending=0 WHERE client_id=?', (row['client_id'],))
            return True
        with self.s.transaction(): self.s.db.execute('UPDATE orders SET cancel_pending=1 WHERE client_id=?', (row['client_id'],))
        try:
            self.v.cancel(row['client_id'], stop=row['role'] == 'STOP', symbol=self.symbol)
        except VenueError:
            pass  # Only a later query can confirm cancellation or a competing fill.
        current = self.drive(row['client_id'])
        if current['state'] in TERMINAL:
            with self.s.transaction(): self.s.db.execute('UPDATE orders SET cancel_pending=0 WHERE client_id=?', (row['client_id'],))
            return True
        return False

    def sync_fills(self, row):
        if not row['response']: return
        native = json.loads(row['response'])
        oid = native.get('actualOrderId') if row['role'] == 'STOP' else native.get('orderId')
        if not oid: return
        if row['role'] != 'STOP' and row['state'] in TERMINAL and 'executedQty' in native:
            found = sum((number(r[0]) for r in self.s.db.execute(
                'SELECT quantity FROM fills WHERE order_id=? AND session_id=?',
                (str(oid), row['session_id']))), Decimal(0))
            if found == number(native['executedQty']):
                return  # Terminal native quantity and validated trade receipts agree.
        query = (row['session_id'], str(oid), row['state'], native.get('executedQty'))
        sampled = getattr(self, '_cycle_fill_queries', None)
        if sampled is not None and query in sampled:
            return
        rows = self.v.read('/fapi/v1/userTrades', symbol=self.symbol, orderId=oid, limit=1000)
        if not isinstance(rows, list) or len(rows) >= 1000:
            raise ValueError('Fill pagination limit/schema requires review; never silently truncate')
        side = json.loads(row['params'])['side']
        for t in rows:
            if (t.get('symbol'), str(t.get('orderId')), t.get('side')) != (self.symbol, str(oid), side) or type(t.get('maker')) is not bool:
                raise ValueError('Fill attribution mismatch')
            qty, price, pnl, fee = positive(t['qty']), positive(t['price']), number(t['realizedPnl'], signed=True), number(t['commission'], signed=True)
            identity = self.symbol + ':' + str(t['id'])
            encoded = canonical_json(t)
            with self.s.transaction():
                old = self.s.db.execute('SELECT payload,session_id FROM fills WHERE id=?', (identity,)).fetchone()
                if old and (old[0] != encoded or old[1] != row['session_id']): raise ValueError('Conflicting fill redelivery')
                inserted = self.s.db.execute('INSERT OR IGNORE INTO fills VALUES (?,?,?,?,?,?,?,?,?,?)',
                                  (identity, str(oid), row['session_id'], str(qty), str(price), str(pnl), str(fee),
                                   t['commissionAsset'], int(t['maker']), encoded))
                if inserted.rowcount:
                    self.s.audit('fill_first_observed', dict(fill_id=identity, client_id=row['client_id'],
                                 role=row['role'], native_fill_time_ms=t.get('time'), server_offset_ms=self.v.offset))

        if sampled is not None:
            sampled.add(query)  # Same native revision only, until the end of this cycle.

    def _external_history(self, path, start, end, **params):
        # A full page is ambiguous. Bisect inclusive windows without overlap.
        pending = [(left, min(left + 604_799_999, end))
                   for left in range(start, end + 1, 604_800_000)]
        requests_left = 32
        while pending:
            if not requests_left:
                raise ExternalReconciliationError("external_history_request_limit")
            requests_left -= 1
            left, right = pending.pop()
            rows = self.v.read(path, symbol=self.symbol, startTime=left, endTime=right, limit=1000, **params)
            if not isinstance(rows, list) or len(rows) > 1000 or any(
                not isinstance(row, dict) or type(row.get("time")) is not int
                or not left <= row["time"] <= right for row in rows
            ):
                raise ExternalReconciliationError("external_history_invalid_page")
            if len(rows) < 1000:
                yield from rows
                continue
            if left == right:
                raise ExternalReconciliationError("external_history_saturated")
            middle = (left + right) // 2
            pending.extend(((left, middle), (middle + 1, right)))

    def _external_position_flat(self):
        rows = self.v.read("/fapi/v3/positionRisk", symbol=self.symbol)
        if not isinstance(rows, list) or len(rows) > 1 or any(
            not isinstance(row, dict)
            or (row.get("symbol"), row.get("positionSide")) != (self.symbol, "BOTH")
            or number(row["positionAmt"], signed=True) for row in rows
        ):
            raise ExternalReconciliationError("external_position_not_flat")

    def _external_flat(self):
        self._external_position_flat()
        for endpoint in ("openOrders", "openAlgoOrders"):
            rows = self.v.read("/fapi/v1/" + endpoint, symbol=self.symbol)
            if not isinstance(rows, list) or rows:
                raise ExternalReconciliationError("external_open_symbol_orders")

    def _external_identity(self):
        config = self.v.read("/fapi/v1/accountConfig")
        if (not isinstance(config, dict) or config.get("dualSidePosition") is not False
                or config.get("multiAssetsMargin") is not False):
            raise ExternalReconciliationError("external_position_mode_mismatch")
        uid = self.s.meta("portfolio_account_uid")
        if uid is None:
            raise ExternalReconciliationError("external_account_identity_unverified")
        if hashlib.sha256(str(self.v.account_uid()).encode()).hexdigest() != uid:
            raise ExternalReconciliationError("external_account_identity_mismatch")

    def _reconcile_external_flattening(self, session, now_ms, orders, *, identity_verified=False):
        if any(row["cancel_pending"] or row["error"]
               or row["state"] not in TERMINAL | {"PREPARED"} for row in orders):
            raise ExternalReconciliationError("external_known_order_unresolved")
        if not identity_verified:
            self._external_identity()
        self._external_flat()
        stamp = int(time.time() * 1000) + self.v.offset
        end = min(now_ms + self.v.offset, stamp)
        key = session["session"]
        known = {r["id"]: r["payload"] for r in self.s.db.execute(
            "SELECT id,payload FROM fills WHERE session_id=?", (key,))}
        anchor = min((json.loads(payload)["time"], int(identity.rsplit(":", 1)[1]))
                     for identity, payload in known.items())
        asset = getattr(self.s, "asset", "USDC")
        owned = set()
        for row in self.s.db.execute("SELECT role,response FROM orders WHERE response IS NOT NULL"):
            native = json.loads(row["response"])
            oid = native.get("actualOrderId" if row["role"] == "STOP" else "orderId")
            if oid:
                owned.add(str(oid))

        evidence = {}
        for trade in self._external_history("/fapi/v1/userTrades", anchor[0], end):
            if ((trade.get("symbol"), trade.get("positionSide"), trade.get("commissionAsset"))
                    != (self.symbol, "BOTH", asset)
                    or trade.get("side") not in ("BUY", "SELL") or type(trade.get("maker")) is not bool
                    or any(type(trade.get(k)) is not int or not 0 < trade[k] < 2**63 for k in ("id", "orderId"))):
                raise ExternalReconciliationError("external_receipt_schema")
            identity = f"{self.symbol}:{trade['id']}"
            if identity in evidence:
                raise ExternalReconciliationError("external_duplicate_receipt")
            encoded = canonical_json(trade)
            old = self.s.db.execute("SELECT payload,session_id FROM fills WHERE id=?", (identity,)).fetchone()
            if old and (old["session_id"] != key or old["payload"] != encoded):
                raise ExternalReconciliationError("external_conflicting_receipt")
            native_id = str(trade["orderId"])
            if not old and native_id in owned:
                raise ExternalReconciliationError("external_order_owned_by_engine")
            qty, price = positive(trade["qty"]), positive(trade["price"])
            pnl, fee = number(trade["realizedPnl"], signed=True), number(trade["commission"], signed=True)
            if (trade["time"], trade["id"]) < anchor:
                raise ExternalReconciliationError("external_before_lifecycle")
            evidence[identity] = (trade, encoded, qty, price, pnl, fee)
        if not known.keys() <= evidence.keys():
            raise ExternalReconciliationError("external_history_missing_known_fills")

        net = Decimal(0)
        candidates = []
        ordered = sorted(evidence.items(), key=lambda item: (item[1][0]["time"], item[1][0]["id"]))
        direction = 1 if json.loads(session["intention"])["direction"] == "long" else -1
        for index, (identity, receipt) in enumerate(ordered):
            trade, _, qty, _, _, _ = receipt
            net += qty if trade["side"] == "BUY" else -qty
            if index < len(ordered) - 1 and net * direction <= 0:
                raise ExternalReconciliationError("external_ambiguous_lifecycle_boundary")
            if identity not in known:
                candidates.append((identity, receipt))
        if not candidates or net:
            raise ExternalReconciliationError("external_fills_do_not_balance_lifecycle")

        # Verify each external order against the native order record; trade history
        # alone does not prove terminal execution or ownership of the total quantity.
        external_orders = {}
        for _, receipt in candidates:
            trade = receipt[0]
            external_orders.setdefault(trade["orderId"], []).append(receipt)
        order_notes = {}
        for oid, receipts in external_orders.items():
            native = self.v.read("/fapi/v1/order", symbol=self.symbol, orderId=oid)
            trades = [receipt[0] for receipt in receipts]
            if (not isinstance(native, dict)
                    or (native.get("symbol"), native.get("positionSide"), native.get("orderId"))
                    != (self.symbol, "BOTH", oid)
                    or native.get("status") not in TERMINAL
                    or type(native.get("reduceOnly")) is not bool
                    or any(t["side"] != native.get("side") for t in trades)
                    or number(native["executedQty"]) != sum((r[2] for r in receipts), Decimal(0))
                    or type(native.get("time")) is not int or type(native.get("updateTime")) is not int
                    or native["time"] > min(t["time"] for t in trades)
                    or native["updateTime"] < max(t["time"] for t in trades)):
                raise ExternalReconciliationError("external_order_evidence_mismatch")
            order_notes[oid] = native["reduceOnly"]

        # Compare the entire lifecycle to income so omitted net-zero trades can
        # still be detected through their realized P&L or trading commissions.
        for kind, slot, sign in (("REALIZED_PNL", 4, 1), ("COMMISSION", 5, -1)):
            expected = {str(r[0]["id"]): sign * r[slot] for r in evidence.values() if r[slot]}
            actual = {}
            for row in self._external_history("/fapi/v1/income", anchor[0], end, incomeType=kind):
                identity = str(row.get("tradeId"))
                income = number(row["income"], signed=True)
                if ((row.get("symbol"), row.get("asset"), row.get("incomeType"))
                        != (self.symbol, asset, kind) or identity in actual):
                    raise ExternalReconciliationError("external_income_identity_conflict")
                if income:
                    actual[identity] = income
            if actual != expected:
                raise ExternalReconciliationError("external_income_does_not_match_fills")
        wallet = self.wallet()[0]
        balances = self.v.read("/fapi/v3/balance")
        if number(one(balances, "asset", asset)["balance"], signed=True) != wallet:
            raise ExternalReconciliationError("external_wallet_snapshot_mismatch")
        self._external_flat()

        with self.s.transaction():
            before = self.s.equity(0)
            for identity, (trade, encoded, qty, price, pnl, fee) in candidates:
                self.s.db.execute("INSERT INTO fills VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (identity, str(trade["orderId"]), key, str(qty), str(price), str(pnl),
                     str(fee), asset, int(trade["maker"]), encoded))
                self.s.db.execute("INSERT INTO fill_provenance VALUES (?,?,?,?)",
                                  (identity, "external", "unclassified", now_ms))
            total = sum((r[4] - r[5] for _, r in candidates), Decimal(0))
            if self.s.equity(0) != before + total:
                raise ExternalReconciliationError("external_expected_equity_mismatch")
            self.accounting(now_ms)
            if self.wallet()[0] != wallet:
                raise ExternalReconciliationError("external_wallet_changed")
            self.s.db.execute("UPDATE orders SET state='CANCELED' WHERE session_id=? AND state='PREPARED'", (key,))
            self.s.db.execute("DELETE FROM metadata WHERE key IN ('external_reconciliation_pending','reconciliation_flat')")
            self.s.session_state(key, "CLOSED", "external_close_observed")
            gross = sum((r[4] for r in evidence.values()), Decimal(0))
            fees = sum((r[5] for r in evidence.values()), Decimal(0))
            funding = sum((Decimal(r[0]) for r in self.s.db.execute(
                "SELECT amount FROM funding WHERE json_extract(payload, '$.time') BETWEEN ? AND ?",
                (anchor[0], ordered[-1][1][0]["time"]))), Decimal(0))
            self.s.audit("external_close_reconciled", dict(
                session_id=key, execution_origin="external", cause="unclassified",
                closure_reason="external_close_observed", external_cause="unclassified",
                reconciled_at_ms=now_ms, realized_pnl=str(gross), fees=str(fees),
                funding=str(funding), net_pnl=str(gross-fees+funding),
                notes="Signed venue position/order/trade/income evidence; external cause unclassified.",
                fill_ids=[identity for identity, _ in candidates],
                fills=[dict(order_id=t["orderId"], trade_id=t["id"], executed_ms=t["time"],
                            side=t["side"], quantity=str(qty), price=str(price),
                            realized_pnl=str(pnl), fee=str(fee), reduce_only=order_notes[t["orderId"]])
                       for _, (t, _, qty, price, pnl, fee) in candidates]))

    def accounting(self, now_ms):
        if self.s.meta('initial_wallet') is None: return
        # Overlap a day so delayed funding records are not lost behind a cursor.
        start = max(int(self.s.meta('funding_start_ms')), int(self.s.meta('funding_scan_ms', now_ms)) - 86400000)
        while start <= now_ms:
            end = min(start + 7 * 86400000 - 1, now_ms)
            rows = self.v.read('/fapi/v1/income', symbol=self.symbol, incomeType='FUNDING_FEE', startTime=start, endTime=end, limit=1000)
            if not isinstance(rows, list) or len(rows) >= 1000: raise ValueError('Funding pagination/schema requires review')
            with self.s.transaction():
                for r in rows:
                    if (r.get('symbol'), r.get('asset'), r.get('incomeType')) != (self.symbol, 'USDC', 'FUNDING_FEE'):
                        raise ValueError('Unexpected funding asset/type')
                    identity = 'funding:' + str(r['tranId'])
                    payload = canonical_json(r)
                    old = self.s.db.execute('SELECT payload FROM funding WHERE id=?', (identity,)).fetchone()
                    if old and old[0] != payload: raise ValueError('Conflicting funding record')
                    self.s.db.execute('INSERT OR IGNORE INTO funding VALUES (?,?,?)', (identity, str(number(r['income'], signed=True)), payload))
            start = end + 1
        wallet, _ = self.wallet()
        expected = number(self.s.meta('initial_wallet')) + self.s.equity(self.c['initial_equity']) - positive(self.c['initial_equity'])
        if abs(wallet - expected) > Decimal('.00000001'):
            raise ValueError('Wallet/fill/funding mismatch; wait/reconcile, no automatic capital adjustment')
        with self.s.transaction(): self.s.set_meta('funding_scan_ms', now_ms)

    def _market(self, session, role, quantity, *, close=False, suffix=''):
        p = json.loads(session['intention'])
        side = 'BUY' if (p['direction'] == 'long') != close else 'SELL'
        params = dict(symbol=self.symbol, side=side, positionSide='BOTH', type='MARKET', quantity=str(quantity),
                      newClientOrderId=order_id(session['id'], role + suffix), newOrderRespType='RESULT')
        if close: params['reduceOnly'] = 'true'
        return self._prepare(session['session'], role, params)

    def _protect(self, session, plan):
        params = dict(algoType='CONDITIONAL', symbol=self.symbol, side='SELL' if plan['direction'] == 'long' else 'BUY',
                      positionSide='BOTH', type='STOP_MARKET', triggerPrice=plan['stop'], workingType='CONTRACT_PRICE',
                      closePosition='true', priceProtect='false', clientAlgoId=order_id(session['id'], 'stop'))
        return self.drive(self._prepare(session['session'], 'STOP', params))

    def _exit(self, session, quantity, reason):
        with self.s.transaction(): self.s.session_state(session['session'], 'EXIT_PENDING', reason)
        # Even if cancellation races a fill, reduceOnly prevents an exit reversing the position.
        for row in self.s.db.execute("SELECT * FROM orders WHERE session_id=? AND role IN ('ENTRY','TP1')", (session['session'],)).fetchall():
            self.cancel(row)
        quantity, _ = self.position()
        if not quantity: return
        previous = self.s.db.execute("SELECT * FROM orders WHERE session_id=? AND role='CLOSE' ORDER BY rowid", (session['session'],)).fetchall()
        if previous and previous[-1]['state'] not in TERMINAL:
            latest = self.drive(previous[-1]['client_id'])
            if latest['state'] not in TERMINAL: return
        if len(previous) >= 3:
            self.block('close_attempts_exhausted; native stop retained; operator required')
            return
        self.drive(self._market(session, 'CLOSE', abs(quantity), close=True, suffix=str(len(previous))))

    def _known_fill_balance(self, session):
        balance = Decimal(0)
        for row in self.s.db.execute("SELECT payload FROM fills WHERE session_id=?", (session["session"],)):
            fill = json.loads(row[0])
            balance += positive(fill["qty"]) * (1 if fill["side"] == "BUY" else -1)
        return balance

    def _verify_cleanup_fills(self, session):
        orders = self.s.db.execute('SELECT * FROM orders WHERE session_id=?', (session['session'],)).fetchall()
        for row in orders:
            self.sync_fills(row)
        for row in self.s.db.execute('SELECT * FROM orders WHERE session_id=?', (session['session'],)):
            if not row['response']: continue
            native = json.loads(row['response'])
            oid = native.get('actualOrderId') if row['role'] == 'STOP' else native.get('orderId')
            if not oid: continue
            if row['role'] == 'STOP':
                native = self.v.read('/fapi/v1/order', symbol=self.symbol, orderId=oid)
                if native.get('symbol') != self.symbol or native.get('side') != json.loads(row['params'])['side']:
                    raise ValueError('Conditional child-order attribution mismatch')
            expected = number(native['executedQty'])
            found = sum((number(r[0]) for r in self.s.db.execute('SELECT quantity FROM fills WHERE order_id=? AND session_id=?', (str(oid), session['session']))), Decimal(0))
            if found != expected: raise ValueError('Native fills not complete yet; no closed-equity finalization')

    def _mark_reconciliation_flat(self, session):
        with background_reads():
            self._external_identity()
        self._external_position_flat()
        with self.s.transaction():
            self.s.set_meta("reconciliation_flat", canonical_json(dict(
                session_id=session["session"], observed_ms=int(time.time()*1000))))

    def _cleanup(self, session, now_ms):
        live = self.v.armed and self.s.execution_mode == "live"
        try:
            self._cleanup_flat(session, now_ms, live)
        except Exception as error:
            if live:
                # A failed diagnostic write must not replace the original failure.
                contradictory = (isinstance(error, ExternalReconciliationError)
                    and str(error) in {"external_position_not_flat", "external_account_identity_mismatch",
                                       "external_account_identity_unverified", "external_position_mode_mismatch"})
                try:
                    if contradictory:
                        with self.s.transaction():
                            self.s.db.execute("DELETE FROM metadata WHERE key='reconciliation_flat'")
                    elif not self.s.meta("reconciliation_flat"):
                        self._mark_reconciliation_flat(session)
                except Exception:
                    pass
                code = (str(error) if isinstance(error, ExternalReconciliationError)
                        else "external_history_rate_deferred" if isinstance(error, RestDeferred)
                        else "external_history_transport" if isinstance(error, (OSError, TimeoutError))
                        else "external_evidence_unverified")
                try:
                    if self.s.meta("external_reconciliation_pending") != code:
                        with self.s.transaction():
                            self.s.set_meta("external_reconciliation_pending", code)
                            detail = (error.diagnostic(phase="flat_cleanup", outcome="pending")
                                      if isinstance(error, ExternalReconciliationError)
                                      else execution_diagnostic(error, operation="reconcile",
                                                                phase="flat_cleanup", outcome="pending"))
                            if isinstance(error, OSError):
                                detail.update(error_class="temporary_read_or_budget", retryability=True)
                            self.s.audit("external_reconciliation_pending", dict(
                                detail, session_id=session["session"], error_code=code))
                except Exception:
                    pass
            raise

    def _cleanup_flat(self, session, now_ms, live):
        self._verify_cleanup_fills(session)
        orders = self.s.db.execute('SELECT * FROM orders WHERE session_id=?',
                                   (session['session'],)).fetchall()
        unbalanced = self._known_fill_balance(session)
        if unbalanced:
            if not live:
                raise ValueError("unbalanced_attributed_fills")
            self._mark_reconciliation_flat(session)
            if any(row["state"] in {"SENDING", "UNKNOWN"} or row["error"]
                   for row in orders):
                raise ExternalReconciliationError("external_known_order_unresolved")
        clear = True
        for row in orders:
            if not self.cancel(row):
                clear = False
        if not clear:
            if unbalanced:
                raise ExternalReconciliationError("external_known_order_unresolved")
            return
        self._verify_cleanup_fills(session)
        if self._known_fill_balance(session):
            if not live:
                raise ValueError("unbalanced_attributed_fills")
            if not unbalanced:
                self._mark_reconciliation_flat(session)
            orders = self.s.db.execute('SELECT * FROM orders WHERE session_id=?',
                                       (session['session'],)).fetchall()
            with background_reads():
                self._reconcile_external_flattening(session, now_ms, orders, identity_verified=True)
            return
        self.accounting(now_ms)
        entered = self.s.db.execute("SELECT response FROM orders WHERE session_id=? AND role='ENTRY'", (session['session'],)).fetchone()
        filled = number(json.loads(entered[0])['executedQty']) if entered and entered[0] else Decimal(0)
        current_reason = self.s.db.execute('SELECT reason FROM sessions WHERE session=?',
                                           (session['session'],)).fetchone()[0]
        with self.s.transaction():
            self.s.db.execute("DELETE FROM metadata WHERE key IN ('external_reconciliation_pending','reconciliation_flat')")
            self.s.session_state(session['session'], 'CLOSED' if filled else 'SKIPPED',
                                 current_reason or ('entry_not_filled' if not filled else None))

    def cycle(self, now_ms, *, new_entries_ok=True):
        # A new attempt invalidates the previous flat observation until a fresh
        # signed position read confirms it again.
        if self.s.meta("reconciliation_flat"):
            with self.s.transaction():
                self.s.db.execute("DELETE FROM metadata WHERE key='reconciliation_flat'")
        if self.v.armed and self.s.meta('key_hash'):
            self.v.load_credentials()
            if hashlib.sha256(self.v._key.encode()).hexdigest() != self.s.meta('key_hash'):
                raise ValueError('API key changed during lifecycle; reviewed recovery required')
        self._cycle_fill_queries = set()
        try:
            self._cycle(now_ms, new_entries_ok=new_entries_ok)
            # Run fee collection only after the lifecycle, and never mask a failed safety
            # operation. Mandatory attribution for entry/ADD/close remains in the lifecycle.
            if self.v.armed:
                active = self.s.active()
                if active:
                    for r in self.s.db.execute('SELECT * FROM orders WHERE session_id=?', (active['session'],)).fetchall():
                        self.sync_fills(r)
                if not active or (active['state'] != 'PENDING' and not self.s.db.execute(
                    "SELECT 1 FROM orders WHERE session_id=? AND (state IN ('SENDING','UNKNOWN') OR error IS NOT NULL)",
                    (active['session'],)).fetchone()):
                    with self.s.transaction():
                        self.s.set_meta('last_reconciliation_ms', int(time.time() * 1000))
        finally:
            self._cycle_fill_queries = None

    def _cycle(self, now_ms, *, new_entries_ok=True):
        session = self.s.active()
        if session is None:
            with self.s.transaction(): self.s.set_meta('last_cycle_ms', now_ms)
            return
        if not self.v.armed:
            raise ValueError('Live lifecycle present while adapter disarmed; reconcile before changing execution mode')
        p = json.loads(session['intention'])
        if session['state'] == 'PENDING':
            if now_ms < p['eligible_timestamp_ms']: return
            reason = ('entry_expired' if now_ms > p['expires_timestamp_ms'] else
                      'entries_review_blocked' if self.s.meta('entries_blocked') else None)
            if reason:
                with self.s.transaction(): self.s.session_state(session['session'], 'SKIPPED', reason)
                return
            if not new_entries_ok:
                return
            with background_reads():
                spec, available, settings = self.entry_guard(now_ms)
                quote = self.quote(now_ms)
            plan = plan_order(p, spec, quote, equity=self.s.equity(self.c['initial_equity']), available=available,
                              leverage=settings['leverage'], max_notional=settings['maxNotionalValue'])
            plan['entry_quote'] = dict(bid=quote['bidPrice'], ask=quote['askPrice'], native_time_ms=quote['time'],
                                      local_observed_at_ms=int(time.time()*1000), server_offset_ms=self.v.offset)
            with self.s.transaction():
                self.s.db.execute("UPDATE sessions SET plan=?,state='ENTRY_PENDING' WHERE session=?", (canonical_json(plan), session['session']))
                cid = self._market(session, 'ENTRY', number(plan['quantity']))
            session = self.s.active()
            self.drive(cid)
        else:
            plan = json.loads(session['plan'])
        for row in self.s.db.execute('SELECT * FROM orders WHERE session_id=?', (session['session'],)).fetchall():
            # Refresh exits/recovery first; PREPARED orders are submitted only by their owning lifecycle stage.
            if row['state'] == 'PREPARED' and row['role'] == 'ENTRY':
                with self.s.transaction():
                    self.s.db.execute('DELETE FROM orders WHERE client_id=?', (row['client_id'],))
                    self.s.db.execute("UPDATE sessions SET plan=NULL,state='PENDING' WHERE session=?", (row['session_id'],))
                return  # Revalidate a prepared entry left by restart before any submit.
            elif row['state'] != 'PREPARED' or row['role'] in ('ENTRY', 'CLOSE'):
                self.drive(row['client_id'])
        entry = self.s.db.execute("SELECT * FROM orders WHERE session_id=? AND role='ENTRY'", (session['session'],)).fetchone()
        amount, other = self.position()
        sign = 1 if plan['direction'] == 'long' else -1
        if other: self.block('unexpected_other_instrument_position')
        if amount and (amount * sign < 0 or abs(amount) > number(plan['quantity'])):
            self.block('unexpected_position_direction_or_size; operator required')
            return
        if not amount:
            if entry and entry['state'] not in TERMINAL and now_ms > p['expires_timestamp_ms']:
                self.cancel(entry)
                entry = self.s.db.execute("SELECT * FROM orders WHERE session_id=? AND role='ENTRY'", (session['session'],)).fetchone()
            if entry and entry['state'] in TERMINAL:
                self._cleanup(self.s.active(), now_ms)
            return
        stop = self._protect(session, plan)
        if stop['state'] not in ('NEW', 'TRIGGERING', 'TRIGGERED'):
            self._exit(session, amount, 'protective_stop_not_confirmed')
            return
        if session['state'] == 'EXIT_PENDING' or now_ms >= plan['force_exit_ms']:
            self._exit(session, amount, session['reason'] or 'time_exit')
            return
        if entry['state'] in ('SENDING', 'UNKNOWN', 'REJECTED'):
            self._exit(session, amount, 'entry_status_uncertain')
            return
        if entry['state'] not in TERMINAL:
            if now_ms > p['expires_timestamp_ms']: self.cancel(entry)
            return  # Stop closePosition already protects any partial entry.
        response = json.loads(entry['response']) if entry['response'] else {}
        filled, price = number(response.get('executedQty', '0')), positive(response.get('avgPrice', '0'))
        split_grid = 10 * number(plan['quantity_step'])
        if not filled or filled % split_grid or filled / 10 < number(plan['min_qty']) or sign * (price - number(plan['stop'])) <= 0:
            self._exit(session, amount, 'partial_fill_or_price_cannot_meet_contract')
            return
        plan.update(actual_entry_price=str(price), actual_entry_quantity=str(filled),
                    actual_initial_price_risk=str(filled * abs(price-number(plan['stop']))),
                    entry_slippage_bps=str(sign * (price/number(plan['entry_reference']) - 1) * 10000))
        with self.s.transaction():
            self.s.db.execute('UPDATE sessions SET plan=? WHERE session=?', (canonical_json(plan), session['session']))
        target = rounded(price + sign * abs(price - number(plan['stop'])), number(plan['tick_size']), up=sign == 1)
        params = dict(symbol=self.symbol, side='SELL' if sign == 1 else 'BUY', positionSide='BOTH', type='LIMIT',
                      quantity=str(filled / 10), price=str(target), timeInForce='GTC', reduceOnly='true',
                      newClientOrderId=order_id(session['id'], 'tp1'))
        tp = self.drive(self._prepare(session['session'], 'TP1', params))
        if tp['state'] == 'REJECTED': self.block('TP1_rejected; original stop/time exit retained')
        with self.s.transaction():
            self.s.session_state(session['session'], 'OPEN')
            self.s.set_meta('last_cycle_ms', now_ms)
