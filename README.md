# MiniMail

## Project Overview

MiniMail is a real length-prefixed TCP mail server and terminal client for the
AUT Computer Networks first project. Python standard library only; no SMTP,
HTTP, web framework or ready-made mail/DNS library. Implemented behavior follows
the supplied minimail.pdf sections 5–6. See the page crosswalk and traceability in
[requirements](docs/part1_requirements.md).

## Team Responsibilities

| Member | Scope |
|---|---|
| Paria | TCP protocol, core server, CLI/API, authentication, SQLite, mail, concurrency, Part 1 tests |
| Zeynab | DNS/resolver/MX/A/cache, HELLO/RELAY, inter-domain delivery, Docker Compose |
| Fatemeh | Attachments, file transfer/hash, performance/loss tests, Wireshark |

## Architecture

CLI → Client API → shared framing → per-connection server thread → Dispatcher
and Session → SQLite. Optional typed relay/peer/attachment interfaces are injected
into MailServer. See [Persian architecture/defense notes](docs/architecture_fa.md).

## Project Structure

```text
common/       constants.py exceptions.py protocol.py
mailserver/   config.py auth.py schema.sql storage.py handlers.py
              interfaces.py server.py Dockerfile
client/       client.py responses.py cli.py
tests/        test_protocol.py test_auth.py test_mail.py test_persistence.py
              test_concurrency.py test_error_handling.py test_client.py
              test_config.py test_integration_contract.py test_runner.py support.py run_tests.py
docs/         part1_requirements.md integration_contract.md architecture_fa.md
              demonstration_fa.md demo.py container_smoke.py changes.md source_review.md
results/part1/ real test output, CSV, server logs, demonstration and checks
```

## Requirements

Python 3.11+ (host validation: Python 3.13; container: Python 3.11), Git; Docker only for container runs.
No pip dependencies. The supplied reference image is for later integration and
is not bundled into this source package.

## Installation

Clone the repository and use the integrated main branch, then create a venv:

```bash
git clone https://github.com/pariagh84/Computer_Networks_AUT.git
cd Computer_Networks_AUT
git switch main
```

```bash
python3 -m venv .venv
source .venv/bin/activate
python --version
```

On Windows activate with `.venv\Scripts\activate`. Python commands below run from
repository root. An existing team repository can receive these files without
replacing teammate DNS/Compose/attachment files; review conflicts before copying.

## Running Mail Server

```bash
python -m mailserver.server --domain a.test --host 127.0.0.1 --port 2525 --data-dir data/a
```

Another terminal can run the same code and isolated data:

```bash
python -m mailserver.server --domain b.test --host 127.0.0.1 --port 2526 --data-dir data/b
```

Both containers normally use internal port 2525; 2526 here avoids host conflict.
Ctrl+C or SIGTERM performs shutdown. Never share a data directory across domains;
the database records and checks its owning domain.

## Running CLI Client

```bash
python -m client.cli --host 127.0.0.1 --port 2525
```

Start with `connect`. Commands: `register`, `login`, `send`, `retry`, `list`,
`fetch`, `delete`, `quit`. The CLI prompts for fields; password entry uses getpass.
For same-process reconnection use `connect`, then login again. Retry is manual;
the client keeps an independent snapshot with the same UUID after 451/uncertain
transport failure. Retry requires login to the original account on the original
host/port; switching accounts cannot send another user's pending draft. Saved
content cannot be changed under an in-flight UUID. `client.pending` returns a
copy for inspection. Pending drafts live in memory until this process exits.
The CLI body prompt is one line; the API supports arbitrary strings/newlines.

## Docker Build and Run

Run from the root (not from mailserver):

```bash
docker build -f mailserver/Dockerfile -t minimail:part1 .
docker run -d --name mail-a -p 2525:2525 -e DOMAIN=a.test -e DATA_DIR=/data -v minimail-a:/data minimail:part1
docker run -d --name mail-b -p 2526:2525 -e DOMAIN=b.test -e DATA_DIR=/data -v minimail-b:/data minimail:part1
docker logs -f mail-a
docker stop mail-a mail-b
```

