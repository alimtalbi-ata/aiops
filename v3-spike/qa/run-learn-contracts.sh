#!/usr/bin/env bash
set -euo pipefail

ROOT="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
V3="$ROOT/v3-spike"

export PYTHONPATH="$V3/vertical:$V3/qa:$ROOT/app:$V3"
export PYTHONDONTWRITEBYTECODE=1

cd "$V3/qa"

timeout 180 python3 -m unittest -v \
    test_audit_learn_recurrence \
    test_novashop_s3_learn \
    test_autonomous_resolution_memory \
    test_learned_rag_references \
    test_rag_model_advisory
