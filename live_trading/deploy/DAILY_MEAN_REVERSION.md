# Daily Mean Reversion — persiapan server dan warm-up

Target BNBUSDC CHECKPOINT-003 dan LTCUSDC CHECKPOINT-005, engine v19
`CoordinatedAccount`. Wallet fisik 102 USDC telah diterima pemilik. Masing-masing
jurnal bermodal awal 100 USDC, risiko 1,2% equity sendiri, fee assumption 4 bps
per sisi, leverage maksimum 5x. Collateral admission memakai available balance
aktual dan reservasi peer. Tidak ada transfer atau hard cap pool.

Tahap ini mengizinkan collection dan dua worker disarmed. Entry live masih
memerlukan persetujuan terpisah. Jalankan langkah ini hanya pada Biznet sebagai
operator sesuai [host boundary](../../docs/operations/PRODUCTION_HOST_BOUNDARY.md).

## Notifier Telegram Daily MR

Gunakan proyek pusat `golden-goose-engine-alerts` dan service `ops-alerts`
yang sudah aktif. Overlay [Daily MR](daily-mr.alerts.compose.yaml) memuat
[konfigurasi live](daily-mr-alerts.live.json) dengan 12 target sebelumnya,
termasuk ZEC M1, serta BNBUSDC CP003, LTCUSDC CP005, ETHUSDC CP006 dan SOLUSDC CP007. Jurnal dibaca melalui
mount read-only. Pertahankan monitor ID, volume `alert_data`, Telegram env,
image notifier terverifikasi dan antrean existing.

Profil [Monte Carlo](burst-performance.json) memakai 94 closed trade BNBUSDC_0003,
120 LTCUSDC_0002, 201 ETHUSDC_0008 dan 90 SOLUSDC_0049 dari ledger yang dipin
checkpoint. Urutkan menurut waktu exit, kalikan net R dengan risiko live 0,012
untuk BNB/LTC atau 0,01 untuk ETH/SOL, lalu gunakan
`model_development.phase_3.monte_carlo.shuffle_trade_paths` dengan equity 1,
500 shuffle dan seed 20260927. Untuk setiap horizon simpan mean, P95 dan P99 dari
kerugian net kumulatif, maximum closed-equity drawdown dan loss streak terpanjang.
Mulai trade tertutup ke-20 per jurnal, bandingkan drawdown saat ini dari puncak
equity tertutup serta loss streak aktif dengan batas P99 maximum drawdown dan
streak terpanjang tersebut. Kerugian net kumulatif tidak dipakai sebagai pemicu
alert atau penghalang recovery. Gabungkan metrik yang melewati batas dalam satu pesan per
model/aset. Selama ada pelanggaran, kirim reminder dengan metrik terbaru paling
cepat 24 jam setelah pengiriman warning terakhir, termasuk setelah restart atau
episode baru. Nilai sama dengan batas tidak memicu alert. Kemenangan mereset
streak; drawdown berhenti melanggar saat kembali <= batas P99.
Kirim satu RECOVERY setelah semua metrik kembali dalam batas, tanpa menunggu
cooldown warning. Perbaikan sebagian tetap mengirim reminder untuk metrik yang
masih melanggar. Kegagalan baca tidak dianggap pulih.
Alert teknis tetap memakai aturan existing. Warm-up pertama ETH/SOL mengabaikan
status disarmed sampai worker pertama kali armed. Setelah horizon sumber, gunakan
jumlah trade terakhir sesuai baseline. Live memakai net P&L setelah fee dan funding dibagi equity
sebelum entry. Alert performa hanya memberi informasi.

Gunakan direktori release dari commit terverifikasi. Untuk perubahan kode,
build image notifier dengan `utils/engine/deploy/Dockerfile.alerts` dan tetapkan
`BURST_ALERTS_COMMIT` ke revisi terverifikasi. Pertahankan env proyek notifier.
Isi `VP_STATE` dan `ZEC_M1_PREPARED_STATE` dengan
path jurnal dari mount worker masing-masing. Gunakan kedua file berikut sebagai
pengganti kombinasi dengan overlay khusus ZEC.

