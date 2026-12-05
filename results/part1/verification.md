# Part 1 verification

Current review: 2026-12-06 (Asia/Tehran). See logs for actual host/container
clock values. No coverage percentage or unperformed experiment is claimed.

| Check | Actual result | Evidence |
|---|---|---|
| Host suite, Python 3.13.5 / macOS | 104 tests, all PASS, 36.324 seconds | tests.txt, results.csv, server.log |
| Container suite, Python 3.11 / Linux arm64 | 104 tests, all PASS, 29.894 seconds | linux/tests.txt, linux/results.csv, linux/server.log |
| Process server + CLI/API demonstration | Passed all scripted assertions; graceful exit | demo.txt, demo_server.log, cli_smoke.txt |
| Docker build | Passed | docker-build.txt |
| iproute2/ip/tc availability | Verified inside server container | docker-tools.txt |
| Independent A/B local mail and A restart | Passed; accounts/read/delete/history persist | container_smoke.txt, docker-a.log, docker-b.log |
| Client against supplied reference | Passed local text-mail lifecycle on c.test | container_smoke.txt, reference.log |
| Compile/import checks | Passed | import_check.txt |
| Inter-domain DNS/HELLO/RELAY | Out of scope, not tested | integration_contract.md |
| Attachments, packet loss, pcap | Out of scope, not tested | integration_contract.md |

The first container smoke run completed all three mail lifecycles, then failed
because Docker restart returned before the application was ready. The original
failure is retained in `container_smoke_initial_failure.txt`. The script now
waits for a successful QUIT on a fresh probe connection before testing restart
persistence. The corrected run passed. No automatic SEND retry was added.

The host baseline before these fixes also passed its original 90 tests (31.109s).
Passing the baseline did not cover malformed server replies or failed-subtest CSV
recording; the new regressions cover those cases. Peer-session behavior remains
an injected-state test because actual HELLO belongs to Part 2.

All recorded accounts/messages/password strings are synthetic test fixtures.
Application server logs omit credentials and private mail content; demonstration
outputs deliberately display the synthetic mailbox content used by assertions.


## Follow-up verification

Nine regression/boundary tests were added in the second review. Six newly added
regression methods were first executed against the pre-fix origin/main source;
they failed as expected (13 assertion failures including subtests, one error).
The unedited failure output is `review_before_fixes.txt`. All 104 current tests
pass on the host and in the rebuilt Linux/Python 3.11 image. Attachment transport
faults are injected doubles, not an implementation of Part 3 file transfer.

The CSV output uses the Python csv writer's standard CRLF line terminator.
`.gitattributes` permits CR at end-of-line for CSV whitespace checks; measured
values and original CSV evidence bytes are preserved.
