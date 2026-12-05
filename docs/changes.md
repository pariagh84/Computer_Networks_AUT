# Review changes and Git delivery

## Baseline and actual corrections

The supplied ZIP already implemented most of Part 1. This review imported that
source in logical commits rather than inventing a historical development story.
All commits have their real creation times. No history was rewritten.

1. Reject nonfinite or nonpositive socket timeouts and invalid port types before
   opening the server. NaN previously passed the positive-value check.
2. Preserve a recognizable command in unexpected internal-error replies instead
   of always returning ERROR. The affected connection closes; others continue.
3. Validate client reply schemas before state changes or CLI display. Malformed
   LIST/FETCH data, nonboolean read, invalid codes and mismatched message IDs
   raise ProtocolError and close the connection. Extra fields remain accepted.
4. Fix CSV evidence generation: a failed unittest subTest now appears in the
   parent test's result row. Add a regression test for the runner itself.
5. Add repeatable Docker and reference-client smoke checks. Correct their startup
   race by waiting for a fresh QUIT probe after restart; preserve the first failure.
6. Re-run all supplied tests and new regressions on host and Linux/Python 3.11.
7. Refresh requirements, integration documentation, Persian defense notes and
   README. Replace stale statements that Docker/reference tests were unavailable.

## Branches and dependency order

| Branch | Scope | Base |
|---|---|---|
| paria/core-server | framing, accounts, database, handlers, concurrent server fixes | main |
| paria/cli-client | CLI/API and strict response validation | paria/core-server |
| paria/tests | baseline coverage, new regressions, reliable CSV recording | paria/cli-client |
| paria/docker-docs | Dockerfile, executable demos, documentation | paria/tests |
| paria/part1 | complete reviewed delivery and measured evidence | paria/docker-docs |

These are stacked branches: later ones include earlier dependencies. Integrate
in that order or review the complete `paria/part1` diff against main. No force
push, main update or merge of unrelated team code is needed. Commit messages use
`feat`, `fix`, `test`, `build`, `docs` and `style` with a scope and concrete action.
Use `git log --oneline main..paria/part1` for the actual history. Future teammate
commits must represent their own work; this review cannot satisfy their required
participation or retroactively spread commits across earlier days.

## Remaining boundaries

DNS, HELLO/RELAY implementation, inter-domain relay, Compose, attachments,
SHA-256 file verification, packet loss and PCAP analysis remain with teammates.
Direct client-to-reference tests are not server-to-server interoperability.
Draft retries remain memory-only; LIST has no pagination in the course protocol;
plain TCP does not encrypt credentials. Full wire-size preflight and explicit
451 responses prevent unsupported work from being reported as success.


## Follow-up review (2026-12-06)

Started from origin/main at 3edf0b6 after the user's PR merges and README title
edit. The title change is preserved. `paria/part1-review` holds actual fixes for
cross-account/endpoint retry, mutation of pending drafts, invalid client timeouts,
attachment FETCH without transport, extra JSON after file-transfer failure, and
missing UUID on internal SEND failure. Added oversized-LIST and conflicting-UUID
race coverage. Nine new tests complement the earlier 95. Six regression methods
were run against the pre-fix code and failed as expected; subtests account for
multiple failures. No main history or teammate implementation is rewritten.
