# Source review and scope

- `minimail.pdf`: all 29 physical pages read, with full sections 5–6 checked
  against request/response field names and all ten codes. Printed page N is
  physical page N+1. The SEND example was also visually rendered and inspected.
- `MiniMail_Paria_Part1.zip`: reviewed source baseline, not a new implementation
  authored during this audit. Its old test evidence was not reused as new results.
- Supplied standalone `part1_requirements.md` and `architecture_fa.md`: reviewed
  alongside the ZIP versions and revised in `docs/` to match this execution.
- Kurose/Ross 8th edition: section 2.7.2, particularly printed 163–164
  (physical 191–192), supports separate accepted TCP sockets and ordered bytes.
  The educational example is not used as a replacement for MiniMail framing.
- NET-Ch2: physical 29–30 discuss plain TCP and TLS; the guide distinguishes
  hashed passwords at rest from unencrypted protocol traffic.
- NET-Ch1 (72 pages) and NS01 (94 pages): inventoried and searched as supplemental
  introductory material. They do not define MiniMail wire behavior. No claim is
  made to have exhaustively reviewed the textbook or all supplementary slides.
- `minimail-reference-1.0.tar.gz`: loaded unchanged into Docker; amd64 image.
  Direct client local-text-mail compatibility tested. No source was extracted
  from the image and no DNS/relay/file transport implementation was borrowed.

## Authority and scope

The user's requested work is Part 1 plus explicit extension contracts. Attached
course material defines the wire contract and describes later team tasks; those
later sections are dependencies, not authorization to implement teammates' work.
No external libraries are required by the delivered application or tests.

The repository was Public when inspected. The user explicitly requested that it
remain Public, despite the PDF's private-submission requirement. Visibility was
not changed. The first review preserved main and delivered `paria/part1`. The user subsequently
merged it through PR #3. The second review starts from that updated main and
preserves the user's README title edit.
