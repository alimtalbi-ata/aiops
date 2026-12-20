"""Exact signed payment profile for one disposable Actions receiver."""
from runtime_payload import require

BRANCH = "qa/v3-central-845-e17-payment-20261220"
SOURCE = "e4e006cff5cd36828135a31c550b767aaad444d3"
RUN = 50549280079
PROFILE = "sha256:ff4cbc53183f5ca2c141def907fbd40dbfa59341a3f1ceac5134048b95b39d58"
BOM = "sha256:9ec41497f75002481cbc22dd99b2810cdfbf572fd25320cf1ce008bfdcf37b6c"
ARCHIVE = "sha256:4cd98a27a8ca428b0918852e359a341bf6cf1789378a224ccc190d1fe37bb7c9"


def bind(env, cold, sealed):
    require(env.get("GITHUB_REPOSITORY") == "alimtalbi-ata/aiops"
            and env.get("GITHUB_REF_NAME") == BRANCH and env.get("GITHUB_EVENT_NAME") == "push"
            and env.get("GITHUB_RUN_ATTEMPT") == "1"
            and env.get("E17_SIGNED_COLD") == "1"
            and all(env.get(k,"0") == "0" for k in ("E17_SIGNED_READ_ONLY",
                "E17_SIGNED_READ_BROWSER", "E17_SIGNED_CONSOLES")), "wrong payment receiver")
    require(cold["source_sha"] == sealed["source_sha"] == SOURCE and cold["producer_run"] == RUN
            and cold["archive_sha256"] == ARCHIVE and cold["bom_sha256"] == sealed["bom_sha256"] == BOM
            and sealed["profile_sha256"] == PROFILE and sealed["runtime_qualified"] is False
            and sealed["production_authorized"] is cold["production_authorized"] is False,
            "wrong payment tuple")
