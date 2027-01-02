"""Rewrite docs/mqtt-v1.md and docs/mqtt-v2.md from the code. See users/token_examples.py."""

import os
from unittest import mock

from django.core.management.base import BaseCommand, CommandError
from django.test.runner import DiscoverRunner
from django.test.utils import setup_test_environment, teardown_test_environment


class Command(BaseCommand):
    help = "Rewrite the example tokens in docs/mqtt-v1.md and docs/mqtt-v2.md from the code."

    def add_arguments(self, parser):
        parser.add_argument(
            "--check",
            action="store_true",
            help="Change nothing; fail if a doc differs from what the code issues now.",
        )

    def handle(self, *args, **options):
        from users import token_examples

        # startup.py names the Site after HOSTNAME when the throwaway database is built
        os.environ.setdefault("HOSTNAME", "localhost")
        runner = DiscoverRunner(verbosity=0, interactive=False)
        setup_test_environment()
        try:
            # the startup hook connects to MongoDB, which the examples never read: skip its 30s wait
            with mock.patch("users.startup.get_persist_db"):
                old_config = runner.setup_databases()
            try:
                rendered = token_examples.render_docs()
            finally:
                runner.teardown_databases(old_config)
        finally:
            teardown_test_environment()

        stale = token_examples.stale_docs(rendered)
        if options["check"]:
            if stale:
                for diff in stale.values():
                    self.stdout.write(diff)
                names = ", ".join(path.name for path in stale)
                raise CommandError(f"Out of date: {names}. Run `{token_examples.COMMAND}`.")
            self.stdout.write("The token docs are up to date.")
            return
        for path in stale:
            path.write_text(rendered[path], encoding="utf-8")
            self.stdout.write(f"Updated docs/{path.name}")
        if not stale:
            self.stdout.write("The token docs are up to date.")
