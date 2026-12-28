# E36 network correction

The 1b0150bd38 routed result used aiops-e35-gamma-qualification. In that namespace DGX POST failed twice with errno 101, Qwen 2.5 fallback succeeded and the catalog returned 503. The earlier host GET used an incorrect /v1/chat/models path. Neither result establishes E36 availability.

Ubuntu inventory identified aiops-e36-gamma-qualification and aiops-e36-qwen35 on aiops-e36-llm, alias llm-critic, persistent volume aiops-e36-qwen35-models, Qwen 3.5 9B short ID 56671c2ab938. Run bash e36-models.sh without arguments for GET-only checks. No model installation or removal. Enterprise still uses the older network. Check consumer configuration before retiring its two tags.
