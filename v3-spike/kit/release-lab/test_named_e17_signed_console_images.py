"""Focused admission tests: no Docker daemon or transferred functional verdict."""
import json
from pathlib import Path
import tempfile
import unittest
from named_e17_console_capture import console_images

class Tests(unittest.TestCase):
    def test_signed_console_images_exact(self):
        source="a"*40
        roles={}
        records={}
        for i,role in enumerate(("temporal-ui","enterprise-browser"),1):
            ref="127.0.0.1:15080/aiops-v3/"+role+"@sha256:"+str(i)*64
            engine="sha256:"+str(i+2)*64
            roles[role]={"reference":ref,"engine_image_id":engine}
            records[ref]=records[engine]={"Id":engine,"RepoDigests":[ref],
                "Config":{"Labels":{"org.opencontainers.image.revision":source}}}
        def docker(*args):
            self.assertEqual(args[:2],("image","inspect"))
            return json.dumps([records[args[2]]]).encode()
        with tempfile.TemporaryDirectory() as root:
            ui,browser,_=console_images(docker,Path(root),source,signed_images=roles)
            self.assertEqual(ui,roles["temporal-ui"]["reference"])
            self.assertEqual(browser,roles["enterprise-browser"]["engine_image_id"])
            with self.assertRaises(ValueError):
                console_images(docker,Path(root),source,signed_images={"temporal-ui":roles["temporal-ui"]})
            records[ui]["Id"]="sha256:"+"9"*64
            with self.assertRaises(ValueError):
                console_images(docker,Path(root),source,signed_images=roles)
