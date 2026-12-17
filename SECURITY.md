# Security policy

Report vulnerabilities privately through [GitHub security advisories](https://github.com/w21180239/realrecording/security/advisories/new), not in a public issue.

A flow file is a program. It runs in the container with the files it names and with network access, so read a flow from somebody else before you run it. With `--real-desktop` it runs on your PC with your rights.

Relevant reports include a way for a flow or a recorded page to reach files on the host that the flow does not name, to write outside the `--out` folder, to start the real-desktop mode without `--real-desktop`, or to keep running after `realrec` has ended.

Only the latest release is supported. Expect a first reply within a week.