```bash
cd "$REL/live_trading/deploy"
mon=(docker compose -p golden-goose-engine-alerts --profile daily-mr-monitor
     -f burst-alerts.compose.yaml -f daily-mr.alerts.compose.yaml)
"${mon[@]}" config --quiet
```

Sebelum cutover, cocokkan target existing, image, volume outbox, mount dan
identitas jurnal. Pastikan empat jurnal terbaca sebagai UID notifier, heartbeat
segar, kontrak sesuai dan empat profil terpetakan. Simpan bukti sebelum/sesudah
di luar source. Jika gate lulus, recreate hanya notifier dengan
`"${mon[@]}" up -d --no-deps --no-build --pull never --force-recreate ops-alerts`.
Verifikasi health, 16 target, antrean dan status delivery, serta ID/image worker
dan collector. Jika gagal, pulihkan konfigurasi dan image notifier sebelumnya
dengan outbox yang sama. Gunakan tes lokal `live_trading/tests/test_daily_mr_alerts.py`
untuk simulasi alert, tanpa menulis ke jurnal produksi.

## 1. Release dan baseline

Gunakan SHA commit baru yang dipublikasikan oleh sesi laptop sebagai `REV`.
Commit pendahulu `0f8303146bde7db5d6ce6d91dfb5a8276062901b` sudah memiliki
image dan receipt build, tetapi versi BNB tersebut mengulang query profil
sepanjang sesi sebelumnya tidak lengkap. Release ini menyimpan marker sesi
unready untuk menghindari backlog ketika cold start. Checkpoint dan engine v19
tetap sama. Bangun image worker baru dari archive Git exact commit.

```bash
set -euo pipefail
umask 077
REV='<SHA penuh yang dipublikasikan dan disetujui>'
REPO='<path checkout Git existing>'
REPORT="$HOME/reports/deploy/daily-mr-${REV:0:7}-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$REPORT"
test "$(git -C "$REPO" ls-remote origin refs/heads/main | cut -f1)" = "$REV"
git -C "$REPO" fetch origin main
git -C "$REPO" rev-parse "$REV^{tree}" > "$REPORT/git-tree.txt"
git -C "$REPO" archive --format=tar "$REV" > "$REPORT/source.tar"
sha256sum "$REPORT/source.tar" > "$REPORT/archive-sha256.txt"
REL=$(mktemp -d "$HOME/.local/share/golden-goose/release-${REV:0:7}-XXXXXX")
tar -xf "$REPORT/source.tar" -C "$REL"
VP_IMAGE="golden-goose/volume-profile:$REV"
docker build --build-arg "CODE_VERSION=$REV" \
  -f "$REL/utils/engine/deploy/Dockerfile.burst-live" \
  -t "$VP_IMAGE" "$REL" 2>&1 | tee "$REPORT/build.log"
docker image inspect --format '{{.Id}} {{index .Config.Labels "org.opencontainers.image.revision"}}' \
  "$VP_IMAGE" > "$REPORT/worker-image.txt"
test "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$VP_IMAGE")" = "$REV"
docker run --rm --network none --entrypoint python "$VP_IMAGE" -c '
from live_trading.live_model import verify_release
from utils.model_registry import verify_model
for symbol in ("bnbusdc", "ltcusdc"):
    c = verify_model("/app/live_trading/live_model/mean_reversion_by_volume_profile/"+symbol+"/strategy.py")
    print(c["symbol"], c["checkpoint"]["id"], c["engine_release"]["path"], c["risk_fraction"], c["initial_equity"])
verify_release()
print("registry PASS")' | tee "$REPORT/package-verification.txt"

fleet() {
  docker inspect --format '{{.Name}} {{.Id}} {{.Image}}' $(docker ps -aq) | sort
}
fleet > "$REPORT/fleet-before.txt"
```

