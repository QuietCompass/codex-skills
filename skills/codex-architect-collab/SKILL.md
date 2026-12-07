---
name: codex-architect-collab
description: >-
  Coordinate an Architect-Implementer workflow between Antigravity (overall architecture,
  data contracts, boundaries, acceptance criteria, and review) and local Codex CLI /
  Codex Desktop (detailed coding design, implementation, and self-testing). Use when the
  user wants to split design vs. coding with Codex, delegate tasks via `codex queue` or
  `codex exec`, or set up reusable file-contract handoffs (`tasks/Txx-*.md`) in any project.
---

# Antigravity ↔ Codex Architect-Implementer Workflow

Use this skill to run a disciplined, traceable, cross-project collaboration where **Antigravity acts as Architect & Reviewer** and **Codex acts as Implementer & Executor**, communicating through structured task contracts in the project's `tasks/` directory.

## Role Division

- **Antigravity (Architect & Reviewer)**
  - Designs overall system flow, module boundaries, data schemas/contracts, expected outcomes, and hard guardrails (read-only directories, API/cost limits, dependency constraints).
  - Breaks work into single-milestone, self-contained task specs (`tasks/Txx-<slug>.md`) with deterministic Definitions of Done (DoD).
  - Audits Codex's deliverables independently (re-running tests and checking output artifacts) before approving the next milestone.
- **Codex (Implementer & Executor)**
  - Owns concrete code design, file edits, unit/smoke tests, and execution inside the task boundaries.
  - Writes a concise delivery & verification report to `tasks/Txx-report.md`.

## Standard 4-Step Loop

### Step 1: Initialize Project Handoff Folder
Create a `tasks/` folder in the target project root using the bundled templates:
- [PROTOCOL_TEMPLATE.md](./resources/PROTOCOL_TEMPLATE.md) -> copy & adapt to `tasks/PROTOCOL.md` (record project guardrails and the user's preferred Codex thread UUID, if any).
- [TASK_SPEC_TEMPLATE.md](./resources/TASK_SPEC_TEMPLATE.md) -> draft `tasks/T01-<slug>.md`, `T02`, etc.

Keep each task focused on **one cohesive milestone** with:
1. Context & concrete problem statement
2. Explicit data contracts (JSON/CLI/file paths)
3. Hard boundaries (read-only assets, offline/zero-cost test requirements, dependency rules)
4. Objective, verifiable DoD checks

### Step 2: Check Codex CLI Readiness
Before dispatching programmatically, verify local CLI availability and auth:

```bash
which codex && codex login status
```

### Step 3: Dispatch Task to Codex
Choose the dispatch mode matching the user's preference:

- **Mode A1 — Queue to Active Codex Desktop Thread + Auto-Wakeup Watcher** (user provides `codex://threads/<UUID>` currently open in Desktop):
  - *Note*: `codex exec resume <UUID>` fails with `thread-store conflict: thread <UUID> already has an active writer` while Desktop holds the write lock. Use `codex queue` paired with the bundled zero-polling Linux kernel `inotify` watcher ([wait_for_report.py](./scripts/wait_for_report.py)) so Antigravity is **automatically woken up the instant Codex finishes writing `tasks/Txx-report.md`** without asking the user to manually copy/paste or remind:
  1. Arm the background watcher FIRST (using `run_command` with `WaitMsBeforeAsync: 500` and `NotificationTimeoutSeconds: 600` so it backgrounds immediately and notifies on exit):
     ```bash
     python3 ~/.agents/skills/codex-architect-collab/scripts/wait_for_report.py \
       <PROJECT_DIR>/tasks/Txx-report.md --timeout 1800
     ```
     *(If `tasks/Txx-report.md` already exists from a prior pass, the script automatically requires a strictly newer `mtime_ns`.)*
  2. Queue the task into the Desktop thread:
     ```bash
     codex queue -C <PROJECT_DIR> \
       --thread <UUID> \
       --resume \
       --message "请接手执行任务 Txx。请先阅读 tasks/PROTOCOL.md 和 tasks/Txx-<slug>.md，严格按数据契约、边界约束与验收标准（DoD）完成编码实现与自测，完成后将修改清单、设计说明和实测结果写入 tasks/Txx-report.md（最后一步落盘），等待 Antigravity 自动验收。"
     ```
  3. Tell the user the queued message ID and end your turn (do NOT poll). As soon as Codex writes and closes `tasks/Txx-report.md`, `wait_for_report.py` exits `0`, the host reactively wakes Antigravity, and Antigravity immediately runs Step 4 (Independent Acceptance & Audit).
  - *Caveat*: When Desktop holds the active writer lock, `codex queue` exits `0` with a resume warning; Desktop normally auto-drains the thread queue, or the user can glance at Desktop if it pauses.

- **Mode A2 — Fork from Desktop Thread (Native Synchronous Auto-Wakeup)**:
  - Inherits full conversation history from `<UUID>` without competing for Desktop's write lock. Run in background via `run_command` (`WaitMsBeforeAsync: 500`, `NotificationTimeoutSeconds: 600`); when the `codex exec fork` process exits, Antigravity is woken up automatically without needing a file watcher, and can iterate via `codex exec resume <FORK_ID>`:
  ```bash
  codex exec fork --skip-git-repo-check \
    -o tasks/Txx-report.md \
    <UUID> \
    "请先阅读 tasks/PROTOCOL.md 和 tasks/Txx-<slug>.md，完成实现与自测并写入 tasks/Txx-report.md。"
  ```

- **Mode A3 — Fresh Worker Thread** (no existing Desktop thread):
  ```bash
  codex exec --skip-git-repo-check \
    -o tasks/Txx-report.md \
    "请先阅读 tasks/PROTOCOL.md 和 tasks/Txx-<slug>.md，完成实现与自测并写入 tasks/Txx-report.md。"
  ```

- **Mode B — Manual UI Handoff**:
  - Leave `tasks/Txx-<slug>.md` ready on disk and give the user a one-line prompt to paste into Codex Desktop.

### Step 4: Independent Acceptance & Audit
Once Codex finishes (and `tasks/Txx-report.md` exists):
1. Read `tasks/Txx-report.md` and inspect modified/created files (`git status` / `git diff` or targeted reads).
2. **Verify boundaries**: Confirm no read-only assets were touched, no banned dependencies were introduced, and no domain hardcoding leaked into generic modules.
3. **Re-run verification independently**: Execute syntax checks (`py_compile` / typecheck / build) and the task's automated tests yourself rather than trusting report text alone.
4. **Gate decision**:
   - **Fail / Partial**: Summarize exact failed assertions or contract mismatches and re-dispatch a focused fix turn (do not rewrite everything yourself unless asked).
   - **Pass**: Report concise verified results to the user and prepare/dispatch `T(xx+1)`.

## Anti-Patterns to Avoid
- **Never set up unbounded two-way auto-pinging** (`Codex -> agy -> Codex -> ...`): always keep one clear orchestrator (Antigravity) or user-gated milestones.
- **Never mix multiple unrelated milestones into one task spec**: keep each `Txx` independently testable.
- **Never skip offline verification guardrails**: require zero-cost/mocked deterministic tests before approving live paid API runs.
