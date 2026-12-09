"""Generate ephemeral private E17 LAB TLS and Keycloak realm material.

Never use an existing realm, key, credential or directory. No grant issued.
CA private key stays outside container bind directories. CI-only.
"""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import uuid

IDP="e17-idp.lab.test"
OPERATOR="e17-operator.lab.test"
CLIENT="aiops-e17-lab"


def generate(root):
    if (os.getenv("GITHUB_ACTIONS")!="true" or os.getenv("RUNNER_ENVIRONMENT")!="github-hosted"
            or os.getuid()==0 or root.exists() or root.is_symlink()
            or root.absolute()!=root.resolve() or not root.parent.is_dir()):
        raise ValueError("fresh disposable CI TLS root required")
    root.mkdir(mode=0o700)
    def run(*args):
        subprocess.run(["openssl",*args],check=True,stdout=subprocess.DEVNULL,
                       stderr=subprocess.PIPE,timeout=30)
    def write(path,data,mode):
        with path.open("x") as f:
            f.write(data)
        path.chmod(mode)
    ca=root/"ca.pem"
    ca_key=root/"ca.key"
    run("req","-x509","-newkey","rsa:2048","-nodes","-days","2",
        "-subj","/CN=Disposable E17 CI CA","-addext","basicConstraints=critical,CA:TRUE",
        "-addext","keyUsage=critical,keyCertSign,cRLSign","-keyout",str(ca_key),"-out",str(ca))
    ca_key.chmod(0o600)
    for name,host in (("idp",IDP),("operator",OPERATOR)):
        folder=root/name
        folder.mkdir(mode=0o700)
        key=folder/"tls.key"
        cert=folder/"tls.crt"
        csr=root/(name+".csr")
        ext=root/(name+".ext")
        write(ext,"subjectAltName=DNS:"+host+"\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n",0o600)
        run("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN="+host,
            "-keyout",str(key),"-out",str(csr))
        run("x509","-req","-in",str(csr),"-CA",str(ca),"-CAkey",str(ca_key),
            "-CAserial",str(root/"ca.srl"),"-CAcreateserial","-days","2","-sha256",
            "-extfile",str(ext),"-out",str(cert))
        run("verify","-CAfile",str(ca),"-verify_hostname",host,str(cert))
        # Bind only these leaf files into rootless nonroot containers. Their
        # host parent remains mode 0700; never mount the CA signing key.
        key.chmod(0o644)
        cert.chmod(0o644)
        write(folder/"ca.pem",ca.read_text(),0o644)
    password=secrets.token_urlsafe(32)
    subject=str(uuid.uuid4())
    realm={"realm":"e17","enabled":True,"sslRequired":"all","registrationAllowed":False,
        "resetPasswordAllowed":False,"accessTokenLifespan":600,
        "defaultSignatureAlgorithm":"RS256",
        "groups":[{"name":"e17-tenant"},{"name":"e17-n2"}],
        "users":[{"id":subject,"username":"e17-operator","enabled":True,
                  "firstName":"E17","lastName":"Operator","email":"operator@example.test",
                  "emailVerified":True,"groups":["/e17-tenant","/e17-n2"],
                  "credentials":[{"type":"password","value":password,"temporary":False}]}],
        "clients":[{"clientId":CLIENT,"enabled":True,"protocol":"openid-connect",
                    "publicClient":True,"standardFlowEnabled":True,"implicitFlowEnabled":False,
                    "directAccessGrantsEnabled":False,"serviceAccountsEnabled":False,
                    "redirectUris":["https://"+OPERATOR+"/auth/oidc/callback"],
                    "webOrigins":["https://"+OPERATOR],
                    "attributes":{"pkce.code.challenge.method":"S256"},
                    "protocolMappers":[{"name":"e17-groups","protocol":"openid-connect",
                        "protocolMapper":"oidc-group-membership-mapper",
                        "config":{"claim.name":"groups","full.path":"false",
                                  "id.token.claim":"true","access.token.claim":"false",
                                  "userinfo.token.claim":"false"}}]}]}
    write(root/"idp"/"e17-realm.json",json.dumps(realm),0o644)
    write(root/"operator"/"login.json",json.dumps({"username":"e17-operator","password":password,
                                                  "subject":subject}),0o644)


if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("e17_lab_idp_material.py NEW_PRIVATE_ROOT")
    generate(Path(sys.argv[1]))
