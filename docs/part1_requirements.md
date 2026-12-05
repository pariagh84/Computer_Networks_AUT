# Part 1 requirements and traceability

Source: supplied `minimail.pdf`, 29 physical PDF pages. Printed/TOC page N corresponds to physical PDF page N+1. References below use printed page (physical PDF page). Read all sections before implementation. The GitHub repository initially contained only LICENSE and a one-line README. The supplied ZIP is the source baseline; the tar.gz is a Docker image. No teammate source files were present or modified.

## Requirements extracted before implementation; final status

| ID | Requirement | Source printed (PDF) | Implementation | Verification | Final status |
|---|---|---|---|---|---|
| P01 | TCP, 4-byte !I, UTF-8 byte length, 1..1048576 | 6–7 (7–8) | common/protocol.py | protocol tests | Implemented / Tested |
| P02 | fragmented and consecutive frames, EOF, timeout | 7,17–19 (8,18–20) | protocol + server + client | protocol/error tests | Implemented / Tested |
| P03 | JSON object, uppercase type, required fields/types, ignore extras | 7–8 (8–9) | protocol + handlers | error tests | Implemented / Tested |
| P04 | responses in request order; reconnect and reauthenticate after timeout | 7 (8) | client.Client, server.RequestHandler | client tests | Implemented / Tested |
| A01 | REGISTER unique, nonempty user without @, salt/hash, not auto-login | 9,18 (10,19) | auth + storage + handlers | auth tests | Implemented / Tested |
| A02 | LOGIN credentials, session independence, no repeated login | 9,18 (10,19) | auth + handlers.Session | auth/concurrency tests | Implemented / Tested |
| A03 | QUIT in every state, 200 then close | 9 (10) | handlers + server | auth tests | Implemented / Tested |
| M01 | SEND UUID, full recipient, empty subject/body allowed, [] attachments | 10–11 (11–12) | handlers + client | mail tests | Implemented / Tested |
| M02 | sender from session; local recipient; commit before 200 | 10–11,18 (11–12,19) | storage.deliver | mail tests | Implemented / Tested |
| M03 | duplicate compare from/to/subject/body/attachments; history survives delete | 11 (12) | delivery_history + atomic transaction | mail/concurrency/persistence tests | Implemented / Tested |
| M04 | 451 preserves UUID, no queue or automatic retry | 11 (12) | client draft API + CLI | client tests | Implemented / Tested |
| M05 | LIST own visible mail only, exact summary, boolean read unchanged | 11–12 (12–13) | storage.list_messages | mail tests | Implemented / Tested |
| M06 | FETCH own mail, exact mail fields, persisted read=true | 12–13 (13–14) | storage.fetch | mail/persistence tests | Implemented / Tested |
| M07 | DELETE own mail, 404 missing/deleted/foreign, durable removal | 13 (14) | storage.delete | mail/persistence tests | Implemented / Tested |
| D01 | durable accounts/mail/read/history, independent domain data | 18–20 (19–21) | storage + config | persistence tests | Implemented / Tested |
| C01 | >=5 clients; slow/disconnected client isolation | 18–19 (19–20) | ThreadingTCPServer | concurrency tests | Implemented / Tested |
| E01 | codes 200/202/250/400/401/403/404/409/451/550, ERROR fallback | 8 (9) | constants + dispatcher | error tests | Implemented / Tested |
| L01 | important operations/results/errors logged, no secrets | 18–19 (19–20); user detail | logging | log tests | Implemented / Tested |
| I01 | CLI accounts/inbox/mail/errors, API independent of input | 18 (19); user detail | client | client/demo | Implemented / Tested |
| X01 | environment domain, name server, independent databases | 20,27 (21,28) | config | config/persistence tests | Implemented / Tested |
| X02 | Docker image, iproute2, data volume, NET_ADMIN guidance | 26–27 (27–28) | Dockerfile + README | results/part1/docker-build.txt; container_smoke.txt | Implemented / Tested (build, A/B containers and restart) |
| X03 | DNS, HELLO/RELAY, inter-domain delivery, Compose | 13–14,19–22 (14–15,20–23) | interfaces only | documented rejection | Out of Scope |
| X04 | attachment bytes/hash, performance, packet loss, pcap | 15–16,22–26 (16–17,23–27) | interfaces only | documented rejection | Out of Scope |

