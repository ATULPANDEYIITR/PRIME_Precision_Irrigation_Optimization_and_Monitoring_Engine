# Security policy

## Supported version

The current repository default branch is the supported development line.

## Reporting a vulnerability

Please do not publish credentials, personal data or exploit details in a public issue. Use GitHub's private vulnerability reporting feature when it is enabled for this repository, or contact the repository owner through a private channel.

## Operational guidance

- Keep the service bound to localhost unless a trusted network boundary is in place.
- Do not expose the unauthenticated API directly to the public internet.
- Use TLS and authentication at a reverse proxy or gateway for shared deployments.
- Do not commit .env files, credentials, field records or private sensor data.
- Treat recommendations as estimates and verify them against field measurements and local agronomic guidance.

## Operational data handling

- Request correlation uses a validated `X-Request-ID` value or a generated random identifier.
- Routine access logs record only a bounded HTTP method, normalized route, response status and request ID.
- Raw request targets and query strings are not copied into routine access logs.
- The Prometheus endpoint uses a fixed route allow-list and does not expose request bodies, field names or query-string values.
- Metrics are in-memory process data. Restrict `/api/metrics` to trusted monitoring systems and keep the unauthenticated API on localhost or behind a trusted, authenticated reverse proxy.
