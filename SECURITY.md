# Security policy

AlphaLens is a local, evidence-research prototype. It is not production
approved and does not claim a production security boundary or SLA.

## Reporting a vulnerability

Please do not open a public issue for a suspected credential leak, arbitrary
code execution path, path traversal, citation-integrity bypass, or access
control failure. Use GitHub private vulnerability reporting when it is
available for this repository, or contact the repository maintainer privately
through the account profile.

Include only the minimum reproduction details required to verify the problem.
Never include real API keys, passwords, private filings, or local `.env`
contents in a report.

## Supported version

Only the current `main` branch is supported. Historical milestone branches,
frozen evaluation artifacts, and rejected model candidates do not receive
security backports.

## Security boundary

- Docker Compose is intended for loopback-only local use.
- Elasticsearch security is disabled in the local Compose profile.
- Admin sessions are a bounded local control, not an enterprise identity
  system.
- Browser operations are typed and do not expose arbitrary SQL, Python, shell,
  browser, or network execution.
- `production_approved=false` remains an explicit project invariant.
