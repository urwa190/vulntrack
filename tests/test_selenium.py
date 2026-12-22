"""Selenium UI tests for VulnTrack (13 test cases).

Run against Docker Compose (default):  pytest tests/test_selenium.py -v
Run against Kubernetes:               BASE_URL=http://localhost:30080 pytest tests/test_selenium.py -v
Watch the browser while it runs:      HEADLESS=0 pytest tests/test_selenium.py -v
"""
import os
import time

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

BASE_URL = os.getenv("BASE_URL", "http://localhost:8080")
SHOT_DIR = os.path.join(os.path.dirname(__file__), "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)

RUN_ID = str(int(time.time()))
STATE = {
    "incident": "Selenium incident " + RUN_ID,
    "asset": "selenium-asset-" + RUN_ID,
    "member": "Selenium User " + RUN_ID,
}


@pytest.fixture(scope="module")
def driver():
    opts = Options()
    if os.getenv("HEADLESS", "1") != "0":
        opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=1500,1100")
    drv = webdriver.Chrome(options=opts)   # Selenium Manager downloads the matching driver
    drv.implicitly_wait(2)
    yield drv
    drv.quit()


def wait(driver, timeout=10):
    return WebDriverWait(driver, timeout)


def shot(driver, name):
    driver.save_screenshot(os.path.join(SHOT_DIR, name + ".png"))


def go(driver, view):
    """Click a sidebar item and wait for its page title."""
    driver.find_element(By.ID, "nav-" + view).click()
    wait(driver).until(EC.visibility_of_element_located((By.ID, "view-" + view)))


def wait_options(driver, select_id, minimum=2):
    """Dropdowns are filled from the API a moment after the page opens - wait for them."""
    wait(driver).until(lambda d: len(Select(d.find_element(By.ID, select_id)).options) >= minimum)


def body_pills(driver):
    """Severity badge texts currently shown in the incident table (JS read = no stale elements)."""
    return driver.execute_script(
        "return [...document.querySelectorAll('#incident-body .pill')].map(e => e.textContent.trim())")


def table_has(driver, body_id, text):
    wait(driver).until(EC.text_to_be_present_in_element((By.ID, body_id), text))


def login(driver, user="admin", pwd="admin123"):
    driver.get(BASE_URL)
    driver.execute_script("sessionStorage.clear()")
    driver.get(BASE_URL)
    wait(driver).until(EC.visibility_of_element_located((By.ID, "login-form")))
    for field, value in (("username", user), ("password", pwd)):
        el = driver.find_element(By.ID, field)
        el.clear()
        el.send_keys(value)
    driver.find_element(By.ID, "login-btn").click()


# ------------------------------------------------------------------ tests
def test_01_homepage_loads(driver):
    """Homepage loads and shows the login form."""
    driver.get(BASE_URL)
    assert "VulnTrack" in driver.title
    assert wait(driver).until(EC.visibility_of_element_located((By.ID, "login-form")))
    shot(driver, "01_homepage")


def test_02_invalid_login_shows_error(driver):
    """Wrong credentials are rejected with an error message."""
    login(driver, pwd="wrong-password")
    err = wait(driver).until(EC.visibility_of_element_located((By.ID, "login-error")))
    assert "Invalid" in err.text
    shot(driver, "02_invalid_login")


def test_03_login_dashboard_and_backend_status(driver):
    """Valid login opens dashboard; badge proves frontend -> backend -> DB connection."""
    login(driver)
    wait(driver).until(EC.visibility_of_element_located((By.ID, "app-view")))
    wait(driver).until(EC.text_to_be_present_in_element((By.ID, "api-status"), "API + DB connected"))
    wait(driver).until(lambda d: d.find_element(By.ID, "stat-total").text not in ("", "0"))
    shot(driver, "03_dashboard")


def test_04_sidebar_navigation_across_modules(driver):
    """Every module opens from the sidebar and shows the right page title."""
    expected = {
        "incidents": "Incident Management", "assets": "Asset Inventory", "team": "Security Team",
        "activity": "Activity Log", "reports": "Reports", "dashboard": "Dashboard",
    }
    for view, title in expected.items():
        go(driver, view)
        wait(driver).until(EC.text_to_be_present_in_element((By.ID, "page-title"), title))
    shot(driver, "04_navigation")


def test_05_add_incident_with_asset_and_assignee(driver):
    """Form behaviour: add an incident, assign it, and see it in the table (stored in the DB)."""
    go(driver, "incidents")
    wait_options(driver, "asset")
    wait_options(driver, "assignee")
    driver.find_element(By.ID, "title").send_keys(STATE["incident"])
    Select(driver.find_element(By.ID, "asset")).select_by_value("web-portal")
    Select(driver.find_element(By.ID, "severity")).select_by_visible_text("High")
    Select(driver.find_element(By.ID, "assignee")).select_by_index(1)
    driver.find_element(By.ID, "description").send_keys("created by automated test")
    driver.find_element(By.ID, "add-btn").click()
    table_has(driver, "incident-body", STATE["incident"])
    row = driver.find_element(By.XPATH, "//tr[contains(., '%s')]" % STATE["incident"])
    assert "web-portal" in row.text and "High" in row.text
    toast = wait(driver).until(EC.visibility_of_element_located(
        (By.XPATH, "//div[contains(@class,'toast') and contains(., 'Incident added')]")))
    assert "success" in toast.get_attribute("class")
    shot(driver, "05_incident_added")


def test_06_search_and_filter_incidents(driver):
    """Search box and severity filter narrow the incident list."""
    search = driver.find_element(By.ID, "search-input")
    search.clear()
    search.send_keys(RUN_ID)
    wait(driver).until(lambda d: len(body_pills(d)) == 1)
    assert STATE["incident"] in driver.find_element(By.ID, "incident-body").text
    search.clear()
    Select(driver.find_element(By.ID, "filter-severity")).select_by_visible_text("Critical")
    wait(driver).until(lambda d: len(body_pills(d)) >= 1 and set(body_pills(d)) == {"Critical"})
    shot(driver, "06_filter_critical")
    Select(driver.find_element(By.ID, "filter-severity")).select_by_visible_text("All severities")
    wait(driver).until(lambda d: len(body_pills(d)) > 1)


def test_07_add_asset(driver):
    """Assets module: register a new asset and see it in the inventory."""
    go(driver, "assets")
    driver.find_element(By.ID, "asset-name").send_keys(STATE["asset"])
    Select(driver.find_element(By.ID, "asset-type")).select_by_visible_text("Database")
    Select(driver.find_element(By.ID, "asset-criticality")).select_by_visible_text("Critical")
    driver.find_element(By.ID, "asset-owner").send_keys("QA Team")
    driver.find_element(By.ID, "add-asset-btn").click()
    table_has(driver, "asset-body", STATE["asset"])
    shot(driver, "07_asset_added")


def test_08_add_team_member(driver):
    """Team module: add a member and see them in the team table."""
    go(driver, "team")
    driver.find_element(By.ID, "member-name").send_keys(STATE["member"])
    driver.find_element(By.ID, "member-email").send_keys("selenium@example.com")
    Select(driver.find_element(By.ID, "member-role")).select_by_visible_text("Developer")
    driver.find_element(By.ID, "add-member-btn").click()
    table_has(driver, "team-body", STATE["member"])
    shot(driver, "08_member_added")


def test_09_activity_log_records_actions(driver):
    """Audit trail: the actions performed by the tests appear in the activity log."""
    go(driver, "activity")
    table_has(driver, "activity-body", STATE["incident"])
    table_has(driver, "activity-body", STATE["asset"])
    shot(driver, "09_activity_log")


def test_10_reports_page_and_csv_button(driver):
    """Reports module shows summary numbers and a CSV download button."""
    go(driver, "reports")
    wait(driver).until(lambda d: d.find_element(By.ID, "report-rate").text.endswith("%"))
    assert driver.find_element(By.ID, "download-csv-btn").is_displayed()
    shot(driver, "10_reports")


def test_11_edit_incident_with_dialog(driver):
    """Edit dialog: change title/severity of an existing incident and see it update."""
    go(driver, "incidents")
    table_has(driver, "incident-body", STATE["incident"])
    row = driver.find_element(By.XPATH, "//tr[contains(., '%s')]" % STATE["incident"])
    row.find_element(By.CSS_SELECTOR, ".edit-btn").click()
    wait(driver).until(EC.visibility_of_element_located((By.ID, "edit-modal")))
    title = driver.find_element(By.ID, "edit-title")
    title.clear()
    STATE["incident"] = STATE["incident"] + " (edited)"
    title.send_keys(STATE["incident"])
    Select(driver.find_element(By.ID, "edit-severity")).select_by_visible_text("Critical")
    shot(driver, "11_edit_dialog")
    driver.find_element(By.ID, "edit-save").click()
    wait(driver).until(EC.invisibility_of_element_located((By.ID, "edit-modal")))
    table_has(driver, "incident-body", "(edited)")
    row = driver.find_element(By.XPATH, "//tr[contains(., '%s')]" % STATE["incident"])
    assert "Critical" in row.text


def delete_row(driver, view, body_id, text, btn_css):
    """Click Delete, answer the 'Are you sure?' dialog with Yes, wait for the row to disappear."""
    go(driver, view)
    table_has(driver, body_id, text)
    row = driver.find_element(By.XPATH, "//tr[contains(., '%s')]" % text)
    row.find_element(By.CSS_SELECTOR, btn_css).click()
    wait(driver).until(EC.visibility_of_element_located((By.ID, "confirm-modal")))
    driver.find_element(By.ID, "confirm-yes").click()
    wait(driver).until(lambda d: text not in d.find_element(By.ID, body_id).text)


def test_12_delete_asks_for_confirmation(driver):
    """Cancel keeps the record; confirming deletes it."""
    go(driver, "incidents")
    table_has(driver, "incident-body", STATE["incident"])
    row = driver.find_element(By.XPATH, "//tr[contains(., '%s')]" % STATE["incident"])
    row.find_element(By.CSS_SELECTOR, ".delete-btn").click()
    wait(driver).until(EC.visibility_of_element_located((By.ID, "confirm-modal")))
    shot(driver, "12_confirm_dialog")
    driver.find_element(By.ID, "confirm-no").click()
    wait(driver).until(EC.invisibility_of_element_located((By.ID, "confirm-modal")))
    assert STATE["incident"] in driver.find_element(By.ID, "incident-body").text   # still there
    delete_row(driver, "incidents", "incident-body", STATE["incident"], ".delete-btn")


def test_13_cleanup_and_logout(driver):
    """Delete the remaining test data (asset, team member), then log out."""
    delete_row(driver, "assets", "asset-body", STATE["asset"], ".delete-asset-btn")
    delete_row(driver, "team", "team-body", STATE["member"], ".delete-member-btn")
    driver.find_element(By.ID, "logout-btn").click()
    assert wait(driver).until(EC.visibility_of_element_located((By.ID, "login-form")))
    shot(driver, "13_logged_out")