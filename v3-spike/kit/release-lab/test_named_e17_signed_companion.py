"""Admission-only tests, no daemon or incident replay."""
import json
import unittest
from named_e17_signed_companion import admit_images
class Tests(unittest.TestCase):
    def test_exact_images(self):
        ref="127.0.0.1:15080/aiops-v3/n8n@sha256:"+"a"*64
        engine="sha256:"+"b"*64
        inputs={"n8n":{"reference":ref,"engine_image_id":engine}}
        def docker(*a):
            self.assertEqual(a,("image","inspect",ref))
            return json.dumps([{"RepoDigests":[ref],"Id":engine,"Os":"linux","Architecture":"amd64"}])
        self.assertEqual(admit_images(docker,inputs,("n8n",),"c"*40),inputs)
        with self.assertRaises(ValueError):admit_images(docker,inputs,("glpi",),"c"*40)
        with self.assertRaises(ValueError):admit_images(docker,{"n8n":{**inputs["n8n"],"reference":"n8nio/n8n:latest"}},("n8n",),"c"*40)
