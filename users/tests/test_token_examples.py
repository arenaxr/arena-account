"""docs/mqtt-v1.md and docs/mqtt-v2.md must show the tokens the code issues now.

users/token_examples.py generates both docs. When this test fails, a change altered the tokens or
the examples: run `python3 manage.py token_examples`, read the doc diff as the permission change
it is, and commit the docs with the code.
"""

from django.test import TestCase

from users import token_examples


class TokenExampleDocsTests(TestCase):
    def test_docs_match_the_tokens_the_code_issues(self):
        stale = token_examples.stale_docs(token_examples.render_docs())
        for path, diff in stale.items():
            with self.subTest(doc=path.name):
                self.fail(
                    f"docs/{path.name} differs from the tokens the code issues now."
                    f" Run `{token_examples.COMMAND}` and commit the result.\n{diff}"
                )

    def test_describe_duration(self):
        cases = {
            30 * 24 * 3600: "30 days",
            24 * 3600 - 0.4: "1 day",
            6 * 3600: "6 hours",
            60: "1 minute",
            90 * 60: "90 minutes",
        }
        for seconds, expected in cases.items():
            with self.subTest(seconds=seconds):
                self.assertEqual(token_examples._describe_duration(seconds), expected)
