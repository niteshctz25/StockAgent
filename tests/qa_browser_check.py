import os
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE_URL = os.getenv("STOCKAGENT_QA_URL", "http://127.0.0.1:8503")
REPO_ROOT = Path(__file__).resolve().parents[1]
CHROME_PATH = os.getenv("CHROME_EXECUTABLE") or next(
    (
        candidate
        for candidate in (
            shutil.which("google-chrome"),
            shutil.which("chromium"),
            shutil.which("chromium-browser"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        )
        if candidate and Path(candidate).exists()
    ),
    None,
)


with sync_playwright() as playwright:
    launch_kwargs = {"headless": True, "args": ["--no-sandbox"]}
    if CHROME_PATH:
        launch_kwargs["executable_path"] = CHROME_PATH
    browser = playwright.chromium.launch(**launch_kwargs)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    console_errors = []
    page_errors = []
    page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
    page.on("pageerror", lambda error: page_errors.append(str(error)))

    page.goto(BASE_URL, wait_until="domcontentloaded", timeout=60000)
    page.locator(".auth-story").wait_for(state="visible", timeout=60000)
    page.get_by_role("heading", name="Welcome back").wait_for(
        state="visible", timeout=60000
    )
    page.locator(".auth-illustration").wait_for(state="visible", timeout=10000)
    page.screenshot(path=str(REPO_ROOT / "qa_login.png"), full_page=True)
    desktop_layout = page.evaluate("""
        () => {
            const left = document.querySelector('.st-key-auth-left').getBoundingClientRect();
            const right = document.querySelector('.st-key-auth-right').getBoundingClientRect();
            return left.top === 0 && right.top === 0 &&
                Math.abs(left.width - right.width) < 1 &&
                Math.abs(left.right - right.left) < 1;
        }
    """)
    headline_color = page.locator(".auth-story-copy h1").evaluate(
        "(node) => getComputedStyle(node).color"
    )

    body = page.locator("body").inner_text(timeout=10000)
    expected_copy = [
        "StockAgent",
        "Command Centre for Smarter Investing",
        "AI-powered analysis",
        "Real-time market signals",
        "Disciplined risk assessment",
        "Welcome back",
        "Sign in to access your Command Centre",
        "STOCKAGENT COMMAND CENTRE",
    ]
    missing_copy = [text for text in expected_copy if text not in body]
    illustration_loaded = page.locator(".auth-illustration").evaluate(
        "(image) => image.complete && image.naturalWidth > 0"
    )
    illustration_has_alt = (
        page.locator(".auth-illustration").get_attribute("alt")
        == "AI analyst and rising market trendlines"
    )
    login_submit_disabled = page.get_by_role(
        "button", name="Unlock Dashboard →"
    ).is_disabled()
    database_error_visible = any(
        "PostgreSQL" in alert for alert in page.locator(
            '[data-testid="stAlert"]'
        ).all_inner_texts()
    )
    database_gate_consistent = login_submit_disabled == database_error_visible

    sign_in_tab = page.get_by_role("tab", name="Sign In")
    create_account_tab = page.get_by_role("tab", name="Create Account")
    tab_controls_present = sign_in_tab.count() == 1 and create_account_tab.count() == 1
    segmented_background = page.get_by_role("tablist").evaluate(
        "(tabs) => getComputedStyle(tabs).backgroundColor"
    )
    tab_widths = page.get_by_role("tab").evaluate_all(
        "(tabs) => tabs.map((tab) => tab.getBoundingClientRect().width)"
    )
    segmented_tabs_equal_width = (
        len(tab_widths) == 2 and abs(tab_widths[0] - tab_widths[1]) < 1
    )
    create_account_tab.click()
    active_panel = page.locator('[role="tabpanel"]:visible').last
    create_account_fields = all(
        active_panel.get_by_label(label, exact=True).count() == 1
        for label in ("Full name", "Username", "Password", "Confirm password")
    )
    page.screenshot(
        path=str(REPO_ROOT / "qa_login_create_account.png"),
        full_page=True,
    )

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    mobile_overflow = page.evaluate(
        "document.documentElement.scrollWidth > document.documentElement.clientWidth"
    )

    checks = {
        "LOGIN_COPY_COMPLETE": not missing_copy,
        "HEADLINE_DARK_CONTRAST": headline_color == "rgb(15, 23, 42)",
        "DESKTOP_SPLIT_SCREEN": desktop_layout,
        "ILLUSTRATION_LOADED": illustration_loaded,
        "ILLUSTRATION_HAS_ACCESSIBLE_NAME": illustration_has_alt,
        "SIGN_IN_AND_CREATE_TABS": tab_controls_present,
        "SEGMENTED_TAB_BACKGROUND": segmented_background == "rgb(239, 246, 255)",
        "SEGMENTED_TABS_EQUAL_WIDTH": segmented_tabs_equal_width,
        "DATABASE_GATE_FAILS_CLOSED": database_gate_consistent,
        "CREATE_ACCOUNT_FIELDS": create_account_fields,
        "NO_MOBILE_HORIZONTAL_OVERFLOW": not mobile_overflow,
        "NO_PAGE_ERRORS": not page_errors,
        "NO_CONSOLE_ERRORS": not console_errors,
    }
    for label, passed in checks.items():
        print(label, passed)
    print("HEADLINE_COLOR", headline_color)
    print("MISSING_COPY", missing_copy)
    print("SEGMENTED_TAB_WIDTHS", tab_widths)
    print("PAGE_ERRORS", page_errors)
    print("CONSOLE_ERRORS", console_errors[:20])

    failed_checks = [label for label, passed in checks.items() if not passed]
    if failed_checks:
        raise SystemExit(f"Browser QA failed: {', '.join(failed_checks)}")

    browser.close()
