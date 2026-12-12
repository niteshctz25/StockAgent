from pathlib import Path


dashboard_path = Path(__file__).with_name("dashboard.py")
dashboard_code = compile(
    dashboard_path.read_text(encoding="utf-8"),
    str(dashboard_path),
    "exec",
)
exec(dashboard_code, globals())
