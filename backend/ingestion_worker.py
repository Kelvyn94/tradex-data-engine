"""
Standalone TradeX Data Engine ingestion worker.

Safe by default: downloads and validates data, but does not write to Neon.
Use --write only after explicitly setting DATA_ENGINE_ALLOW_DB_WRITES=true.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path



def parse_csv(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return default
    return [part.strip() for part in value.split(",") if part.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a validated market-data ingestion batch.")
    parser.add_argument("--assets", help="Comma-separated assets; defaults to configured assets")
    parser.add_argument("--timeframes", help="Comma-separated timeframes; defaults to configured timeframes")
    parser.add_argument("--days", type=int, default=3, choices=range(1, 31))
    parser.add_argument("--write", action="store_true", help="Persist to configured database (requires explicit environment opt-in)")
    args = parser.parse_args()

    if args.write and os.getenv("DATA_ENGINE_ALLOW_DB_WRITES", "").lower() != "true":
        print("Refusing database writes: set DATA_ENGINE_ALLOW_DB_WRITES=true explicitly.", file=sys.stderr)
        return 2

    # Settings currently require DATABASE_URL even for provider-only work.
    # Supply a deliberately unusable local placeholder for dry-runs so no
    # Neon credentials or database connection are needed or attempted.
    if not args.write and not os.getenv("DATABASE_URL"):
        os.environ["DATABASE_URL"] = "postgresql://dry_run:dry_run@127.0.0.1:5432/dry_run"

    from backend.config.settings import settings
    from backend.services.download_service import DownloadService

    assets = parse_csv(args.assets, settings.ASSETS)
    timeframes = parse_csv(args.timeframes, settings.TIMEFRAMES)
    if not assets or not timeframes:
        parser.error("At least one asset and timeframe are required.")

    end = datetime.now(timezone.utc).replace(tzinfo=None)
    start = end - timedelta(days=args.days)
    result = DownloadService().run_download_pipeline(
        start_date=start, end_date=end, assets=assets, timeframes=timeframes
    )

    attempts = result.get("total_attempts", 0)
    successes = result.get("total_success", 0)
    summary = {
        "mode": "write" if args.write else "dry-run",
        "start": start.isoformat() + "Z",
        "end": end.isoformat() + "Z",
        "attempts": attempts,
        "successes": successes,
        "failures": attempts - successes,
        "database_writes": 0,
        "report_path": result.get("report_path"),
    }

    # Fail closed: never partially persist a batch with failed downloads.
    if summary["failures"]:
        print(json.dumps(summary, indent=2))
        print("Batch rejected: at least one asset/timeframe failed.", file=sys.stderr)
        return 1

    if args.write:
        import pandas as pd

        for asset, timeframes_result in result.get("results", {}).items():
            for timeframe, item in timeframes_result.items():
                path = item.get("raw_path")
                if not path or not Path(path).is_file():
                    print(f"Missing validated raw file for {asset} {timeframe}; aborting.", file=sys.stderr)
                    return 1

        from backend.services.database_service import db_service
        for asset, timeframes_result in result.get("results", {}).items():
            for timeframe, item in timeframes_result.items():
                frame = pd.read_csv(item["raw_path"])
                frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
                summary["database_writes"] += db_service.store_candles(frame, asset, timeframe)

    print(json.dumps(summary, indent=2))
    if not args.write:
        print("Dry-run complete: no database writes. Validated raw CSVs and reports are written locally.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
