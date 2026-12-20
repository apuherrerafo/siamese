# Siamese

**How much code are you about to write for an assumption nobody has checked?**

Your coding agent can give you a perfectly reasonable plan in seconds. If its first guess is wrong, you might spend the afternoon building a fix that passes its tests and leaves your users with the same problem.

Give **Siamese**, a plugin for Claude Code and Codex, the problem before you commit to a solution. The two ghosts are a pair of AI reviewers. They get the same brief, explore possible answers independently, then read each other’s proposals. Each has to answer the other’s strongest objection and say what they would change. A third reviewer weighs the evidence. Sometimes the most useful result is a single measurement that settles the argument.

**Meet the pair.** Imagine your app takes four seconds to show search results. You ask Siamese what to change.

![Two Siamese ghosts debate a cache. One asks who helps the first searcher. The other asks who measured the database. Their judge calls for a request trace and a repeat-search count.](docs/ghost-debate.png)

<details>
<summary>Read the comic as text</summary>

**Ghost A** wants to cache repeated searches. **Ghost B** asks what happens to the first person who searches. A concedes the idea depends on repeat traffic. B wants to tune the database, then realizes neither of them knows where the four seconds went.

**The judge** asks for one slow request timed end to end and a count of repeated searches. Those observations decide what to investigate first. A later PR can carry the original question and the checks agreed for the fix.

</details>

