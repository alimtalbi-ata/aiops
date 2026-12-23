# Converged Enterprise recovery qualification

LAB only. L4 HOLD; production DENY.

Producer: 628ff586c1acfba02b197a5f92c9bfa1ce9cb930, run 51316178003. Reuse signed OCI without rebuilding images.

## Separate evidence tracks

- T7 synthetic #845: workflow v3-d-845-pg-restore.yml. Run 51369548463 failed on missing multidomain-discovery.json; do not promote the overall result. Corrected run 51372308017 has no observed jobs yet.
- Named E17: receiver 42fbc3a8b87539f456ac6100481e14028db5002e, run 51344900621 succeeded for native multiconsole qualification, not physical restore.
- Contract run 51370231179 succeeded; unit tests do not attest physical recovery.

## Reuse and integration boundary

Historical e17-runtime-ci.py invokes e17_pg_restore.prove followed by e17_temporal_restore.prove. It expects project v3-e17-pinned-runtime-ci and identical producer and checkout SHA. The named receiver named_e17_runtime_ci.py uses v3-e17-named-installed-ci and independent producer identity. Do not bypass these guards. Adapt only after binding the named episode, original report, native history and signed image identity. Verify application restore before Temporal restore, fresh isolated destinations, exact history readback and cleanup. No action replay, no Learn promotion, no production authorization.

Physical named E17 restoration remains NOT_RUN.
