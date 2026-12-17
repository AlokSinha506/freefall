from urllib.parse import parse_qs, urlsplit

import pytest

from freefall import instant
from freefall.commands import parse_line


@pytest.mark.parametrize("app", ["Safari", "com.apple.Safari"])
@pytest.mark.parametrize("phrase", ["Open Safari and search for", "Open Safari, then search Google for"])
def test_single_open(app, phrase):
    query = 'red panda #facts &x="foo" + 1'
    intent = instant.safari_search(f"{phrase} {query}.", app)
    line, = instant.plan(intent, 1280, 800)
    command = parse_line(line)
    assert command.verb == "open"
    url = urlsplit(command.args["text"])
    assert (url.scheme, url.netloc, url.path) == ("https", "www.google.com", "/search")
    assert parse_qs(url.query) == {"q": [query]}


@pytest.mark.parametrize("app", [None, "Google Chrome", "Safari Helper", "TextEdit"])
def test_other_apps(app):
    assert instant.safari_search("Open Safari and search for red pandas", app) is None


@pytest.mark.parametrize("query", [".", "red pandas and send an email", "test\npress return", "x" * 500])
def test_ambiguous_search(query):
    assert instant.safari_search("Open Safari and search for " + query, "Safari") is None


@pytest.mark.parametrize("mode,reply", [("background", "Done."), ("dry-run", "Preview only. No action taken.")])
def test_spoken_search_replies_once_after_ack(monkeypatch, mode, reply):
    import asyncio

    from test_instant import NoNetwork, ack, client, until

    NoNetwork(monkeypatch)

    async def run():
        async with client(mode, decider="local") as (ws, s):
            await s.create(dict(client="Freefall.app/0.3", modes=[mode], mode=mode,
                                target_app="com.apple.Safari", capture="app"))
            await s.listen(b"", transcript="Open Safari and search for red panda facts.")
            cmd, = (await until(ws, "computer.commands"))["cmds"]
            assert cmd["line"] == 'open "https://www.google.com/search?q=red+panda+facts"'
            await ack(ws, cmd)
            assert (await until(ws, "say"))["text"] == reply
            await s.job
            await s.listen(b"", transcript="Search for...")
            assert "repeat" in (await until(ws, "say"))["text"]
            await s.listen(b"", transcript="[BLANK_AUDIO]")
            assert "repeat" in (await until(ws, "say"))["text"]

    asyncio.run(run())


def test_spoken_search_never_says_done_on_failure(monkeypatch):
    import asyncio

    from test_instant import NoNetwork, ack, client, until

    NoNetwork(monkeypatch)

    async def run():
        async with client("background", decider="local") as (ws, s):
            await s.create(dict(client="Freefall.app/0.3", modes=["background"], mode="background",
                                target_app="Safari", capture="app"))
            await s.listen(b"", transcript="Open Safari and search for red panda facts.")
            cmd, = (await until(ws, "computer.commands"))["cmds"]
            await ack(ws, cmd, ok=False, error="off_target_app")
            assert "couldn't finish" in (await until(ws, "say"))["text"]
            await s.job

    asyncio.run(run())


def test_ready_requires_accepted_frame_and_does_not_repeat():
    import asyncio

    from test_instant import client, frame, send, until

    async def run():
        async with client("background", decider="local") as (ws, s):
            await s.create(dict(client="Freefall.app/0.3", modes=["background"], mode="background",
                                target_app="Safari", capture="app"))
            await send(ws, "media.frame.meta", seq=30)
            await ws.send(frame(31))
            await send(ws, "media.frame.meta", seq=31)
            assert (await until(ws, "say"))["text"] == "Ready."
            await ws.send(frame(32))
            await send(ws, "media.frame.meta", seq=32)
            await send(ws, "input.audio.end")
            assert "Hold the talk keys" in (await until(ws, "say"))["text"]

    asyncio.run(run())


def test_safari_clarification():
    assert "quit Safari" in instant.safari_clarification("Close Safari.")
    assert "close this tab" in instant.safari_clarification("Close the browser you just opened.")
    assert "Private mode" in instant.safari_clarification("Take me back to codec screen.")
    assert instant.safari_clarification("Open Safari and search for red pandas.") is None
    assert instant.safari_clarification("Open notes.example.com") is None


@pytest.mark.parametrize("spoken", ["Quit Safari.", "Close this tab."])
def test_safari_close_requires_confirmation(monkeypatch, spoken):
    import asyncio

    from test_instant import NoNetwork, client, send, until
    from brain_host import as_brain_host

    as_brain_host(monkeypatch, "macos")
    NoNetwork(monkeypatch)

    async def run():
        async with client("background", decider="local") as (ws, s):
            await s.create(dict(client="Freefall.app/0.3", modes=["background"], mode="background",
                                target_app="Safari", capture="app"))
            await s.listen(b"", transcript=spoken)
            req = await until(ws, "confirm.request")
            await send(ws, "confirm.reply", confirm_id=req["confirm_id"], approved=False)
            await asyncio.wait_for(s.job, 2)
            assert not s.acted

    asyncio.run(run())