Simpan bukti conformance build, actual image ID, registry, konfigurasi efektif
dan volume. Bandingkan roster 20 container existing dengan bukti lama di
`$HOME/reports/deploy/daily-mr-0f83031/`. Periksa native protection dan posisi
worker existing secara read-only, termasuk unresolved mutation atau deadline
exit yang dekat sebelum rollout collector. Pastikan ada kapasitas disk untuk
dua hari aggregate-print journal, WAL dan feed, serta headroom CPU/memori.
Gunakan receipt terpisah per perubahan dan post-check sesuai
[deployment receipt](README.md#deployment-receipt-and-scope-gate).
Helper `deployment_receipt.py` saat ini mengasumsikan replacement satu model
terdaftar dengan baseline container. Untuk perubahan feed dan penambahan dua
service baru ini, simpan receipt operasional dengan source/tree/archive, target,
image ID, config hash, command/mount/port, writer ownership, preserved roster,
rollback dan hasil check aktual. Jangan mengisi baseline model fiktif untuk
collector atau worker baru. FAIL/UNVERIFIED pada keselamatan replacement
menghentikan replacement itu.

## 2. Margin broker

Pada akun daily mean reversion yang UID-nya telah dicocokkan dengan dua
account JSON, ulangi pemeriksaan flat dan zero open orders/algo. Gunakan
Binance USDⓈ-M Futures, buka kontrak BNBUSDC dan LTCUSDC satu per satu,
pilih Cross → Isolated pada margin selector simbol, konfirmasi, lalu pastikan
leverage 5x dan auto-add margin Off. Pertahankan one-way dan single-asset.
Jangan menempatkan order untuk mengubah setting. Jalur ini memakai UI broker
karena adapter REST existing hanya mengizinkan GET dan mutation order/algo
yang diproteksi. Endpoint setting margin juga belum terdaftar di shared REST
budget. [Petunjuk Binance](https://www.binance.com/en/support/faq/detail/360038075852).
Verifikasi ulang via read-only server pada bagian 6. Margin CROSSED atau
warm-up belum lengkap hanya memblokir tahap entry.

## 3. Rollout collector existing, hanya konfigurasi subscription

Collector existing memakai satu DB, outbox dan source epoch per venue/product.
Konfigurasi exact release memuat ETHUSDC, HYPEUSDT, INJUSDT, UNIUSDC, BNBUSDC,
LTCUSDC dan `nats://nats:4222`. Collector source tidak berubah untuk rollout
ini, sehingga gunakan image collector existing yang sudah terbukti dengan
binding konfigurasi baru. Cocokkan image ID, schema/owner/environment feed dan
state sebelum change. Jangan menjalankan project collector baru.

```bash
COL=golden-goose-live-market-binance-collector-1
docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}} {{index .Config.Labels "com.docker.compose.service"}} {{index .Config.Labels "com.docker.compose.project.working_dir"}} {{index .Config.Labels "com.docker.compose.project.config_files"}}' "$COL"
docker inspect --format '{{range .Mounts}}{{println .Destination .Source .Type .RW}}{{end}}' "$COL" > "$REPORT/collector-mounts-before.txt"
docker inspect --format '{{.Id}} {{.Image}} {{.Config.Image}} {{json .Config.Cmd}}' "$COL" > "$REPORT/collector-before.txt"
docker cp "$COL:/app/config/binance.json" "$REPORT/feed-before.json"
export GG_MARKET_IMAGE=$(docker inspect --format '{{.Config.Image}}' "$COL")
test "$(docker image inspect --format '{{.Id}}' "$GG_MARKET_IMAGE")" = "$(docker inspect --format '{{.Image}}' "$COL")"
export GG_BINANCE_FEED_CONFIG="$REL/utils/engine/deploy/market_feed/burst-binance.json"
sha256sum "$GG_BINANCE_FEED_CONFIG" > "$REPORT/feed-after.sha256"
```

Rekonstruksi `market` sebagai array command Compose existing dari label di atas,
dengan project `golden-goose-live-market`, working directory, urutan `-f` dan
external `--env-file` yang digunakan operator pada rollout sebelumnya. Contoh
di bawah memakai satu file. Tambahkan semua overlay existing jika ada.

```bash
market=(docker compose -p golden-goose-live-market \
  --project-directory '<working directory existing>' \
  --env-file '<env file existing>' -f '<compose file existing>')
"${market[@]}" config --quiet
"${market[@]}" config --format json | python3 -c '
import json,sys
s=json.load(sys.stdin)["services"]["binance-collector"]
print(json.dumps({k:s[k] for k in ("image","command","volumes","networks","group_add")}, indent=2))'
```

Hasil harus cocok dengan baseline untuk `/data`, `/rest-budget`, image ID,
command, group, networks dan rate limits. Satu-satunya perubahan target adalah
bind source `/app/config/binance.json`. Jangan cetak raw Compose env/inspect.
Ambil snapshot feed dan broker di bagian 4 sebelum menjalankan penggantian;
simpan cursor, epoch, stream identity, mount dan roster untuk pembanding.
Sesudah scope gate dan native protection PASS, jalankan:

```bash
"${market[@]}" up -d --no-deps --no-build --pull never binance-collector
docker inspect --format '{{range .Mounts}}{{println .Destination .Source .Type .RW}}{{end}}' "$COL" > "$REPORT/collector-mounts-after.txt"
fleet > "$REPORT/fleet-after-collector.txt"
diff -u "$REPORT/fleet-before.txt" "$REPORT/fleet-after-collector.txt" || true
```

Hanya ID container collector boleh berubah. `/data`, `/rest-budget` dan
source epoch harus tetap. NATS, broker volume, private streams, seluruh worker
existing dan notifier dipertahankan. Periksa juga setting rate/GID actual
collector dan worker existing, jangan mengubah shared limiter. Bila feed
existing gagal pulih, rollback hanya config binding collector ke path/image
baseline yang telah diverifikasi, memakai `up -d --no-deps --no-build --pull
never binance-collector`. Jurnal feed terbaru dan checkpoint tetap digunakan.

## 4. Feed, coverage dan JetStream

Jalankan snapshot berikut sebelum dan setelah rollout. Simpan output terpilih
dengan nama berbeda. Saat baseline, BNB/LTC boleh belum tersedia. Sesudah
rollout ulangi selama beberapa menit hingga enam simbol memiliki pesan fresh
dan outbox stabil. Jangan panggil warmup candle collector untuk menggantikan
native aggregate-trade warm-up model.

```bash
docker exec -i "$COL" python - <<'PY'
import asyncio, json, sqlite3, time
from contextlib import closing
from utils.engine.collectors.market_data.broker import connect

symbols = ('ETHUSDC','HYPEUSDT','INJUSDT','UNIUSDC','BNBUSDC','LTCUSDC')
with closing(sqlite3.connect('file:/data/binance.sqlite?mode=ro', uri=True)) as db:
    meta = dict(db.execute("SELECT key,value FROM metadata WHERE key IN ('source_epoch','stream_sequence','last_loop_ms','last_publish_ms','environment','venue','schema')"))
    print('feed metadata', meta)
    for s, raw in db.execute('SELECT symbol,state FROM feeds'):
        st = json.loads(raw)
        print(s, st['cursor']['agg_trade_id'], st['cursor']['timestamp_ms'],
              st['coverage_start_ms'], st['complete_from_ms'])
    print('outbox', db.execute('SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM outbox').fetchone())

async def main():
    nc = await asyncio.wait_for(connect('nats://nats:4222'), 5)
    try:
        js = nc.jetstream()
        info = await js.stream_info('GG_EXEC_V1')
        print('stream', info.created, info.config.max_age, info.config.max_bytes, info.state.messages)
        for symbol in symbols:
            try:
                msg = await js.get_last_msg('GG_EXEC_V1', f'exec.v1.binance.futures.{symbol}.trade')
                event = json.loads(msg.data)
                print(symbol, 'seq', msg.seq, 'source', event['source_sequence'],
                      'age_ms', int(time.time()*1000)-event['event_timestamp_ms'],
                      'epoch', event['source_epoch'], 'quality', event['quality'])
            except Exception as exc:
                print(symbol, 'MISSING_OR_UNVERIFIED', type(exc).__name__)
    finally:
        await nc.close()
asyncio.run(main())
PY
```

Untuk setiap simbol perlu cursor maju, timestamp fresh, epoch cocok dengan DB,
dan pesan JetStream valid. Periksa log `FEED_DISCONNECTED`, `MARKET_INVALID`,
gap/reset coverage, outbox dan headroom REST. Pastikan stream creation identity,
retention 7200 detik dan max bytes tetap. Gap pada suatu simbol perlu bukti
recovery atau coverage baru. Health collector saja tidak membuktikan coverage.

## 5. Dua worker disarmed persisten dan restart

Gunakan journal existing yang telah dibuat; external account JSON masih valid
jika frozen config hash cocok. Tidak perlu jurnal, akun, broker atau private
feed baru. Set external env berikut, menggunakan shared REST GID/rate existing.

```bash
CFG="$HOME/.config/golden-goose/daily-mean-reversion"
export VP_IMAGE VP_ARMING_ENV="$CFG/arming-disabled.env"
vp=(docker compose -p golden-goose-volume-profile --env-file "$CFG/deployment.env" \
    -f "$REL/live_trading/deploy/volume-profile.compose.yaml" \
    -f "$REL/live_trading/deploy/volume-profile.disarmed.compose.yaml")
"${vp[@]}" config --quiet
"${vp[@]}" config --format json | python3 -c '
import json,sys
services=json.load(sys.stdin)["services"]
assert set(services)=={"bnb-vp-live","ltc-vp-live"}
for name,s in services.items():
    cmd=s["entrypoint"]+s["command"]
    assert not {"--armed","--preflight","--duration"}.intersection(cmd)
    assert s.get("environment",{}).get("BINANCE_PRODUCTION_ACK", "")==""
    assert s["restart"]=="unless-stopped"
    print(name, cmd, s["image"], s["restart"], s["volumes"])'
```

Konfirmasi mount `/data` menunjuk
`/home/adjopi20/.local/share/golden-goose/hype-burst`, `/rest-budget` ke
`/home/adjopi20/.local/share/golden-goose/binance-rest-budget`, secret read-only
ke `$CFG/futures`, network external `golden-goose-live-market_broker`, dan
image ID cocok. Pastikan satu writer/journal dan account/symbol. Setelah check,
start masing-masing service dengan project/dua file yang sama.

```bash
"${vp[@]}" up -d --no-deps --no-build --pull never bnb-vp-live
"${vp[@]}" up -d --no-deps --no-build --pull never ltc-vp-live
"${vp[@]}" ps
for service in bnb-vp-live ltc-vp-live; do
  cid=$("${vp[@]}" ps -q "$service")
  docker inspect --format '{{.Id}} {{.Image}} {{json .Config.Cmd}} {{.HostConfig.RestartPolicy.Name}}' "$cid"
done
fleet > "$REPORT/fleet-after-workers.txt"
```

Tidak boleh muncul `--armed`, `--preflight` atau `--duration` pada command
container. Periksa heartbeat, `worker_armed=0`, no active session/orders/fills,
equity 100 masing-masing, durable ID berbeda dan cursor meningkat.

Snapshot berikut membaca setiap journal secara read-only dan menampilkan
readiness serta lag consumer langsung dari NATS. Jalankan untuk kedua service
sebelum dan sesudah satu controlled `"${vp[@]}" restart SERVICE` per worker;
durable ID, profile, ATR dan cursor harus lanjut tanpa kehilangan coverage.

```bash
for service in bnb-vp-live ltc-vp-live; do
  "${vp[@]}" exec -T "$service" python - "$service" <<'PY'
import asyncio, json, sqlite3, sys, time
from contextlib import closing
from importlib import import_module
from utils.engine.collectors.market_data.broker import connect

asset = {'bnb-vp-live':'bnbusdc','ltc-vp-live':'ltcusdc'}[sys.argv[1]]
m = import_module('live_trading.live_model.mean_reversion_by_volume_profile.'+asset+'.strategy')
now = int(time.time()*1000)
first, opening, end = m.session_bounds(now)
with closing(sqlite3.connect('file:/data/'+m.DATABASE+'?mode=ro', uri=True)) as db:
    def meta(key, default=None):
        row = db.execute('SELECT value FROM metadata WHERE key=?',(key,)).fetchone()
        return row[0] if row else default
    def obj(key):
        return json.loads(meta(key,'null'))
    state, atr, cursor = (obj(k) for k in ('mr_state','mr_atr','public_cursor'))
    durable = obj('burst_consumer_id')
    profile_ready = bool(state and state['opening']==opening and
                         state.get('val',0)<state.get('poc',0)<state.get('vah',0))
    atr_ready = (asset!='bnbusdc' or bool(atr and atr['value'] is not None and
                 atr['value']>0 and 0<=now-atr['available_ms']<m.HOUR))
    print('symbol', m.SYMBOL, 'armed', meta('worker_armed'), 'heartbeat_age_ms',
          now-int(meta('worker_heartbeat_ms','0')), 'error', meta('worker_error'))
    print('prior_NY_ms', first, opening, 'profile_ready', profile_ready, 'state', state,
          'ATR_ready', atr_ready, 'ATR', atr, 'open_hour', obj('mr_hour'))
    print('cursor', cursor, 'age_ms', now-cursor['timestamp_ms'] if cursor else None,
          'consumer', durable, 'broker_identity', obj('burst_broker_identity'),
          'epoch', obj('burst_source_epoch'), 'committed_stream_seq',obj('burst_broker_sequence'))
    print('retained_print_bounds', db.execute('SELECT stamp FROM mr_prints ORDER BY id LIMIT 1').fetchone(),
          db.execute('SELECT stamp FROM mr_prints ORDER BY id DESC LIMIT 1').fetchone())
    print('active_sessions', db.execute("SELECT COUNT(*) FROM sessions WHERE state NOT IN ('DISARMED','SKIPPED','CLOSED')").fetchone()[0],
          'orders', db.execute('SELECT COUNT(*) FROM orders').fetchone()[0],
          'fills', db.execute('SELECT COUNT(*) FROM fills').fetchone()[0],
          'recent_resets', db.execute("SELECT kind,payload FROM audit WHERE kind IN ('profile_reset','feed_gap') ORDER BY id DESC LIMIT 5").fetchall())

async def main():
    if not durable:
        print('consumer pending creation'); return
    nc = await asyncio.wait_for(connect('nats://nats:4222'), 5)
    try:
        info = await nc.jetstream().consumer_info('GG_EXEC_V1',durable)
        print('consumer', info.config.filter_subject, 'pending', info.num_pending,
              'ack_pending', info.num_ack_pending, 'redelivered', info.num_redelivered,
              'delivered_stream', info.delivered.stream_seq, 'ack_floor_stream', info.ack_floor.stream_seq)
    finally:
        await nc.close()
asyncio.run(main())
PY
done
```

Warm-up memerlukan satu sesi NY 09:30–09:30 sebelumnya yang lengkap dengan
chronological native aggTrades, ditandai `mr_state` dengan VAL/POC/VAH valid
untuk sesi NY saat ini. Marker `done=True` tanpa VAL/POC/VAH berarti profil
belum siap. BNB juga membutuhkan previous close dan 14 completed UTC 1H true
ranges berturut-turut (Wilder ATR14); `available_ms` adalah batas jam selesai.
Jangan memperkirakan kesiapan hanya dari waktu proses berjalan. Retensi
JetStream dibatasi waktu dan ukuran, sehingga cold start di tengah sesi dapat
melewatkan satu boundary penuh dan siap pada boundary berikutnya. Jika source
gap tidak bisa direpair, model reset profil dan ATR BNB lalu memulai coverage
baru. Pantau lag, pending/redelivery dan cursor agar restart tidak melewati
retensi; receipt recovery membutuhkan kontinuitas ID dan epoch. Sesi yang sudah
menemukan kandidat saat disarmed dapat bertanda `done=True` dengan profil valid
atau sesi `DISARMED`. Jangan replay kandidat lampau setelah arming.

## 6. Read-only broker preflight dan handoff

Ulangi read-only broker check via exact image dengan shared REST mount dan
credentials existing. Contoh memakai service BNB setelah kedua worker ada.
Periksa UID terhadap account JSON, flat seluruh akun, zero open orders/algo,
saldo 102 USDC, mode, fee dan settings dua simbol; jangan cetak UID/keys/raw
account response pada receipt umum.

```bash
"${vp[@]}" exec -T bnb-vp-live python - <<'PY'
import json
from decimal import Decimal
from pathlib import Path
from utils.engine.execution.burst_futures import BurstFuturesOrders

root=Path('/run/account-secrets')
v=BurstFuturesOrders(execution_enabled=False, api_key_file=root/'api-key', hmac_secret_file=root/'hmac-secret')
try:
    v.sync_time()
    uid=str(v.account_uid())
    cfg=v.read('/fapi/v1/accountConfig')
    assert cfg['canTrade'] and not cfg['dualSidePosition'] and not cfg['multiAssetsMargin']
    assert all(Decimal(p['positionAmt'])==0 for p in v.read('/fapi/v3/positionRisk'))
    assert not v.read('/fapi/v1/openOrders') and not v.read('/fapi/v1/openAlgoOrders')
    balance=next(a for a in v.read('/fapi/v3/account')['assets'] if a['asset']=='USDC')
    print('wallet',balance['walletBalance'],'available',balance['availableBalance'])
    for symbol in ('BNBUSDC','LTCUSDC'):
        assert uid==str(json.loads((root/(symbol.lower()+'.json')).read_text())['expected_account_uid'])
        setting=next(s for s in v.read('/fapi/v1/symbolConfig',symbol=symbol) if s['symbol']==symbol)
        fee=v.read('/fapi/v1/commissionRate',symbol=symbol)
        print(symbol,setting['marginType'],setting['leverage'],setting['isAutoAddMargin'],fee['takerCommissionRate'])
        assert setting['marginType']=='ISOLATED' and setting['leverage']==5 and setting['isAutoAddMargin'] is False
        assert Decimal(fee['takerCommissionRate'])==Decimal('.0004')
    print('account and symbol settings PASS')
finally:
    v.close()
PY
```

Worker CLI `--preflight` membutuhkan writer lock pada canonical journal. Hentikan
dua worker disarmed dalam window pendek, jalankan preflight satu per satu dengan
command lengkap, kemudian hidupkan lagi memakai overlay disarmed, termasuk jika
preflight gagal akibat margin atau credential. Tidak ada worker duplikat pada
journal yang sama. Collector dan broker tetap berjalan.

```bash
"${vp[@]}" stop bnb-vp-live ltc-vp-live
for asset in bnbusdc ltcusdc; do
  case "$asset" in
    bnbusdc) service=bnb-vp-live; checkpoint=003 ;;
    ltcusdc) service=ltc-vp-live; checkpoint=005 ;;
  esac
  if "${vp[@]}" run --rm --no-deps -T "$service" \
      --database "/data/mr_volume_profile_${asset}_checkpoint_${checkpoint}.sqlite" \
      --account-settings "/run/account-secrets/$asset.json" \
      --api-key-file /run/account-secrets/api-key \
      --hmac-secret-file /run/account-secrets/hmac-secret \
      --market-nats-url nats://nats:4222 --preflight \
      > "$REPORT/${asset}-preflight.log" 2>&1; then
    echo "$asset preflight PASS"
  else
    echo "$asset preflight FAIL — review sanitized log"
  fi
done
"${vp[@]}" up -d --no-deps --no-build --pull never bnb-vp-live ltc-vp-live
```

Sesudah kedua preflight PASS dan warm-up dilanjutkan, cocokkan binding peer
yang akan digunakan coordinator tanpa membuka writer tambahan.

```bash
"${vp[@]}" exec -T bnb-vp-live python - <<'PY'
import hashlib, json, sqlite3
from contextlib import closing
from importlib import import_module
from pathlib import Path
from utils.engine.contracts import content_hash
from utils.engine.execution.burst_futures import BurstFuturesStore

root=Path('/run/account-secrets')
mods={s:import_module('live_trading.live_model.mean_reversion_by_volume_profile.'+s.lower()+'.strategy')
      for s in ('BNBUSDC','LTCUSDC')}
key_hash=hashlib.sha256((root/'api-key').read_text(encoding='utf-8-sig').strip().encode()).hexdigest()
for symbol,m in mods.items():
    account=json.loads((root/(symbol.lower()+'.json')).read_text())
    uid=str(account['expected_account_uid'])
    uid_hash=hashlib.sha256(uid.encode()).hexdigest()
    assert account['account_group']=='daily-mean-reversion'
    peer=next(s for s in mods if s!=symbol)
    expected=dict(mods[peer].Strategy.execution_config(armed=True),expected_account_uid=uid)
    assert account['peer_journals']=={peer:{'database':'/data/'+mods[peer].DATABASE,'config':expected}}
    own=dict(m.Strategy.execution_config(),expected_account_uid=uid)
    frozen={k:v for k,v in own.items() if k not in ('execution_enabled','accept_new_entries')}
    with closing(BurstFuturesStore(Path('/data')/m.DATABASE,own,read_only=True)) as journal:
        assert journal.meta('config_hash')==content_hash(frozen)
        assert journal.meta('key_hash')==key_hash and journal.meta('portfolio_account_uid')==uid_hash
        assert journal.meta('worker_symbol')==symbol and journal.meta('coordinated_account')=='1'
        assert not journal.active()
        print(symbol,'peer and journal identity PASS', 'equity',journal.equity('100'))
    with closing(sqlite3.connect('file:/data/portfolio-accounts.sqlite?mode=ro',uri=True)) as db:
        assert db.execute('SELECT uid_hash FROM account_uids WHERE name=?',(account['account_group'],)).fetchone()==(uid_hash,)
PY
```

Simpan evidence preflight, peer config identity check pada admission lock,
actual wallet, leverage, fee, allocation equity, collector/worker IDs dan pin
release. Validasi bootstrap/near-threshold feature parity BNB terhadap ATR14
canonical pada origin warm-up yang sama; catat beda origin terhadap riset dan
venue conformance yang masih belum terverifikasi. Health tidak membuktikan
lifecycle order native.

Laporkan tiga status independen kepada pemilik.

- **Collection** — enam simbol fresh, continuity/epoch/feed DB valid, stream
  dan roster existing dipertahankan, outbox/lag/REST acceptable.
- **Warm-up** — masing-masing previous NY profile ready, BNB completed ATR14
  ready, continuity dan durable consumer lolos restart, atau bukti detail yang
  masih kurang. Worker tetap disarmed selama menunggu.
- **Entry live** — belum diizinkan. Laporkan hasil broker preflight, parity,
  venue conformance dan status kesiapan di atas. Production acknowledgement
  tetap kosong; overlay disarmed tetap aktif sampai persetujuan terpisah.
