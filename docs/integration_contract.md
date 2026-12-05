# Integration contract — Parts 2 and 3

This describes extension points, not delivered implementations. The executable
`Protocol` declarations are in `mailserver/interfaces.py`. No DNS resolver,
HELLO/RELAY implementation, file-byte transport, or Compose file is included.
Default behavior: external SEND, valid attachment SEND and unauthenticated HELLO
return **451 with an explicit not-implemented reason**. Wrong session state is
403. Malformed attachment metadata is 400. No 202/250 is sent by Part 1.

## Shared contracts

All dictionary keys and wire responses follow PDF section 5. JSON is framed by
`common.protocol.send_message(sock, dict)` / `recv_message(sock) -> dict`.
`recv_exact(sock, count) -> bytes` never consumes bytes from the next frame.
`FrameLengthError` requires connection close; `ProtocolError` from an already
consumed frame can return 400 and continue. `TimeoutError`, `ConnectionError`
and socket `OSError` propagate to the connection owner, which closes immediately.
Never swallow a timeout and reuse that connection. A new connection has a fresh
`Session`; login/HELLO must be repeated.

`MailError(code: int, message: str)` is a **safe public** error: only use
409, 451, 550 (or 400/403 for validation/auth rules) with nonprivate messages.
`Dispatcher.handle` translates it to the originating command and response code.
SQLite errors become 451. Extensions must not include passwords, bodies or
subjects in errors/logs. Log canonical validated UUIDs only.

Each request thread owns its Session and socket. Do not retain either globally.
`State.UNAUTHENTICATED`: REGISTER, LOGIN, HELLO, QUIT.
`State.AUTHENTICATED`: SEND, LIST, FETCH, DELETE, QUIT.
`State.PEER`: RELAY, QUIT. `Session.peer_domain` is initially None.
QUIT always gets 200 followed by close. State validation precedes field parsing.

## Zeynab: outgoing relay

Install an object with this interface:

```python
class RelayGateway(Protocol):
    def deliver(self, mail: dict[str, Any]) -> None: ...

server = MailServer(config, relay=gateway, peers=peer_commands)
```

`Dispatcher._execute(SEND)` calls `gateway.deliver(mail)` for a destination
outside `config.domain`. `mail` contains exactly msg_id, from, to, subject,
body, attachments. The from field was built from the authenticated user. UUID
and destination domain are normalized. No DB transaction/lock is open here.
Return only after receiving final RELAY=250; Dispatcher then sends SEND=200.
Raise `MailError(409|451|550, reason)` for a failed delivery; never return a false
success. Do not return an arbitrary dictionary: the return contract is None.

Use `config.name_server` (from NAME_SERVER/--name-server) for DNS, and
`config.domain` for HELLO. Resolve MX then A. PDF requires 1-second DNS timeout,
at most 3 additional query attempts and TTL cache; those are your implementation.
DNS NXDOMAIN/missing MX/A is 550. DNS outage is 451. Relay socket waits at most
10 seconds. Open a separate TCP connection; HELLO before RELAY; read each reply
before sending next command. No relay retries/queue. On lost final reply, return
451 even if delivery may have happened. The client's explicit retry reuses UUID.

## Zeynab: incoming HELLO/RELAY

```python
class PeerCommands(Protocol):
    def handle(self, request: dict[str, Any], session: Session,
               sock: socket.socket) -> dict[str, Any]: ...
```

Dispatcher routes HELLO and RELAY only after applying the state matrix. For
HELLO, validate required domain string, then set `session.peer_domain` and
`session.state = State.PEER`, returning `{'code': 200}`. Do not change state when
validation fails. HELLO is identification, not cryptographic authentication.
For RELAY, validate from and ensure its domain equals `session.peer_domain`;
a mismatch is 403. Reuse `validate_mail(request, sender)` for UUID, to, subject,
body and metadata; validate the from address separately. Ensure recipient domain
is this server's domain before delivery.

For text-only RELAY call `storage.deliver(mail) -> bool`. True means newly
committed; False means identical prior delivery (including a deleted inbox row).
Both map to final `{'code': 250, 'msg_id': mail['msg_id']}`. A conflict raises
MailError(409); absent recipient raises 550; sqlite failure is mapped to 451 by
the dispatcher. This method is deliberately shared with local SEND, so unique
constraints and duplicate detection stay identical. Do not insert directly into
messages alone or remove delivery_history during DELETE.

## Fatemeh: attachment SEND and FETCH

```python
class AttachmentTransfer(Protocol):
    def receive_and_deliver(self, mail: dict[str, Any], sock: socket.socket,
                            session: Session) -> None: ...
    def send_after_fetch(self, mail: dict[str, Any],
                         sock: socket.socket) -> None: ...
```

Install as `MailServer(config, attachments=transfer, relay=gateway, peers=peers)`.
SEND metadata validation already checks name (basename), nonnegative integer
size (bool rejected), lowercase 64-character hexadecimal sha256. Extra metadata
fields are discarded. `receive_and_deliver` owns all interim 202 responses and
raw byte reception; Dispatcher emits the **single final** SEND=200 only after
this method returns. Validate recipient existence/local routing before 202.
Use framed 202 with type SEND and msg_id. Without 202 the client must send no
file bytes. File bytes have neither JSON encoding nor a length prefix.

