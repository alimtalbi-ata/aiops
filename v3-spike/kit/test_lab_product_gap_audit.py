import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from lab_product_gap_audit import audit,BOM,SERVICES,digest

SHA="a"*40
def fixture():
    images={s:{"reference":"127.0.0.1:15080/aiops-v3/"+s+"@sha256:"+"b"*64,
        "manifest_digest":"sha256:"+"b"*64,"config_digest":"sha256:"+"c"*64,"engine_image_id":"sha256:"+"d"*64,
        "os":"linux","architecture":"amd64"} for s in SERVICES}
    bom={"classification":"DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM","schema_version":1,"source_sha":SHA,"production_authorized":False,"images":images}
    def raw(x):return json.dumps(x,sort_keys=True).encode()
    common={"source_sha":SHA,"production_authorized":False,"result":"PASS","bom_sha256":digest(raw(bom))}
    sbom={**common,"classification":"V3_E17_LAB_SBOM_INDEX","vulnerability_scan":"NOT_RUN",
        "images":{s:{**{k:v for k,v in row.items() if k not in ("os","architecture")},"packages":42,"report_sha256":"sha256:"+"e"*64} for s,row in images.items()}}
    sig={"classification":"V3_E17_LAB_DISTRIBUTION","result":"PASS","production_authorized":False,
        "public_key_sha256":"sha256:"+"a"*64,"statement_sha256":"sha256:"+"b"*64,
        "statement":{"classification":"V3_E17_LAB_DISTRIBUTION","production_authorized":False,"source_sha":SHA,
            "bom_sha256":common["bom_sha256"],"platform":"linux/amd64","schema_version":3,
            "sbom_index_sha256":digest((json.dumps(sbom,sort_keys=True,indent=2)+"\n").encode()),"archive_sha256":"sha256:"+"c"*64}}
    content={**common,"classification":"V3_E17_CONTENT_EXPORT","images":11,"blobs":75,"bytes":42}
    return {BOM:bom,"sbom-scan.json":sbom,"sbom-verify.json":copy.deepcopy(sbom),"distribution-signature-verify.json":sig,"e17-content-verify.json":content}

class GapAuditTests(unittest.TestCase):
    def run_archive(self,rows,sha=SHA):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"receipts.zip"
            with zipfile.ZipFile(p,"w") as z:
                for name,row in rows.items():z.writestr(name,json.dumps(row,sort_keys=True).encode())
            return audit(p,sha)
    def test_valid_lab_stays_hold(self):
        r=self.run_archive(fixture())
        self.assertEqual(r["result"],"HOLD_PRODUCT")
        self.assertEqual(r["missing_required_product_services"],["hitl"])
        self.assertEqual(len(r["lab_images"]),11)
        self.assertEqual(r["vulnerability_scan"],"NOT_RUN")
        self.assertFalse(r["production_authorized"])
    def test_wrong_sha(self):
        with self.assertRaises(ValueError):self.run_archive(fixture(),"f"*40)
    def test_mutations(self):
        for file,key,value in ((BOM,"production_authorized",True),(BOM,"classification","PRODUCT"),
            ("sbom-verify.json","bom_sha256","sha256:"+"f"*64),("sbom-scan.json","vulnerability_scan","PASS"),
            ("distribution-signature-verify.json","result","FAIL"),("e17-content-verify.json","images",10)):
            with self.subTest(file=file,key=key):
                rows=fixture();rows[file][key]=value
                with self.assertRaises(ValueError):self.run_archive(rows)
    def test_missing_receipt(self):
        rows=fixture();rows.pop("sbom-verify.json")
        with self.assertRaises(KeyError):self.run_archive(rows)
    def test_signature_wrong_index(self):
        rows=fixture();rows["distribution-signature-verify.json"]["statement"]["sbom_index_sha256"]="sha256:"+"f"*64
        with self.assertRaises(ValueError):self.run_archive(rows)
if __name__=="__main__":unittest.main()
