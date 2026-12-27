# WiFiYar repository instructions

## Mandatory documentation maintenance

Documentation is part of every change. Whenever code or behavior changes—or a change affects configuration, environment variables, database schema/migrations, API contracts, authentication/security, operations, CI/workflows, deployment, release status, or user-facing behavior—update all materially affected documentation in the same branch and pull request whenever practical.

Keep the relevant README(s), `STATUS.md`, `CHANGELOG.md`, API/portal/site guides, release index, architecture notes, and operational/security guides accurate. Update only documents relevant to the change; avoid unrelated edits. Use a separate documentation PR only when a follow-up is more appropriate, and link it to the implementation PR.

Record status and evidence precisely: distinguish proposed, implemented, tested, merged, released, and deployed. Verify commit SHAs and workflow results before documenting them. Never claim tests, hardware acceptance, migrations, releases, or deployments passed without evidence. Preserve unresolved risks and limitations.

Before completing work, review the final diff for documentation completeness and consistency with the code. A merge to `main` does not itself create a release or deployment.
