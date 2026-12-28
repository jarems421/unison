"""Keys come from `.env`, and never replace one already set."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from unison.env_file import load_env


class EnvFileTests(unittest.TestCase):
    def test_keys_are_read_and_the_environment_wins(self) -> None:
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"SET": "kept"}, clear=True):
            path = Path(d) / ".env"
            load_env(path)  # a missing file is fine
            path.write_text("\ufeffKEY = \"a=b\"\n# NOTE=x\nEMPTY=\nSET=other\nnonsense\n", encoding="utf-8")
            load_env(path)
            self.assertEqual(dict(os.environ), {"KEY": "a=b", "SET": "kept"})


if __name__ == "__main__":
    unittest.main()
