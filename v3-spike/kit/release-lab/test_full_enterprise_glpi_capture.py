import base64,importlib,json,unittest
m=importlib.import_module("full-enterprise-glpi-capture")
class CaptureContract(unittest.TestCase):
    def test_png_and_readback_fence(self):
        png=bytes.fromhex("89504e470d0a1a0a0000000d49484452")+ (1920).to_bytes(4,"big")+(1080).to_bytes(4,"big")+b"fixture"
        data=dict(png=base64.b64encode(png).decode(),blocked=3,login_posts=1,read_phase_writes_forwarded=0)
        self.assertEqual(m.decode_capture(json.dumps(data).encode())[0],png)
        for key,value in (("read_phase_writes_forwarded",1),("login_posts",2),("png","AAAA")):
            with self.subTest(key=key),self.assertRaises(ValueError): m.decode_capture(json.dumps(dict(data,**{key:value})).encode())
        compile(m.BROWSER_CODE,"<browser>","exec")
