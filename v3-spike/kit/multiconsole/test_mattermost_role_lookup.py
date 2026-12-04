"""Only authenticated same-origin reads of pinned lab role definitions are allowed."""
from pathlib import Path
from runpy import run_path
import unittest

match=run_path(str(Path(__file__).with_name("mattermost-capture.py")))["readonly_role_lookup"]
ORIGIN="http://127.0.0.1:18065"
URL=ORIGIN+"/api/v4/roles/names"


class RoleLookupTest(unittest.TestCase):
    def test_exact_native_read(self):
        self.assertTrue(match(URL,"POST",ORIGIN,True,["channel_user","team_user"]))

    def test_every_other_route_or_body_is_denied(self):
        for url,method,authenticated,body in (
            (URL,"POST",False,["channel_user"]), (URL,"PUT",True,["channel_user"]),
            (URL+"?x=1","POST",True,["channel_user"]), ("https://example.test/api/v4/roles/names","POST",True,["channel_user"]),
            (ORIGIN+"/api/v4/channels/members/me/view","POST",True,["channel_user"]),
            (ORIGIN+"/api/v4/roles/abc/patch","POST",True,["channel_user"]),
            (URL,"POST",True,["unrecognized_role"]), (URL,"POST",True,[]),
            (URL,"POST",True,["channel_user"]*13), (URL,"POST",True,{"name":"channel_user"})
        ):
            with self.subTest(url=url,method=method,authenticated=authenticated):
                self.assertFalse(match(url,method,ORIGIN,authenticated,body))
