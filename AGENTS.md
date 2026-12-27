# Repository-wide working rules

## Documentation is part of every change

Treat project documentation as a required part of implementation, not as optional cleanup.

Whenever a change affects application behavior, code, configuration, environment variables, database schema or migrations, APIs, authentication, security, operations, workflows/CI, deployment, release status, or user-facing behavior:

1. Update every document that is materially affected by the change.
2. Keep the relevant README(s), `STATUS.md`, `CHANGELOG.md`, API/portal/site guides, release indexes, architecture notes, operations guides, and security notes consistent with the actual code. Update only the documents relevant to the change; do not make unrelated edits.
3. For an implementation change, include the documentation updates in the same feature branch and pull request whenever practical. If documentation is a separate follow-up, open a dedicated documentation PR and link it to the implementation PR.
4. Update `STATUS.md` and `CHANGELOG.md` when a change materially affects project status, a feature, a security boundary, test evidence, or release readiness.
5. Record exact commit/PR/workflow identifiers only after verifying them. Clearly distinguish proposed, implemented, tested, merged, released, and deployed states.
6. Never claim a test, CI workflow, hardware test, migration, release, or deployment passed unless its result has been checked. Preserve known limitations and unresolved risks in the relevant documentation.
7. Before finishing, review the diff to confirm the documentation matches the final code and no relevant document was left stale.

Documentation updates must not silently change application version numbers, create release claims, or imply production readiness. A merge to `main` is not a release or deployment.
