# Keep OCI Enterprise integration gates

Status: source LAB qualified; OCI not qualified. PR #1157.

Reuse the existing Enterprise producer and independent receiver, not the Demo distribution.
The source POC compose is not an immutable product BOM. The historical
.github/workflows/v3-full-enterprise-cold-oci.yml is pinned to source b812ad4b
and must not be relabelled as evidence for a new build.

## Required gates
1. Locate the current Enterprise producer and its exact source revision.
2. Converge the reviewed Keep changes onto that revision without changing unrelated services.
3. Package only the guarded adapter and required runtime dependencies; do not vendor Keep ee/ or introduce an obligatory Keep server.
4. Preserve upstream license obligations and inventory dependency licenses.
5. Verify the E17 ownership migrations 010 and 011 in the installed distribution.
6. Generate a new signed immutable BOM and independent receiver pins; never reuse historical signatures.
7. Cold install Enterprise without Demo; publish synthetic Keep fixtures through the installed boundary.
8. Verify replay, independent Evidence, canonical GAMMA catalogue and Chromium 1920x1080.
9. Reject conflicting deliveries across separate publication batches using a durable admission boundary before any LIVE qualification.

Source proof: commit 74d023d6063141499b7893e68f85b579fee7a621, run 51361267662.
No raw wire evidence, authenticated network receiver, production authorization,
or tenant-qualified GAMMA access is claimed. Keep remains optional.

## Converged producer campaign
Base GAMMA producer: 628ff586c1acfba02b197a5f92c9bfa1ce9cb930.
Keep source convergence: d96c9405da1a4f0a25f4d679e22fda1961ea9bfa; contract 51362266791, runtime 51362266763, real services and Chromium 51362267014 all SUCCESS.
Support assembly: 3511adb70b190c23d2357de479c070db450afbfd adds nine keep-lab files to the existing signed support inventory, not an installed service.
Producer candidate: cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3; run 51362614485, exact checkout, preflight and rootless daemon SUCCESS; build pending final verdict.
Receiver must use the exact candidate SHA and original artifact IDs/digests, verify keep-lab bytes against the signed support manifest, and independently exercise installed services. No prior signature or runtime PASS is transferable.

Receiver preflight at 96439f972656de90c986369901b80197aba8931c: run 51364291167 SUCCESS; contract run 51364290739 SUCCESS. Syntax and invalid-profile/pin rejection only. Producer 51362614485 still building; original ZIP admission, signature and cold restore remain unqualified.

## Signed candidate and receiver evidence
- Producer 51362614485: SUCCESS, 24 images, source cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3.
- Metadata receiver 51365413496: SUCCESS, ED25519, BOM, SBOM index and nine Keep support files verified.
- Reviewed pins: .github/lab-pins/keep-cb7262.json (b1481953e60b8025b0e84b62c0fa2614f50ac3f6).
- Cold receiver 51366141880: original ZIP download and byte admission PASS, rootless daemon PASS, restore running.
- Technical startup receiver 51366802598: pending under shared receiver concurrency; no business replay or production authorization.
- Keep remains signed support code, not an installed webhook service. Installed Keep replay and GAMMA browser proof remain open.

## Cold readback completion
- Run 51366141880 completed SUCCESS: exact signed producer, original ZIP bytes, independent rootless daemon, all 24 OCI images restored. No source rebuild. Technical startup and installed Keep replay are separate gates.
- Source-only atomic admission rollback: contract CI 51367557189 SUCCESS at bac71f71bb9ce2b347f279bbf326fc8203af7411; not part of the signed candidate.

## Technical startup completion
- Run 51366802598 SUCCESS: cold restore and technical startup of exact signed Enterprise candidate completed; not a LIVE authorization or installed Keep worker qualification.
- Atomic queue contract 51368882009 and Keep runtime 51368882083 SUCCESS at 7d6cb9dbf762d76196565d0612f9ccbb0f25bb6e. Source changes are not in the signed candidate.
- Explicit bounded queue drain added at 70773fa45049d2a6b439d252f59052d9048f3d67; no scheduler or concurrent-worker claim.

## Keep V2 installed acceptance — candidate a45b502

Contract 51572331468 and receiver preflight 51572331475 succeeded; cold receiver 51572331465 in progress at review. Signed support is not an installed service. The next installed test must use the restored candidate's signed keep-lab bytes and existing Core/Evidence/Policy/Twin boundaries, not source checkout modules or a rebuilt service. Use isolated synthetic tenant and scoped disposable credentials. Verify migrations 010–013 before enabling the optional catalogue; reject missing schema without mutating it implicitly. Exercise firing, replay, conflict rollback, resolution, reactivation and cross-tenant denial; compare Core/Evidence readback and GAMMA desktop evidence. Keep activation, vault resolution, real OIDC and LIVE remain separate gates. Record exact candidate, receiver daemon and artifact IDs in the receipt. No automatic closure or production authorization.