Receive exact declared sizes, in metadata order, over this same socket. Use
random temporary filenames under a configured server-owned directory; never
construct a disk path directly from the user-supplied filename. Stream in bounded
chunks with a 10-second idle timeout; update SHA-256 incrementally. For a wrong
hash, drain all remaining declared file bytes, remove temporary files and raise
MailError(451, safe reason), leaving framing intact. For short transfer/EOF/timeout,
remove temporary files and propagate the transport exception so the connection
closes. Log the validated msg_id and safe cause.

Storage is deliberately conservative: `Storage.deliver` currently rejects
nonempty attachments. Extend it (or add a verified-delivery method) only after
implementing file verification. `messages.attachments` is ordered JSON metadata;
`complete=0` is excluded by LIST/FETCH/DELETE. The existing text path publishes
only complete messages. A recommended extension keeps staging outside the inbox,
verifies/atomically renames all files, then inserts history and complete inbox in
one short transaction. Alternatively add pending tables; do not mark a pending
message as delivered. Never hold a SQLite write lock while waiting for bytes.

Keep exact canonical metadata (name, size, sha256 order) in delivery_history's
content; compare from/to/subject/body/metadata in the same transaction. Even an
identical duplicate with attachments must complete the protocol's 202/byte
sequence before returning success. Unique msg_id must serialize concurrent
commits. A failed transfer must not poison history with a successful delivery.

File-system rename and SQLite commit are not one atomic operation. Design a
cleanup/recovery routine for orphan files after crash and for failed commit;
never make the message visible before all files are safely installed. UUID-based
server-owned paths plus a staging directory are suitable. Document this added
recovery work when implementing Part 3. Part 1 provides the metadata/visibility
seams, not this file transaction implementation.

FETCH: server sends the final FETCH JSON first, then calls `send_after_fetch`
when attachments are present. Send exact bytes in metadata order. Never send a
JSON error inside partially emitted raw bytes: propagate failure and close.
Do not delete the stored server copy on failed download. If attachment transport
is not installed, a restored database containing attachments returns 451 before
marking mail read or sending success. `Storage.fetch(user: str, msg_id: str, *,
allow_attachments: bool = False) -> dict[str, Any]` enforces that check; the
dispatcher enables it only when an attachment transport is installed. Once FETCH
JSON has been sent, unexpected transfer exceptions only close the connection;
they never append framed JSON inside the raw file stream.

Incoming RELAY with attachments needs the same receiving helper, with type RELAY
and final 250, wired through PeerCommands. Outgoing relay with attachments needs
staged file paths and coordinated gateway/transfer implementation; the current
text gateway's mail dictionary alone does not carry file handles. Add a private
transfer context containing paths (not wire JSON), and clean it up in finally.

## Fatemeh: Client API

Network exchange is `Client._exchange(message) -> dict`; CLI uses public methods
and does not touch the socket. `Client.request` holds a per-client RLock for the
entire exchange. Extend `_exchange` to:

1. SEND metadata; read first reply. If it is not 202, return it as the final reply.
2. If 202, send exact raw bytes from the selected local files, then receive final
   SEND response. Preserve original UUID and content for explicit retry.
3. For FETCH=200, receive/verify the declared bytes before returning to CLI.
4. Cleanup downloads on failure, keep server copy, and close on timeout/EOF.

Current client rejects unexpected 202 or attachment FETCH and closes to prevent
stream corruption. No working file transfer is claimed. Add file selection to
CLI only after implementing this API. Retain the exchange lock across raw bytes;
do not call another command until the final response/download has finished.

## Docker Compose handoff

Use repository root as build context and `mailserver/Dockerfile` as dockerfile.
Two instances share an image but have different DOMAIN and separate `/data`
volumes. Both listen internally on 2525; expose distinct host ports when needed.
Set NAME_SERVER to your DNS container address. Add iproute2-dependent packet-loss
testing with `cap_add: [NET_ADMIN]` only for own mailserver services. No Compose
file or zones.txt is supplied. Direct client-to-reference text-mail tests are
recorded; server-to-server interoperability remains unimplemented and untested.


## Client reply validation extension

`client.responses.validate_response(request: dict[str, Any], reply: dict[str, Any])
-> None` raises `ProtocolError` for malformed replies, mismatched message IDs,
unexpected 202 and nonempty attachment FETCH. `Client.request` closes on this
exception. Part 3 must extend this validation together with `_exchange` so that
202 is consumed as an intermediate response and attachment bytes are fully
received before returning the final mail. Do not merely remove the rejection
and expose success before completing the transfer.


Retry identity: `Client.pending` is a deep-copy inspection property. The client
retains private snapshots with their original host, port and authenticated user.
`retry(msg_id)` requires that same identity after reconnection; attempts under
another account or changes to pending content raise ValueError without sending
bytes or deleting the draft. New content needs a new UUID. This remains an
in-memory manual retry facility, not a delivery queue or automatic retry.
