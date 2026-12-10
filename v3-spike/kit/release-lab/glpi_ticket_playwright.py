"""Shared ticket view for the existing GLPI Playwright driver."""
import re
from urllib.parse import urlsplit


def render_ticket(page, origin, ticket_id, run_id, incident_id, expected_title):
    from urllib.parse import urlsplit
    from playwright.sync_api import Error as PlaywrightError
    target = origin + "/front/ticket.form.php?id=" + str(ticket_id)
    try:
        response = page.goto(target, wait_until="domcontentloaded", timeout=30000)
    except PlaywrightError:
        raise ValueError("GLPI ticket page unavailable or redirected") from None
    if response is None or response.status != 200 or urlsplit(page.url) != urlsplit(target):
        raise ValueError("GLPI ticket page unavailable or redirected")
    title = page.get_by_text(expected_title, exact=True).first
    title.wait_for(state="visible", timeout=30000)
    body = page.locator("body").inner_text()
    markers = (run_id, incident_id, "Core status: CREATED", "Root cause: UNKNOWN",
               "Operational decision: DENY", "No Worker execution or recovery established")
    if not all(marker in body for marker in markers) or page.locator('input[type="password"]').is_visible():
        raise ValueError("GLPI ticket does not show the expected incident state")
    title.scroll_into_view_if_needed()
    return page.screenshot(full_page=False)


def capture_bound_page(page, bound):
    """Use a dedicated authenticated page from the already verified retained LAB.

    The caller must attest the live daemon and exact GLPI service/port beforehand.
    The harness must use a dedicated context with service workers blocked. This
    helper neither opens a session nor copies any credentials.
    """
    origin = "http://127.0.0.1:18081"
    current = urlsplit(page.url)
    run = bound.get("run_id")
    incident = bound.get("incident_id")
    title = bound.get("ticket_title")
    tid = bound.get("ticket_id")
    if (bound.get("classification") != "V3_RETAINED_GLPI_CAPTURE_INPUT_BOUND"
            or bound.get("capture_performed") is not False
            or bound.get("production_authorized") is not False
            or type(tid) is not int or tid <= 0
            or not isinstance(run, str) or re.fullmatch(r"RUN-[A-F0-9]{16}", run) is None
            or incident != "INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1"
            or title != "[SYNTHETIC] VCENTER_API_DOWN — " + run
            or (current.scheme, current.netloc) != ("http", "127.0.0.1:18081")
            or page.viewport_size != {"width": 1920, "height": 1080}):
        raise ValueError("private authenticated GLPI page and bound input required")

    def only_read(route):
        request = route.request
        target = urlsplit(request.url)
        if request.method not in ("GET", "HEAD") or (target.scheme, target.netloc) != (
                "http", "127.0.0.1:18081"):
            route.abort()
        else:
            route.fallback()

    page.route("**/*", only_read)
    try:
        return render_ticket(page, origin, tid, run, incident, title)
    finally:
        page.unroute("**/*", only_read)
