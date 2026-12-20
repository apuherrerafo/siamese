# Decisions and pull requests

Use the Python script in `scripts/verify_target.py` relative to this skill. The assistant or coordinator conducts the discussion. The commands below validate its record. They never start another agent.

## Before code

1. Run `context --caller standalone --task decide` when direct ownership is known. For a host, substitute `--caller harness --coordinator NAME` or `--caller meta-harness --coordinator NAME`. A missing owner triggers `ask_context`. The host receives `deliberate` and assigns models. For a request limited to an outline, use `--task plan` and end with alternatives and checks.
2. Agree on the question, ticket or explicit case ID, constraints, acceptance criteria and call budget. The default allowed external calls is zero. Take an objective measurement first if it resolves the question. If a required observation is missing, return the request for that observation. Use a single pair for a normal decision. Ask the host for more pairs only for different, costly risks. Count two independent readings and two replies per pair, plus a third reviewer's initial reading and assessment. A pair needs six calls in total including the third reviewer. Two pairs need ten. Count failed launches and any separate research in the host's ledger. Reserve the full planned spend before calling anyone. Do not reuse the technical review budget for this stage.
3. Research applicable evidence and generate distinct options without a fixed maximum. Include preserving the current design when viable. Group duplicates. Pick two complementary lenses per pair. A pair can investigate a single route or compare several. Assign different routes to additional pairs if helpful. Freeze shared criteria and sources. Collect the independent initial readings and the third reviewer's first view before showing anyone a peer response. Ask for evidence and the strongest counterexample.
4. Exchange each pair's initial readings. Each participant challenges the other's strongest claim, replies to the objection against their own idea and records what they retain, revise or withdraw. Evaluate the strongest surviving combinations alongside the original options. The third reviewer explains every disposition against the same criteria. Eliminate solutions that violate essential constraints. Prefer the simplest remaining route by agreed effort, risk and reversibility. State what observation would reverse the recommendation. If evidence cannot settle a material question, stop with `insufficient`.
5. Start from the [synthetic example](decision.example.json). Never reuse its content as live evidence. Record real session identifiers, models, separate initial readings, objections, revisions, comparisons and the next check. Use `python3 -B /absolute/path/to/verify_target.py decide /absolute/path/to/decision.json --caller standalone` or the appropriate coordinated flags. The script checks declared structure and planned successful readings. It cannot verify mental independence or the truth of the text. A host must separately enforce the total budget. An incomplete decision can use `{"ticket":"T","question":"Can we proceed?","criteria":["privacy"],"limit":0,"pairs":[],"outcome":"insufficient","missing":"Access observation","next":"Read as a new member"}`.
6. For a recommendation, use the exact name of an assessed option as `choice`. A new combination must first appear in the options and in the judge’s comparison. Keep the returned `selection` intact, including its ID. Carry it into a Git case when there is code. Tie each criterion to an executable test via `checks[criterion].test` and `proof`. Check that each command actually tests the agreed behavior. Re-run `context` with task `review` for code. A change of scope or decision requires a new record. For a standalone technical review without a prior decision, omit `selection`.

## Review a PR

Use the authorized host's current PR metadata. Require a clean checked-out candidate and two current, available local refs. Ask the caller to refresh stale refs before starting or returning an assessment. The plugin does not fetch from GitHub. Source and target repo names are declarations. A fork's refs must both be present in the reviewed clone.

Add this object under the `pr` key of the external case. Replace every sample value with the agreed target.

```json
{
  "id": "42",
  "base_repo": "owner/project",
  "head_repo": "contributor/project",
  "base_ref": "refs/remotes/origin/main",
  "head_ref": "refs/heads/review-42",
  "base_sha": "FULL_BASE_SHA",
  "head_sha": "FULL_HEAD_SHA"
}
```

Use `pin FULL_HEAD_SHA --mode check` or an authorized review mode. Require `target.pr` and `target.comparison` before describing a result as a PR review. The script checks each ref against the declared SHA, the checked-out HEAD, a unique merge base, changed files and a digest of the full three-dot diff. Review the actual diff and affected behavior. A moved ref invalidates the original case even when the file list is unchanged. Pin a fresh case and rerun applicable checks. A remote change that is absent from the local refs is invisible. A dirty worktree needs a separate local review and must never be labeled as the PR.

Use `advance`, `reserve`, `note`, `close` and `handoff` as described in [the CLI contract](CONTRATO.md). For a coordinated handoff compare the original key and target with the returned fields. Separate reproduced defects, risks, missing evidence and applicable checks. Stop at the recommendation. No merge, push or deployment is authorized by a technical verdict.

