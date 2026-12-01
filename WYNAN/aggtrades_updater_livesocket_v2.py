import asyncio
import json
import os
import re
import tempfile
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import pandas as pd
import requests
import websockets
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

# Standard Binance UM Futures aggTrades Schema
COLUMN_NAMES = [
    "agg_trade_id",
    "price",
    "quantity",
    "first_trade_id",
    "last_trade_id",
    "transact_time",
    "is_buyer_maker",
]

BASE_INPUT_DIR = (
    Path(__file__).resolve().parent.parent / "WYNAN" / "binance_aggts_hist"
)

BINANCE_WS_BASE = "wss://fstream.binance.com/market/stream"
BINANCE_REST_AGGTRADES = "https://fapi.binance.com/fapi/v1/aggTrades"
BINANCE_VISION_DAILY = "https://data.binance.vision/data/futures/um/daily/aggTrades"


def create_resilient_session(
    retries: int = 5, backoff_factor: float = 1.5
) -> requests.Session:
    """Thread-safe HTTP session with connection pooling and automatic backoff retries."""
    session = requests.Session()
    retry_strategy = Retry(
        total=retries,
        backoff_factor=backoff_factor,
        status_forcelist=[429, 500, 502, 503, 504],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(
        max_retries=retry_strategy, pool_connections=20, pool_maxsize=20
    )
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


SESSION = create_resilient_session()


def get_symbol_folder(symbol: str) -> Path:
    folder = BASE_INPUT_DIR / f"{symbol.upper()}_current_data"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def atomic_write_parquet(df: pd.DataFrame, target_path: Path):
    """Thread-safe atomic Parquet writer using PyArrow (no global DuckDB lock contention)."""
    if df.empty:
        return

    clean_df = (
        df[COLUMN_NAMES]
        .drop_duplicates(subset=["agg_trade_id"], keep="last")
        .sort_values("agg_trade_id")
    )
    staging_path = target_path.parent / f".tmp_atomic_{target_path.name}"
    try:
        clean_df.to_parquet(
            staging_path, engine="pyarrow", compression="zstd", index=False
        )
        os.replace(staging_path, target_path)
    except Exception:
        staging_path.unlink(missing_ok=True)
        raise


def inspect_parquet_coverage(
    pqt_path: Path,
) -> tuple[int | None, int | None, int]:
    """Thread-safe inspection using an isolated DuckDB connection."""
    if not pqt_path.exists():
        return None, None, 0

    try:
        with duckdb.connect() as con:
            res = con.execute(
                f"""
                SELECT 
                    MAX(transact_time) AS max_ts,
                    MAX(agg_trade_id) AS max_id,
                    COUNT(*) AS row_cnt
                FROM read_parquet('{pqt_path.as_posix()}')
                """
            ).fetchone()
        return res[0], res[1], res[2]
    except Exception:
        return None, None, 0


def is_day_file_complete(pqt_path: Path, date_str: str) -> bool:
    """Verifies whether a historical daily Parquet file covers up to the end of that UTC day."""
    max_ts, _, row_cnt = inspect_parquet_coverage(pqt_path)
    if max_ts is None or row_cnt == 0:
        return False

    day_start = datetime.strptime(date_str, "%Y-%m-%d").replace(
        tzinfo=timezone.utc
    )
    min_expected_end_ts = int(
        (day_start + timedelta(hours=23, minutes=55)).timestamp() * 1000
    )
    return max_ts >= min_expected_end_ts


def _raw_trades_to_df(all_trades: list[dict]) -> pd.DataFrame:
    if not all_trades:
        return pd.DataFrame(columns=COLUMN_NAMES)

    df = pd.DataFrame(all_trades).rename(
        columns={
            "a": "agg_trade_id",
            "p": "price",
            "q": "quantity",
            "f": "first_trade_id",
            "l": "last_trade_id",
            "T": "transact_time",
            "m": "is_buyer_maker",
        }
    )

    df["agg_trade_id"] = df["agg_trade_id"].astype("int64")
    df["price"] = df["price"].astype("float64")
    df["quantity"] = df["quantity"].astype("float64")
    df["first_trade_id"] = df["first_trade_id"].astype("int64")
    df["last_trade_id"] = df["last_trade_id"].astype("int64")
    df["transact_time"] = df["transact_time"].astype("int64")
    df["is_buyer_maker"] = df["is_buyer_maker"].astype("bool")

    return df.drop_duplicates(subset=["agg_trade_id"], keep="last")[COLUMN_NAMES]


def fetch_aggtrades_range_sync(
    symbol: str,
    start_ts: int,
    end_ts: int,
    last_known_id: int | None = None,
) -> pd.DataFrame:
    """Fast REST API paginator using `fromId` after initial timestamp anchor."""
    all_trades = []
    current_start = start_ts
    next_from_id = (last_known_id + 1) if last_known_id is not None else None

    while True:
        if next_from_id is not None:
            params = {
                "symbol": symbol.upper(),
                "fromId": next_from_id,
                "limit": 1000,
            }
        else:
            if current_start > end_ts:
                break
            params = {
                "symbol": symbol.upper(),
                "startTime": current_start,
                "endTime": end_ts,
                "limit": 1000,
            }

        try:
            res = SESSION.get(BINANCE_REST_AGGTRADES, params=params, timeout=15)
            if res.status_code == 429:
                retry_after = int(res.headers.get("Retry-After", 5))
                time.sleep(retry_after)
                continue
            if res.status_code != 200:
                print(
                    f"[{symbol}] ❌ REST API error ({res.status_code}): {res.text}"
                )
                break

            data = res.json()
            if not data:
                break

            filtered_batch = [t for t in data if t["T"] <= end_ts]
            all_trades.extend(filtered_batch)

            if data[-1]["T"] >= end_ts or len(data) < 1000:
                # If < 1000 returned on fromId, we reached the live tip
                if data[-1]["T"] >= end_ts or next_from_id is not None:
                    break

            next_from_id = data[-1]["a"] + 1
            time.sleep(0.02)

        except Exception as e:
            print(f"[{symbol}] ⚠️ REST network glitch ({e}), retrying...")
            time.sleep(2)
            continue

    return _raw_trades_to_df(all_trades)


def download_vision_zip_to_parquet_sync(
    symbol: str, date_str: str, output_parquet_path: Path, tmp_path: Path
) -> bool:
    """Downloads a daily zip archive from data.binance.vision and converts via isolated DuckDB."""
    file_name = f"{symbol}-aggTrades-{date_str}"
    zip_filename = f"{file_name}.zip"
    url = f"{BINANCE_VISION_DAILY}/{symbol}/{zip_filename}"

    try:
        res = SESSION.get(url, stream=True, timeout=20)
    except Exception:
        return False

    if not res or res.status_code != 200:
        return False

    temp_zip_file = tmp_path / f"{symbol}_{zip_filename}"
    staging_pqt = (
        output_parquet_path.parent / f".tmp_atomic_{output_parquet_path.name}"
    )

    try:
        with open(temp_zip_file, "wb") as f:
            for chunk in res.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)

        with zipfile.ZipFile(temp_zip_file, "r") as z:
            csv_members = [n for n in z.namelist() if n.endswith(".csv")]
            if not csv_members:
                return False

            extracted_csv_path = Path(z.extract(csv_members[0], tmp_path))
            csv_str = extracted_csv_path.as_posix()
            staging_str = staging_pqt.as_posix()

            with duckdb.connect() as con:
                con.execute(
                    f"""
                    COPY (SELECT * FROM read_csv_auto('{csv_str}'))
                    TO '{staging_str}'
                    (FORMAT 'parquet', COMPRESSION 'zstd');
                    """
                )
            os.replace(staging_pqt, output_parquet_path)
            extracted_csv_path.unlink(missing_ok=True)

        temp_zip_file.unlink(missing_ok=True)
        return True
    except Exception as e:
        print(f"[{symbol}] ⚠️ Zip error for {date_str}: {e}")
        temp_zip_file.unlink(missing_ok=True)
        staging_pqt.unlink(missing_ok=True)
        return False