[When to use it](#when-to-use-siamese) · [How it works](#how-it-works) · [Scripts and evidence](#what-the-scripts-do) · [Install](#install) · [Our meta-harness](#inside-our-meta-harness)

![Siamese workflow: a problem is shared, independent reviewers explore alternatives and challenge assumptions, an independent judge weighs the evidence, and scripts bind checks to the code version.](docs/workflow.svg)

## What problems does it address?

- **The first plausible plan becomes the only plan.** Siamese asks reviewers to explore alternatives and identify what would change their recommendation.
- **A hidden assumption reaches implementation.** Reviewers challenge one another with concrete objections and record what was changed or remains uncertain.
- **A green test gets applied to the wrong change.** Scripts bind checks to the agreed repository, commit, local edits and scope. A changed target needs fresh evidence.
- **A decision gets lost before the PR.** The handoff carries the chosen approach, objections, acceptance criteria, checks and missing evidence to the next reviewer.

These steps make assumptions and missing evidence visible. A reviewer can still miss a problem, and a check only establishes what it actually tests.

## When to use Siamese

| Your situation | Ask Siamese | What you receive |
|---|---|---|
| Several architectures could meet the same requirements. | “Compare these options against our users, budget and constraints. What would change your recommendation?” | A recommendation, alternatives and their trade-offs. |
| Your agent has a plan, but you want to challenge it before building. | “Which assumption could make this plan fail? What can we check?” | An independent challenge and the next useful check. |
| A feature touches existing behavior. | “Review this change against the agreed requirements and look for regressions.” | Findings and checks tied to the reviewed version. |
| A PR follows an earlier design decision. | “Does this PR implement the chosen approach and satisfy its criteria?” | A versioned review and any missing evidence. |
| One test or measurement settles the question. | “Run the agreed check.” | The objective result, without adding reviewer calls for that check. |

## How it works

1. **Set the brief.** State the problem, scope, constraints and available evidence. The host identifies who coordinates and sets the budget.
2. **Explore options.** When a decision needs review, independent perspectives develop alternatives against the same criteria. The host assigns suitable expertise and available models.
3. **Challenge and decide.** Reviewers respond to the strongest objections. A separate reviewer assesses the options and evidence, then recommends a path or reports insufficient evidence. Additional pairs and rounds depend on the problem and budget.
4. **Carry the decision into code.** Record why the approach was chosen and how to check it. When code exists, review the exact version and return the result to the person or coordinating system.

Siamese is a skill and verification scripts used by your existing client or coordinator. The host launches reviewers and controls models and permissions. The scripts check records and execute authorized checks. They do not independently launch a team or prove the reviewers’ reasoning.

## What uses tokens?

Start with the cheapest action that can answer the question. A local script can tell whether the checkout changed since review. An agreed regression test can check the behavior affected by a change. Running these checks directly takes **zero model calls**. If a required observation is missing, collect it before asking another model to interpret it.

For a **design decision**, one pair and an independent judge use six planned model calls: two initial readings, two replies, the judge’s own reading and the final assessment. A genuinely different risk can justify another pair. Each additional pair adds four calls. The host sets the total budget.

For a **code review**, choose the depth that matches the risk:

| Review mode | Use it when | Reviewers |
|---|---|---|
| Direct | An agreed test can settle the question. | None |
| Focused | You fixed one known failure and want someone to try a counterexample. | One |
| Pair | A change touches several concerns or the reviewers may disagree about a trade-off. | Two perspectives and a judge |
| Deep | An expensive decision is still disputed and new evidence could change it. | Up to two rounds, with a budget |

Siamese can skip a model call when a script settles the question. We have not measured a reduction in total tokens or cost across projects.

## What the scripts do

Before accepting code-review evidence, the scripts check the case, repository, folder, scope, commit and expected local changes. A matching commit alone cannot identify uncommitted work. For a PR, the host supplies the current PR information and local refs. A different target requires a new review.

The scripts link each acceptance criterion to a check, record results and missing evidence, and hand the result back to the caller. They can verify which version a test ran against. A reviewer still needs to decide whether that test proves the intended behavior. Run trusted test commands in an appropriate environment. [Decision and PR workflow](plugins/siamese/skills/siamese/WORKFLOW.md)

## What the comparison found

For a real comparison, we reviewed the program that installs the Siamese plugin into Claude Code or Codex. We tested version 1.0.1 with temporary directories and simulated client responses. If copying stopped halfway, running the installer again hit the folder it had already created. In a second case, the client registered the plugin but failed to turn it on. Siamese and Superpowers found both problems. Both recommended finishing the copy before exposing it and identifying which setup step still needed attention.

| Tool | What it answered in this case |
|---|---|
| [Superpowers Brainstorming](https://github.com/obra/superpowers/blob/main/skills/brainstorming/SKILL.md) | Reached the design in one agent session with coordinator input. A good fit when you want to work through a design with one agent. |
| Siamese | Used three sessions and six readings. The exchange recorded a condition for automatic recovery: first establish that the existing registration points to the expected source. The next agent received the decision and checks tied to the reviewed version. |
| [Trustbut](https://github.com/isAlmogK/trustbut) | Found five tests that detected other changes. Those tests left installer recovery untested. Useful when you need to know whether a particular test detects a change. |
| [Cortex](https://github.com/EcuaByte-lat/Cortex) | Carried the operator’s reproduced finding into a resumed session. Useful when your main problem is continuity. |

The extra readings produced a more explicit handoff. The comparison found no additional reproduced failure over Superpowers. Token counts and billing were unavailable. [Method and results](docs/installer-comparison.md)

Other tools cover adjacent jobs. [LLM Council](https://github.com/karpathy/llm-council) lets models assess one another’s answers. [Anthropic Code Review](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/code-review) reviews hosted PRs. Siamese is useful when the same decision needs to travel from an open question into checks on a particular change.

## Inside our meta-harness

You can use Siamese directly in a single coding client. A **harness** is the software that lets an agent use tools, run commands and keep track of the task. On our team, **meta-harness** means the layer that coordinates work across those environments. This use of the term also appears in other multi-agent projects. [Agent harnesses](https://cloud.google.com/discover/agent-harness) · [Example of cross-harness coordination](https://github.com/ychamel/MetaHarness/blob/main/GUIDE.md)

We use **Grokbots as part of that coordination layer**. Our host chooses the clients, models, permissions and budget, then launches separate Claude Code and Codex command-line sessions. Siamese supplies the review procedure and the evidence record. The host receives the result and decides whether to revise, collect evidence or finish.

The example below adds two constraints to the slow-search case. Prices change during the day, and different users may see different products. A faster answer that quotes an old price or shows the wrong catalog would fail. The host starts with a trace. If it settles the question, the run ends there. If both query tuning and caching remain viable, three pairs can examine speed, freshness and visibility in parallel. A fresh judge reads the brief independently before seeing their conclusions.

![Our meta-harness with Grokbots assigns three Claude Code and Codex pairs to latency, freshness and user-specific results. Each pair exchanges objections. If the trace leaves a trade-off open, the judge compares a public-only cache with query tuning. Local scripts bind later PR checks to a checkout. The host chooses the next step.](docs/grokbot.png)

[Open the full-size diagram](docs/grokbot.png) · [Diagram marks](docs/diagram-marks.md)

For this illustrated decision, three pairs and one judge budget **14 model calls**. An actual team with a trace already available could start there and skip the debate. If evidence is missing, the handoff names the observation to collect. The host authorizes any further round.

| Where you run Siamese | Who owns the next step? |
|---|---|
| Directly in your coding client | You set the limits. Your assistant returns the recommendation and evidence to you. |
| Inside a task harness | Your workflow supplies the case, runs authorized checks and applies its retry policy. |
| Inside a meta-harness | Your coordinator selects sessions and consumes their results. The included example shows how to validate a returned result against the assigned case. |

If ownership is unclear, Siamese asks who is coordinating before it proceeds. [Context routing example](examples/context_demo.py) · [Reference handoff consumer](examples/meta_harness.py)

## Install

Run this once in your terminal to install Siamese from the official GitHub release:

```sh
npx --yes https://github.com/apuherrerafo/siamese/releases/download/v1.0.2/siamese-1.0.2.tgz
```

The installer selects Codex if available, or Claude Code if that is your only client. In Codex, look for **Siamese is enabled in Codex**. When both clients are present, you can target Claude explicitly by appending `install claude` to the command. Requires Node 18+, npm, Python 3.11+, Git and a client with native plugin support.

Open a fresh session with a model available to your account and ask: “Use Siamese. Search takes four seconds in my app. Would caching help the first search too? I have no timing data yet. What should I measure first?”

[ZIP installation without npm, native commands and recovery](docs/install.md)

## Development

Run `python3 -B -m unittest tests.test_flow tests.acceptance tests.test_pipeline` from the distribution root. [Decision and PR workflow](plugins/siamese/skills/siamese/WORKFLOW.md) · [Record schema](contract.schema.yaml)

[MIT](LICENSE) · apuherrerafo
