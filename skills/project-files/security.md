# SECURITY.md

The file holds the project's [threat model](https://cheatsheetseries.owasp.org/cheatsheets/Threat_Modeling_Cheat_Sheet.html): the attacks to expect and the response to each. Use these headings, in this order:

```markdown
# Security

## Threat model

### Assets

### Trust boundaries

### Threats

### Accepted risks
```

- **Assets:** the data, the money and the abilities an attacker would want, each with the place that holds it.
- **Trust boundaries:** the points where input from an untrusted person or service enters, and the people and services the code trusts.
- **Threats:** a table with each threat, its response and the code or the setting behind that response. Find the threats by going through each trust boundary with STRIDE (spoofing, tampering, repudiation, information disclosure, denial of service, elevation of privilege).
- **Accepted risks:** the threats left without a response, each with the user's reason.

Rules for the content:

- Check each response in the code before you write it: later sessions take the file as proof that the protection exists.
- Open an issue for each missing protection, in a private place when the repository is public.
- Propose a risk to accept and wait for the user's answer: the user alone accepts a risk.

## Public repository

GitHub shows `SECURITY.md` to visitors as the security policy, the page on reporting a vulnerability. `gh repo view --json visibility` prints the repository's visibility.

- Open the file with a section `## Reporting a vulnerability`, above the threat model: a private channel, such as GitHub's private vulnerability reporting, and the versions that get fixes when the project maintains several.
- Ask the user for the channel.
- Keep open weaknesses, secrets, internal addresses and customers' names out of the file: attackers read it too.
- Leave an existing policy in its file. With the policy in `.github/SECURITY.md`, the root file holds the threat model alone, since GitHub looks in `.github/` [before the root](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file).