def consolidate_yesterday_hourly_files_sync(
    symbol: str, yesterday_str: str, pqt_folder: Path, tmp_path: Path
):
    """Merges yesterday's 24 hourly files into a single daily Parquet using an isolated DuckDB connection."""
    hourly_files = sorted(
        pqt_folder.glob(f"{symbol}-aggTrades-{yesterday_str}_H*.parquet")
    )
    if not hourly_files:
        return

    daily_target = pqt_folder / f"{symbol}-aggTrades-{yesterday_str}.parquet"
    staging_daily = pqt_folder / f".tmp_atomic_{daily_target.name}"

    if daily_target.exists() and is_day_file_complete(
        daily_target, yesterday_str
    ):
        for hf in hourly_files:
            hf.unlink(missing_ok=True)
        return

    existing_hours: dict[int, Path] = {}
    for hf in hourly_files:
        match = re.search(r"_H(\d{2})\.parquet$", hf.name)
        if match:
            hr = int(match.group(1))
            if 0 <= hr <= 23:
                existing_hours[hr] = hf

    print(
        f"[{symbol}] 🔄 Consolidating {len(existing_hours)}/24 hourly shards for {yesterday_str}..."
    )

    # Case 1: All 24 hourly files exist -> DuckDB merge
    if len(existing_hours) == 24:
        shard_paths = [existing_hours[h].as_posix() for h in range(24)]
        with duckdb.connect() as con:
            con.execute(
                f"""
                COPY (
                    SELECT DISTINCT ON (agg_trade_id) *
                    FROM read_parquet({shard_paths})
                    ORDER BY agg_trade_id
                )
                TO '{staging_daily.as_posix()}'
                (FORMAT 'parquet', COMPRESSION 'zstd');
                """
            )
        os.replace(staging_daily, daily_target)
        for hf in hourly_files:
            hf.unlink(missing_ok=True)
        print(f"[{symbol}] ✅ Merged 24/24 hours -> {daily_target.name}")
        return

    # Case 2: Try Binance Vision official daily zip
    if download_vision_zip_to_parquet_sync(
        symbol, yesterday_str, daily_target, tmp_path
    ):
        for hf in hourly_files:
            hf.unlink(missing_ok=True)
        print(
            f"[{symbol}] ✅ Replaced partial shards with Vision zip -> {daily_target.name}"
        )
        return

    # Case 3: Top up remaining hours of yesterday via REST API
    day_start = datetime.strptime(yesterday_str, "%Y-%m-%d").replace(
        tzinfo=timezone.utc
    )
    day_end_ts = int((day_start + timedelta(days=1)).timestamp() * 1000) - 1

    sorted_hrs = sorted(existing_hours.keys())
    contiguous_hrs = [h for idx, h in enumerate(sorted_hrs) if h == idx]

    if contiguous_hrs:
        last_hr = contiguous_hrs[-1]
        max_ts, max_id, _ = inspect_parquet_coverage(existing_hours[last_hr])
        resume_start_ts = (
            max_ts
            if max_ts
            else int(
                (day_start + timedelta(hours=last_hr + 1)).timestamp() * 1000
            )
        )
        shard_paths = [existing_hours[h].as_posix() for h in contiguous_hrs]
        with duckdb.connect() as con:
            existing_df = con.execute(
                f"SELECT * FROM read_parquet({shard_paths})"
            ).df()
    else:
        max_id = None
        resume_start_ts = int(day_start.timestamp() * 1000)
        existing_df = pd.DataFrame(columns=COLUMN_NAMES)

    missing_df = fetch_aggtrades_range_sync(
        symbol,
        start_ts=resume_start_ts,
        end_ts=day_end_ts,
        last_known_id=max_id,
    )
    combined_df = pd.concat(
        [existing_df, missing_df], ignore_index=True
    ).drop_duplicates(subset=["agg_trade_id"], keep="last")

    if not combined_df.empty:
        atomic_write_parquet(combined_df, daily_target)
        for hf in hourly_files:
            hf.unlink(missing_ok=True)
        print(
            f"[{symbol}] ✅ Topped up & merged yesterday -> {daily_target.name}"
        )


