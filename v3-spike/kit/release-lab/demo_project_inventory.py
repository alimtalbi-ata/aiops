"""Read-only check of the actual persistent Demo Compose topology."""
from collections import Counter

EXPECTED = {
    "aiops-demo-lab": {"san-sim": 1, "storage-mock-api": 1},
    # storage-observer is a one-shot service in the collect profile, not a daemon.
    "aiops-demo-novashop": {"api": 2, "nginx": 1, "postgres": 1, "redis": 1,
                          "prometheus": 1, "blackbox": 1, "s3": 1,
                          "s3-latency": 1, "grafana": 1},
}


def verify_project(project, rows, enterprise_ids):
    expected = EXPECTED[project]
    ids = set()
    counts = Counter()
    for row in rows:
        identity = row["Id"]
        labels = row["Config"]["Labels"]
        if (not identity or identity in ids or identity in enterprise_ids
                or labels.get("com.docker.compose.project") != project
                or row["State"]["Running"] is not True):
            raise ValueError("foreign, duplicate or stopped Demo container: " + project)
        ids.add(identity)
        counts[labels.get("com.docker.compose.service")] += 1
    if counts != expected:
        raise ValueError("Demo service/replica count mismatch: " + project)
    return dict(counts)
