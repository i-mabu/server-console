# Contributing

[日本語](CONTRIBUTING.md) | [English](CONTRIBUTING.en.md)

Thanks for contributing to ServerPortal / ServerGuard.

## Development

- Dependencies are Python 3.11+ standard library only. No pip installs needed.
- Tests: `python -m unittest discover -s tests -v`
- Comment headings use the one-line emoji format (for example
  `# 📌 ○○`), and comment bodies are basically written in Japanese.
- English Conventional Commits are recommended for commit messages.

## Rules

- If you change behavior, commands, config keys, or environment variable
  names, state the reason and migration path in the PR.
- Keep dangerous features disabled by default with explicit opt-in
  (safe defaults).
- Never include real hostnames, real IPs, tailnet names, passwords,
  tokens, or webhook URLs. Use placeholders such as `host-a` /
  `example.com` for examples.
- Report vulnerabilities via the route in [SECURITY.en.md](SECURITY.en.md),
  not a public issue.

## Versioning

- Semantic Versioning. Tags are GPG-signed and named `vX.Y.Z` only.
- Record changes under `## [Unreleased]` in `CHANGELOG.md`; on release,
  rename that section to `## [X.Y.Z] - YYYY-MM-DD`.
- Keep every version mention (package definition, README, in-app display,
  tests) in sync with the tag. Never tag a version whose mentions are stale.
- Releases are created from the tag by `.github/workflows/release.yml`,
  which verifies that the tag matches the version definition and that the
  CHANGELOG section exists. Release notes come from that section and state
  whether the version is deployed / verified on real devices.

## Issues and pull requests

- Create one issue per small topic. Split large work into small topics,
  open an issue for each, and link the child issues from the parent issue,
  which keeps only the overall picture.
- As work progresses, add memo comments to the issue at each milestone:
  progress, decisions and their reasons, verification results, and
  remaining work. Before closing an issue, comment the outcome (commits,
  tests/CI, anything unverified) so the issue alone tells the story.
- Use the issue templates (bug report / feature request / task).
  Labels: type `bug` / `enhancement` / `task` / `documentation`,
  priority `priority: high` / `priority: low`,
  state `blocked` / `needs decision`.
- Keep pull requests small and scoped to one issue; link it with
  `Closes #<number>`. Write verification results in the pull request
  and merge only with CI green.
- Commit messages are in English
  [Conventional Commits](https://www.conventionalcommits.org/) format
  and commits are GPG-signed.
- Never write secrets or personal information in issues or pull
  requests; mask them first.

## Dependency updates

- The application runs on the Python standard library only; there are no
  third-party dependencies. CI guards this with
  `scripts/check_dependencies.py` (adding a dependency declaration file or
  a non-stdlib import fails), instead of running `pip-audit` over nothing.
- The only external dependencies are GitHub Actions. Updates arrive as
  Dependabot PRs (weekly; minor/patch grouped, major separate). Merge only
  when CI is green, and review major updates before merging.
- If you add a third-party dependency, add pinned direct dependencies, a
  `requirements.lock.txt` pinning transitive ones, lockfile-exact install,
  and a CI dependency audit (`pip-audit`) in the same change, and replace
  the check above with a declaration/lock consistency check. Audit
  exclusions are allowed one at a time, only when no fixed version exists,
  with the reason and confirmation date recorded.
- To roll back, revert the update commit. If a declaration and lockfile
  exist, revert them together, never only one.