def sync_symbol_disk_state_sync(symbol: str, prev_days: int):
    """Performs full rolling maintenance for a single symbol:
      1. Prunes out-of-window daily files and dead hourly shards.
      2. Consolidates yesterday's hourly shards if rolling over midnight.
      3. Backfills any missing or incomplete historical daily files in `prev_days`.
      4. Bulk-fetches any missing completed UTC hours (`_H00`..`_H{now.hour - 1}`) for today in one pass.
    """
    symbol = symbol.upper()
    pqt_folder = get_symbol_folder(symbol)

    now_utc = datetime.now(timezone.utc)
    today_utc = now_utc.date()
    today_str = today_utc.strftime("%Y-%m-%d")
    yesterday_str = (today_utc - timedelta(days=1)).strftime("%Y-%m-%d")

    start_date = today_utc - timedelta(days=prev_days)
    completed_dates = [
        (start_date + timedelta(days=i)).strftime("%Y-%m-%d")
        for i in range(prev_days)
    ]

    valid_daily_filenames = {
        f"{symbol}-aggTrades-{d}.parquet" for d in completed_dates
    }
    valid_today_hourly_filenames = {
        f"{symbol}-aggTrades-{today_str}_H{h:02d}.parquet"
        for h in range(now_utc.hour)
    }
    yesterday_hourly_prefix = f"{symbol}-aggTrades-{yesterday_str}_H"

    # 1. Prune out-of-window daily files & dead hourly shards (leaves hidden .tmp_* files alone)
    for file_path in pqt_folder.glob("*.parquet"):
        fname = file_path.name
        if fname.startswith("."):
            continue
        is_valid_daily = fname in valid_daily_filenames
        is_valid_today_hr = fname in valid_today_hourly_filenames
        is_yesterday_hr = fname.startswith(yesterday_hourly_prefix)

        if not (is_valid_daily or is_valid_today_hr or is_yesterday_hr):
            file_path.unlink(missing_ok=True)
            print(f"[{symbol}] 🗑️ Purged out-of-window file: {fname}")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # 2. Roll over yesterday's hourly shards into yesterday's daily Parquet
        if prev_days >= 1:
            consolidate_yesterday_hourly_files_sync(
                symbol, yesterday_str, pqt_folder, tmp_path
            )

        # 3. Backfill missing or incomplete historical daily files
        for d_str in completed_dates:
            target_pqt = pqt_folder / f"{symbol}-aggTrades-{d_str}.parquet"
            if not target_pqt.exists() or not is_day_file_complete(
                target_pqt, d_str
            ):
                if not download_vision_zip_to_parquet_sync(
                    symbol, d_str, target_pqt, tmp_path
                ):
                    day_start = datetime.strptime(
                        d_str, "%Y-%m-%d"
                    ).replace(tzinfo=timezone.utc)
                    day_start_ts = int(day_start.timestamp() * 1000)
                    day_end_ts = (
                        int((day_start + timedelta(days=1)).timestamp() * 1000)
                        - 1
                    )
                    df = fetch_aggtrades_range_sync(
                        symbol, start_ts=day_start_ts, end_ts=day_end_ts
                    )
                    if not df.empty:
                        atomic_write_parquet(df, target_pqt)
                        print(
                            f"[{symbol}] ✅ Backfilled full day (API): {target_pqt.name}"
                        )
                else:
                    print(
                        f"[{symbol}] ✅ Backfilled full day (Vision): {target_pqt.name}"
                    )

    # 4. Bulk-fetch all missing completed UTC hours of today in ONE continuous stream
    missing_hours = [
        h
        for h in range(now_utc.hour)
        if not (
            pqt_folder / f"{symbol}-aggTrades-{today_str}_H{h:02d}.parquet"
        ).exists()
    ]

    if missing_hours:
        day_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
        first_missing_h = missing_hours[0]
        last_missing_h = missing_hours[-1]

        bulk_start_ts = int(
            (day_start + timedelta(hours=first_missing_h)).timestamp() * 1000
        )
        bulk_end_ts = (
            int(
                (day_start + timedelta(hours=last_missing_h + 1)).timestamp()
                * 1000
            )
            - 1
        )

        last_id = None
        if first_missing_h > 0:
            prev_hr_path = (
                pqt_folder
                / f"{symbol}-aggTrades-{today_str}_H{first_missing_h - 1:02d}.parquet"
            )
            _, prev_max_id, _ = inspect_parquet_coverage(prev_hr_path)
            if prev_max_id is not None:
                last_id = prev_max_id

        bulk_df = fetch_aggtrades_range_sync(
            symbol,
            start_ts=bulk_start_ts,
            end_ts=bulk_end_ts,
            last_known_id=last_id,
        )

        if not bulk_df.empty:
            # Partition bulk DataFrame by UTC hour and write each missing hour atomically
            hour_series = pd.to_datetime(
                bulk_df["transact_time"], unit="ms", utc=True
            ).dt.hour
            for h in missing_hours:
                hr_filename = f"{symbol}-aggTrades-{today_str}_H{h:02d}.parquet"
                hr_path = pqt_folder / hr_filename
                hr_slice = bulk_df[hour_series == h]
                if not hr_slice.empty:
                    atomic_write_parquet(hr_slice, hr_path)
            print(
                f"[{symbol}] ✅ Backfilled {len(missing_hours)} closed hour(s) "
                f"(H{first_missing_h:02d}–H{last_missing_h:02d} | {len(bulk_df):,} trades)"
            )

    print(f"[{symbol}] 🟢 Bootstrap & sync complete.")


