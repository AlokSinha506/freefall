import asyncio
import plistlib

import pytest

from freefall import mac_switch
from test_instant import NoNetwork, ack, client, send, until


@pytest.fixture
def apps(tmp_path, monkeypatch):
    for name, bundle in [("ChatGPT", "com.openai.codex"), ("Safari", "com.apple.Safari"), ("Notes", "com.apple.Notes")]:
        folder = tmp_path / f"{name}.app" / "Contents"
        folder.mkdir(parents=True)
        (folder / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": bundle}))
    monkeypatch.setattr(mac_switch, "_ROOTS", [tmp_path])


@pytest.mark.parametrize("phrase", [
    "Switch from Safari back to Codex.", "Take me back to codec screen.",
    "Switch back to Code X", "Open Codex", "Go back to ChatGPT", "Back to Codex",
])
def test_codex_alias(apps, phrase):
    intent = mac_switch.switch(phrase)
    assert (intent.text, intent.expected_bundle) == ("ChatGPT", "com.openai.codex")


@pytest.mark.parametrize("phrase", [
    "Switch to /tmp/app", "Open Safari and send a message", "Switch to safari.com",
    "Switch to Safari\npress return", "Switch to something unknown", "Type exactly switch to Notes",
])
def test_non_switches(apps, phrase):
    assert mac_switch.switch(phrase) is None


def test_verify_activation_before_speaking(apps, monkeypatch):
    NoNetwork(monkeypatch)

    async def run():
        async with client("drive", decider="local") as (ws, s):
            await s.create(dict(client="Freefall.app/0.3", modes=["drive"], mode="drive",
                                drive_consent=True, capture="screen"))
            await send(ws, "client.state", frontmost_app="Safari", frontmost_bundle="com.apple.Safari")
            await s.listen(b"", transcript="Switch back to Codex.")
            cmd, = (await until(ws, "computer.commands"))["cmds"]
            assert cmd["line"] == 'open "ChatGPT"'
            await ack(ws, cmd)
            await asyncio.sleep(0.2)
            assert not s.job.done()
            await send(ws, "client.state", frontmost_app="ChatGPT", frontmost_bundle="com.openai.codex")
            assert (await until(ws, "say"))["text"] == "Done."
            await s.job

    asyncio.run(run())
