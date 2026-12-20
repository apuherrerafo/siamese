# Siamese

Ask your agent to use Siamese to compare ways to solve a problem, challenge an existing plan, or review a change. Start with a decision and a success criterion. To check code, provide the ticket or a case ID, the repository, working folder, scope, full commit and expected local state. For a PR, provide both Git refs and both commit IDs as well.

The scripts require Git and Python 3.11 or later. Run only approved checks on trusted code. Agent calls use your host and budget. See [the skill](skills/siamese/SKILL.md) for coordination and [the workflow](skills/siamese/WORKFLOW.md) for the evidence contract.

Once the local marketplace is registered in Claude Code, use `/plugin install siamese@siamese-local`.
