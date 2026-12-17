# Vix Evolution Proposals

A Vix Evolution Proposal (VEP) records a reviewed decision about public semantics that developers or conforming implementations may rely on. The [public process](https://vixcpp.com/engineering/evolution/vep-process/) explains its lifecycle. This directory is the canonical source for proposal records and the numbered index. Website pages may publish a derived index; they must not become a separate decision record.

A VEP is normally needed for ownership, borrowing or lifetime rules; cancellation, deadlines, completion and faults; cross-Domain semantics; Provider and capability requirements; Standard conformance and profiles; foundational abstractions; or deliberate breaking public semantic changes. A bug report, ordinary compatible correction, internal refactor or feature request does not become a VEP merely by existing. A normative Standard change requires an accepted VEP and separate specification integration.

Anyone may propose a VEP. Start with a problem report or research discussion in [Vix Discussions](https://github.com/vixcpp/vix/discussions/categories/ideas). Do not put private vulnerability details in a public proposal; use [SECURITY.md](../SECURITY.md). The author and a maintainer refine the problem, alternatives, compatibility scope and evidence before a Draft is marked Under Review.

## Allocate an identifier

The next identifier is `next_id` in [index.json](index.json). Reserve it in the same pull request that adds `VEP-NNNN.md` and increments `next_id`. Numbers are permanent. Rejected, withdrawn and superseded proposals stay indexed and their files remain. Do not reuse a number or rename a proposal after publication. A draft can be discussed without a number; allocate one when it enters the repository.

Copy [TEMPLATE.md](TEMPLATE.md) and remove inapplicable optional sections with a short reason. Add the proposal to `index.json` with its exact path, status, public discussion URL and dates. Update the index as review and implementation advance. Run `python3 scripts/check_veps.py` locally. The pull request and public discussion are linked, but GitHub reactions do not decide the proposal.

## Review and decisions

States are **Draft**, **Under Review**, **Accepted**, **Rejected**, **Withdrawn** and **Superseded**. An Under Review proposal receives an ordinary public review window of about 14 days. Major semantic or compatibility changes normally receive about 28 days. These are review targets, not deadlines that force a decision on incomplete evidence. A substantive revision restarts or extends review; the proposal records the revised date. Maintainers record objections and alternatives in the discussion and proposal before deciding.

The Vix project maintainer makes the final technical decision after considering evidence and public feedback. A decision records its rationale, date and decision authority. Rejected proposals retain their reasoning. A superseded record links to its successor. Acceptance approves a semantic direction; it does not mean the Standard has been amended, the implementation has landed or a release is qualified. Track those separately through the `implementation` field, applicable Standard revision and release record.

Normative changes appear only when incorporated into a published specification revision. Implementation and conformance tests follow that contract. A stable Vix release page identifies when the behavior becomes available. A prototype or merged source change alone is not a published feature.
