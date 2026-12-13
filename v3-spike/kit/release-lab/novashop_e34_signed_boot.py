"""Hosted LAB boot witness for the already authenticated dual signed install.

Input is the in-process runtime BOM after verified import, not a file/route.
This witness exposes no service and does not import images or create a Run.
"""
from copy import deepcopy
import hashlib
import ipaddress
import json
import re

from distribution_manifest import require
from novashop_signed_distribution import docker, guard


_PROJECT = "aiops-dual-signed"
_BACKEND = _PROJECT + "_backend"
_ROLES = ("postgres", "core", "evidence")
_RUNTIME = {"postgres","core","evidence","twin","policy","worker","gamma","temporal","temporal-postgres"}
_QUERY = """SELECT system_identifier::text, d.oid::bigint, current_database()::text,
 session_user::text, pg_is_in_recovery(), host(inet_server_addr()),
 inet_client_addr() IS NULL, current_setting('transaction_read_only')::boolean
 FROM pg_catalog.pg_control_system()
 JOIN pg_catalog.pg_database AS d ON d.datname=current_database()"""
_APP_READ = """import json,os,psycopg,sys
try:
    with psycopg.connect(os.environ["DATABASE_URL"],connect_timeout=3,
         options="-c statement_timeout=3000 -c default_transaction_read_only=on") as c:
        print(json.dumps(c.execute(sys.argv[1]).fetchone()))
except Exception:
    sys.exit(1)
"""


def _digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def _collect(runtime, expected_source, expected_daemon, engine):
    require(type(runtime) is dict and runtime.get("source_sha")==expected_source
            and re.fullmatch(r"[a-f0-9]{40}",expected_source)
            and runtime.get("classification")=="DISPOSABLE_POC_IMAGE_BOM"
            and runtime.get("production_authorized") is False
            and set(runtime["images"])==_RUNTIME,"foreign signed runtime")
    require(bool(expected_daemon) and engine("info","--format","{{.ID}}")==expected_daemon,
            "receiver changed")
    network,=json.loads(engine("network","inspect",_BACKEND))
    require(network["Internal"] is True and network["Driver"]=="bridge"
            and network["Labels"].get("com.docker.compose.project")==_PROJECT
            and re.fullmatch(r"[a-f0-9]{64}",network["Id"]),"foreign backend")
    members={}
    for role in _ROLES:
        cid=engine("ps","--no-trunc","--filter","label=com.docker.compose.project="+_PROJECT,
                   "--filter","label=com.docker.compose.service="+role,"--format","{{.ID}}")
        require(re.fullmatch(r"[a-f0-9]{64}",cid),"ambiguous installed service: "+role)
        row,=json.loads(engine("inspect","--type","container",cid))
        state=row["State"]; cfg=row["Config"]; labels=cfg["Labels"]; pin=runtime["images"][role]
        site=row["NetworkSettings"]["Networks"]
        require(set(site)=={_BACKEND},"service outside private backend: "+role)
        endpoint=site[_BACKEND]; addr=ipaddress.IPv4Address(endpoint["IPAddress"])
        require(row["Id"]==cid and labels.get("com.docker.compose.project")==_PROJECT
                and labels.get("com.docker.compose.service")==role and cfg["Image"]==pin["reference"]
                and row["Image"]==pin["engine_image_id"] and state["Health"]["Status"]=="healthy"
                and state["Running"] is True and row["HostConfig"]["Privileged"] is False
                and not any(row["NetworkSettings"]["Ports"].values())
                and endpoint["NetworkID"]==network["Id"] and addr.is_private
                and not (addr.is_loopback or addr.is_link_local or addr.is_unspecified
                         or addr.is_multicast or addr.is_reserved),"foreign or exposed service: "+role)
        members[role]=dict(container=cid,image=row["Image"],ip=str(addr),
                           started=state["StartedAt"],restarts=row["RestartCount"])
    require(len({x["container"] for x in members.values()})==3
            and len({x["ip"] for x in members.values()})==3,"duplicate service identity")
    pg=members["postgres"]
    local=engine("exec","-e","PGOPTIONS=-c default_transaction_read_only=on",
                 pg["container"],"psql","-X","-A","-t","-h","/var/run/postgresql",
                 "-U","aiops","-d","aiops","-v","ON_ERROR_STOP=1","-c",_QUERY).split("|")
    require(len(local)==8 and re.fullmatch(r"[1-9][0-9]{0,19}",local[0])
            and re.fullmatch(r"[1-9][0-9]{0,9}",local[1]) and int(local[1])<2**32
            and local[2:]==["aiops","aiops","f","","t","t"],
            "unqualified local PostgreSQL identity")
    expected=[local[0],int(local[1]),"aiops","aiops",False,pg["ip"],False,True]
    for role in ("core","evidence"):
        app=json.loads(engine("exec",members[role]["container"],"python","-c",_APP_READ,_QUERY))
        require(app==expected and type(app[1]) is int and all(type(app[i]) is bool for i in (4,6,7)),
                "database peer changed: "+role)
    return dict(source_sha=expected_source,consumer_daemon_id=expected_daemon,network_id=network["Id"],
                members=members,system_identifier=local[0],database_oid=int(local[1]),address=pg["ip"])


class _SignedBootWitness:
    """Keep live boot pins in process; never reconstruct from a downloaded receipt."""
    def __init__(self, runtime, *, expected_source, expected_daemon):
        guard()
        self._runtime=deepcopy(runtime)
        self._source, self._daemon=expected_source, expected_daemon
        self._boot=_collect(self._runtime,self._source,self._daemon,docker)

    def database_pin(self):
        boot=self._boot
        return dict(installation_sha256=self.confirm(),system_identifier=boot["system_identifier"],
                    database_oid=boot["database_oid"],address=boot["address"])

    def confirm(self):
        guard()
        current=_collect(self._runtime,self._source,self._daemon,docker)
        require(current==self._boot,"installed Core, Evidence or PostgreSQL changed")
        return _digest(current)
