# E36 installed inventory

Ubuntu inventory at 734f52e77f confirms exact DGX model listing on host and E36, active routed LAB status with DENY and qwen35-9b-shared. Ollama reports qwen3.5:9b digest 56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90. No inference was requested. E36 catalog returned HTTP 503. Enterprise has no explicit local profile and shares aiops-v3-llm-internal with the old fallback services.

Run python3 -B e36_catalog_path.py on the rootless host. It checks both installed GAMMA containers via local HTTP and the existing loopback relay. No changes to networks, services or model stores. A 503 alone does not establish a missing network. Do not disconnect old services on that evidence.
