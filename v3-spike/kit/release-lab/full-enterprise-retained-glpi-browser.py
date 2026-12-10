"""Native GLPI ticket capture on the same disposable installed receiver.

No ticket creation, update, second intake or external GLPI connection.
The existing freshly installed LAB fixture uses the default local administrator.
"""
import base64,hashlib,json,re,struct,subprocess
from importlib import import_module
from inspect import getsource
from glpi_ticket_playwright import capture_bound_page, render_ticket
from oci_transport import require

retained=import_module("full-enterprise-retained-dossier")


def capture(glpi_identity,images,out,receipt,run_id):
    cid=glpi_identity["container_id"]
    tid=receipt["ticket_id"]
    require(re.fullmatch(r"[a-f0-9]{12,64}",cid)
            and re.fullmatch(r"RUN-[A-F0-9]{16}",run_id)
            and type(tid) is int and tid>0,"exact ticket identity")
    require(receipt["source_sha"]==retained.SOURCE and receipt["run_id"]==run_id
            and receipt["result"]=="PASS" and receipt["native_rest_readback"] is True
            and receipt["native_rest_created"] is True and receipt["ticket_status"]==1
            and receipt["action_authorized"] is False
            and receipt["production_authorized"] is False,"foreign ticket")
    glpi=retained.inspect("container",cid)
    require(glpi["State"]["Running"] and glpi["Image"]==images["glpi"]["engine_image_id"]
            and glpi["Config"]["Labels"]["com.docker.compose.project"]=="v3-full-glpi-ci",
            "private GLPI fixture only")
    script=getsource(render_ticket)+"\n"+r"""import base64,json,sys
from playwright.sync_api import sync_playwright
tid,rid,iid=sys.argv[1:]
origin="http://127.0.0.1"
with sync_playwright() as p:
    browser=p.chromium.launch(args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1920,"height":1080},device_scale_factor=1)
    page.goto(origin+"/",wait_until="domcontentloaded")
    # Default login is restricted to this fresh isolated LAB fixture.
    user=page.locator('input[name="login_name"],input#login_name')
    password=page.locator('input[name="login_password"],input[type="password"]')
    user.first.fill("glpi")
    password.first.fill("glpi")
    password.first.press("Enter")
    page.wait_for_load_state("domcontentloaded")
    raw=render_ticket(page,origin,int(tid),rid,iid,"[SYNTHETIC] VCENTER_API_DOWN — "+rid)
    browser.close()
    print(json.dumps({"ticket_id":int(tid),"run_id":rid,"png":base64.b64encode(raw).decode("ascii")}))
"""
    name="v3-retained-glpi-browser"
    retained.cmd("create","--name",name,"--network","container:"+cid,*retained.SECURE,
                 "--shm-size","256m","--tmpfs","/tmp:rw,nosuid,nodev,size=512m",
                 "-e","HOME=/tmp","--entrypoint","python",images["enterprise-browser"]["reference"],
                 "-c",script,str(tid),run_id,receipt["incident_id"])
    row=retained.inspect("container",name)
    require(row["Image"]==images["enterprise-browser"]["engine_image_id"]
            and row["HostConfig"]["NetworkMode"]=="container:"+cid
            and row["HostConfig"]["ReadonlyRootfs"] and not row["HostConfig"]["Privileged"]
            and not any(m["Type"]=="bind" for m in row["Mounts"]),"browser scope")
    try:
        data=retained.cmd("start","-a",name,timeout=180)
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
        raise RuntimeError("native GLPI browser capture unavailable") from None
    require(len(data)<=8*1024*1024,"bounded screenshot output")
    result=json.loads(data)
    require(set(result)=={"ticket_id","run_id","png"} and result["ticket_id"]==tid
            and result["run_id"]==run_id,"capture identity")
    raw=base64.b64decode(result["png"],validate=True)
    require(len(raw)<=6*1024*1024 and raw[:8]==b"\x89PNG\r\n\x1a\n"
            and struct.unpack(">II",raw[16:24])==(1920,1080),"desktop PNG")
    filename="glpi-retained-ticket-1920x1080.png"
    with (out/filename).open("xb") as f:f.write(raw)
    proof={"result":"PASS","source_sha":retained.SOURCE,"run_id":run_id,
           "incident_id":receipt["incident_id"],"ticket_id":tid,
           "native_ticket_sha256":receipt["native_ticket_sha256"],
           "glpi_image_id":glpi["Image"],"browser_image_id":row["Image"],
           "capture":filename,"sha256":hashlib.sha256(raw).hexdigest(),
           "width":1920,"height":1080,"production_authorized":False}
    with (out/"glpi-retained-capture.json").open("x") as f:json.dump(proof,f,sort_keys=True)
    return proof


def capture_retained_page(page, intake_raw, ticket_raw, verified_daemon, run_id):
    """Join original receipts and drive the existing renderer on a trusted page."""
    binding = import_module("verify-retained-glpi-capture-input").verify(
        intake_raw, ticket_raw, verified_daemon, run_id)
    raw = capture_bound_page(page, binding)
    require(24 <= len(raw) <= 6 * 1024 * 1024 and raw[:8] == b"\x89PNG\r\n\x1a\n"
            and struct.unpack(">II", raw[16:24]) == (1920, 1080), "desktop PNG")
    binding.pop("live_readback_performed")
    return raw, {**binding, "classification": "V3_RETAINED_GLPI_BROWSER_CAPTURE",
                 "capture_performed": True, "browser_identity_visible": True,
                 "live_rest_readback_performed": False,
                 "png_sha256": hashlib.sha256(raw).hexdigest(),
                 "width": 1920, "height": 1080}
