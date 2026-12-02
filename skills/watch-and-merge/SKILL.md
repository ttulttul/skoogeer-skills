---
name: watch-and-merge
description: Push finished session changes as one or more pull requests across repositories, iteratively fix failing CI up to three times, wait up to 15 minutes for and address new PR comments, and merge the PRs in dependency order. Use only when explicitly invoked (for example, /watch-and-merge) after implementation changes are complete.
disable-model-invocation: true
---

# Watch and Merge

Take finished changes from the current session, open pull requests across every affected repository, shepherd them through CI and review feedback, and merge them automatically once clean.

## Preconditions and boundaries

- Run this workflow only when explicitly requested after the user's code changes are complete.
- Never push directly to a repository's default branch (`main`, `master`, etc.).
- Do not bypass branch protection rules, force-merge over failing required checks, or merge past an explicit human hold/block comment (for example, "do not merge" or an architectural objection requiring user input).
- Use the host environment's native PR and CI tools (such as PR MCP tools) when available; otherwise use the repository's CLI (such as `gh`).
- When waiting for CI or comments, use the host's event-driven PR watch mechanism when available, or poll at a bounded interval (for example, every 30–60 seconds) tracked against wall-clock time. Avoid tight loops.

## Prepare and open PR(s)

Before entering the loop, prepare every repository modified in this session:

1. Inspect `git status` and the working-tree changes in each affected repository. Stage only intended session changes, then inspect `git diff --cached` before committing to confirm the staged contents contain no unrelated edits, temporary artifacts, or secrets.
2. Ensure each repository is on a dedicated feature branch (create one if currently on the default branch or detached `HEAD`).
3. If there are staged changes, commit them with clear commit messages following repository conventions. Otherwise, proceed to the push step.
4. Push each branch to its remote and open a pull request (or update an existing open PR for that branch) with a clear title and summary.
5. If changes span multiple repositories, cross-link the PRs in their descriptions and determine the dependency order in which they must be merged.
6. Track the following state across the loop:
   - Tracked PRs (repository, PR URL/number, branch, latest pushed head SHA, merge order, and open/merged status).
   - CI recovery attempts used (starts at `0`, maximum `3`; counts both fix pushes and flake re-runs).
   - A running log of all PR comments received and how each was handled.

## Watch-and-merge loop

Follow these steps in order:

### Step 1: Wait for CI to pass

Monitor all CI checks on the latest pushed head SHA(s) across every remaining open PR.

- Wait until all checks for the current head SHA(s) finish; do not act on stale runs from older commits.
- If a repository has no configured CI checks, verify after a brief grace period that no checks were triggered and treat CI as passing.
- When CI passes on all remaining open PRs, go to **Step 3**.
- If CI fails on any open PR, go to **Step 2**.

### Step 2: Fix failing CI (up to three attempts)

Attempt to resolve CI failures up to **3 times**.

- If the tracked CI recovery attempt count has already reached **3** and CI still fails, stop attempting fixes and go to **Step 5**.
- Inspect the failing check logs to identify the root cause.
- If a failure is clearly a transient infrastructure flake with no code defect, re-run the failed job, increment the tracked attempt count once without committing or pushing, and return directly to **Step 1**.
- Otherwise, implement a proper fix (reproducing locally when practical). Do not disable tests, weaken assertions, or silence linters merely to force green checks. Stage only intended changes, verify `git diff --cached`, commit and push the fix, increment the tracked attempt count, and return to **Step 1**.

### Step 3: Wait up to 15 minutes for new comments

Once CI is green on all remaining open PRs, wait up to **15 minutes** (wall-clock time) while checking for new comments across all open PRs.

- Check all feedback sources: inline review threads, open PR tasks (for example, Bitbucket tasks), review summaries, and top-level PR issue comments (from both humans and review bots).
- Ignore your own replies and comments already addressed in an earlier iteration.
- Handle each new comment or task as follows:
  - **Actionable (fixable by a change):** Make the necessary code, test, or documentation changes across the affected repository or repositories. Stage only intended changes, verify `git diff --cached`, and commit and push the changes first. **After the push succeeds**, reply to each addressed comment/thread explaining what changed (include the commit SHA when helpful) and resolve the review thread or task if supported. Record the comment and resolution for **Step 6**, then return to **Step 1** (CI must pass on the new push, a fresh 15-minute comment window begins once green, and any prior approvals cleared by the push must be re-obtained when approval is required).
  - **Non-actionable / informational** (for example, approvals or automated status/preview summaries requiring no change): Note if relevant and continue waiting.
  - **Explicit hold or unresolvable objection** (for example, "do not merge", a request to wait for someone else, or a product/design disagreement that cannot be resolved with a straightforward fix): Stop the loop without merging, report the comment to the user, and ask how to proceed.
- When 15 minutes have elapsed with no new actionable comments, perform one final check across all open PRs to confirm no last-second comments or tasks arrived and CI is still green, then go to **Step 4**.

### Step 4: Merge PRs in sequence

Before merging each remaining open PR, verify it is ready:

- All required CI checks are green on the latest head SHA.
- No unaddressed actionable comments, unresolved blocking review threads, or open PR tasks remain.
- Any applicable approval requirement (from branch protection rules or repository/organization review policy) is satisfied by a current approval on the latest head SHA. Because pushing commits to fix CI or address comments can clear existing approvals (for example, on Bitbucket or strict GitHub rulesets), verify that a fresh approval was granted after the latest push whenever approval is required.
- The PR is not a draft and has no merge conflicts.
  - If a straightforward merge conflict appeared while waiting, update the branch, resolve the conflict cleanly, push, and return to **Step 1**.
  - If an approval is required by branch protection or repository/organization policy and is missing—including when a push cleared prior approvals—do **not** bypass it. Continue watching and waiting for approval (and if new actionable comments arrive while waiting, handle them and return to **Step 1**). If the environment cannot wait further, or if merge is blocked by other branch protection rules or a complex conflict, stop without bypassing protections, explain the exact blocker to the user, and ask for input.

When merging multiple PRs, merge them in an appropriate dependency sequence:

- Merge upstream dependencies first (for example, shared libraries, schemas/contracts, or base infrastructure) and downstream consumers afterward, recording each PR as merged once complete.
- If merging an upstream PR invalidates or re-triggers CI on any remaining open downstream PR, resume **Step 1** for the remaining open PRs so any downstream failure goes through the **Step 2** fix loop and **Step 5** escalation path.
- Respect each repository's preferred or configured merge strategy (squash, merge commit, or rebase).

After all PRs have merged, go to **Step 6**.

### Step 5: Report CI failure and ask for input

CI could not be made to pass within three recovery attempts, so the failing PR(s) are not mergeable. Do not merge any failing PR or any PR that depends on it.

Inform the user clearly:

- State that CI could not be made to pass after three attempts and that the remaining PR(s) were left unmerged.
- List every tracked PR with its repository, link, branch, and status—retaining any upstream PR(s) that were already merged before a downstream PR failed CI.
- Summarize the failing check(s), what was attempted across the three iterations, and the remaining error.
- Ask the user for input on what to do next.

### Step 6: Report successful merge

Inform the user that the PR(s) merged successfully:

- List each merged PR with its repository, link, and merge order (when multiple PRs were merged).
- Provide a concise summary of all comments made during the watch loop and how each one was addressed (or explicitly state that no comments were posted during the 15-minute wait).
