# Enterprise storage scenario acceptance
Status: PLANNED; no vendor integration or autonomous action attested.
## Platforms
- SAN: Dell PowerStore/PowerMax, Pure FlashArray, Hitachi VSP, HPE Alletra/Primera/3PAR.
- NAS: NetApp ONTAP, Dell PowerScale, Pure FlashBlade.
- Object: Dell ECS/ObjectScale, NetApp StorageGRID, Pure FlashBlade S3, generic S3-compatible storage.
## Scenario matrix
| Family | Incident | Signals | Candidate LAB remediation / verification |
|---|---|---|---|
| SAN | Path loss | multipath state, FC errors | restore isolated path / independent I/O |
| SAN | Latency | read/write p95, queue depth | remove injected load / fresh I/O latency |
| SAN | Capacity | pool free bytes, thin allocation | remove fixture data / free capacity |
| SAN | Controller failover | controller health, path state | simulated failover / I/O continuity |
| SAN | Replication lag | lag, link health | restore LAB link / lag and consistency |
| SAN | Fabric fault | CRC, link resets, zoning mismatch | restore fixture link / path health |
| NAS | NFS/SMB unavailable | protocol probes, service health | restore LAB service / fresh client I/O |
| NAS | Quota or inode exhaustion | quota, inode usage | remove fixture files / free quota |
| NAS | Node or interface failure | node health, LIF/interface state | restore isolated interface / client probe |
| NAS | Latency | protocol latency, throughput | remove fixture load / independent probe |
| NAS | Snapshot/replication failure | job state, lag | retry isolated fixture / verified copy |
| Object | S3 errors | HTTP 5xx, request latency | restore LAB endpoint / PUT GET HEAD |
| Object | Capacity or quota | usable bytes, bucket quota | remove fixture objects / capacity |
| Object | Degraded redundancy | shard/replica health | restore isolated node / integrity |
| Object | Replication lag | pending objects, lag | restore LAB link / checksum comparison |
| Object | Authentication failure | 403, credential expiry | restore test credential / scoped access |
## Canonical topology
tenant -> site -> array/cluster -> controller/node -> pool -> volume/LUN/share/bucket -> host/datastore/application; SAN fabric/switch/port/path and replication peers are explicit edges. Vendor IDs mapped to canonical asset IDs; no parallel store.
## Acceptance
Read-only vendor telemetry first; distinguish real observations, synthetic fixtures and planned capabilities. Same tenant/asset/incident/run/evidence IDs across Core, Twin, Workbench, GAMMA and IA. Policy DENY production, bounded disposable LAB only, independent Verify and durable Learn. Record detection latency, RCA accuracy, false positives, recovery time, IOPS, p95 latency, throughput, capacity, replication lag, data integrity, model tokens and screenshots. No destructive volume, snapshot, bucket or replication operations in production.
