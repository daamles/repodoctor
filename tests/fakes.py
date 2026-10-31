"""Fake credentials assembled at runtime.

The literals are split so that neither RepoDoctor (scanning its own repo) nor
GitHub push protection sees a complete secret in the source. None of these are
real or valid credentials.
"""

from __future__ import annotations


def _j(*parts: str) -> str:
    return "".join(parts)


AWS_KEY = _j("AK", "IA", "Z7QW3RTY5UIO9PLK")
GITHUB_TOKEN = _j("gh", "p_", "Zx81Kq0Lm2Nb4Vc6Xa9Sd7Fg5Hj3Kl1Qw0Er")
GITHUB_PAT = _j(
    "github", "_pat_", "11ABCDEFG0", "aZ9yX8wV7uT6sR5qP4oN3mL2kJ1iH0gF9eD8cB7aZ6yX5wV4uT3sR2qP1oN0"
)
STRIPE_KEY = _j("sk", "_live_", "51HqZx81Kq0Lm2Nb4Vc6Xa9S")
SLACK_TOKEN = _j("xo", "xb-", "123456789012-abcdEFGHijkl")
GOOGLE_KEY = _j("AI", "za", "SyD7f8g9H0j1K2l3M4n5O6p7Q8r9S0t1U2v")
ANTHROPIC_KEY = _j("sk", "-ant-", "api03-Zx81Kq0Lm2Nb4Vc6Xa9Sd7Fg5Hj3Kl1Qw0Er")
OPENAI_KEY = _j("sk", "-proj-", "Zx81Kq0Lm2Nb4Vc6Xa9Sd7Fg5Hj3Kl1Qw0ErTy")
JWT = _j(
    "ey",
    "JhbGciOiJIUzI1NiJ9",
    ".",
    "ey",
    "JzdWIiOiIxMjM0NTY3ODkwIn0",
    ".",
    "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
)
PRIVATE_KEY_HEADER = _j("-----BEGIN ", "RSA PRIVATE", " KEY-----")
DB_PASSWORD = _j("Hq7", "zP2xLw9")
DB_URL = _j("postgres", "://admin:", DB_PASSWORD, "@db.internal:5432/app")
GENERIC_PASSWORD = _j("S3c", "r3t!", "Pa55w0rdZ")
PASSWORD_KEY = _j("pass", "word")
API_KEY_NAME = _j("api", "_key")

TODO, FIXME, HACK, XXX = "TO" + "DO", "FIX" + "ME", "HA" + "CK", "XX" + "X"
