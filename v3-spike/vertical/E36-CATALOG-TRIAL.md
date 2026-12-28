# E36 catalog trial

At 8b97b3ea08 Ubuntu reported DIFFERENT between the two GAMMA configurations, a single core alias owner v3-lab-enterprise-core-1 and a healthy Enterprise reference with two items. The earlier rollback left E36 detached from the backend.

From a clean pinned checkout, supply E36_LAB_TOKEN from the approved local LAB configuration for Core and run python3 -B e36_catalog_trial.py. No credential is read from existing containers. The trial uses normal Docker environment injection, visible to Docker administrators during the trial. Never commit or paste a token. No host port, no existing audit volume, no inference. Only the created container is removed. If interrupted externally, check aiops-e36-catalog-trial for cleanup. A pass qualifies this transient path only. Existing services and Qwen 2.5 stores are unchanged.
