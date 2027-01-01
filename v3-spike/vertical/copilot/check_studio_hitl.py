"""Exercise the actual packaged GLPI report with network disabled."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright


def exercise(page, ticket, outcome):
    page.goto(Path("Studio/index.html").resolve().as_uri())
    page.click('a[href="GAMMA-Preuves-S3.html"]')
    page.wait_for_selector("#casebook[open]")
    if ticket != 2:
        page.click(f"#pick-{ticket}")
    private = f"champ-prive-{ticket}-{outcome}"

    def enter(*names):
        for name in names:
            page.fill("#" + name, private)

    def click(*names):
        for name in names:
            page.click("#" + name)

    enter("owner")
    click("take", "investigate", "collect", "attach")
    enter("analysis")
    click("qualify")
    enter("request", "target")
    click("send-request")
    positions = [4, 5]
    if outcome == "escalate":
        click("escalate")
    else:
        enter("reply-by", "reply")
        click("respond", "submit-plan")
        enter("judge", "why")
        positions.append(7)
        if outcome == "deny":
            click("deny-plan")
        else:
            click("accept-plan")
            if outcome == "failure":
                click("simulate-failure")
            else:
                click("simulate", "verify-health", "finish")

    page.wait_for_selector("#summary-hitl")
    report = page.inner_text("#case-report")
    assert page.locator(".review-jump").count() == len(positions)
    click("summary-trace")
    trace = page.inner_text("#decision-trace")
    assert "Analyst · C001 retenu" in trace and "Critic · accord sur le signal" in trace
    assert "Même preuve" in trace and private not in trace
    expected = {"escalate":"Sans réponse", "deny":"Refus", "failure":"Échec simulé",
                "health":"Rejeu terminé"}[outcome]
    assert expected in trace
    assert ("Santé historique du LAB" in trace) == (outcome == "health")
    assert ("Non effectuée" in trace) == (outcome in ("escalate", "deny"))
    page.click("#decision-trace summary")
    receipt = page.inner_text("#decision-trace details small:nth-of-type(2)").split()[-1]
    assert len(receipt) == 64 and receipt in report
    click("summary-proof")
    assert page.locator("#phase-assets [aria-pressed=true]").get_attribute("data-asset") == "audit"
    click("phase-return")
    page.click("#decision-trace button")
    assert page.input_value("#review-position") == str(positions[-1])
    click("summary-hitl")
    for slot, pos in enumerate(positions):
        click("summary-hitl")
        page.locator(".review-jump").nth(slot).click()
        assert page.input_value("#review-position") == str(pos)
        click("summary-proof")
        assert f"GLPI nº {ticket} " in page.inner_text("#phase-origin")
        assert page.locator("#phase-assets [aria-pressed=true]").get_attribute("data-asset") == (
            "resume" if pos == 7 else "request")
        click("phase-return")
        with page.expect_download() as download:
            click("route-save")
        path = download.value.path()
        raw = path.read_text()
        data = json.loads(raw)
        assert data["evidence"] in trace
        assert private not in raw and data["position"] == pos and data["ticket"] == ticket
        assert data["events"][-1] in {"deny":["Refus"], "escalate":["Sans réponse"],
            "failure":["Échec simulé"], "health":["PASS","FAIL"]}[outcome]
        page.locator("#route-file").set_input_files(path)
        page.wait_for_selector("#route-reader[open]")
        assert data["events"][pos] in page.inner_text("#route-reader [aria-current]")
        click("route-close")
        assert page.inner_text("#case-report") == report
    click("case-close")
    for view in (2, 3):
        click(f"link-view-{view}", "launch", "decision-chat")
        reply = page.locator("#feed p").last.inner_text()
        assert data["incident"] in reply and data["run"] in reply and data["evidence"] in reply, reply
        assert "Production DENY" in reply and private not in reply
        assert "Critic · Accord sur la même preuve" in reply
        assert {"escalate":"Escalade sans réponse", "deny":"Refus",
                "failure":"Échec simulé", "health":"Santé historique · PASS"}[outcome] in reply
        page.fill("#ask", "/aiops décision")
        click("send")
        assert page.locator("#feed p").last.inner_text() == reply
        click("audit-chat")
        assert data["evidence"] in page.inner_text("#audit-detail")
        click("audit-close", "close")
        print("COPILOT_TRACE_PASS", ticket, outcome, view, flush=True)
    click("link-view-0", "launch")
    assert page.locator("#decision-chat").is_hidden()
    assert data["incident"] not in page.inner_text("#feed")
    click("propose")
    page.fill("#reason", private + "-draft")
    click("handoff")
    assert f"Mattermost · GLPI nº {ticket}" in page.inner_text("#scope")
    assert page.input_value("#reason") == ""
    assert private not in page.inner_text("#feed")
    assert page.inner_text("#propose") == "Reprendre"
    click("propose")
    page.fill("#reason", private + "-reason")
    click("no" if ticket == 3 else "yes")
    verdict = "Proposition refusée" if ticket == 3 else "Simulation validée"
    click("handoff")
    assert f"GLPI · GLPI nº {ticket}" in page.inner_text("#scope")
    assert verdict in page.inner_text("#feed") and private not in page.inner_text("#feed")
    click("close", "link-view-2", "launch", "decision-chat")
    assert "Revue Copilot · " + verdict in page.locator("#feed p").last.inner_text()
    click("close", "wall-mm", "launch", "decision-chat")
    assert data["incident"] in page.locator("#feed p").last.inner_text()
    assert private not in page.inner_text("#feed")
    other = {2:3, 3:1, 4:0}[ticket]
    click("close", f"link-{other}", "link-view-3", "launch", "decision-chat")
    assert "Revue Copilot · Non demandée" in page.inner_text("#feed")
    assert data["evidence"] not in page.inner_text("#feed")
    print("S3_RELAY_PASS", ticket, outcome, verdict, flush=True)
    print("S3_HITL_PASS", page.viewport_size, ticket, outcome, positions, data["events"][-1], flush=True)


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for width, height in [(1440, 900), (1920, 1080)]:
        for ticket, outcome in [(2,"escalate"), (3,"deny"), (4,"failure"),
                                (2,"health"), (3,"health"), (4,"health")]:
            page = browser.new_page(offline=True, viewport=dict(width=width, height=height))
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None)
            page.set_default_timeout(7000)
            exercise(page, ticket, outcome)
            assert not errors, errors
            page.close()
    browser.close()
