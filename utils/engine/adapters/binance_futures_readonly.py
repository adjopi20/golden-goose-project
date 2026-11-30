"""Allowlisted Binance USD-M GETs only. No order, cancel, or account mutation API."""
import base64
from contextlib import contextmanager
from contextvars import ContextVar
import hmac
from pathlib import Path
import re
import time
from urllib.parse import urlencode

import requests

from utils.engine.adapters.binance_rest_budget import RestBudget, RestDeferred, RestReadThrottled


_background = ContextVar("binance_rest_background", default=False)


@contextmanager
def background_reads():
    token = _background.set(True)
    try:
        yield
    finally:
        _background.reset(token)


class PreflightError(ValueError):
    """Only messages safe to show without credentials or raw venue responses."""


def secret_bytes(path, limit):
    try:
        with Path(path).open('rb') as handle:
            value = handle.read(limit + 1)
    except (OSError, TypeError):
        raise PreflightError('Cannot read a required secret mount; check path/permissions') from None
    if len(value) > limit or not value:
        raise PreflightError('Invalid secret file size')
    return value


class BinanceFuturesReadOnly:
    rest_background = False
    BASE = 'https://fapi.binance.com'
    PUBLIC = {'/fapi/v1/time', '/fapi/v1/exchangeInfo', '/fapi/v1/ticker/bookTicker'}
    PRIVATE = {'/fapi/v3/account', '/fapi/v3/balance', '/fapi/v1/accountConfig', '/fapi/v3/positionRisk',
               '/fapi/v1/openOrders', '/fapi/v1/openAlgoOrders',
               '/fapi/v1/symbolConfig', '/fapi/v1/commissionRate'}

    def __init__(self, *, api_key_file=None, private_key_file=None, passphrase_file=None,
                 hmac_secret_file=None, session=None, api_key=None, budget=None):
        if hmac_secret_file is not None and (private_key_file is not None or passphrase_file is not None):
            raise PreflightError('Choose one Binance signing method per account')
        self.hmac_secret_file = hmac_secret_file
        self.api_key_file = api_key_file
        self._provided_key = api_key
        self.private_key_file = private_key_file
        self.passphrase_file = passphrase_file
        self.http = session if session is not None else requests.Session()
        self.http.trust_env = False
        self._key = self._signer = None
        self.offset = None
        self.budget = budget if budget is not None else RestBudget()

    def load_credentials(self):
        from cryptography.exceptions import UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        if self._signer is not None:
            return
        try:
            key = (self._provided_key.strip() if self._provided_key is not None else
                   secret_bytes(self.api_key_file, 1024).decode('utf-8-sig').strip())
        except UnicodeError:
            raise PreflightError('API key file must contain the API key as plain text') from None
        if not re.fullmatch(r'[A-Za-z0-9]{16,512}', key):
            raise PreflightError('Invalid API key file; do not paste a private key into it')
        if self.hmac_secret_file is not None:
            secret = secret_bytes(self.hmac_secret_file, 1024).strip()
            if not re.fullmatch(rb'[A-Za-z0-9]{16,512}', secret):
                raise PreflightError('Invalid Binance HMAC secret file')
            self._key, self._signer = key, secret
            return
        pem = secret_bytes(self.private_key_file, 65536)
        password = None
        if self.passphrase_file:
            try:
                with Path(self.passphrase_file).open('rb') as handle:
                    password = handle.read(4097).rstrip(b'\r\n') or None
            except OSError:
                raise PreflightError('Cannot read passphrase mount') from None
            if password and len(password) > 4096:
                raise PreflightError('Passphrase file too large')
        try:
            signer = load_pem_private_key(pem, password=password)
        except (ValueError, TypeError, UnsupportedAlgorithm):
            raise PreflightError('Cannot load private PEM; check key type and passphrase mount') from None
        if not isinstance(signer, Ed25519PrivateKey):
            raise PreflightError('The PEM signing key must be Ed25519')
        self._key, self._signer = key, signer

    def _signature(self, fields):
        payload = urlencode(fields).encode('ascii')
        if self.hmac_secret_file is not None:
            return hmac.digest(self._signer, payload, 'sha256').hex()
        return base64.b64encode(self._signer.sign(payload)).decode('ascii')

    def get(self, path, **parameters):
        if path not in self.PUBLIC | self.PRIVATE:
            raise PreflightError('Endpoint not allowed by read-only preflight')
        return self._get(self.BASE, path, parameters, signed=path in self.PRIVATE)

    def account_uid(self):
        result = self._get('https://api.binance.com', '/api/v3/account',
                           {'omitZeroBalances': 'true'}, signed=True)
        uid = result.get('uid') if isinstance(result, dict) else None
        if type(uid) is not int or uid <= 0:
            raise PreflightError('Binance account UID missing or invalid')
        return uid

    def _reserve(self, method, path, params):
        opens_risk = (method == 'POST' and path == '/fapi/v1/order' and params.get('reduceOnly') != 'true')
        return self.budget.acquire(method, path, params, background=(
            opens_risk or (method == 'GET' and (self.rest_background or _background.get()))))

    def _observe(self, ticket, response, payload=None):
        if ticket is not None:
            self.budget.observe(ticket, response, payload)

    def _get(self, base, path, parameters, *, signed):
        if any(k in parameters for k in ('signature', 'timestamp', 'recvWindow')):
            raise PreflightError('Caller cannot override signing parameters')
        params, headers = dict(parameters), {}
        if signed:
            self.load_credentials()
            if self.offset is None:
                raise PreflightError('Synchronize server time before authenticated reads')
        ticket = self._reserve('GET', path, params)
        if signed:
            params.update(timestamp=int(time.time() * 1000) + self.offset, recvWindow=5000)
            params['signature'] = self._signature(params)
            headers['X-MBX-APIKEY'] = self._key
        try:
            response = self.http.get(base + path, params=params, headers=headers,
                                     timeout=(5, 15), allow_redirects=False)
        except requests.RequestException:
            if ticket is not None:
                self.budget.transport_failure(ticket)
            # requests exceptions may contain a signed URL. Never display them.
            raise RestDeferred('venue_read_transport', 1) from None
        try:
            result = response.json()
        except ValueError:
            self._observe(ticket, response)
            if response.status_code == 200:
                raise PreflightError('Invalid JSON from Binance GET') from None
            result = None
        else:
            self._observe(ticket, response, result)
        code = result.get('code') if isinstance(result, dict) and type(result.get('code')) is int else None
        if response.status_code in (418, 429) or code in (-1003, -1015):
            raise RestReadThrottled('venue_throttled_read', 1)
        if response.status_code in (408, 500, 502, 503, 504) or code == -1021:
            raise RestDeferred('venue_read_unavailable', 1)
        if response.status_code != 200 or (code is not None and code < 0):
            raise PreflightError(f'Binance GET failed: HTTP {response.status_code}, code {code}; no automatic retry')
        if not isinstance(result, (dict, list)):
            raise PreflightError('Unexpected Binance GET response shape')
        return result

    def sync_time(self):
        before = int(time.time() * 1000)
        row = self.get('/fapi/v1/time')
        after = int(time.time() * 1000)
        stamp = row.get('serverTime') if isinstance(row, dict) else None
        if type(stamp) is not int or stamp <= 0 or not 0 <= after - before <= 5000:
            raise RestDeferred('venue_time_sync', 1)
        self.offset = stamp - (before + after) // 2

    def close(self):
        self.http.close()
