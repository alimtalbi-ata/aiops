# E36 DGX LAB migration

DGX remains primary. The only active routed fallback is qwen35-9b-shared on llm-critic:11434. Set AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE=qwen35-9b-shared or omit the variable. Explicit legacy selection fails startup. Analyst and Critic remain sequential, with no attestation of model independence. Historical profile definitions remain for previous receipts and offline tests.

Run bash e36-locate-qwen.sh to locate existing Ollama stores without inference. The E35 network previously exposed only Qwen 2.5. Reuse the qualified Qwen 3.5 store and ensure the service alias llm-critic points to it before replacing the running configuration. Retire only the two old tags from their identified stores after switching consumers. Never delete shared volumes. No live removal is performed by this commit.
