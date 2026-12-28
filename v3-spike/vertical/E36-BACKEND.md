# E36 LAB backend

At 42e7e73d0b the isolated E36 container failed core DNS resolution and returned HTTP 503 at both relay and GAMMA. The Enterprise reference had backend membership and both catalog reads returned HTTP 200 with two items.

Run python3 -B e36_backend.py --apply from v3-spike/vertical on the rootless host. Adds backend membership to the isolated E36 container only, giving it connectivity to services on the LAB backend. No new published ports, inference or changes to Enterprise containers. Keeps the link after catalog, model inventory and routing checks pass. On verification failure attempts to disconnect only a newly added link. To undo a successful addition use docker --context rootless network disconnect v3-lab-enterprise_backend aiops-e36-gamma-qualification. This network change belongs to the current container and is not a Compose deployment. L4 HOLD / PROD DENY.
