# Contributing to Nexus Kernel

Start from main. Isolate one change per commit and identify the upstream commit and licence for any borrowed patch. Explain the failure being addressed and include a reproducible before-and-after check.

Run bash -n on each shell script and actionlint on workflow changes. For build changes include the Actions URL, source manifest, resolved configuration differences and first failing step. Label hardware evidence by model and firmware. Redact identifiers and keep private backups out of Git. See [testing](docs/TESTING.md).

## Issue triage and release evidence

Use the repository's bug/feature forms and pull request template. Follow the [maintainer guide](docs/MAINTAINER_GUIDE.md) for review and the [release checklist](docs/RELEASE_CHECKLIST.md) for candidate-specific gates. Never claim unrun physical tests or report unverified adoption. New original kernel-specific contributions should follow the [licensing scope](docs/LICENSING.md) and retain applicable upstream attribution.
