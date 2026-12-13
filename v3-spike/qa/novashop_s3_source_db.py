"""Read-only proof of the LAB PostgreSQL peer shared by Core and Evidence."""
from copy import deepcopy
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import subprocess

from novashop_s3_lab_db_peer import LabDatabasePeer, confirm_peer

_PROJECT = "aiops-v3-poc"
_NETWORK = _PROJECT + "_backend"
_PORTS = {"core":"810/tcp","evidence":"812/tcp"}
_IDENTITY = """SELECT system_identifier::text, d.oid::bigint, current_database()::text,
session_user::text, pg_is_in_recovery(), host(inet_server_addr())
FROM pg_catalog.pg_control_system()
JOIN pg_catalog.pg_database AS d ON d.datname=current_database()"""
_APP_READ = """import json,os,psycopg,sys
try:
    with psycopg.connect(os.environ["DATABASE_URL"],connect_timeout=3,
                         options="-c statement_timeout=3000") as c:
        print(json.dumps(c.execute(sys.argv[1]).fetchone()))
except Exception:
    sys.exit(1)
"""


def _require(ok):
    if not ok:
        raise ValueError("unqualified E34 source PostgreSQL composition")


def _docker(*args):
    return subprocess.check_output(
        ["docker",*args],stderr=subprocess.DEVNULL,text=True,timeout=12).strip()


class SourceDatabaseBoot:
    """Hold only live Docker identities and the peer verified at startup."""

    def __init__(self, *, socket_dir, core_port, evidence_port):
        _require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
                 and os.getenv("NOVASHOP_E34_CLOSURE_READBACK")=="1")
        root=Path(os.environ["V3_ROOT"])
        self._socket=root/"db-socket"
        _require(root.parent==Path("/tmp") and root.name.startswith("aiops-v3-")
                 and root==root.resolve() and root.stat().st_uid==os.getuid()
                 and not (root.stat().st_mode & 0o077)
                 and Path(socket_dir)==self._socket and self._socket.resolve()==self._socket
                 and stat.S_ISSOCK((self._socket/".s.PGSQL.5432").lstat().st_mode))
        _require(all(type(p) is int and 1024<=p<=65535 for p in (core_port,evidence_port))
                 and core_port!=evidence_port)
        self._ports={"core":core_port,"evidence":evidence_port}
        self._root=root
        self._initial,self.peer=self._read()

    def _read(self):
        rows={}
        for svc in ("postgres","core","evidence"):
            cid=_docker("ps","--no-trunc","--filter","label=com.docker.compose.project="+_PROJECT,
                        "--filter","label=com.docker.compose.service="+svc,"--format","{{.ID}}")
            _require(re.fullmatch(r"[a-f0-9]{64}",cid))
            row,=json.loads(_docker("inspect","--type","container",cid))
            labels=row["Config"]["Labels"]
            _require(row["Id"]==cid and labels["com.docker.compose.project"]==_PROJECT
                     and labels["com.docker.compose.service"]==svc
                     and row["State"]["Health"]["Status"]=="healthy"
                     and not row["HostConfig"]["Privileged"])
            rows[svc]=row
        backend,=json.loads(_docker("network","inspect",_NETWORK))
        _require(backend["Driver"]=="bridge" and backend["Internal"] is True
                 and backend["Labels"]["com.docker.compose.project"]==_PROJECT)
        peers={}
        for svc,row in rows.items():
            n=row["NetworkSettings"]["Networks"][_NETWORK]
            ip=ipaddress.IPv4Address(n["IPAddress"])
            _require(n["NetworkID"]==backend["Id"] and ip.is_private and not ip.is_loopback)
            peers[svc]={"container_id":row["Id"],"image_id":row["Image"],"ip":str(ip),
                        "started_at":row["State"]["StartedAt"],"restart_count":row["RestartCount"]}
            published={k:v for k,v in row["NetworkSettings"]["Ports"].items() if v}
            if svc=="postgres":
                _require(not published)
                mounts={m["Destination"]:(m["Type"],m["Source"],m["RW"]) for m in row["Mounts"]}
                _require(mounts.get("/run/e34")==("bind",str(self._socket),True)
                         and mounts.get("/var/lib/postgresql/data")==("bind",str(self._root/"data/postgres"),True))
            else:
                _require(published=={_PORTS[svc]:[{"HostIp":"127.0.0.1","HostPort":str(self._ports[svc])}]})
        pg=peers["postgres"]
        identity=_docker("exec",pg["container_id"],"psql","-X","-A","-t","-h","/run/e34",
                         "-U","aiops","-d","aiops","--set","ON_ERROR_STOP=1","-c",_IDENTITY).split("|")
        _require(len(identity)==6 and identity[2:]==["aiops","aiops","f",""]
                 and re.fullmatch(r"[1-9][0-9]{0,19}",identity[0]) and identity[1].isdigit())
        peer=LabDatabasePeer(str(self._socket),identity[0],int(identity[1]),"aiops","aiops")
        for svc in _PORTS:
            result=json.loads(_docker("exec",peers[svc]["container_id"],"python","-c",_APP_READ,_IDENTITY))
            _require(result==[peer.system_identifier,peer.database_oid,"aiops","aiops",False,pg["ip"]])
        sock=(self._socket/".s.PGSQL.5432").lstat()
        _require(stat.S_ISSOCK(sock.st_mode))
        return {"network_id":backend["Id"],"peers":peers,"database_oid":peer.database_oid,
                "system_identifier":peer.system_identifier,"socket":[sock.st_dev,sock.st_ino]},peer

    def confirm(self):
        current,peer=self._read()
        _require(current==self._initial and peer==self.peer)
        return deepcopy(current)

    def connect(self):
        import psycopg
        c=psycopg.connect(host=self.peer.socket_dir,dbname="aiops",user="aiops",port=5432,
                          password=os.environ["V3_DB_PASSWORD"],connect_timeout=4,autocommit=True,
                          options="-c statement_timeout=5000 -c lock_timeout=3000")
        try:
            confirm_peer(c,self.peer)
        except Exception:
            c.close()
            raise
        return c