Set `-e NAME_SERVER=<DNS-container-IP>` when Part 2 is ready. Image installs
iproute2. Part 4 loss experiments need `--cap-add NET_ADMIN`, or Compose
`cap_add: [NET_ADMIN]` for your mail server services. Check interface with
`ip addr`; later experiments use `tc qdisc add dev eth0 root netem delay 10ms loss 1%`
and cleanup `tc qdisc del dev eth0 root`. No packet-loss results are claimed here.
Zeynab owns the final Compose file, zones and reference-server integration.
Docker build and two isolated server containers were tested. The client also
completed local text-mail operations directly against the supplied reference
image. This does **not** establish server-to-server interoperability; that needs
Zeynab's DNS/relay implementation. See `results/part1/container_smoke.txt`.

Reproduce the additional container checks (use fresh volume names for isolation):

```bash
docker build -f mailserver/Dockerfile -t minimail-paria:part1 .
docker run -d --name minimail-paria-a -p 127.0.0.1:12525:2525 -e DOMAIN=a.test -v minimail-paria-a-audit:/data minimail-paria:part1
docker run -d --name minimail-paria-b -p 127.0.0.1:12526:2525 -e DOMAIN=b.test -v minimail-paria-b-audit:/data minimail-paria:part1
docker load -i /path/to/minimail-reference-1.0.tar.gz
docker run -d --name minimail-paria-reference --platform linux/amd64 -p 127.0.0.1:12527:2525 -e DOMAIN=c.test minimail-reference:1.0
python -m docs.container_smoke
```

The script restarts `minimail-paria-a` and leaves its test accounts in the test
volume. It waits for readiness on a fresh probe connection before testing
persistence. Stop/remove these named test containers when finished; remove only
the test volumes you no longer need. The reference image is amd64.

## Environment Variables

CLI options override the environment. No domain is hardcoded in application logic.

| Variable | CLI | Default |
|---|---|---|
| DOMAIN | --domain | required |
| HOST | --host | 0.0.0.0 |
| PORT | --port | 2525 |
| DATA_DIR | --data-dir | data (Docker: /data) |
| NAME_SERVER | --name-server | unset, reserved for Zeynab |
| SOCKET_TIMEOUT | --timeout | 10 seconds |

## Database Design

The complete executable schema is [mailserver/schema.sql](mailserver/schema.sql).
users stores a unique username, 16-byte random salt, PBKDF2-HMAC-SHA256 digest,
and per-account 600,000 iteration count. No plaintext passwords. settings binds
one domain to a database. messages stores the current inbox, real boolean read
values on the wire and a complete flag for future staged attachments.
delivery_history retains exact canonical delivered content after DELETE.

Each operation opens and closes its own SQLite connection. Parameterized queries,
foreign keys, unique constraints, WAL and short transactions protect consistency.
BEGIN IMMEDIATE makes duplicate checking and delivery atomic under concurrency.
Hashing and network waits do not hold a DB write lock. Attachment metadata is an
ordered JSON column, currently `[]`, designed to be extended by Part 3.

## Supported Commands

| Command | Required request fields beyond type | Success fields beyond type/code |
|---|---|---|
| REGISTER | user:string, password:string | none |
| LOGIN | user:string, password:string | none |
| QUIT | none | none; then close |
| SEND | msg_id:UUID string, to:string, subject:string, body:string, attachments:[] | msg_id |
| LIST | none | messages:array of msg_id/from/to/subject/read |
| FETCH | msg_id:UUID string | mail with msg_id/from/to/subject/body/attachments/read |
| DELETE | msg_id:UUID string | none |

REGISTER/LOGIN are unauthenticated only; SEND/LIST/FETCH/DELETE need a user session.
QUIT is always allowed. Extra fields are ignored. Client-supplied from is ignored.
Domain names are normalized to lowercase without trailing dot; local usernames
remain case-sensitive. UUID inputs normalize to canonical hyphenated lowercase.

## Response Codes

