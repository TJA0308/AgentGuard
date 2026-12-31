# Changelog

## 0.1.0 (unreleased)

### Added
- stdio MCP proxy with YAML rules (allow, deny, ask), default deny and a JSONL audit log.
- Local approval page for `ask` calls.
- Labelled set of 103 tool calls, an evaluation command and blind second labelling.
- Policy for the official MCP filesystem server, a Docker image and demos.
- `scripts/mutate.py`, which checks the tests by planting bugs.
- Redaction of recognisable secrets in the audit log.

### Fixed
- Path spellings (`a/../`, backslashes, trailing dots, letter case) no longer dodge deny rules.
- Requests other than tool calls and protocol messages are refused.
- Allow rules no longer accept arguments they do not name.
- Deny rules are checked before any other rule.
- SSH private keys outside `.ssh/` are denied.
- More secret files are denied, and `git diff` now needs approval.
- Requests that cannot be handled (nested too deeply, unwritable audit log) are blocked and answered with an error.
- The approval page can no longer be framed by another website.
- `.env` look-alikes such as `.envrc` and `.env-local` are denied.
