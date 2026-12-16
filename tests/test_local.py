"""Local startup must stay private and default to no real email."""

import base64
import os
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

import run
import server


class TestLocalStartup(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt" and shutil.which("powershell.exe"), "Windows PowerShell")
    def test_task_principal_guard_resolves_accounts_to_the_current_user_sid(self):
        root = Path(__file__).resolve().parents[1]
        script = r"""
$ErrorActionPreference = 'Stop'
. (Join-Path $PWD.Path 'tools/task_identity.ps1')
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
foreach ($name in @($identity.Name, $identity.User.Value)) {
    if (-not (Test-TaskPrincipalIsCurrentUser $name)) { throw 'Equivalent identity rejected' }
}
$shortName = ($identity.Name -split '\\')[-1]
$shortMatches = $false
try {
    $shortSid = [Security.Principal.NTAccount]::new($shortName).Translate(
        [Security.Principal.SecurityIdentifier]
    )
    $shortMatches = $shortSid.Equals($identity.User)
} catch { }
if ((Test-TaskPrincipalIsCurrentUser $shortName) -ne $shortMatches) {
    throw 'Unqualified account was not checked by resolved SID'
}
foreach ($name in @('', 'S-1-5-not-a-sid', 'S-1-5-21-0-0-0-31234', ('.\' + [Guid]::NewGuid()))) {
    if (Test-TaskPrincipalIsCurrentUser $name) { throw 'Different or unresolved identity accepted' }
}
"""
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-EncodedCommand",
                base64.b64encode(script.encode("utf-16-le")).decode("ascii"),
            ],
            cwd=root,
            capture_output=True,
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="backslashreplace"))

    def test_dashboard_sign_in_task_is_private_and_battery_available(self):
        script = Path(__file__).parents[1] / "tools" / "local_dashboard.ps1"
        content = script.read_text(encoding="utf-8")
        self.assertIn("-AllowStartIfOnBatteries", content)
        self.assertIn("-DontStopIfGoingOnBatteries", content)
        self.assertIn("-RunLevel Limited", content)
        self.assertIn("127.0.0.1:8787", content)

    def test_local_startup_defaults_mail_off(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(run, "load_env"),
            patch.object(server, "main") as start,
        ):
            run.main()
            self.assertEqual(os.environ["EMAIL_DELIVERY_ENABLED"], "false")
            start.assert_called_once()

    def test_local_startup_rejects_public_bind(self):
        for host in ("0.0.0.0", "::", "192.168.1.8", "example.org"):
            with (
                self.subTest(host=host),
                patch.dict(os.environ, {"HOST": host}, clear=True),
                patch.object(run, "load_env"),
                patch.object(server, "main") as start,
            ):
                with self.assertRaisesRegex(ValueError, "loopback"):
                    run.main()
                start.assert_not_called()

    def test_local_startup_preserves_existing_secrets(self):
        values = {
            "HOST": "127.0.0.1",
            "ADMIN_PASSWORD": "existing-test-only",
            "SESSION_SECRET": "existing-test-only-secret",
        }
        with (
            patch.dict(os.environ, values, clear=True),
            patch.object(run, "load_env"),
            patch.object(server, "main"),
        ):
            run.main()
            self.assertEqual(os.environ["ADMIN_PASSWORD"], values["ADMIN_PASSWORD"])
            self.assertEqual(os.environ["SESSION_SECRET"], values["SESSION_SECRET"])
