# Antigravity ↔ Codex Collaboration Protocol

## Role Division
- **Antigravity (Architect & Reviewer)**:
  - Owns system architecture, module boundaries, data contracts, expected behavior, and objective Definitions of Done (DoD).
  - Audits Codex deliverables, re-runs verification commands, and gates progression to the next task.
- **Codex (Implementer & Executor)**:
  - Owns detailed code design, implementation, unit/integration tests, and task execution strictly within `tasks/Txx-*.md`.
  - Records modified files, key design choices, test commands, and observed results in `tasks/Txx-report.md`.

## Hard Guardrails
1. **Single-task closed loop**: Complete and verify `T01` before starting `T02`.
2. **Read-only assets**: Never modify or overwrite protected input/fixture directories specified in task specs.
3. **Cost & external-call safety**: Offline unit/smoke tests must run with zero paid API calls unless a task explicitly specifies scope and budget.
4. **Dependency hygiene**: Respect project runtime constraints; do not silently install global packages or add unapproved dependencies.
5. **Traceability**: All specs (`Txx-*.md`) and delivery reports (`Txx-report.md`) remain plain text in `tasks/`.

## Project Codex Thread Reference
- Preferred Desktop thread UUID: `<FILL_IN_UUID_OR_REMOVE>`
- Dispatch via queue (active Desktop thread):
  `codex queue -C <PROJECT_ROOT> --thread <UUID> --resume --message "<prompt>"`
- Dispatch via fork (synchronous automation without lock conflict):
  `codex exec fork --skip-git-repo-check -o tasks/Txx-report.md <UUID> "<prompt>"`