class LiveHourBufferManager:
    """Manages active-hour WebSocket tick buffers across all symbols."""

    def __init__(self, symbols: list[str], prev_days: int):
        self.symbols = [s.upper() for s in symbols]
        self.prev_days = prev_days
        self.buffers: dict[str, list[dict]] = {s: [] for s in self.symbols}
        self.active_hour_key: dict[str, tuple[str, int]] = {}
        self.locks: dict[str, asyncio.Lock] = {
            s: asyncio.Lock() for s in self.symbols
        }

        now_utc = datetime.now(timezone.utc)
        init_key = (now_utc.strftime("%Y-%m-%d"), now_utc.hour)
        for s in self.symbols:
            self.active_hour_key[s] = init_key

    def _temp_checkpoint_path(
        self, symbol: str, date_str: str, hour: int
    ) -> Path:
        folder = get_symbol_folder(symbol)
        return (
            folder
            / f".tmp_live_{symbol}-aggTrades-{date_str}_H{hour:02d}.parquet"
        )

    def _final_hour_path(
        self, symbol: str, date_str: str, hour: int
    ) -> Path:
        folder = get_symbol_folder(symbol)
        return folder / f"{symbol}-aggTrades-{date_str}_H{hour:02d}.parquet"

    def warm_from_temp_checkpoint_sync(self, symbol: str):
        """Thread-safe recovery of mid-hour checkpoint + REST backfill up to current second."""
        date_str, hour = self.active_hour_key[symbol]
        tmp_path = self._temp_checkpoint_path(symbol, date_str, hour)
        now_utc = datetime.now(timezone.utc)
        hr_start = now_utc.replace(
            hour=hour, minute=0, second=0, microsecond=0
        )
        hr_start_ts = int(hr_start.timestamp() * 1000)
        now_ts = int(now_utc.timestamp() * 1000)

        existing_df = pd.DataFrame(columns=COLUMN_NAMES)
        last_id = None
        fetch_start_ts = hr_start_ts

        if tmp_path.exists():
            try:
                with duckdb.connect() as con:
                    existing_df = con.execute(
                        f"SELECT * FROM read_parquet('{tmp_path.as_posix()}')"
                    ).df()
                if not existing_df.empty:
                    last_id = int(existing_df["agg_trade_id"].max())
                    fetch_start_ts = int(existing_df["transact_time"].max())
            except Exception:
                existing_df = pd.DataFrame(columns=COLUMN_NAMES)

        if now_ts - fetch_start_ts > 2000:
            gap_df = fetch_aggtrades_range_sync(
                symbol,
                start_ts=fetch_start_ts,
                end_ts=now_ts,
                last_known_id=last_id,
            )
            combined = pd.concat(
                [existing_df, gap_df], ignore_index=True
            ).drop_duplicates(subset=["agg_trade_id"], keep="last")
        else:
            combined = existing_df

        if not combined.empty:
            atomic_write_parquet(combined, tmp_path)
            self.buffers[symbol] = combined.to_dict("records")
            print(
                f"[{symbol}] 📡 Warmed active hour H{hour:02d} buffer ({len(combined):,} trades)."
            )

    def _records_to_df(self, records: list[dict]) -> pd.DataFrame:
        if not records:
            return pd.DataFrame(columns=COLUMN_NAMES)
        df = pd.DataFrame(records)
        df["agg_trade_id"] = df["agg_trade_id"].astype("int64")
        df["price"] = df["price"].astype("float64")
        df["quantity"] = df["quantity"].astype("float64")
        df["first_trade_id"] = df["first_trade_id"].astype("int64")
        df["last_trade_id"] = df["last_trade_id"].astype("int64")
        df["transact_time"] = df["transact_time"].astype("int64")
        df["is_buyer_maker"] = df["is_buyer_maker"].astype("bool")
        return df.drop_duplicates(subset=["agg_trade_id"], keep="last")[
            COLUMN_NAMES
        ]

    async def ingest_trade(self, symbol: str, payload: dict):
        """Processes a single live `@aggTrade` WebSocket event."""
        symbol = symbol.upper()
        if symbol not in self.locks:
            return

        ts_ms = int(payload["T"])
        trade_dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
        trade_hour_key = (trade_dt.strftime("%Y-%m-%d"), trade_dt.hour)

        row = {
            "agg_trade_id": int(payload["a"]),
            "price": float(payload["p"]),
            "quantity": float(payload["q"]),
            "first_trade_id": int(payload["f"]),
            "last_trade_id": int(payload["l"]),
            "transact_time": ts_ms,
            "is_buyer_maker": bool(payload["m"]),
        }

        async with self.locks[symbol]:
            current_key = self.active_hour_key[symbol]

            if trade_hour_key > current_key:
                await self._finalize_hour_locked(
                    symbol, current_key[0], current_key[1]
                )
                self.active_hour_key[symbol] = trade_hour_key
                self.buffers[symbol] = [row]
            elif trade_hour_key == current_key:
                self.buffers[symbol].append(row)

    async def _finalize_hour_locked(
        self, symbol: str, date_str: str, hour: int
    ):
        """Seals the completed hour's buffer, fills any micro-gap via REST, and atomically publishes it."""
        records = self.buffers[symbol]
        tmp_path = self._temp_checkpoint_path(symbol, date_str, hour)
        final_path = self._final_hour_path(symbol, date_str, hour)

        df = self._records_to_df(records)

        hr_start = datetime.strptime(date_str, "%Y-%m-%d").replace(
            hour=hour, tzinfo=timezone.utc
        )
        hr_start_ts = int(hr_start.timestamp() * 1000)
        hr_end_ts = int((hr_start + timedelta(hours=1)).timestamp() * 1000) - 1

        if df.empty or int(df["transact_time"].min()) > (hr_start_ts + 5000):
            full_df = await asyncio.to_thread(
                fetch_aggtrades_range_sync, symbol, hr_start_ts, hr_end_ts
            )
            if not full_df.empty:
                df = pd.concat([df, full_df], ignore_index=True).drop_duplicates(
                    subset=["agg_trade_id"], keep="last"
                )
        else:
            max_ts = int(df["transact_time"].max())
            max_id = int(df["agg_trade_id"].max())
            if max_ts < (hr_end_ts - 1500):
                tail_df = await asyncio.to_thread(
                    fetch_aggtrades_range_sync,
                    symbol,
                    max_ts,
                    hr_end_ts,
                    max_id,
                )
                if not tail_df.empty:
                    df = pd.concat(
                        [df, tail_df], ignore_index=True
                    ).drop_duplicates(subset=["agg_trade_id"], keep="last")

        if not df.empty:
            await asyncio.to_thread(atomic_write_parquet, df, final_path)
            print(
                f"[{symbol}] 🚀 PUBLISHED COMPLETED HOUR: {final_path.name} ({len(df):,} trades)"
            )

        tmp_path.unlink(missing_ok=True)

    async def flush_checkpoints_loop(self, interval_sec: int = 30):
        """Periodically saves active-hour buffers to hidden `.tmp_live_*` files and seals quiet hours."""
        while True:
            await asyncio.sleep(interval_sec)
            now_utc = datetime.now(timezone.utc)
            now_key = (now_utc.strftime("%Y-%m-%d"), now_utc.hour)

            for symbol in self.symbols:
                async with self.locks[symbol]:
                    current_key = self.active_hour_key[symbol]

                    if now_key > current_key and now_utc.second >= 2:
                        await self._finalize_hour_locked(
                            symbol, current_key[0], current_key[1]
                        )
                        self.active_hour_key[symbol] = now_key
                        self.buffers[symbol] = []
                        continue

                    if self.buffers[symbol]:
                        df = self._records_to_df(self.buffers[symbol])
                        tmp_path = self._temp_checkpoint_path(
                            symbol, current_key[0], current_key[1]
                        )
                        await asyncio.to_thread(
                            atomic_write_parquet, df, tmp_path
                        )


