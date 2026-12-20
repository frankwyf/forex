# Releasing

Releases are source distributions of the Django application, not PyPI packages or hosted deployments.

1. Update forex.__version__, CHANGELOG.md and docs/releases/vX.Y.Z.md together. Review any dependency snapshot changes.
2. Run python -m pip check and python scripts/verify.py. Review the diff for runtime files and secrets.
3. Open a PR and wait for every supported CI matrix job to pass. Merge the reviewed result.
4. Fetch main, confirm a clean tree, and create an annotated vX.Y.Z tag on the verified main commit. Use the maintainer's GitHub noreply email.
5. Push that tag. The Release workflow reruns the same complete CI matrix on the tag.
6. Only after all jobs pass, the workflow validates tag/version/HEAD agreement, builds ZIP and tar.gz archives from tracked Git files, calculates SHA256SUMS.txt, and publishes a GitHub release using the checked-in notes.
7. Inspect the workflow and published assets. Do not move an already published tag to fix a problem; publish a new patch version.

A local preview can be built with python scripts/build_release.py --output dist from a clean committed checkout. With --tag vX.Y.Z, the builder also enforces tag/version and commit equality.

Run `python scripts/rehearse_release.py` from a clean commit for a disposable local tag,
archive, checksum, extracted-source test and tamper-rejection rehearsal. It creates no
tags in the project repository and performs no network requests. GitHub signing and
publication require a separate authorized rehearsal.

The builder rejects tracked .env, SQLite databases, log files and .venv contents. Untracked files are excluded by git archive. File-name checks are defense in depth and are not a full secret scanner.

Third-party actions are pinned to official upstream revisions. The build job receives OIDC and attestation permissions to sign its output. Only the final release job receives contents:write. The release workflow does not deploy an application or modify an operator's database.

The build emits a platform-scoped CycloneDX inventory, an exact asset manifest and signed provenance. The publishing job checks the manifest and verifies each asset against the repository, release workflow, source commit and tag. GitHub verification remains subject to the repository's supported attestation features. Downloaders can use `gh attestation verify FILE --repo OWNER/REPO --signer-workflow OWNER/REPO/.github/workflows/release.yml` and compare SHA256SUMS.txt. Provenance identifies the workflow and commit, and does not establish bit-for-bit reproducibility.

## Governance checklist

Before enabling rules, confirm a maintainer can still merge a reviewed PR and that required checks have stable names. Configure the main branch to require pull requests and successful CI and security checks, block force pushes and deletion, and restrict update and deletion of v* tags. Allow creation for authorized release publishers. Enable private vulnerability reporting where available and confirm the SECURITY.md contact route. Rules and private reporting are GitHub settings and require maintainer access. Test changes in a separate ruleset or repository before enforcing them. Do not publish a test release to the production repository.
