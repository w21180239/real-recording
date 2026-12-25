# Security policy

Report vulnerabilities privately through [GitHub security advisories](https://github.com/PettingFishV/real-recording/security/advisories/new), not in a public issue.

A flow file is a program. It runs in the container with the files it names and with network access, so read a flow from somebody else before you run it. With `--real-desktop` it runs on your PC with your rights.

Relevant reports include a way for a flow or a recorded page to reach files on the host that the flow does not name, to write outside the `--out` folder, to start the real-desktop mode without `--real-desktop`, or to keep running after `realrec` has ended.

The promises of `realrec learn` ([LEARNING.md](./docs/en/LEARNING.md)) are in scope. Please report:

- any way to learn a key, a text or the order of keys from what it writes, prints or leaves behind after a crash
- anything from its data folder that reaches a network, the recorder container, `verdict.json`, a log or the clip folder, apart from the profile's name and numbers
- a way to start the recorder without the user's consent, or one in which it keeps running after `stop`, `pause` or `forget`
- another account of the same machine that can read the data folder without administrator rights

Only the latest release is supported. Expect a first reply within a week.