async def listen_binance_aggtrades_forever(
    symbols: list[str], manager: LiveHourBufferManager
):
    """Connects to Binance's combined UM Futures `@aggTrade` WebSocket stream for all symbols."""
    streams = "/".join(f"{s.lower()}@aggTrade" for s in symbols)
    ws_url = f"{BINANCE_WS_BASE}?streams={streams}"

    backoff = 1
    while True:
        connect_time = time.time()
        try:
            print(
                f"\n🔌 Connecting to Binance Futures WebSocket ({len(symbols)} streams)..."
            )
            async with websockets.connect(
                ws_url,
                ping_interval=60,
                ping_timeout=20,
                close_timeout=10,
                max_queue=16384,
            ) as ws:
                print(
                    f"✅ Live WebSocket connected! Streaming real-time aggTrades for {len(symbols)} symbols."
                )
                backoff = 1

                async for raw_msg in ws:
                    if time.time() - connect_time > 23.5 * 3600:
                        print(
                            "🔄 Rotating WebSocket connection at 23.5h mark..."
                        )
                        break

                    msg = json.loads(raw_msg)
                    data = msg.get("data")
                    if data and data.get("e") == "aggTrade":
                        await manager.ingest_trade(data["s"], data)

        except Exception as e:
            print(
                f"⚠️ WebSocket disconnected ({e}). Reconnecting in {backoff}s..."
            )
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)


