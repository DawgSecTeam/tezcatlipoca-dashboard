"""In-process run event bus: threads publish, SSE/MCP subscribers receive.

Every publish also lands in the store first (see run_manager), so this bus is
best-effort live delivery; the event cursor is the source of truth for recovery. A
subscriber therefore replays `snapshot()` first and then follows the live queue — subscribe
BEFORE reading, or an event lands in the gap and the subscriber waits on keepalives forever.
A run's terminal state also closes its stream: a failed/orphaned run has no later event to
push, so "wait for the push" must not mean "wait forever"."""

import asyncio
import json
import threading

from dashboard.diagnose import redact

# The states a run never leaves (the store's terminal set).
TERMINAL_STATES = ("succeeded", "failed", "cancelled")

# Driver flags whose VALUE is a credential. `extra_args` is caller-supplied and appended
# verbatim to the driver command (runner.build_command), so a `--api-token secret` riding
# along would be echoed into the lifecycle event's `cmd` — and from there into every SSE
# frame, MCP cursor replay and watch_run push that serializes it (F-208).
_CREDENTIAL_FLAGS = frozenset({"--api-token", "--password", "--token", "--secret",
                               "--api-key", "--passwd"})


def _redact_cmd(cmd):
    """Redact credential-bearing flag values in a driver command list.

    The flag and its value are SEPARATE list elements (`--api-token`, `secret`), so a
    per-string regex cannot catch the pair — walk the list and replace the value. Both the
    `--flag value` and `--flag=value` forms are handled. The driver still receives the real
    command; only the recorded/echoed copy is redacted.
    """
    out = []
    hide_next = False
    for arg in cmd:
        if hide_next:
            out.append("<redacted>")
            hide_next = False
            continue
        flag, eq, _ = str(arg).partition("=")
        if flag in _CREDENTIAL_FLAGS:
            if eq:
                out.append(f"{flag}=<redacted>")
            else:
                out.append(arg)
                hide_next = True
            continue
        out.append(arg)
    return out


def _redact_event(event):
    """Defense-in-depth credential redaction before event data leaves the process.

    The runner redacts `cmd` before emitting, but snapshot()/stream() must not trust that
    every producer remembered: a credential that reached the stored event data would
    otherwise be serialized to SSE/MCP clients verbatim. String values go through
    diagnose.redact (credential-shaped patterns); a `cmd` list gets the flag-value walk
    since `--api-token` and its value are separate elements a per-string regex cannot pair.
    """
    out = {}
    for key, value in event.items():
        if key == "cmd" and isinstance(value, list):
            out[key] = _redact_cmd(value)
        elif isinstance(value, str):
            out[key] = redact(value)
        else:
            out[key] = value
    return out


def snapshot(store, run_id, since=0):
    """Every stored event after `since`, plus whether the stream is over (`closed`)."""
    nxt, events = store.get_events(run_id, since)
    run = store.get_run(run_id) or {}
    return {"next": nxt, "events": [_redact_event(e) for e in events],
            "closed": run.get("state") in TERMINAL_STATES, "state": run.get("state")}


def is_terminal_event(event):
    """Whether an event IS the run's end: a lifecycle/state event carrying a terminal state.

    The auto-reclaim announcement is emitted after the terminal event and also carries the
    failed state; it is bookkeeping, so it is not a second end.
    """
    return (event.get("state") in TERMINAL_STATES
            and "auto_reclaim_run" not in event)


async def stream(bus, store, run_id, since=0):
    """SSE frames for `run_id`: replay persisted events from `since`, then live ones.

    The queue is subscribed before the read so nothing falls between them; an event that
    was both replayed and pushed is skipped by sequence number. The generator ends after a
    terminal event, and also when the record says the run is over (a run torn by a restart
    can close without its terminal event having been written to the stream).
    """
    queue = bus.subscribe(run_id)
    delivered = since
    try:
        snap = snapshot(store, run_id, since)
        for event in snap["events"]:
            delivered = max(delivered, event["seq"])
            yield f"data: {json.dumps(event)}\n\n"
        if snap["closed"]:
            return
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=15)
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
                # Re-read on an idle tick: it catches a terminal event published into a gap
                # and a record closed by another writer, either of which would otherwise
                # leave the subscriber on an endless keepalive stream.
                snap = snapshot(store, run_id, delivered)
                for event in snap["events"]:
                    delivered = max(delivered, event["seq"])
                    yield f"data: {json.dumps(event)}\n\n"
                if snap["closed"]:
                    return
                continue
            if event["seq"] <= delivered:
                continue
            delivered = event["seq"]
            # Redact the live-push path too: the bus carries what the producer emitted,
            # and a producer that forgot to redact must not leak through the SSE stream.
            yield f"data: {json.dumps(_redact_event(event))}\n\n"
            if is_terminal_event(event):
                return
    finally:
        bus.unsubscribe(run_id, queue)


class EventBus:
    def __init__(self):
        self._lock = threading.Lock()
        self._subs = {}  # run_id -> [(loop, queue)]

    def subscribe(self, run_id):
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue()
        with self._lock:
            self._subs.setdefault(run_id, []).append((loop, queue))
        return queue

    def unsubscribe(self, run_id, queue):
        with self._lock:
            subs = self._subs.get(run_id) or []
            self._subs[run_id] = [(l, q) for (l, q) in subs if q is not queue]

    def publish(self, run_id, event):
        with self._lock:
            subs = list(self._subs.get(run_id) or [])
        for loop, queue in subs:
            loop.call_soon_threadsafe(self._put, queue, event)

    @staticmethod
    def _put(queue, event):
        queue.put_nowait(event)
