# E36.2 LAB observations

Ubuntu direct probe b8befdf4ec reported DGX Analyst UNAVAILABLE_OR_INVALID after 25.418 ms. Cause unknown. Local Qwen 2.5 0.5B selected the synthetic candidate in 4715.388 ms and Qwen 2.5 7B agreed in 48931.067 ms. Shared Qwen 3.5 was unconfirmed. GAMMA catalog returned HTTP 503. These were direct calls.

Run bash e36-models.sh --route-legacy in v3-spike/vertical to compare host and container DGX inventories and exercise the real E36 router in a disposable process. The deployed GAMMA process and its breaker are independent. A successful role pair can use DGX, local fallback or both. Inspect each role before claiming fallback. Two failed primary attempts do not demonstrate the three-failure threshold. No production authorization.
