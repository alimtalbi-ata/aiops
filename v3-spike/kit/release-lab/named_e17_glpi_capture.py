"""Native GLPI E17 desktop capture, derived from retained GLPI browser journey.

Authentication may establish a session only. Ticket writes are blocked after
login; independent REST readback proves the actual ticket did not change.
"""
import base64
import hashlib
import json
import re
import struct
from named_e17_glpi_projection import require,digest

SCRIPT="import base64,json,sys\nfrom urllib.parse import urlsplit\nfrom playwright.sync_api import sync_playwright\ntid,rid,iid,title,lines_json=sys.argv[1:]\nlines=json.loads(lines_json)\nblocked=[]\nauthentication=True\norigin=\"http://127.0.0.1\"\nwith sync_playwright() as p:\n    browser=p.chromium.launch(args=[\"--no-sandbox\"])\n    page=browser.new_page(viewport={\"width\":1920,\"height\":1080},device_scale_factor=1)\n    def fence(route):\n        u=urlsplit(route.request.url)\n        method=route.request.method\n        if (u.scheme,u.netloc)!=(\"http\",\"127.0.0.1\") or (\n                method not in (\"GET\",\"HEAD\") and not\n                (authentication and method==\"POST\" and u.path==\"/front/login.php\")):\n            blocked.append(method)\n            route.abort()\n        else:\n            route.continue_()\n    page.route(\"**/*\",fence)\n    page.goto(origin+\"/\",wait_until=\"domcontentloaded\",timeout=30000)\n    # Default login is restricted to this fresh isolated LAB fixture.\n    user=page.locator('input[name=\"login_name\"],input#login_name')\n    password=page.locator('input[name=\"login_password\"],input[type=\"password\"]')\n    user.first.fill(\"glpi\")\n    password.first.fill(\"glpi\")\n    password.first.press(\"Enter\")\n    page.wait_for_load_state(\"domcontentloaded\")\n    authentication=False\n    page.goto(origin+\"/front/ticket.form.php?id=\"+tid,wait_until=\"domcontentloaded\")\n    page.get_by_text(title,exact=True).first.wait_for(state=\"visible\",timeout=30000)\n    body=page.locator(\"body\").inner_text()\n    assert rid in body and iid in body and \"Operational decision: DENY\" in body\n    assert \"Root cause: UNKNOWN\" in body\n    normalized=\" \".join(body.split())\n    assert all(\" \".join(line.split()) in normalized for line in lines)\n    assert urlsplit(page.url).path==\"/front/ticket.form.php\"\n    assert urlsplit(page.url).query==\"id=\"+tid\n    assert not page.locator('input[type=\"password\"]').is_visible()\n    raw=page.screenshot(full_page=False)\n    browser.close()\n    print(json.dumps({\"ticket_id\":int(tid),\"run_id\":rid,\"blocked_requests\":len(blocked),\"png\":base64.b64encode(raw).decode(\"ascii\")}))\n"

def capture(execute,root,source,draft,receipt,cid,images,client,check_live,check_companion,*,browser_pin=None):
    tid=receipt["ticket_id"]
    rid=draft["run_id"]
    require(receipt["classification"]=="V3_E17_GLPI_NATIVE_TICKET_READBACK"
            and receipt["source_sha"]==draft["source_sha"]==source and receipt["run_id"]==rid
            and receipt["incident_id"]==draft["incident_id"]
            and receipt["draft_sha256"]==draft["draft_sha256"]
            and receipt["native_rest_readback"] is True and receipt["native_rest_created"] is True
            and receipt["production_authorized"] is False and receipt["action_authorized"] is False
            and type(tid) is int and tid>0 and re.fullmatch(r"[a-f0-9]{64}",cid),"foreign ticket")
    if browser_pin is None:
        manifest=json.loads((root/"named-demo-images.json").read_text())
        browser=manifest["browser_id"]
        require(manifest["source_sha"]==source and manifest["production_authorized"] is False
                and re.fullmatch(r"sha256:[a-f0-9]{64}",browser),"foreign browser manifest")
        image,=json.loads(execute("image","inspect",browser))
        require(image["Id"]==browser and image["Config"]["Labels"]["org.opencontainers.image.revision"]==source,"foreign browser image")
    else:
        from named_e17_signed_companion import admit_images
        browser=admit_images(execute,{"enterprise-browser":browser_pin},("enterprise-browser",),source)["enterprise-browser"]["engine_image_id"]
    check_live()
    check_companion()
    before=client.read_ticket(tid)
    require(digest(list(before))==receipt["native_ticket_sha256"],"ticket changed before capture")
    name="v3-e17-glpi-native-browser"
    require(not execute("ps","-aq","--filter","name=^/"+name+"$").strip(),"existing browser")
    execute("create","--name",name,"--network","container:"+cid,"--pull","never",
            "--user","1000:1000","--cap-drop","ALL","--security-opt","no-new-privileges","--read-only",
            "--shm-size","256m","--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777","-e","HOME=/tmp",
            "--entrypoint","python",browser,"-B","-c",SCRIPT,str(tid),rid,draft["incident_id"],
            draft["draft"]["name"],json.dumps(draft["draft"]["content"].splitlines()))
    try:
        row,=json.loads(execute("inspect","--type","container",name))
        require(row["Image"]==browser and row["HostConfig"]["NetworkMode"]=="container:"+cid
                and row["HostConfig"]["ReadonlyRootfs"] is True and not row["HostConfig"]["Privileged"]
                and not row["HostConfig"]["PortBindings"]
                and not any(m["Type"]=="bind" for m in row["Mounts"]),"browser scope")
        raw=execute("start","-a",name,timeout=180)
        require(0<len(raw)<=6*1024*1024,"bounded screenshot envelope")
        got=json.loads(raw)
        require(got["ticket_id"]==tid and got["run_id"]==rid and type(got["blocked_requests"]) is int
                and got["blocked_requests"]>=0,"capture identity")
        png=base64.b64decode(got["png"],validate=True)
        require(24<len(png)<=4*1024*1024 and png[:16]==bytes.fromhex("89504e470d0a1a0a0000000d49484452")
                and struct.unpack(">II",png[16:24])==(1920,1080),"desktop PNG")
        after=client.read_ticket(tid)
        require(digest(list(after))==receipt["native_ticket_sha256"],"ticket changed during capture")
        check_live()
        check_companion()
        filename="glpi-e17-ticket-1920x1080.png"
        with (root/filename).open("xb") as f:f.write(png)
        return {"classification":"V3_E17_GLPI_NATIVE_CAPTURE","result":"PASS","source_sha":source,
                "run_id":rid,"incident_id":draft["incident_id"],"ticket_id":tid,
                "native_ticket_sha256":receipt["native_ticket_sha256"],"draft_sha256":draft["draft_sha256"],
                "glpi_image_id":images["glpi"]["engine_image_id"],"browser_image_id":browser,
                "capture":filename,"sha256":hashlib.sha256(png).hexdigest(),"width":1920,"height":1080,
                "ticket_readback_unchanged":True,"blocked_requests":got["blocked_requests"],
                "production_authorized":False}
    finally:
        execute("rm","-f",name,timeout=30)
