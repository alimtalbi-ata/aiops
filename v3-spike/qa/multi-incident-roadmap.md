# Multi-domain POC acceptance roadmap

HTTP and DNS are reference scenarios, not product architecture. Reuse canonical incident, Evidence, AI review, Policy, Worker, Verify and Learn interfaces. No scenario-specific bypass.

| Domain | Scenario | Measured signal | Bounded LAB action | Independent verify | Status |
|---|---|---|---|---|---|
| Application | HTTP latency | request latency/error | existing HTTP fixture reset | fresh HTTP requests | historical partial proof |
| Network | DNS SERVFAIL | UDP response codes | DNS fixture reset | five fresh DNS probes | component proof only |
| System | CPU saturation | CPU usage and latency | stop fixed disposable load | fresh CPU and service probes | planned |
| Storage | Disk capacity | free bytes | remove fixed LAB fixture files | fresh free bytes | planned |
| Database | Connection saturation | active connections and errors | release fixed LAB connections | fresh SQL probes | planned |
| Kubernetes | CrashLoop | restart count and readiness | restore fixed LAB deployment | readiness and fresh requests | planned |
| Messaging | Queue backlog | queue depth and age | resume fixed LAB consumer | depth and delivery probes | planned |
| Infrastructure | Dependency unavailable | health and dependency graph | restore fixed LAB dependency | independent health probes | planned |

A: desktop incident catalog, generic timeline and domain-specific evidence rendering. B: common diagnostic envelope, CMDB relationships and bounded resolution catalog; prioritize CPU and database after existing adapters. C: common authenticated execution and verification lifecycle; fixed LAB targets only. D: parameterized acceptance matrix, positive/negative/abstention, replay, restart, KPI and screenshots. CENTRAL: prioritize shared integration and parallel domain increments, avoid blocking HTTP release on portfolio completion. All new domains are planned until measured evidence exists. No production authorization.
