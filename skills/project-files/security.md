# SECURITY.md

The file holds the project's [threat model](https://cheatsheetseries.owasp.org/cheatsheets/Threat_Modeling_Cheat_Sheet.html): the attacks to expect and the response to each. Use these headings, in this order:

```markdown
# Security

## Threat model

### Scope

### Assets

### Trust boundaries

### Threats

### Accepted risks
```

- **Scope:** the people who use the project, the place it runs, and the attackers who can reach it. Without a scope the agent assumes a public service under attack and adds protections nobody needs.
- **Assets:** the data, the money and the abilities an attacker would want, each with the place that holds it.
- **Trust boundaries:** the points where input from an untrusted person or service enters, and the people and services the code trusts.
- **Threats:** a table with each threat, its response and the code or the setting behind that response. Find the threats by going through each trust boundary with STRIDE (spoofing, tampering, repudiation, information disclosure, denial of service, elevation of privilege).
- **Accepted risks:** the threats left without a response, each with the user's reason and the protection to leave out: "No login: the app runs only on the shop's own computer."

Rules for the content:

- Check each response in the code before you write it: later sessions take the file as proof that the protection exists.
- Open an issue for each missing protection, in a private place when the repository is public.
- Propose a risk to accept and wait for the user's answer: the user alone accepts a risk.
- Review the scope and the accepted risks with the user when the project reaches new people or runs in a new place: a risk accepted on one computer is open to everyone from the day of the launch.

## Public repository

GitHub shows `SECURITY.md` to visitors as the security policy, the page on reporting a vulnerability. `gh repo view --json visibility` prints the repository's visibility.

- Open the file with a section `## Reporting a vulnerability`, above the threat model: a private channel, such as GitHub's private vulnerability reporting, and the versions that get fixes when the project maintains several.
- Ask the user for the channel.
- Keep secrets, internal addresses, customers' names and every weakness an attacker could use out of the file: attackers read it too.
- Record such a weakness in a private place, such as the tracker, also when the user accepts the risk. The file lists the accepted risks that give an attacker nothing.
- Leave an existing policy in its file. With the policy in `.github/SECURITY.md`, the root file holds the threat model alone, since GitHub looks in `.github/` [before the root](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file).
