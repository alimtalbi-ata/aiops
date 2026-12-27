# Historical source-kit CI candidate recipe

This recipe is separate from PR #1170 and does not change its base, head, or the
existing parent verifier.

## Recorded incident

The 2026-12-26 13:50 Paris run `51950229607` records event base
`37fbfd253d4754721f9a4612dd4a90b2e5022e5a` and event head
`23a9a237be0748d97bc038e6a7406e43c41dca16`. Its checkout object
`4829a4c760f708b9b8802b478b817139e4d6b768` has actual ordered parents
`08b7d86cabbadfb3c1628ce10e8e6d3590c6a478` and
`23a9a237be0748d97bc038e6a7406e43c41dca16`. These are not the event pair.
The original four jobs correctly stopped before runtime.

## Procedure

After this branch is reviewed and merged so GitHub exposes the workflow from
the default branch, run **V3 historical source-kit candidate preparation**
with the exact base and head SHA values. Defaults are the event pair above.

The workflow fetches only those two object IDs, verifies both are full commit
objects, creates a merge tree with `git merge-tree --write-tree`, then creates
a detached merge commit with ordered parents `[base, head]`. It verifies the
resulting commit object and uploads a JSON receipt. It never updates a branch
or changes PR #1170.

If either object cannot be fetched, either SHA is malformed, or the merge
conflicts, preparation exits non-zero and no candidate SHA is emitted.
Downstream runtime scheduling must require successful completion of this
preparation job and consume only its `candidate_sha` output. Do not retry with
a different base or use a PR merge ref as a fallback.

## Scope and limits

- This workflow prepares and verifies a candidate only; it does not run the
  four rootless/capacity/services/config runtime jobs.
- It does not modify the existing strict verifier.
- It does not touch OCI Enterprise, ONTAP, B's Run/Evidence/tenant contract,
  A's UI, or D's independent qualification.
- A successful candidate receipt is not OCI build/import/install/runtime
  qualification and does not authorize production.