| Code | Meaning |
|---|---|
| 200 | Success; SEND delivered or identical prior delivery |
| 202 | Attachment transfer accepted (reserved; not emitted by Part 1) |
| 250 | Relay accepted (reserved; not emitted by Part 1) |
| 400 | Invalid fields/JSON/type/frame or unknown command |
| 401 | Invalid credentials |
| 403 | Command forbidden in current session state |
| 404 | Message not found in this user's inbox |
| 409 | Duplicate username or conflicting UUID/content |
| 451 | Temporary failure; also explicit unavailable Part 2/3 feature |
| 550 | Local recipient does not exist |

Unknown/unrecognizable commands use type ERROR. Valid SEND errors echo a valid
msg_id. External destinations are not labeled nonexistent without a DNS lookup.
Malformed complete frames get 400; illegal lengths get 400 and close. Timeout
closes the connection; no later command uses it.

## Sample Usage

```python
from client.client import Client

alice = Client('127.0.0.1', 2525)
alice.connect()
print(alice.register('alice', 'choose-a-password'))
print(alice.login('alice', 'choose-a-password'))
mail = alice.new_mail('bob@a.test', 'Hello', 'سلام باب')
reply = alice.send(mail)  # Bob must already be registered.
print(reply)
# Only when the user explicitly chooses to retry a 451:
# print(alice.retry(mail['msg_id']))
alice.quit()
```

[The Persian demonstration](docs/demonstration_fa.md) covers the full 16-step
presentation. Reproduce the actual process-level evidence with:

```bash
python -m docs.demo
```

## Running Tests

```bash
python -m unittest discover -s tests -v
python -m tests.run_tests
python -m compileall -q common mailserver client tests docs
```

The recorded runner writes `results/part1/tests.txt`, `results.csv` (one measured
row per test with expected result), and `server.log`. Tests use real loopback TCP,
ephemeral ports, temporary DBs, production password cost and isolated state.
Fault injection is used for database failures and extension contracts; it is
explicit in the tests. See [verification](results/part1/verification.md) for the
final actual results. The first container smoke failure is retained with its readiness-race explanation.

## Known Limitations

- DNS/HELLO/RELAY, attachments, final Compose, server-to-server reference
  interoperability and packet-loss/PCAP work remain for Zeynab/Fatemeh.
- No TLS is defined in this project protocol. Credential hashing protects stored
  passwords; it does not encrypt TCP traffic. This is a course/lab server.
- Thread-per-connection is intended for the course load; no internet-scale
  connection/rate limiting or mailbox quota is implemented.
- Responses share the 1 MiB cap. SEND is rejected before storing if FETCH would
  exceed it. LIST over the cap returns 451; no nonstandard pagination is invented.
- read=true means FETCH was successfully processed/committed, not proof the human
  received it. The PDF has no application-level FETCH acknowledgment.
- Pending retries are memory-only and CLI body input is single-line.

## Integration Guide

See [integration_contract.md](docs/integration_contract.md) for exact Python
signatures, exceptions, session transitions, same-socket byte ownership,
attachment publication/cleanup and Compose handoff. No partial implementation
returns a fabricated success.

## Implemented and Not Implemented Features

Implemented: strict shared framing, secure stored credentials, independent
sessions, local SEND/LIST/FETCH/DELETE, durable duplicate history, transaction
rollback, threaded server/shutdown, configurable instances, CLI/API, unit and
integration evidence, Dockerfile and extension contracts.

Not implemented: other teammates' Parts 2–4. A supplied Docker reference image
is not treated as source code and is not modified. The supplied ZIP is the import
baseline; commits do not pretend that existing code was newly authored during
this review. Topic branches build on each other: `paria/core-server` →
`paria/cli-client` → `paria/tests` → `paria/docker-docs` → `paria/part1`.
The original delivery was merged into main through PR #3. Follow-up fixes are
reviewed on `paria/part1-review`; use main after that review is merged. Historical
branch tips remain available, but are not the current installation target.
The change inventory is in [changes.md](docs/changes.md).
