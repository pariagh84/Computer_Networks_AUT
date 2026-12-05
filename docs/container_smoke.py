"""Exercise running A/B/reference containers without implementing relay or DNS.

Requires the three containers/ports documented in README. Uses unique accounts.
Only restarts the explicitly named A container; volumes are retained.
"""
import argparse
import json
import subprocess
import time
import uuid

from client.client import Client


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--a-container", default="minimail-paria-a")
    parser.add_argument("--a-port", type=int, default=12525)
    parser.add_argument("--b-port", type=int, default=12526)
    parser.add_argument("--reference-port", type=int, default=12527)
    args = parser.parse_args()
    token = uuid.uuid4().hex[:12]
    clients = []

    def connect(port):
        c = Client("127.0.0.1", port)
        c.connect()
        clients.append(c)
        return c

    def check(label, reply, code=200):
        print(label, json.dumps(reply, ensure_ascii=False), flush=True)
        assert reply["code"] == code, label
        return reply

    def lifecycle(port, domain):
        alice, bob = connect(port), connect(port)
        a, b = "alice_" + token, "bob_" + token
        check(domain + " REGISTER Alice", alice.register(a, "test-pass"))
        check(domain + " REGISTER Bob", bob.register(b, "test-pass"))
        check(domain + " duplicate", alice.register(a, "test-pass"), 409)
        check(domain + " bad login", alice.login(a, "wrong"), 401)
        check(domain + " Alice login", alice.login(a, "test-pass"))
        check(domain + " Bob login", bob.login(b, "test-pass"))
        draft = alice.new_mail(b + "@" + domain, "سلام", "Persian متن")
        check(domain + " SEND", alice.send(draft))
        check(domain + " duplicate SEND", alice.send(draft))
        inbox = check(domain + " LIST", bob.list_messages())["messages"]
        assert len(inbox) == 1 and inbox[0]["read"] is False
        check(domain + " unauthorized FETCH", alice.fetch(draft["msg_id"]), 404)
        mail = check(domain + " FETCH", bob.fetch(draft["msg_id"]))["mail"]
        assert mail["body"] == draft["body"] and mail["read"] is True
        check(domain + " DELETE", bob.delete(draft["msg_id"]))
        check(domain + " absent FETCH", bob.fetch(draft["msg_id"]), 404)
        check(domain + " duplicate after DELETE", alice.send(draft))
        assert check(domain + " empty LIST", bob.list_messages())["messages"] == []
        saved = alice.new_mail(b + "@" + domain, "Persistent", "Saved body")
        check(domain + " persistent SEND", alice.send(saved))
        check(domain + " mark read", bob.fetch(saved["msg_id"]))
        return alice, bob, draft, saved

    try:
        alice, bob, deleted, saved = lifecycle(args.a_port, "a.test")
        other = connect(args.b_port)
        check("B isolated from A account", other.login("alice_" + token, "test-pass"), 401)
        lifecycle(args.b_port, "b.test")
        # Direct client-to-reference test ONLY: no cross-domain delivery claim.
        lifecycle(args.reference_port, "c.test")
        for c in clients:
            c.close()
        subprocess.run([args.docker, "restart", args.a_container], check=True)
        # Docker restart returns before the application is ready on Desktop.
        deadline = time.monotonic() + 10
        while True:
            probe = Client("127.0.0.1", args.a_port, timeout=1)
            try:
                probe.connect()
                if probe.quit()["code"] == 200:
                    break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
            finally:
                probe.close()
        bob = connect(args.a_port)
        check("Restart needs login", bob.list_messages(), 403)
        check("Restart retained account", bob.login("bob_" + token, "test-pass"))
        inbox = check("Restart retained mail and read", bob.list_messages())["messages"]
        assert len(inbox) == 1 and inbox[0]["read"] is True
        check("Restart retained deletion", bob.fetch(deleted["msg_id"]), 404)
        alice = connect(args.a_port)
        check("Restart Alice login", alice.login("alice_" + token, "test-pass"))
        check("Restart retained duplicate history", alice.send(deleted))
        assert len(bob.list_messages()["messages"]) == 1
        print("PASS: A/B local mail, isolation, restart persistence; direct reference client compatibility")
        print("NOT TESTED: inter-domain relay, DNS, attachments, packet loss")
    finally:
        for c in clients:
            c.close()


if __name__ == "__main__":
    main()