Additional user requirements: stdlib Python >=3.11; SQLite parameterized SQL, transactions, isolated connections; PBKDF2-HMAC and constant-time comparison; graceful shutdown; strict nonfinite JSON rejection; retained manual-retry drafts; educational Persian documentation; real evidence; authorized topic-branch pushes; no history rewrite. No PDF command names, field names, or response codes may be changed. Unsupported external delivery/attachment operations use explicit 451, not success or false NXDOMAIN. Missing/invalid attachment metadata uses 400.

A frame can be valid at the 1 MiB boundary while its FETCH response would exceed that boundary. Reject such a SEND with 400 before storing it. An oversized LIST is reported as 451; the PDF defines no pagination extension.

## Additional user requirements and final evidence

| ID | Requirement | Source | File / class or function | Evidence | Status |
|---|---|---|---|---|---|
| U01 | PBKDF2, 16-byte independent salts, compare_digest, no plaintext | User §7; PDF 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password | AuthTests.test_salted_passwords, test_login | Implemented / Tested |
| U02 | Parameterized SQL, constraints, short per-thread transactions | User §10 | mailserver/storage.py: connection, register, deliver | AuthTests.test_sql_injection_is_data; ConcurrencyTests | Implemented / Tested |
| U03 | Atomic rollback if storage fails after history insert | User §8,10 | Storage.deliver | MailTests.test_rollback_after_history_insert | Implemented / Tested |
| U04 | Graceful shutdown, release connections/workers | User §6,12 | MailServer.server_close; main | ConcurrencyTests.test_shutdown_wakes_idle_clients; docs.demo | Implemented / Tested |
| U05 | Strict nonfinite/invalid Unicode rejection | User §5 | common/protocol.py: recv_message, encode_message | ProtocolTests NaN/Infinity/overflow/surrogate cases | Implemented / Tested |
| U06 | Input-independent API and explicit manual retry | User §11 | client/client.py: Client | ClientTests; docs.demo | Implemented / Tested |
| U07 | Secrets/content not logged; safe error causes and UUID logged | User §13 | Dispatcher.handle, RequestHandler.handle | ErrorTests.test_logs_redact_private_values; server.log | Implemented / Tested |
| U08 | Runtime data ignored but evidence retained | User §18 | .gitignore | results/part1/static_checks.txt | Implemented / Tested |
| U09 | Type hints, English code, standard library only, small modules | User §3,4,18 | common/, mailserver/, client/ | import_check.txt; static_checks.txt; code review | Implemented / Tested |
| U10 | Persian educational guide, exact integration signatures | User §14,17,20 | architecture_fa.md, integration_contract.md | document review; ExtensionTests.test_relay_hook_and_failure | Implemented |
| U11 | Real process server/client demonstration and restart | User §17,19 | docs/demo.py | demo.txt, demo_server.log, cli_smoke.txt | Implemented / Tested |
| U12 | Topic branches, meaningful commits, authorized push; no history rewrite | Latest user request; PDF 28 (29) | docs/changes.md | Git log and origin branch verification | Implemented; team-wide historical participation remains outside this review |

## Detailed test-to-implementation matrix

Each row below is based on the actual final results.csv, not a planned test.
Printed page references precede physical PDF references. A test may exercise
multiple requirements; subcases are visible in source. Full command/field
comparisons are asserted by MailTests.test_lifecycle_and_exact_fields.

