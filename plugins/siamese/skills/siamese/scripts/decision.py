"""Decision records and local PR identities. No model calls or network."""
import os
import re


def need(condition, message):
    if not condition:
        raise ValueError(message)


def norm(text):
    return " ".join(text.casefold().split())


def strings(row, fields):
    need(isinstance(row, dict) and all(isinstance(row.get(k), str)
         and row[k].strip() for k in fields.split()), "Required fields: " + fields)


def distinct(values):
    return len({norm(s) for s in values}) == len(values)


def validate(record):
    """Check structure and declared provenance. Quality still needs human judgment."""
    strings(record, "ticket question next outcome")
    criteria = record["criteria"]
    need(isinstance(criteria, list) and criteria and all(isinstance(c, str) and c.strip()
         for c in criteria) and distinct(criteria), "Invalid criteria")
    need(record["outcome"] in ("recommended", "insufficient"), "Invalid outcome")
    pairs = record["pairs"]
    limit = record["limit"]
    need(type(limit) is int and limit >= 0 and isinstance(pairs, list), "Invalid budget")
    used = 0
    sessions, routes, readings, challenges = [], [], [], []
    for pair in pairs:
        need(isinstance(pair, list) and len(pair) == 2, "Expected a pair")
        need(all(isinstance(p, dict) for p in pair), "Invalid pair")
        for i, p in enumerate(pair):
            strings(p, "session model lens initial evidence challenges objection response revised")
            need(p["challenges"] == pair[1-i]["session"], "Missing cross-examination")
            need(p.get("blind") is True, "Independent first reading required")
            sessions.append(p["session"])
            readings.append(p["initial"])
            challenges.append(p["objection"])
        need(distinct([p["lens"] for p in pair]), "Use complementary perspectives")
        used += 4
    if pairs:
        routes = record["options"]
        need(isinstance(routes, list) and routes and all(isinstance(s, str) and s.strip()
             for s in routes) and distinct(routes), "Invalid alternatives")
        judge = record["judge"]
        strings(judge, "session model initial objection reason evidence")
        need(judge.get("blind") is True, "Independent third reading required")
        sessions.append(judge["session"])
        readings.append(judge["initial"])
        used += 2
        need(distinct(sessions) and all(norm(s) != "unknown" for s in sessions),
             "Shared or unknown session")
        need(distinct(readings) and distinct(challenges), "Duplicate reviews")
        need(set(judge["comparison"]) == set(routes), "Unassessed alternative")
        for option in routes:
            strings(judge["comparison"][option], "reason")
    need(used <= limit, "Reviewer budget exceeded")
    if record["outcome"] == "recommended":
        need(pairs, "Missing reviewers")
        strings(record, "choice falsifier")
        need(record["choice"] in routes, "Choice was not assessed by the judge")
        checks = record["checks"]
        need(isinstance(checks, dict) and set(checks) == set(criteria), "Incomplete checks")
        for c in criteria:
            strings(checks[c], "test expected rationale")
    else:
        strings(record, "missing")
        need(not record.get("choice"), "Unresolved decision")
    return used


def link(case, record, fingerprint, encode, digest):
    need(digest(encode(record)) == fingerprint, "Decision changed")
    validate(record)
    need(record["outcome"] == "recommended", "Decision needs evidence")
    need(record["ticket"] == case["ticket"] and record["choice"] == case["scope"] and
         record["criteria"] == case["invocation"]["criteria"], "Decision mismatch")
    for criterion, spec in record["checks"].items():
        name = spec["test"]
        need(name in case["required"] and name in case["proof"][criterion],
             "Decision check not bound to criterion")


def local_pr(pr, current, git, digest):
    fields = "id base_repo head_repo base_ref head_ref base_sha head_sha"
    strings(pr, fields)
    need(set(pr) == set(fields.split()), "Unexpected PR fields")
    need(not current["local"]["dirty"], "PR requires clean tree. Review local edits separately")
    for side in ("base", "head"):
        ref, sha = pr[side+"_ref"], pr[side+"_sha"]
        need(ref.startswith(("refs/heads/", "refs/remotes/", "refs/pull/"))
             and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha), "Full refs and SHA required")
        git("check-ref-format", ref)
        need(git("rev-parse", "--verify", ref+"^{commit}").decode().strip() == sha,
             "PR_REF_CHANGED " + side)
    base, head = pr["base_sha"], pr["head_sha"]
    need(head == current["commit"], "PR_HEAD_MISMATCH")
    bases = git("merge-base", "--all", base, head).decode().splitlines()
    need(len(bases) == 1, "Expected one merge base")
    args = ("diff", "--no-ext-diff", "--no-textconv", "--no-renames")
    paths = git(*args, "--name-only", "-z", bases[0], head, "--")
    need(paths, "Empty PR diff")
    delta = git(*args, "--binary", "--full-index", bases[0], head, "--")
    return dict(merge_base=bases[0], files=[os.fsdecode(s) for s in paths.split(b"\0") if s],
                diff_sha256=digest(delta))

