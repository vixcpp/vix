# Security Policy

Vix includes native code, process and network facilities, TLS and HTTP components, package acquisition, and distribution verification. A security report should identify the affected revision or release, the relevant platform and compiler, the observed behavior, and a minimal reproducer when one can be shared safely.

## Supported code

The active integration branch is `next`. Published release maintenance follows the [public maintenance policy](https://vixcpp.com/docs/project/maintenance/); a historical tag or archived development record is not by itself a maintenance promise. Until a new public distribution is announced, use its exact revision when reporting a problem. The [Downloads](https://vixcpp.com/downloads) page is the public entry point for release identity and verification information.

## Private reporting

Do not post exploit details, credentials, private keys, or sensitive user data in a public issue. Send a private report to **adastrablockchain@gmail.com** with `Vix security report` in the subject. Include the affected component, impact, reproduction conditions, and whether the issue has been disclosed elsewhere. The maintainers can then coordinate triage and a fix before public disclosure.

A vulnerability entirely within a third-party dependency should also be reported to that dependency's maintainers. If Vix's use or distribution of the dependency creates the exposure, report it to Vix as well.

Release archives, checksums, signatures, and trusted public keys are security material. A build or installer must not skip a required integrity check merely to make acquisition succeed. Never commit production private keys or tokens.
