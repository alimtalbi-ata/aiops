# E36.1 isolated GAMMA probe

Run from v3-spike/vertical on the Ubuntu rootless Docker host.
Only aiops-e35-gamma-qualification is targeted. No installation or container restart.

1. Run `python3 -B e36_lab_probe.py` for read-only inventory. Compare 12 checkout files against /lab/vertical, the LAB flags, HTTP runtime and Qwen 3.5 9B inventory. A different checkout requires separate isolated staging.
2. After inventory passes, `python3 -B e36_lab_probe.py --infer --include-dgx` requests synthetic RAG Analyst and Critic calls directly on DGX and Qwen. Without --include-dgx only Qwen is exercised. A caller timeout stops the sequence and cannot guarantee remote cancellation.
3. Exit 0 means the selected checks passed, 2 means runtime mismatch, other failures require investigation. Model validation includes valid abstention. The Ollama digest is reported for comparison, not authenticated.

These direct calls do not qualify automatic failover, independence, OCI deployment or production. The Chromium suite uses simulated model transport for routed E30 and E31 receipts. L4 HOLD / production DENY.