async def daily_midnight_rollover_loop(symbols: list[str], prev_days: int):
    """Runs shortly after 00:00:05 UTC every day to consolidate yesterday's 24 hourly files."""
    last_rolled_date = datetime.now(timezone.utc).date()
    sem = asyncio.Semaphore(6)

    async def roll_symbol(sym: str):
        async with sem:
            await asyncio.to_thread(
                sync_symbol_disk_state_sync, sym, prev_days
            )

    while True:
        await asyncio.sleep(10)
        now_utc = datetime.now(timezone.utc)
        if now_utc.date() > last_rolled_date and now_utc.second >= 5:
            print(
                f"\n🌙 UTC Midnight Rollover ({now_utc.strftime('%Y-%m-%d')}) — consolidating yesterday & pruning old files..."
            )
            await asyncio.gather(*(roll_symbol(s) for s in symbols))
            last_rolled_date = now_utc.date()
            print("🌅 Midnight rollover complete for all symbols!\n")


async def run_perpetual_updater(symbols: list[str], prev_days: int = 33):
    """Main async orchestrator with isolated DuckDB connections and bulk hourly catch-up."""
    print("=================================================================")
    print(
        f"🚀 STARTING PERPETUAL BINANCE AGGTRADES UPDATER ({len(symbols)} SYMBOLS)"
    )
    print(f"Rolling Historical Window: {prev_days} days + live hourly shards")
    print("=================================================================\n")

    sem = asyncio.Semaphore(6)

    async def bootstrap_one(sym: str):
        async with sem:
            await asyncio.to_thread(
                sync_symbol_disk_state_sync, sym, prev_days
            )

    await asyncio.gather(*(bootstrap_one(s) for s in symbols))

    # Concurrently warm active-hour buffers before opening WebSocket
    manager = LiveHourBufferManager(symbols, prev_days)

    async def warm_one(sym: str):
        async with sem:
            await asyncio.to_thread(
                manager.warm_from_temp_checkpoint_sync, sym
            )

    await asyncio.gather(*(warm_one(s) for s in symbols))

    await asyncio.gather(
        listen_binance_aggtrades_forever(symbols, manager),
        manager.flush_checkpoints_loop(interval_sec=30),
        daily_midnight_rollover_loop(symbols, prev_days),
    )


if __name__ == "__main__":
    rolling_days = 33
    symbols = [
        "ADAUSDT",
        "WLDUSDT",
        "TAOUSDT",
        "HYPEUSDT",
        "INJUSDT",
        "ARBUSDT",
        "UNIUSDT",
        "NEARUSDT",
        "ICPUSDT",
        "TIAUSDT",
        "SOLUSDT",
        "XRPUSDT",
        "DOGEUSDT",
        "BNBUSDT",
        "ETHUSDT",
        "BTCUSDT",
        "XAUUSDT",
    ]

    try:
        asyncio.run(
            run_perpetual_updater(symbols=symbols, prev_days=rolling_days)
        )
    except KeyboardInterrupt:
        print("\n🛑 Perpetual updater stopped cleanly by user.")