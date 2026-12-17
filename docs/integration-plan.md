# Integration Plan: `expansion/` → Upstream Catalog

Goal: register the expansion operations in the upstream operation catalog so
they are reachable through `twincat_search` / `twincat_describe` /
`twincat_execute`, then offer them upstream as a PR.

## Steps

1. **Verify upstream state from source.** Catalog operation count and contract
   shape have differed between README and `operations.md` before (73 vs 66).
   Read the code on the branch you integrate against; never assume.
2. **Sync with upstream.** Merge/rebase `upstream/main` into
   `phase1-readonly-intelligence`; resolve conflicts in favor of upstream
   behavior for upstream code.
3. **Register operations** as read-only, no-grant catalog entries, using
   `expansion/operation-contract.json` as the shape reference. Keep the
   security gate in front of every expansion operation; do not bypass it for
   catalog convenience.
4. **Tests at the catalog boundary.** Discovery finds each operation, describe
   returns its contract, execute runs it against the sample machine, and
   write-shaped misuse is refused. The 47 expansion tests keep passing as-is.
5. **Profiles.** Expansion operations belong in the read-only/core profile so
   Cursor users get them without widening the write surface.
6. **Docs.** Move `docs/` references from standalone paths to catalog operation
   names in the same commit.

## Upstream PR path

- One PR per operation family (impact, project intelligence, diagnostics,
  security hardening), not one giant PR.
- Each PR: tests first, sample-machine evidence, real-bench evidence when
  available, honest limits section.
- Clean-room rule: competitor feature ideas are fine, competitor code is not.
- Keep MIT attribution intact everywhere.

## Not yet designed (needs a human decision first)

- Phase 3 guarded action (writes with grants, target allowlists, value ranges,
  write journal with undo, two-person approval for red operations).
- Phase 4 fleet/compliance (drift, staged rollout, security audit).
- Secure ADS client support and DPAPI grant-secret storage on Windows.
