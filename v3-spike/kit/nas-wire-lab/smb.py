"""A disposable read-only-root SMB fixture. No external accounts or forwarding."""
from impacket.smbserver import SimpleSMBServer

server = SimpleSMBServer(listenAddress="0.0.0.0", listenPort=1445)
server.addShare("LABREAD", "/share", "Synthetic NAS protocol test")
server.setSMB2Support(True)
server.start()
