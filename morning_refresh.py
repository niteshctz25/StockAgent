from __future__ import annotations

import os
import sys

import database
from portfolio_refresh import refresh_user_portfolio

_SAFE_VALUE_ERRORS = {
    "Upload a Groww stock or mutual-fund holdings export first.",
    "Select a morning or intraday report.",
    "A valid StockAgent username is required.",
}


def main() -> int:
    url = database.database_url()
    if not url:
        raise RuntimeError("DATABASE_URL is not configured.")
    if (url.startswith('"') and url.endswith('"')) or (url.startswith("'") and url.endswith("'")):
        raise ValueError("DATABASE_URL is wrapped in quotes; remove the outer quotes in the secret.")
    username = os.getenv("STOCKAGENT_USERNAME", "").strip()
    if not username:
        raise RuntimeError("Set the STOCKAGENT_USERNAME Actions variable or secret.")
    run_type = os.getenv("REFRESH_MODE", "MORNING").strip().upper()
    if run_type not in ("MORNING", "INTRADAY"):
        raise RuntimeError("REFRESH_MODE must be MORNING or INTRADAY.")

    print("Step: initializing database schema...", flush=True)
    database.init_database()

    print("Step: resolving configured StockAgent account...", flush=True)
    try:
        user_id = database.get_user_id_by_username(username)
    except ValueError as exc:
        raise ValueError(
            "STOCKAGENT_USERNAME format is invalid: use your StockAgent login username "
            "(3-32 characters: letters, numbers, dot, underscore, or hyphen — not an email or full name with spaces)."
        ) from exc
    if not user_id:
        raise RuntimeError(
            "No StockAgent account matched STOCKAGENT_USERNAME. Check spelling and case against the Sign In username."
        )

    print(f"Step: refreshing portfolio ({run_type})...", flush=True)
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
    except ValueError as exc:
        message = str(exc)
        if message in _SAFE_VALUE_ERRORS or message.startswith(
            ("DATABASE_URL is wrapped", "STOCKAGENT_USERNAME format")
        ):
            print(f"Portfolio refresh stopped (ValueError): {message}", file=sys.stderr)
        else:
            print("Portfolio refresh stopped (ValueError).", file=sys.stderr)
        raise SystemExit(1)
    except RuntimeError as exc:
        message = str(exc)
        if message.startswith((
            "DATABASE_URL is not",
            "Set the STOCKAGENT_USERNAME",
            "REFRESH_MODE must be",
            "No StockAgent account matched",
            "The configured StockAgent account",
            "Portfolio refresh failed.",
        )):
            print(f"Portfolio refresh stopped (RuntimeError): {message}", file=sys.stderr)
        else:
            print("Portfolio refresh stopped (RuntimeError).", file=sys.stderr)
        raise SystemExit(1)
    except Exception as exc:
        print(f"Portfolio refresh stopped ({type(exc).__name__}).", file=sys.stderr)
        raise SystemExit(1)
