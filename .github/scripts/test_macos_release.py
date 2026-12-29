import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest


class MacReleaseTests(unittest.TestCase):
    workflows = Path(__file__).resolve().parents[1] / "workflows"
    build = (workflows / "flutter-build.yml").read_text().split("  build-for-macOS:\n")[1]

    def test_release_runner_choices(self):
        release = (self.workflows / "release.yml").read_text()
        options = re.findall(r"^          - (macos-.*)$", release, re.M)
        self.assertEqual(options, ["macos-26", "macos-26-intel"])
        self.assertIn("macos-runner: ${{ inputs.macos-runner }}", release)
        header = self.build.split("    steps:")[0]
        self.assertIn("needs: [generate-bridge]", header)
        self.assertIn("inputs.macos-runner || matrix.job.os", header)
        step = release.split("      - name: Validate macOS runner\n")[1].split("      - ")[0]
        script = textwrap.dedent(step.split("run: |\n")[1])
        for runner in options + ["", "self-hosted", "macos-26-xlarge"]:
            with self.subTest(runner=runner):
                result = subprocess.run(["bash", "-ec", script],
                                        env=dict(os.environ, MACOS_RUNNER=runner))
                self.assertEqual(result.returncode == 0, runner in options)

    @unittest.skipUnless(sys.platform == "darwin", "requires Apple clang and lipo")
    def test_arm64_package_rejects_mixed_architectures(self):
        step = self.build.split("      - name: Verify Apple Silicon binaries\n")[1].split("      - name:")[0]
        script = textwrap.dedent(step.split("run: |\n")[1])
        with tempfile.TemporaryDirectory() as root:
            app = Path(root) / "flutter/build/macos/Build/Products/Release/RustDesk.app/Contents"
            for arch in ["arm64", "x86_64"]:
                subprocess.run(["clang", "-arch", arch, "-c", "-x", "c", "-", "-o", arch],
                               input=b"int main(void) { return 0; }", cwd=root, check=True)
            files = [app / path for path in ("MacOS/RustDesk", "MacOS/service", "Frameworks/liblibrustdesk.dylib")]
            for path in files:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.symlink_to(Path(root) / "arm64")
            subprocess.run(["bash", "-ec", script], cwd=root, check=True)
            for path in files:
                path.unlink()
                path.symlink_to(Path(root) / "x86_64")
                self.assertNotEqual(subprocess.run(["bash", "-ec", script], cwd=root).returncode, 0)
                path.unlink()
                path.symlink_to(Path(root) / "arm64")
