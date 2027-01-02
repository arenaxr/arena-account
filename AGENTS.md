# Agent Guide

Orientation for agents (and humans) working in this repo. Detailed docs live in the files below — this file is just the index.

## Start here
- [README.md](README.md) — what arena-account is: Django user account management and authentication for the ARENA.
- [REQUIREMENTS.md](REQUIREMENTS.md) — machine- and human-readable reference for features, architecture, and source layout.

## Conventions & development rules
- [CONTRIBUTING.md](CONTRIBUTING.md) — mandatory rules for all contributors, **including agents**: dependency pinning, development rules.
- Stacks never run [arena_account/settings.py](arena_account/settings.py): arena-services-docker mounts its own copy, rendered from `conf-templates/account-settings.py.tmpl` in that repo. Every change to `settings.py` needs the same change there. See [CONTRIBUTING.md](CONTRIBUTING.md#settings-and-the-deployment-template).

## Tests
- `HOSTNAME=localhost python3 manage.py test` — the full suite (SQLite only; no MongoDB or Docker stack needed). `HOSTNAME` is mandatory, and a swallowed 30s MongoDB timeout at startup is expected.
- [users/tests/](users/tests/) — one module per area: MQTT tokens, MQTT topic matching, MQTT topic cleanup and building, token example docs, models, middleware, template tags, utils, health. Only `test_health`, `test_mqtt_token` and `test_token_examples` touch a database; the other six run in under a second each.
- [CONTRIBUTING.md](CONTRIBUTING.md) — setup, and how to run a single module or single test.

## MQTT authentication
- [docs/mqtt-v1.md](docs/mqtt-v1.md) — sample MQTT JWT topic permissions v1 (deprecated; no longer issued).
- [docs/mqtt-v2.md](docs/mqtt-v2.md) — sample MQTT JWT topic permissions v2.
- Both docs are generated from [users/token_examples.py](users/token_examples.py): never edit them by hand. After a change to token output, run `python3 manage.py token_examples` and commit the doc diff with the code; `test_token_examples` fails until you do. See [CONTRIBUTING.md](CONTRIBUTING.md#token-examples-in-the-docs).

## Release history
- [CHANGELOG.md](CHANGELOG.md) — generated release history (release-please; Conventional Commits).
