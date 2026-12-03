"""Synthetic archive mutations only; never installed runtime proof."""
import copy
import io
import json
import unittest
import zipfile
from PIL import Image
from audit_installed_desktop import SIZES, GROUPS, check_desktop, sha, unique_json

SOURCE = "a" * 40


class DesktopAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = {}
        cls.reports = {}
        for width, height in SIZES:
            stem = "capacity-oci-browser" + ("" if (width, height) == SIZES[0]
                                            else f"-{width}x{height}")
            report = dict(source_sha=SOURCE, viewport=dict(width=width, height=height),
                          production_authorized=False, read_only_network=True,
                          inference_performed=False, target="INSTALLED_OCI_GAMMA")
            i = 0
            for key, count in zip(GROUPS, (15, 3, 9)):
                report[key] = []
                for _ in range(count):
                    name = f"view-{i}.png"
                    raw = io.BytesIO()
                    with Image.new("RGB", (width, height), (i, 12, 34)) as im:
                        im.save(raw, format="PNG")
                    data = raw.getvalue()
                    cls.images[stem + "/" + name] = data
                    report[key].append(dict(screenshot=name, screenshot_sha256=sha(data),
                                            run_id=f"run-{i}"))
                    i += 1
            cls.reports[stem] = report

    def run_audit(self, reports=None, images=None, mutation=None):
        reports = copy.deepcopy(self.reports if reports is None else reports)
        images = dict(self.images if images is None else images)
        buf = io.BytesIO()
        rows = []
        with zipfile.ZipFile(buf, "w") as z:
            for stem, report in reports.items():
                raw = json.dumps(report, sort_keys=True).encode()
                z.writestr(stem + ".json", raw)
                rows.append(dict(viewport=report["viewport"], report_sha256=sha(raw),
                                 screenshots=27, operator_views=9, same_semantic_projection=True))
            for path, data in images.items():
                z.writestr(path, data)
        campaign = {"gamma_desktop_viewports": rows}
        release = copy.deepcopy(campaign)
        if mutation:
            mutation(campaign, release)
        with zipfile.ZipFile(buf) as z:
            return check_desktop(z, campaign, release, reports["capacity-oci-browser"], SOURCE)

    def test_valid(self):
        self.assertEqual(self.run_audit(), {"1600x1000": 27, "1366x768": 27, "1920x1080": 27})

    def test_foreign_run_rehashed(self):
        reports = copy.deepcopy(self.reports)
        reports["capacity-oci-browser-1366x768"]["operator_views"][0]["run_id"] = "foreign"
        with self.assertRaisesRegex(ValueError, "semantic projection"):
            self.run_audit(reports=reports)

    def test_wrong_dimensions_rehashed(self):
        reports = copy.deepcopy(self.reports)
        images = dict(self.images)
        stem = "capacity-oci-browser-1366x768"
        shot = reports[stem]["views"][0]
        raw = io.BytesIO()
        with Image.new("RGB", (100, 100), (255, 0, 0)) as im:
            im.save(raw, format="PNG")
        images[stem + "/" + shot["screenshot"]] = raw.getvalue()
        shot["screenshot_sha256"] = sha(raw.getvalue())
        with self.assertRaisesRegex(ValueError, "screenshot dimensions"):
            self.run_audit(reports=reports, images=images)

    def test_extra_png(self):
        images = dict(self.images)
        images["capacity-oci-browser/extra.png"] = next(iter(images.values()))
        with self.assertRaisesRegex(ValueError, "archive screenshot inventory"):
            self.run_audit(images=images)

    def test_image_tamper(self):
        images = dict(self.images)
        images["capacity-oci-browser/view-0.png"] = images["capacity-oci-browser/view-1.png"]
        with self.assertRaisesRegex(ValueError, "screenshot digest"):
            self.run_audit(images=images)

    def test_release_mismatch(self):
        def mutate(c, r):
            r["gamma_desktop_viewports"][0]["report_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "release viewport binding"):
            self.run_audit(mutation=mutate)

    def test_duplicate_json(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            unique_json(b'{"source_sha":"a","source_sha":"b"}')


if __name__ == "__main__":
    unittest.main()
