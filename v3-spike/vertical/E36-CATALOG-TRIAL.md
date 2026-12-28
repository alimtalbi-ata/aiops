# E36 catalog trial — automatic existing LAB identity

Base: 6899e226005ea576916b9b80742a300fe058034a. The previous trial
required a manually supplied E36_LAB_TOKEN. The signed kit's
release-lab/e17_base_lifecycle.py already provisions V3_LAB_TOKEN in
base-<project>/lab.env (0600) and binds the receiver to its project and local
rootless daemon. compose.template.yml injects that value into Core and GAMMA.

The trial now resolves that existing state automatically. It checks the fixed
LAB project, local rootless socket/context, matching Core/GAMMA Compose
project and working directory labels, private receiver/state permissions,
binding.json, and the exact lifecycle lab.env format. It reads no container
environment and never generates, prints, or requests a token. A missing,
foreign, malformed or inaccessible source is a hard failure before candidate
creation. No search of home directories, interactive prompt, or environment
token override. This supports the retained E17 lifecycle layout; a different
installer layout remains unqualified and is rejected.

The unchanged trial uses the existing E36 image, private networks, read-only
source mounts and temporary audit storage. Docker administrators can inspect
the trial environment while it runs, as before. No published port, no existing
audit volume, no inference, no changes to Enterprise services or Qwen stores.
A 401/403 stops immediately. Only the created trial is removed.

Validation in isolated development workspace:
- python3 -m unittest discover -s tests -p 'test_dgx_*.py' -v
  (14 targeted tests: existing 3 trial tests + 11 identity/entrypoint tests).
- Real rootless Docker/Enterprise LAB runtime qualification: NOT RUN.
- Production authorization: DENY. No OCI rebuild or production activation.

A future live qualification must run from the exact candidate checkout with
the authorized LAB lifecycle state available. A transient trial PASS does not
qualify persistent E36 activation.
