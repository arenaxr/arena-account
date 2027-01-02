# Contributing to ARENA Account

The general Contribution Guide for all ARENA projects can be found [here](https://docs.arenaxr.org/content/contributing.html).

This document covers **development rules and conventions** specific to this repository. These rules are mandatory for all contributors, including automated/agentic coding tools.

## Development Rules

### 1. Dependencies — Pin All Versions

**All dependencies must use exact, pegged versions** (no `^`, `~`, or `*` ranges). This prevents version drift across environments and ensures reproducible builds for security.

**Dependency rollups.** Title a PR that updates dependencies the software ships with, such as a monthly rollup, `fix(deps): ...` (for example `fix(deps): roll up the December dependency updates`), and give its commit the same subject. release-please leaves `chore` and `build` commits out of the changelog and opens no release PR for them, so a `chore(deps):` rollup never gets released. Keep `chore(deps):` for updates that ship nothing, such as development, test or CI tooling.

## Local Development

To develop the `arena-account` locally:
1. Run `init-config.sh` in the parent `arena-services-docker` directory to generate the required `.env` secrets and configuration files.
2. Start the local stack using `docker-compose -f docker-compose.localdev.yaml up -d arena-account`
3. The Django source folder is mounted via the localdev compose file. For testing or migrations, you can exec into the container and use `manage.py`.

That container route is what you want for migrations against the live stack. For the unit test suite you do not need the stack at all — see [Testing](#testing) below for the standalone route.

## Settings and the deployment template

No ARENA stack runs this repo's `arena_account/settings.py`, not even localdev. [arena-services-docker](https://github.com/arenaxr/arena-services-docker) renders its own copy from [`conf-templates/account-settings.py.tmpl`](https://github.com/arenaxr/arena-services-docker/blob/master/conf-templates/account-settings.py.tmpl) and mounts it over `arena_account/settings.py`. A change to `settings.py` does nothing in a stack until the template has it too.

So when you change `settings.py`, open a PR in arena-services-docker that makes the same change to the template. Keep the template's deployment values:

- `ALLOWED_HOSTS` ends with `$HOSTNAMES_LIST`, the stack's hostnames.
- `DEBUG` is `False`.
- `MQTT_TOKEN_PRIVKEY` is the key path inside the container.
- `ACCOUNT_DEFAULT_HTTP_PROTOCOL` is `"https"`.
- The database is in `db/`, where the stack mounts the account data.
- `PUBSUB` takes the MQTT host and realm from `${HOSTNAME}` and `${ARENA_REALM}`.

`init-config.sh` renders the template with `envsubst`, so a `$` in it starts a variable name; write a literal `$` as `${ESC}`. A server gets the new template the next time `init.sh` runs there.

## Testing

The Django test suite runs standalone — it uses a throwaway SQLite database and needs neither the `arena-services-docker` stack nor MongoDB. Run it before committing; CI runs the same command on every PR and push to `main`.

```sh
python3.12 -m venv env && . env/bin/activate   # Django 6.0 needs 3.12 or newer; CI runs 3.14
pip install -r requirements.txt
HOSTNAME=localhost python3 manage.py test
```

`HOSTNAME` is mandatory: `users/startup.py` stores it as the `django_site` name, and without it the test database migration fails with `IntegrityError: NOT NULL constraint failed: django_site.name`. Putting `HOSTNAME=localhost` in your local `.env` also works, since `manage.py` calls `load_dotenv()` — but `make test` sets neither, so use one or the other.

The tests take about 10s, yet the run takes about 40s. `post_migrate` calls `get_persist_db()`, which waits out a 30s MongoDB server-selection timeout and prints:

```
arena_persist: connecting...
arena_persist: error: mongodb:27017: [Errno -2] Name or service not known ... Timeout: 30s
```

The exact error text varies with your resolver: a host that cannot resolve `mongodb` reports `Name or service not known`, one that resolves it reports a refused connection. Either way, outside the Docker stack this is expected — `users/persist_db.py` catches it and the suite still reports `OK`. `Error: keyfile not found` and `Service Unavailable: /user/health` in the output are expected too.

To narrow while iterating:

```sh
HOSTNAME=localhost python3 manage.py test users.tests.test_mqtt_match
HOSTNAME=localhost python3 manage.py test users.tests.test_utils.ParsePersistDateTests.test_iso_string_with_zulu_suffix
```

Only three of the nine modules are database-backed: `test_health`, `test_mqtt_token` and `test_token_examples`, the only three that use Django's `TestCase`. Every other module — `test_middleware`, `test_models`, `test_mqtt_match`, `test_mqtt_topics`, `test_templatetags`, `test_utils` — uses `SimpleTestCase` or plain `unittest.TestCase`, so the runner skips test-database creation altogether: each finishes in under a second and never waits on MongoDB. The three database-backed modules each take 30 to 40s on their own, almost all of it that wait.

## Token examples in the docs

[docs/mqtt-v1.md](docs/mqtt-v1.md) and [docs/mqtt-v2.md](docs/mqtt-v2.md) show the tokens this service issues under several conditions. They are generated from the examples in [users/token_examples.py](users/token_examples.py), so do not edit them by hand. `users/tests/test_token_examples.py` fails when a change alters the tokens the code issues. After such a change:

```sh
python3 manage.py token_examples          # rewrites both docs in a few seconds, without the MongoDB wait
python3 manage.py token_examples --check  # changes nothing; fails if a doc is out of date
```

Read the doc diff as the permission change it is, and commit it with the code. `make token-docs` runs the same command. Neither needs `HOSTNAME` or `SECRET_KEY`.

v2 tokens are requested the way clients request them, through `POST /user/v2/mqtt_auth` and the device page, with the random session number fixed. `/user/mqtt_auth` refuses v1 requests, so the v1 doc calls the remaining v1 code directly.

- To show a new condition, add an `Example` to a section in `users/token_examples.py`, or a user, scene or grant to `create_world()`.
- To show a new kind of token, add a `Section` to `V2_SECTIONS` and have `_request_v2()` request that token the way its client does.

Then run the command and commit the docs.

## Code Style
- Follow standard Python formatting guidelines (`black` and `PEP 8`).
- Ensure all HTTP handlers return standard JSON payloads.

The `arena-account` uses [Release Please](https://github.com/googleapis/release-please) to automate CHANGELOG generation and semantic versioning. Your PR titles *must* follow Conventional Commit standards (e.g., `feat:`, `fix:`, `chore:`).

> [!CAUTION]
> **Never use `BREAKING CHANGE` in commit/PR bodies or the `!` suffix on commit/PR types (e.g., `feat!:`, `fix!:`).** These tokens cause release-please to automatically bump the major version. Major version increments are reserved for the maintainer's explicit decision — contributors and agents do not decide what constitutes a breaking change for semver purposes.

> [!IMPORTANT]
> **Issue and PR References in Commit & PR Messages:**
> Only use `#NN` notation in commit messages, PR titles, and PR descriptions if they correspond to actual GitHub issues or pull requests. Do **not** use `#NN` notation for internal enumerations of planning docs or triage items (e.g., use `Task NN` or plain text instead), as this creates erroneous links and may result in unintended automatic actions.

> [!IMPORTANT]
> **No emoji in documentation, code comments, commit messages, or GitHub issue/PR titles and descriptions.**
> Write plain text. Emoji render inconsistently across editors, terminals, diffs, and generated release notes, and add nothing a plain word does not. This applies to all contributors, including automated/agentic coding tools. Icons in the software's own user interface are fine, but they must follow the project's existing conventions for UI icons.


## CI & Dependency Management Conventions
- **GitHub Actions Tag SHA Pinning**: All GitHub Action references in `.github/workflows/` MUST be pinned to the exact commit SHA of the official release tag (e.g., `uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0`).
- **Inline Version Comments**: The inline comment next to the SHA MUST specify the exact tag version used. This enables Dependabot to recognize the release version, generate human-readable SemVer PR titles (`from X.Y.Z to A.B.C`), and automatically update version comments during upgrades.