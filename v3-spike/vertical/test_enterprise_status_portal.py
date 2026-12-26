"""Focused source contract for native GAMMA status. Fixtures are not runtime evidence."""
import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import enterprise_status_portal as portal

class Handler:
    def __init__(self, enabled=True, path=portal.ROUTE, headers=None):
        self.path=path
        self.server=SimpleNamespace(enterprise_status_enabled=enabled)
        self.headers=headers or {}
        self.responses=[]
    def reply(self,*args):
        self.responses.append(args)

class Contract(unittest.TestCase):

    def test_navigation_anchor_missing(self):
        with self.assertRaises(ValueError):
            portal.with_link(b"<header></header>")

    def test_navigation_anchor_duplicate(self):
        marker = b"<!-- GAMMA_ENTERPRISE_NAV -->"
        with self.assertRaises(ValueError):
            portal.with_link(marker * 2)

    def test_navigation_anchor_language_independent(self):
        marker = b"<!-- GAMMA_ENTERPRISE_NAV -->"
        for label in (b"Technical tools", b"Administration"):
            source = b"</nav>" + marker + b"<details>" + label
            linked = portal.with_link(source)
            self.assertEqual(
                linked,
                b"</nav>" + portal.LINK + b"<details>" + label,
            )


    def test_native_navigation_and_snapshot_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"status.json"
            doc={"classification":"V3_ENTERPRISE_LAB_STATUS_ONLY",
                 "project":"v3-lab-test","production_authorized":False,
                 "functional_qualification":False,
                 "modules":{n:{"state":"NOT_ENABLED"} for n in portal.MODULES},
                 "consoles":{"gamma":{"url":"http://127.0.0.1:18080","http_verified":False}},
                 "collected_at":datetime.now(timezone.utc).isoformat()}
            doc["modules"]["core"]["state"]="HEALTHY"
            def write(value):
                path.write_text(json.dumps(value))
                path.chmod(0o600)
            def response(expected,**kwargs):
                h=Handler(**kwargs)
                self.assertTrue(portal.dispatch(h))
                self.assertEqual(len(h.responses),1)
                self.assertEqual(h.responses[0][0],expected)
                return h.responses[0][1]
            with patch.object(portal,"FILE",str(path)):
                write(doc)
                page=response(200)
                self.assertIn(b"http://127.0.0.1:18080",page)
                self.assertIn(b"Operations Studio",page)
                self.assertIn("Conteneurs sains".encode(),page)
                self.assertIn(b"<caption>",page)
                hidden=copy.deepcopy(doc)
                hidden["consoles"]={}
                hidden["modules"]["glpi"]["state"]="UNVERIFIED"
                write(hidden)
                empty=response(200)
                self.assertIn("Aucune adresse locale confirmée".encode(),empty)
                self.assertIn("État ou accès non confirmé".encode(),empty)
                self.assertNotIn(b"http://127.0.0.1",empty)
                write(doc)
                operator=Path(portal.__file__).with_name("operator.html").read_bytes()
                linked=portal.with_link(operator)
                self.assertEqual(linked.count(portal.LINK),1)
                # Regression: the Enterprise entry point is integrated into the
                # primary operator navigation on desktop, not orphaned at the end
                # of the header below the collapsible sections.
                self.assertIn(b"</nav>" + portal.LINK, linked)
                self.assertNotIn(portal.LINK + b"</header>", linked)
                response(404,enabled=False)
                response(403,headers={"Content-Length":"1"})
                response(403,headers={"Transfer-Encoding":"chunked"})
                self.assertFalse(portal.dispatch(Handler(path="/")))
                for name,change in (
                    ("expired",{"collected_at":(datetime.now(timezone.utc)-timedelta(seconds=301)).isoformat()}),
                    ("future",{"collected_at":(datetime.now(timezone.utc)+timedelta(seconds=30)).isoformat()}),
                    ("production",{"production_authorized":True}),
                    ("false qualification",{"functional_qualification":True}),
                    ("foreign link",{"consoles":{"gamma":{"url":"https://example.org","http_verified":False}}}),
                    ("missing module",{"modules":{}}),
                ):
                    with self.subTest(name=name):
                        write({**doc,**change})
                        response(503)
                write(doc)
                path.chmod(0o644)
                response(503)
                path.unlink()
                self.assertIn(b"ENTERPRISE_STATUS_UNVERIFIED",response(503))
                self.assertIn(b"ENTERPRISE_STATUS_UNVERIFIED",response(503,headers={"Accept":"text/html;q=0"}))
                stale=response(503,headers={"Accept":"text/html,application/json;q=0.9"})
                self.assertIn(b"Operations Studio",stale)
                self.assertIn(b"nouvelle collecte",stale)
                self.assertNotIn(b"http://127.0.0.1",stale)
                target=Path(tmp)/"target"
                target.write_text(json.dumps(doc))
                target.chmod(0o600)
                path.symlink_to(target)
                response(503)

if __name__=="__main__":
    unittest.main()
