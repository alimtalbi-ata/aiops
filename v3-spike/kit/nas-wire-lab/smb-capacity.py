"""Private writable SMB fixture backed only by its bounded LAB tmpfs."""
import pathlib
from impacket.smbserver import SimpleSMBServer

root=pathlib.Path("/lab-capacity")
if root.stat().st_uid!=1000 or not root.is_mount():
    raise ValueError("LAB tmpfs required")
s=SimpleSMBServer(listenAddress="0.0.0.0",listenPort=1445)
s.addShare("LABCAP",str(root),"Disposable bounded LAB only")
s.setSMB2Support(True)
s.start()
