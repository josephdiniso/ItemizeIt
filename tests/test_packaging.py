import os
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

LAUNCHER = Path(__file__).resolve().parent.parent / "packaging" / "launch.py"


class LauncherTest(unittest.TestCase):
    def test_defaults_to_web_app_and_preserves_cli_arguments(self):
        for arguments, expected in [([], ["serve"]), (["--db", "custom.db", "statements"],
                                                      ["--db", "custom.db", "statements"])]:
            with self.subTest(arguments=arguments), patch.object(sys, "argv", ["ItemizeIt", *arguments]):
                with patch("itemizeit.cli.main", return_value=0) as main:
                    with self.assertRaises(SystemExit) as exit:
                        runpy.run_path(str(LAUNCHER), run_name="__main__")
                    self.assertEqual(exit.exception.code, 0)
                    main.assert_called_once_with(expected)

    def test_frozen_linux_does_not_export_bundled_library_paths(self):
        for original in [None, "/original/libraries"]:
            environment = {"LD_LIBRARY_PATH": "/bundled/libraries"}
            if original is not None:
                environment["LD_LIBRARY_PATH_ORIG"] = original
            with self.subTest(original=original), patch.dict(os.environ, environment, clear=True):
                with patch.object(sys, "frozen", True, create=True), patch.object(sys, "platform", "linux"):
                    with patch("itemizeit.cli.main", return_value=0):
                        with self.assertRaises(SystemExit):
                            runpy.run_path(str(LAUNCHER), run_name="__main__")
                        self.assertEqual(os.environ.get("LD_LIBRARY_PATH"), original)
