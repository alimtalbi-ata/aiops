# DGX fallback — LAB development (#1178)

Primary: existing pinned DGX Nemotron. Approved fallback candidates:
Analyst qwen2.5:0.5b-instruct, Critic qwen2.5:7b-instruct.
Reuse existing isolated Ollama workflows.

The process-local breaker admits one primary attempt at a time. Three
consecutive failed attempts open the circuit for 60 seconds. After that,
one attempt may probe recovery. Success resets failures; failure reopens
the circuit. Restart resets breaker state.

The breaker does not itself enforce the 60-second inference deadline.
Transport integration must enforce a wall-clock deadline, preserve
validated role outputs and Critic veto, and distinguish transport failures
from valid abstentions or disagreement. No action authority is granted.
Preserve existing ledger contracts and record actual provider provenance.

Current scope: standalone breaker and deterministic unit tests.
Pending: execution of tests, transport integration, fallback configuration,
attempt receipts, CI qualification and Enterprise packaging review.
No production authorization or OCI rebuild.

Run from v3-spike/vertical:
```sh
python -m unittest discover -s tests -p test_dgx_circuit_breaker.py -v
```
