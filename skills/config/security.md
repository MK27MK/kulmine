# SECURITY.md

The file holds the project's threat model under `# Security` and `## Threat model`, with these `###` headings in this order:

- **Scope:** the people who use the project, the place it runs, and the attackers who can reach it.
- **Assets:** the data, money and abilities an attacker would want, each with its storage location.
- **Trust boundaries:** the points where untrusted input enters, and the people and services the code trusts.
- **Threats:** a table of the STRIDE threats at each boundary, with the response and the code behind it.
- **Accepted risks:** the threats left without a response, each with the user's reason and the protection to leave out: "No login: the app runs only on the shop computer." The user alone accepts a risk.

Open an issue for each missing protection, and review scope and accepted risks with the user when the project reaches new people or a new place.

## Public repository

GitHub shows `SECURITY.md` to visitors as the security policy.

- Open the file with `## Reporting a vulnerability`, a private channel the user chose.
- Record in a private place, such as the tracker, every weakness an attacker could use, accepted risks included.
- Leave an existing policy in its file. With one in `.github/SECURITY.md`, which GitHub reads first, the root file holds the threat model alone.
