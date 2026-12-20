import json
import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

API_DIR = Path(__file__).resolve().parent.parent

# Setting name: environment variable.
SECRETS = {
    "SECRET_KEY": "DJANGO_SECRET_KEY",
    "DB_PASSWORD": "DB_PASSWORD",
    "MANAGER_PASSWORD": "MANAGER_PASSWORD",
    "PSP_WEBHOOK_SECRET": "PSP_WEBHOOK_SECRET",
    "ENCRYPTION_KEY": "ENCRYPTION_KEY",
}

# Prints the secrets as the settings read them.
READ_SECRETS = """
import json
from config import settings
print(json.dumps({
    "SECRET_KEY": settings.SECRET_KEY,
    "DB_PASSWORD": settings.DATABASES["default"]["PASSWORD"],
    "MANAGER_PASSWORD": settings.MANAGER_PASSWORD,
    "PSP_WEBHOOK_SECRET": settings.PSP_WEBHOOK_SECRET,
    "ENCRYPTION_KEY": settings.ENCRYPTION_KEY,
}))
"""


def load_settings(**env):
    """Imports the settings in a fresh process: they are read once, at import."""
    unset = {*SECRETS.values(), "DEMO"}
    clean = {key: value for key, value in os.environ.items() if key not in unset}
    return subprocess.run(
        [sys.executable, "-c", READ_SECRETS],
        cwd=API_DIR,
        env=clean | env,
        capture_output=True,
        text=True,
    )


class SecretsTest(SimpleTestCase):
    def test_each_secret_is_required(self):
        # Empty, as Compose passes an unset one.
        for name in SECRETS.values():
            others = {other: "set" for other in SECRETS.values() if other != name}
            with self.subTest(name):
                result = load_settings(**others, **{name: ""})

                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"{name} is not set", result.stderr)
                self.assertIn("DEMO=1", result.stderr)

    def test_demo_fills_in(self):
        result = load_settings(DEMO="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        values = json.loads(result.stdout)
        self.assertTrue(all(values.values()))

    def test_set_secrets_win(self):
        # Without DEMO, and with it: a real secret is never replaced.
        env = {variable: f"real-{variable}" for variable in SECRETS.values()}
        for demo in ["", "1"]:
            with self.subTest(demo=demo):
                result = load_settings(**env, DEMO=demo)

                self.assertEqual(result.returncode, 0, result.stderr)
                expected = {name: f"real-{variable}" for name, variable in SECRETS.items()}
                self.assertEqual(json.loads(result.stdout), expected)
