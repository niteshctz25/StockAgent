# StockAgent Working Instructions

## Required handoff

Before ending an implementation session:

1. Read `IMPLEMENTATION_STATUS.md`.
2. Update the top dated session section with completed work.
3. Add exact QA commands and outcomes.
4. Add unresolved issues and the first concrete next step.
5. Update `project_reference\DESIGN_AND_IMPLEMENTATION.md` whenever code,
   architecture, behavior, security, QA, or known gaps change, so the backup
   stays current with the implementation.
6. Update `project_reference\README.md` when files are added, removed, or the
   contents of that backup folder change.
7. Update `DESIGN_SPEC.md` and the design sections in the reference guide when
   the UI, colors, dimensions, typography, spacing, assets, routes, or interaction
   states change.
8. Update `README.md` only when setup or public behavior changes.
9. Do not rely on chat context as project memory.

The root `IMPLEMENTATION_STATUS.md` and `project_reference\` backup are required
handoff records. Keep them synchronized in every implementation session; do not
leave the reference bundle stale.

## Change rules

- Preserve the existing Streamlit/Python/PostgreSQL architecture.
- Keep real Groww holdings separate from virtual holdings.
- Never call brokerage order APIs from virtual trading.
- Revalidate user input and enforce `user_id` isolation in database helpers.
- Store timestamps in UTC and format them as IST only in the UI.
- Never commit credentials or TOTP seeds.
- Use parameterized SQL for user-provided values.
- Use the existing login design in `app.py` as recovery reference if authentication is restored.
