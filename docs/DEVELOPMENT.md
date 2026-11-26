# Development Guide — Local OCR Service

## 1. Development approach

This project will be implemented with GitHub Copilot (Student plan) as a coding assistant.

The human maintainer remains responsible for:
- Reviewing architecture and generated changes.
- Running commands locally.
- Managing the Python environment.
- Approving dependencies and model downloads.
- Reviewing privacy and security behavior.
- Running tests and accepting each phase.

Copilot must not be treated as an autonomous project owner. It must work in small, reviewable tasks.

The detailed product requirements are in `MICROSERVICE_OCR.md`. Architecture is in `ARCHITECTURE.md`; security requirements are in `SECURITY.md`.

## 2. Environment ownership

The user will manually create and activate the Python virtual environment.

AI coding agents must:
- Not create or activate the environment unless explicitly requested.
- Not assume a specific virtual environment path.
- Not run global package installation.
- Not upgrade Python or system tools without approval.
- Provide Windows Command Prompt commands when installation steps are needed.
- State whether a command must be run inside the activated environment.
- Avoid changing the user's machine-level PATH or environment variables without approval.

The project should declare dependencies in `pyproject.toml` and maintain a reproducible lockfile. Document installation commands, but let the user execute them.

## 3. Windows setup expectations

The user will create the repository and Python environment manually.

The project documentation should eventually provide a clear Windows CMD sequence similar to:

```cmd
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

These commands are illustrative. Update them to match the actual dependency manager and optional extras chosen by the implementation. Do not execute them automatically.

Tesseract is an optional external system dependency. Document its installation and executable discovery separately. Do not make the primary OCR engine depend on Tesseract being installed.

## 4. Coding standards

- Python 3.12-compatible code.
- Type hints on public functions and interfaces.
- Pydantic models for API boundaries.
- Clear separation of API, services, domain, engines and persistence.
- Small, focused functions.
- Explicit exception handling.
- No swallowed exceptions.
- No hardcoded machine-specific paths.
- No hidden network calls.
- No unnecessary abstractions.
- No unused dependencies.
- No model-specific logic in API routes.
- Keep comments focused on non-obvious decisions.

Use formatting and linting tools selected by the project (for example Ruff). Add static type checking if it provides practical value.

## 5. Copilot operating instructions

At the beginning of a task, Copilot must read:
1. `MICROSERVICE_OCR.md`
2. `ARCHITECTURE.md`
3. `DEVELOPMENT.md`
4. `SECURITY.md`
5. Relevant existing implementation and tests

Copilot must:
- Work only on the currently approved phase.
- Inspect before editing.
- Explain the intended file changes before broad changes.
- Prefer small batches of related files.
- Avoid rewriting working code without a reason.
- Ask before introducing a new major dependency or architectural change.
- Verify official model documentation, artifact compatibility and licenses.
- Never invent model names, release versions, benchmark numbers or capabilities.
- Never download models or large artifacts without explicit approval.
- Never make cloud calls or add telemetry.
- Never add a cloud fallback.
- Never put model weights, user documents, database files or secrets in Git.
- Run relevant tests after changes.
- Report exact commands run and their results.
- Identify tests not run and why.
- Update documentation and changelog when appropriate.
- Stop and request approval at the end of each phase.

## 6. Ten-phase delivery plan

Complete one phase at a time. The user must explicitly approve the next phase.

### Phase 1 — Foundation
Repository inspection, package metadata, application skeleton, settings, logging, health endpoint, SQLite connection foundation, privacy-safe defaults and initial tests.

**Exit:** Service starts and health endpoint works; no OCR model is required yet.

### Phase 2 — Engine integration
Engine interface/registry, RapidOCR adapter, verified PP-OCR artifact selection, optional Tesseract adapter, capability reporting and engine tests.

**Exit:** Enabled engines initialize independently and return the common internal result type.

### Phase 3 — PDF and image pipeline
Safe input handling, PDF inspection, native text extraction, page rendering, image loading, optional preprocessing and page-level processing.

**Exit:** Digital and scanned documents take appropriate processing paths.

### Phase 4 — REST API and result contract
OCR endpoint, schemas, canonical JSON, TXT/Markdown exports, error mapping, OpenAPI descriptions and API tests.

**Exit:** A separate client can submit a document and receive a stable result.

### Phase 5 — Jobs and persistence
Asynchronous jobs, bounded workers, job states, status/result endpoints, deletion, cleanup and restart reconciliation.

**Exit:** Large jobs can be processed without blocking API request handling.

### Phase 6 — Benchmark and optimization
Authorized benchmark corpus, ground truth, CER/WER measurement, engine comparison, inference backend comparison, memory profiling and tuning.

**Exit:** Primary configuration is selected based on measured results on target hardware.

### Phase 7 — Advanced routing
Selective fallback, capability-aware routing, optional advanced engine evaluation, table/layout experiments and future model feasibility notes.

**Exit:** Routing is configurable and API output remains stable.

### Phase 8 — Security and privacy hardening
Upload validation, limits, path safety, retention, log redaction, network verification, dependency/model license review and security tests.

**Exit:** Security checklist passes with evidence.

### Phase 9 — Deployment and integration
Docker CPU deployment, native Windows instructions, persistent volumes, backup/restore, consumer integration examples and integration testing with pdf-craft where available.

**Exit:** Service can be deployed independently and consumed by another application.

### Phase 10 — V1 release
Full regression, end-to-end, privacy, security and performance tests; documentation review; known limitations; release checklist and version tag preparation.

**Exit:** All V1 acceptance criteria in `MICROSERVICE_OCR.md` are met.

## 7. Task execution loop

For each task:

1. Restate the task and its scope.
2. Inspect relevant files.
3. Identify assumptions and risks.
4. Propose a small implementation plan.
5. Wait for user approval when the task changes architecture, dependencies, privacy boundaries or phase scope.
6. Implement the approved changes.
7. Run focused tests.
8. Review the diff for unrelated changes, secrets, data files and accidental network calls.
9. Summarize changed files, tests and remaining work.
10. Stop at the phase boundary and request approval.

Do not combine multiple phases to save time.

## 8. Git workflow

- `main` is the source-of-truth branch.
- Use focused commits after a task or approved milestone.
- Do not commit broken or untested changes.
- Do not commit `.venv`, model files, documents, SQLite runtime databases, logs or generated outputs.
- Review `git status` and `git diff` before committing.
- Use descriptive commit messages.
- Do not push or create releases without the user's approval.

Suggested commit style:
- `chore: initialize service foundation`
- `feat: add rapidocr engine adapter`
- `feat: add scanned pdf processing`
- `test: add document pipeline integration tests`
- `docs: document local deployment`

## 9. Testing expectations

Run focused tests during implementation. Add unit tests for domain logic and adapters, integration tests for API-to-service flows, and security tests for uploads, paths and cleanup.

Before a phase is accepted:
- Run relevant tests.
- Report pass/fail counts.
- Report skipped tests.
- Explain any untested behavior.
- Do not claim success from code inspection alone.

The full suite runs at Phase 10, but testing must not be postponed until then.

## 10. Definition of done

A task is done only when:
- The implementation is complete.
- Validation and error handling exist.
- Relevant tests pass.
- Documentation is updated.
- Privacy implications are reviewed.
- No unrelated changes are included.
- The diff is reviewed.
- Remaining limitations are stated honestly.

A phase is done only when its exit criteria are met and the user approves moving forward.