| ID | Tested requirement / expected result | Printed page (PDF) | Implementation file and owner | Exact test | Status |
|---|---|---|---|---|---|
| T001 | invalid account fields return 400, create no account. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_at_user` | Tested / PASS |
| T002 | duplicate account=409, original password remains valid. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_duplicate` | Tested / PASS |
| T003 | invalid account fields return 400, create no account. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_empty_password` | Tested / PASS |
| T004 | invalid account fields return 400, create no account. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_empty_user` | Tested / PASS |
| T005 | unknown/wrong password=401; correct=200; repeat=403. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_login` | Tested / PASS |
| T006 | 200 then EOF in unauthenticated/user/peer states. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_quit_all_states` | Tested / PASS |
| T007 | REGISTER=200, subsequent LIST=403 until LOGIN. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_register_no_login` | Tested / PASS |
| T008 | distinct random salts/hashes, no plaintext password column. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_salted_passwords` | Tested / PASS |
| T009 | SQL-looking username is stored as data; users table survives. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_sql_injection_is_data` | Tested / PASS |
| T010 | invalid account fields return 400, create no account. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_wrong_password_type` | Tested / PASS |
| T011 | invalid account fields return 400, create no account. | 9,18 (10,19) | mailserver/auth.py: hash_password, verify_password; mailserver/storage.py: Storage.register/authenticate; mailserver/handlers.py: Dispatcher._execute | `test_auth.AuthTests.test_wrong_user_type` | Tested / PASS |
| T012 | wrong response command forces close to prevent desync. | 7,11,18 (8,12,19) | client/client.py: Client.request/_exchange/send/retry; client/cli.py: display | `test_client.ClientTests.test_bad_response_closes` | Tested / PASS |
| T013 | CLI renders error reason/code and read/unread states. | 7,11,18 (8,12,19) | client/client.py: Client.request/_exchange/send/retry; client/cli.py: display | `test_client.ClientTests.test_display` | Tested / PASS |
| T014 | 451 retains exact original draft; retry reuses UUID/content. | 7,11,18 (8,12,19) | client/client.py: Client.request/_exchange/send/retry; client/cli.py: display | `test_client.ClientTests.test_manual_retry_keeps_snapshot` | Tested / PASS |
| T015 | connect clears authentication; LIST returns 403 until login. | 7,11,18 (8,12,19) | client/client.py: Client.request/_exchange/send/retry; client/cli.py: display | `test_client.ClientTests.test_reconnect_requires_login` | Tested / PASS |
| T016 | shared client lock preserves complete request/reply order. | 7,11,18 (8,12,19) | client/client.py: Client.request/_exchange/send/retry; client/cli.py: display | `test_client.ClientTests.test_sequential_exchange_from_threads` | Tested / PASS |
| T017 | timeout drops old socket/auth; draft retained; no next send. | 7,11,18 (8,12,19) | client/client.py: Client.request/_exchange/send/retry; client/cli.py: display | `test_client.ClientTests.test_timeout_closes_and_preserves_draft` | Tested / PASS |
| T018 | new drafts get distinct valid UUID4 values. | 7,11,18 (8,12,19) | client/client.py: Client.request/_exchange/send/retry; client/cli.py: display | `test_client.ClientTests.test_uuid_generation` | Tested / PASS |
| T019 | five concurrent identical deliveries=200 and one inbox row. | 18–19 (19–20) | mailserver/server.py: MailServer, RequestHandler; mailserver/storage.py: Storage.register/deliver | `test_concurrency.ConcurrencyTests.test_duplicate_delivery_race` | Tested / PASS |
| T020 | five simultaneous sessions each see only their own mail. | 18–19 (19–20) | mailserver/server.py: MailServer, RequestHandler; mailserver/storage.py: Storage.register/deliver | `test_concurrency.ConcurrencyTests.test_five_clients_isolated` | Tested / PASS |
| T021 | simultaneous same username yields one 200 and four 409. | 18–19 (19–20) | mailserver/server.py: MailServer, RequestHandler; mailserver/storage.py: Storage.register/deliver | `test_concurrency.ConcurrencyTests.test_registration_race` | Tested / PASS |
| T022 | shutdown joins workers despite idle sockets. | 18–19 (19–20) | mailserver/server.py: MailServer, RequestHandler; mailserver/storage.py: Storage.register/deliver | `test_concurrency.ConcurrencyTests.test_shutdown_wakes_idle_clients` | Tested / PASS |
| T023 | incomplete slow frame holds no lock; five other clients finish. | 18–19 (19–20) | mailserver/server.py: MailServer, RequestHandler; mailserver/storage.py: Storage.register/deliver | `test_concurrency.ConcurrencyTests.test_slow_and_disconnected_client` | Tested / PASS |
| T024 | all ten response constants match the supplied PDF. | 7,20,27 (8,21,28) | mailserver/config.py: Config, parse_config; common/constants.py: Code | `test_config.ConfigTests.test_codes` | Tested / PASS |
| T025 | default port=2525, timeout=10; no hardcoded domain default. | 7,20,27 (8,21,28) | mailserver/config.py: Config, parse_config; common/constants.py: Code | `test_config.ConfigTests.test_default_port` | Tested / PASS |
| T026 | domain/host/port/data/name-server/timeout load from env/CLI. | 7,20,27 (8,21,28) | mailserver/config.py: Config, parse_config; common/constants.py: Code | `test_config.ConfigTests.test_environment_and_overrides` | Tested / PASS |
| T027 | unknown/missing/lowercase/non-string type=ERROR 400. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_bad_types_and_unknown_commands` | Tested / PASS |
| T028 | truncated header/payload affect only that connection. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_disconnect_mid_frame` | Tested / PASS |
| T029 | valid requests ignore extra fields. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_extra_fields_ignored` | Tested / PASS |
| T030 | complete=0 rows cannot be listed/fetched/deleted. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_incomplete_mail_hidden` | Tested / PASS |
| T031 | unexpected failure=451 + close, other connections survive. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_internal_failure_isolated` | Tested / PASS |
| T032 | FETCH/DELETE missing, non-string, invalid UUID=400. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_invalid_fetch_delete_ids` | Tested / PASS |
| T033 | invalid length=400 followed by EOF; server still accepts. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_invalid_lengths_close` | Tested / PASS |
| T034 | invalid complete payload=400; subsequent QUIT still works. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_invalid_payload_keeps_boundary` | Tested / PASS |
| T035 | logs include code/cause/UUID but exclude credentials/content. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_logs_redact_private_values` | Tested / PASS |
| T036 | missing account fields=400 and connection remains usable. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_required_fields` | Tested / PASS |
| T037 | incomplete header times out and connection closes. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_server_timeout_closes` | Tested / PASS |
| T038 | unauthenticated mail/RELAY=403; HELLO=451; user HELLO=403. | 7–9,12–13,18 (8–10,13–14,19) | mailserver/handlers.py: Dispatcher.handle, require, message_id; mailserver/server.py: RequestHandler.handle | `test_error_handling.ErrorTests.test_state_permissions` | Tested / PASS |
| T039 | SEND without UUID=400, with no inbox mutation. | 10–14 (11–15); user §14 | mailserver/handlers.py: Dispatcher._execute; mailserver/interfaces.py: RelayGateway | `test_integration_contract.ExtensionTests.test_missing_msg_id` | Tested / PASS |
| T040 | external SEND invokes gateway once; failures propagate. | 10–14 (11–15); user §14 | mailserver/handlers.py: Dispatcher._execute; mailserver/interfaces.py: RelayGateway | `test_integration_contract.ExtensionTests.test_relay_hook_and_failure` | Tested / PASS |
| T041 | valid metadata gets explicit 451, no 202 or stored mail. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_attachments_not_implemented` | Tested / PASS |
| T042 | differences in subject/body/to/from=409, original unmodified. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_duplicate_conflicts` | Tested / PASS |
| T043 | same UUID/content=200, one copy, no resurrection after DELETE. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_duplicate_identical_and_deleted` | Tested / PASS |
| T044 | empty strings are valid subject/body. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_empty_content` | Tested / PASS |
| T045 | external destination=451 with explicit reason, never 550/200. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_external_not_implemented` | Tested / PASS |
| T046 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_invalid_attachment_item` | Tested / PASS |
| T047 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_invalid_attachment_size` | Tested / PASS |
| T048 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_invalid_attachments` | Tested / PASS |
| T049 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_invalid_body` | Tested / PASS |
| T050 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_invalid_empty_to` | Tested / PASS |
| T051 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_invalid_subject` | Tested / PASS |
| T052 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_invalid_to` | Tested / PASS |
| T053 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_invalid_uuid` | Tested / PASS |
| T054 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_invalid_uuid_type` | Tested / PASS |
| T055 | SEND/LIST/FETCH/DELETE exact fields and durable read semantics. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_lifecycle_and_exact_fields` | Tested / PASS |
| T056 | legal SEND frame that cannot fit FETCH is rejected before store. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_maximum_frame_rejected_if_fetch_would_overflow` | Tested / PASS |
| T057 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_missing_attachments` | Tested / PASS |
| T058 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_missing_body` | Tested / PASS |
| T059 | local missing recipient=550, nothing inserted. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_missing_recipient` | Tested / PASS |
| T060 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_missing_subject` | Tested / PASS |
| T061 | invalid SEND field=400; recipient inbox unchanged. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_missing_to` | Tested / PASS |
| T062 | knowing another user's UUID grants no FETCH/DELETE access. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_ownership` | Tested / PASS |
| T063 | failed inbox insert rolls history back too; later retry works. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_rollback_after_history_insert` | Tested / PASS |
| T064 | extra from field ignored; stored sender is session user. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_sender_spoofing` | Tested / PASS |
| T065 | sqlite failure=451; retry same draft succeeds once. | 10–13 (11–14) | mailserver/handlers.py: validate_mail, Dispatcher._execute; mailserver/storage.py: Storage.deliver/list_messages/fetch/delete | `test_mail.MailTests.test_temporary_storage_failure` | Tested / PASS |
| T066 | accidentally reusing another domain's database is rejected. | 11,13,18–20 (12,14,19–21) | mailserver/storage.py: Storage; mailserver/schema.sql; mailserver/server.py: MailServer | `test_persistence.PersistenceTests.test_domain_database_guard` | Tested / PASS |
| T067 | two domains have independent accounts and inboxes. | 11,13,18–20 (12,14,19–21) | mailserver/storage.py: Storage; mailserver/schema.sql; mailserver/server.py: MailServer | `test_persistence.PersistenceTests.test_independent_databases` | Tested / PASS |
| T068 | accounts/mail/read/deletion/history all survive server restart. | 11,13,18–20 (12,14,19–21) | mailserver/storage.py: Storage; mailserver/schema.sql; mailserver/server.py: MailServer | `test_persistence.PersistenceTests.test_restart_accounts_mail_read_delete_history` | Tested / PASS |
| T069 | malformed/non-object/non-finite JSON is rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_array` | Tested / PASS |
| T070 | two concatenated frames remain two independent objects. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_consecutive` | Tested / PASS |
| T071 | EOF in header raises ConnectionError, never hangs. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_eof_header` | Tested / PASS |
| T072 | EOF in body raises ConnectionError. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_eof_payload` | Tested / PASS |
| T073 | malformed/non-object/non-finite JSON is rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_infinity` | Tested / PASS |
| T074 | malformed/non-object/non-finite JSON is rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_invalid_json` | Tested / PASS |
| T075 | zero and >1 MiB lengths raise FrameLengthError. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_invalid_lengths` | Tested / PASS |
| T076 | malformed/non-object/non-finite JSON is rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_invalid_utf8` | Tested / PASS |
| T077 | exactly 1048576 payload bytes are accepted. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_maximum` | Tested / PASS |
| T078 | malformed/non-object/non-finite JSON is rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_nan` | Tested / PASS |
| T079 | malformed/non-object/non-finite JSON is rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_negative_infinity` | Tested / PASS |
| T080 | malformed/non-object/non-finite JSON is rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_null` | Tested / PASS |
| T081 | malformed/non-object/non-finite JSON is rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_overflow` | Tested / PASS |
| T082 | valid JSON round-trips exactly. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_roundtrip` | Tested / PASS |
| T083 | malformed/non-object/non-finite JSON is rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_scalar` | Tested / PASS |
| T084 | outbound NaN/Infinity are rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_send_nonfinite` | Tested / PASS |
| T085 | local oversized encoding fails before sending bytes. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_send_oversized` | Tested / PASS |
| T086 | reader tolerates each header byte arriving separately. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_split_header` | Tested / PASS |
| T087 | incremental payload is reconstructed without loss. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_split_payload` | Tested / PASS |
| T088 | malformed/non-object/non-finite JSON is rejected. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_surrogate` | Tested / PASS |
| T089 | idle recv raises TimeoutError. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_timeout` | Tested / PASS |
| T090 | prefix measures UTF-8 bytes, Persian text preserved. | 6–8,16–17 (7–9,17–18) | common/protocol.py: recv_exact, recv_message, encode_message, send_message | `test_protocol.ProtocolTests.test_unicode_byte_length` | Tested / PASS |


## Review additions (2026-12-05)

| ID | Requirement / expected result | Printed page (PDF) | Implementation | Exact test / evidence | Status |
|---|---|---|---|---|---|
| R01 | Reject NaN/infinite timeout and noninteger/out-of-range port before binding | User §6,19 | mailserver/config.py: Config.__post_init__ | ConfigTests.test_invalid_numeric_settings | Implemented / Tested |
| R02 | Keep recognizable command type on unexpected internal failure, close socket | 8 (9) | mailserver/server.py: RequestHandler.handle | ErrorTests.test_internal_failure_isolated | Implemented / Tested |
| R03 | Reject malformed success payload, code and mismatched SEND UUID; close socket | 7–13 (8–14) | client/responses.py: validate_response; Client.request | ClientTests.test_malformed_success_closes | Implemented / Tested |
| R04 | Reject missing mail fields and string-valued read | 11–13 (12–14) | client/responses.py: _mail | ClientTests.test_malformed_mail_fields_close | Implemented / Tested |
| R05 | Ignore extra response fields; ordinary errors keep connection usable | 7–8 (8–9) | client/responses.py: validate_response | ClientTests.test_error_with_extra_fields_is_accepted | Implemented / Tested |
| R06 | Evidence runner must include failed subtests in CSV | User §16 | tests/run_tests.py: RecordedResult | RunnerTests.test_subtest_failure_is_recorded | Implemented / Tested |
| R07 | Run real image, two independent volumes, restart and direct reference client | 18–19 (19–20); user §19 | Dockerfile; docs/container_smoke.py | results/part1/container_smoke.txt | Tested |

The 90 original named test rows above remain covered. Five additional test
methods are included in the current CSV (R02 strengthens an existing test).
Direct client-to-reference checks do not test HELLO, RELAY, DNS or attachment
interoperability. Peer-state tests are injected state tests until Part 2 exists.


## Second review (2026-12-06)

| ID | Requirement / expected result | Source | Owner | Exact tests | Status |
|---|---|---|---|---|---|
| R08 | Retry preserves original sender, endpoint and immutable content | User §8,11; PDF 11 (12) | Client.send/retry/pending | ClientTests.test_retry_requires_original_login, test_retry_rejects_different_server, test_pending_snapshot_cannot_be_overwritten | Implemented / Tested |
| R09 | Client rejects nonfinite/invalid socket settings | User §11 | Client.__init__ | ClientTests.test_invalid_client_timeout | Implemented / Tested |
| R10 | No successful attachment FETCH without transport, no JSON inside file bytes | User §14; PDF 15–16 (16–17) | Storage.fetch; RequestHandler.handle | ExtensionTests.test_fetch_without_attachment_transport_fails_before_success, test_fetch_transfer_failure_closes_without_json_in_file | Implemented / Tested with injected extension |
| R11 | Unexpected SEND failure retains command/UUID and closes TCP | PDF 8,11 (9,12) | RequestHandler.handle | ErrorTests.test_internal_send_failure_keeps_message_id | Implemented / Tested |
| R12 | Oversized LIST returns 451, connection and mailbox remain usable | User §5,9; framing bound PDF 7 (8) | Dispatcher.handle | MailTests.test_oversized_list_returns_error_and_preserves_connection | Tested |
| R13 | Concurrent conflicting UUID contents commit exactly once | PDF 11 (12); user §12 | Storage.deliver | ConcurrencyTests.test_conflicting_delivery_race | Tested |

Nine additional tests bring the current suite to 104 methods. The attachment
checks simulate an installed extension or a restored Part 3 database; they do not
claim file-transfer functionality. Failure evidence against the previous commit
is retained separately under results/part1/review_before_fixes.txt.
