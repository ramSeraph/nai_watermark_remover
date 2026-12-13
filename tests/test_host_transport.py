import runpy
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

WRAPPER = runpy.run_path(str(Path(__file__).resolve().parents[1] / "build-host"))


class HostTransportTests(unittest.TestCase):
    def setUp(self):
        self.config = dict(
            host="builder@example.test",
            key="/tmp/a key",
            root="/build workspace",
            code="code",
            venv=".venv",
        )

    def test_run_quotes_every_argument_and_preserves_stdin(self):
        args = ["python", "-c", 'print("$HOME; `false`")', "a b", "quote'foo"]
        command = WRAPPER["run_command"](self.config, args)
        self.assertIn("-T", command)
        self.assertEqual(command[-2], self.config["host"])
        self.assertEqual(shlex.split(command[-1].split(" && exec ", 1)[1]), args)
        self.assertIn("cd '/build workspace/code'", command[-1])

    def test_tunnel_binds_only_loopback_and_fails_on_port_conflict(self):
        command = WRAPPER["tunnel_command"](self.config, 8767, 8768, True)
        self.assertIn("127.0.0.1:8767:127.0.0.1:8768", command)
        self.assertIn("ExitOnForwardFailure=yes", command)
        self.assertIn("-N", command)
        self.assertIn("-f", command)
        self.assertEqual(command[-1], self.config["host"])
        with self.assertRaises(ValueError):
            WRAPPER["tunnel_command"](self.config, 0, 8768)

    def test_transfers_are_rooted_and_sync_excludes_private_data(self):
        command = WRAPPER["transfer_command"](self.config, "sync", [], "")
        self.assertIn("--exclude=.local/", command)
        self.assertIn("--exclude=*", command)
        self.assertIn("--rsync-path=mkdir -p -- '/build workspace/code/' && exec rsync", command)
        self.assertNotIn("--delete", command)
        self.assertEqual(command[-1], "builder@example.test:'/build workspace/code/'")
        for path in ("../escape", "/absolute", "code/../../escape"):
            with self.assertRaisesRegex(ValueError, "configured build root"):
                WRAPPER["remote_path"](self.config, path)
        with self.assertRaisesRegex(ValueError, "Private connection"):
            WRAPPER["transfer_command"](
                self.config,
                "push",
                [str(Path(WRAPPER["HERE"]) / ".local/build-host.json")],
                "code/",
            )

    @unittest.skipUnless(shutil.which("rsync"), "rsync is required")
    def test_sync_copies_package_and_template_without_data_or_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            destination.mkdir()
            wanted = [
                "build-host",
                "pyproject.toml",
                "uv.lock",
                "LICENSE",
                "README.md",
                "src/nai_watermark_remover/core.py",
                "src/nai_watermark_remover/cli.py",
                "src/nai_watermark_remover/data/profile.json",
                "src/nai_watermark_remover/data/template.png",
                "tests/test_host_transport.py",
                ".python-version",
            ]
            excluded = [
                "data/report.json",
                "inputs/scan.pdf",
                "output/scan.cleaned.png",
                "cleaned/report.json",
                "research/prototype.py",
                "scratch/experiment.py",
                ".local/build-host.json",
                ".aws/config.json",
                ".venv/lib/module.py",
                "__pycache__/module.pyc",
                "scan.tif",
                "scan.pdf",
                "scan.jpg",
                "src/nai_watermark_remover/data/extra.png",
                "dist/package.whl",
                "build/temp.py",
                "export/bounds.geojson",
                "graphify-out/graph.json",
                "node_modules/library/index.js",
            ]
            for name in wanted + excluded:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name)
            # Exercise the actual rsync filters through a local transfer.
            with patch.dict(WRAPPER["transfer_command"].__globals__, HERE=source):
                command = WRAPPER["transfer_command"](self.config, "sync", [], "")
            command[-1] = str(destination) + "/"
            subprocess.run(command, check=True, capture_output=True, text=True)
            actual = {
                p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()
            }
            self.assertEqual(actual, set(wanted))


if __name__ == "__main__":
    unittest.main()
