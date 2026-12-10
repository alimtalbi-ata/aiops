"""Offline contract checks only; these tests do not attest a browser run."""
import struct
import unittest
import zlib

import e17_private_dossier_browser as probe

class BrowserWitnessContract(unittest.TestCase):
    def test_exact_origins_and_read_path(self):
        for method,url in (("GET",probe.PORTAL+"/dossier"),
                           ("GET",probe.PORTAL+"/auth/oidc/callback?state=fixture"),
                           ("POST",probe.IDP+probe.REALM+"/login-actions/authenticate?fixture"),
                           ("GET",probe.IDP+"/resources/fixture/file.css")):
            self.assertTrue(probe.allowed(method,url))
        for method,url in (("POST",probe.PORTAL+"/dossier"),
                           ("POST",probe.PORTAL+"/api/v1/e17/operator/submit"),
                           ("GET",probe.PORTAL+"/dossier?run_id=foreign"),
                           ("GET","https://e17-operator.lab.test.evil/dossier"),
                           ("GET","http://e17-operator.lab.test/dossier"),
                           ("GET","https://e17-operator.lab.test:443/dossier"),
                           ("POST",probe.IDP+probe.REALM+"/login-actions/../authenticate"),
                           ("GET",probe.IDP+"/resources/%2e%2e/path")):
            self.assertFalse(probe.allowed(method,url))

    def test_screenshot_envelope_rejects_mismatched_viewport(self):
        def chunk(name,data):
            return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data))
        def png(w,h):
            return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))
                    +chunk(b"IDAT",zlib.compress(bytes((1+w*3)*h)))+chunk(b"IEND",b""))
        raw=png(1920,1080)
        self.assertEqual(probe.checked_png(raw)["size"],[1920,1080])
        for bad in (png(1440,900),raw[:24],raw[:-1],raw+b"x",raw[:-1]+bytes([raw[-1]^1])):
            with self.assertRaises((ValueError,zlib.error)):
                probe.checked_png(bad)

if __name__=="__main__":
    unittest.main()
