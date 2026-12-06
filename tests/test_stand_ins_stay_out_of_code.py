"""The stand-in names belong in prose and test data, never where an API or a shell expects its own word.

The privacy scrub (58c86189) replaced the owner's first name everywhere it appeared, and that name is also
a real word to two other programs: PowerShell's `Invoke-WebRequest -Uri` and the `uri` field of a Gemini
file upload. The Qwen installer then aborted on every Node-less Windows box and every Gemini voice clip
failed with "upload returned no file URI" - and the voice test had been scrubbed the same way, so it
agreed with the bug. This pins the installer's word.
"""
from taskuary import cliinstall


def test_the_powershell_installer_downloads_with_the_parameter_powershell_knows():
    cmd = cliinstall.powershell_installer('https://vendor.example/install.ps1')
    assert "Invoke-WebRequest -UseBasicParsing -Uri 'https://vendor.example/install.ps1'" in cmd

