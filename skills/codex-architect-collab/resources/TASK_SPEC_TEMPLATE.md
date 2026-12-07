# Txx：<Short Imperative Task Title>

## 1. Context & Problem Statement
- Summarize the current state and concrete bottleneck(s) with measured facts where available.

## 2. Goals & Data Contracts
### Goal A: <Name>
- Explicit input/output file paths, CLI flags, and JSON/interface schemas.
- Edge cases that must be handled cleanly.

### Goal B: <Name>
- Explicit behavior expectations and backward compatibility rules.

## 3. Boundaries & Constraints
- **Read-only / Do not touch**: list protected directories or public interfaces.
- **Cost / Network guardrails**: e.g., no live paid API calls during offline verification.
- **Runtime / Dependencies**: allowed libraries and tools only.

## 4. Definition of Done (DoD)
1. **Static / Syntax check**: exact command (e.g., `python3 -m py_compile ...` or build check).
2. **Deterministic automated test(s)**: exact test file/command and concrete assertions that must pass.
3. **Artifact / Output check**: exact generated files and structural/visual invariants to verify.
4. **Delivery report**: write changed files, design notes, executed commands, and outputs to `tasks/Txx-report.md`.
