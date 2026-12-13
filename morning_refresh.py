from __future__ import annotations

import os
import sys

import database
from portfolio_refresh import refresh_user_portfolio


def main() -> int:
    if not database.database_url():
        raise RuntimeError("DATABASE_URL is not configured.")
    username = os.getenv("STOCKAGENT_USERNAME", "").strip()
    if not username:
        raise RuntimeError("Set the STOCKAGENT_USERNAME Actions variable.")
    run_type = os.getenv("REFRESH_MODE", "MORNING").strip().upper()
    if run_type not in ("MORNING", "INTRADAY"):
        raise RuntimeError("REFRESH_MODE must be MORNING or INTRADAY.")

    database.init_database()
    user_id = database.get_user_id_by_username(username)
    if not user_id:
        raise RuntimeError("The configured StockAgent account was not found.")
    result = refresh_user_portfolio(user_id, run_type)
    print(
        "Portfolio refresh completed: "
        f"mode={run_type}, status={result['status']}, "
        f"holdings={len(result['holdings'])}, "
        f"candidates={result['candidate_count']}, "
        f"report={'saved' if result['report_id'] else 'not generated'}."
    )
    if result["warnings"]:
        print(f"Refresh notes: {len(result['warnings'])} non-fatal issue(s).")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Portfolio refresh stopped ({type(exc).__name__}).", file=sys.stderr)
        raise SystemExit(1)
