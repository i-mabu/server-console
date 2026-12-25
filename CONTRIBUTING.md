# Contributing

[English](CONTRIBUTING.md) | [日本語](CONTRIBUTING.ja.md)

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
- Report vulnerabilities via the route in [SECURITY.md](SECURITY.md),
  not a public issue.
