"""Offline inventory from exact signed LAB SBOM; not a legal or release verdict."""
import collections, hashlib, json, pathlib, re, subprocess, sys, tempfile, zipfile

SOURCE = '09627e9e7962d47f56ca4f5b185196c1f2262e77'
ARCHIVE = '84cb1c2ba60ee90f94ba2fa088a65ce937a54f06112f41bd97e2b90a8799672d'
KEY = 'ffe89cef9920d85793c3169e4cce2776974cf6c5dba9248b1b53bbce2662ea69'
RUNTIME = set('core twin evidence policy temporal worker gamma postgres temporal-postgres'.split())
QA = {'capacity-client','e17-target'}

def require(ok, message):
    if not ok: raise ValueError(message)

def sha(raw): return hashlib.sha256(raw).hexdigest()

def audit(path):
    with open(path,'rb') as f: require(hashlib.file_digest(f,'sha256').hexdigest()==ARCHIVE,'foreign ZIP')
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as tmp:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'invalid ZIP')
        root=pathlib.Path(tmp)
        for name in ('manifest.json','manifest.sig','public.der'):
            (root/name).write_bytes(z.read('auth/'+name))
        require(sha((root/'public.der').read_bytes())==KEY,'foreign LAB key')
        subprocess.run(['openssl','pkeyutl','-verify','-pubin','-keyform','DER','-inkey',str(root/'public.der'),'-rawin','-in',str(root/'manifest.json'),'-sigfile',str(root/'manifest.sig')],check=True,capture_output=True)
        manifest=json.loads((root/'manifest.json').read_bytes())
        raw=z.read('sbom/index.json'); index=json.loads(raw)
        require(manifest['source_sha']==index['source_sha']==SOURCE and manifest['production_authorized'] is index['production_authorized'] is False,'foreign source or authority')
        require(manifest['sbom_index_sha256']=='sha256:'+sha(raw) and set(index['images'])==RUNTIME|QA,'foreign SBOM index')
        result={}
        for name in sorted(RUNTIME|QA):
            raw=z.read('sbom/'+name+'.spdx.json'); entry=index['images'][name]
            require(entry['report_sha256']=='sha256:'+sha(raw),'foreign SPDX report')
            packages=json.loads(raw)['packages']; ids=[p['SPDXID'] for p in packages]
            require(len(packages)==entry['packages']==len(set(ids)),'invalid package inventory')
            declared=collections.Counter(); concluded=collections.Counter(); gaps=[]; review=[]
            for p in packages:
                d=p.get('licenseDeclared','MISSING'); c=p.get('licenseConcluded','MISSING')
                require(isinstance(d,str) and isinstance(c,str) and d.strip() and c.strip(),'invalid license field')
                declared[d]+=1; concluded[c]+=1
                row={k:p.get(k) for k in ('SPDXID','name','versionInfo')}
                if d in ('NOASSERTION','NONE','MISSING'): gaps.append(row)
                if re.search(r'\b(?:A?GPL|LGPL|GFDL)-|LicenseRef-',d): review.append({**row,'licenseDeclared':d})
            result[name]={'scope':'RUNTIME' if name in RUNTIME else 'QA_ONLY','manifest_digest':entry['manifest_digest'],'packages':len(packages),'declared':dict(declared),'concluded':dict(concluded),'declaration_gaps':gaps,'manual_review_candidates':review}
        totals={scope:{'packages':sum(v['packages'] for v in result.values() if v['scope']==scope),'declaration_gaps':sum(len(v['declaration_gaps']) for v in result.values() if v['scope']==scope),'concluded_noassertion':sum(v['concluded'].get('NOASSERTION',0) for v in result.values() if v['scope']==scope)} for scope in ('RUNTIME','QA_ONLY')}
        return {'classification':'LAB_LICENSE_INVENTORY_ONLY','source_sha':SOURCE,'archive_sha256':ARCHIVE,'lab_signature_verified':True,'external_trust_attested':False,'images':result,'totals':totals,'license_compliance':'NOT_QUALIFIED','vulnerability_scan':'NOT_RUN','production_authorized':False}

if __name__=='__main__':
    print(json.dumps(audit(sys.argv[1]),sort_keys=True,indent=2))
