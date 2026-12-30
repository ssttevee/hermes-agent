# Who owns this screen?

Executable discussion fixture for [Hermes #180128](https://github.com/NousResearch/hermes-agent/issues/180128). This branch adds only this directory on top of the [screen/browser integration reference](https://github.com/ssttevee/hermes-agent/commit/bcd264784b433a7ed86c5c23264af3dc863e9fdb). No gateway changes or plugin installation. Run from the repository root.

## 1. Proposed behaviour

```sh
python -B prototype/ownership/test_contract.py -v
```

Standard library, Python 3.10+. `test_contract.py` specifies the behaviour; `contract.py` is one deliberately small, in-memory model. Swap the `Authority` import for an adapter to test a different implementation.

| Surface | Profile | Trusted resource path |
| --- | --- | --- |
| desktop | A | display |
| peer | B | display |
| screen, handoff | A | display / browser / tab |
| remote | A | other / browser / tab |

Exact paths alias. Parent and child conflict: a desktop-wide action covers its tab. A separate root stays usable even when names and profiles coincide. The model assumes the supervisor has verified these paths, not guessed from a URL. It cannot infer which real browser is behind a task ID.

`prepare` is the point before queuing work or asking for approval. `dispatch` checks the ticket again at the recorded delivery boundary. A private grant also stops other observers; an ordinary grant does not. `done` returns whether this exact grant was released **and** the resource can resume. A timeout or disconnect instead pauses until trusted recovery. Replacement retires old grants and tickets. A single lock protects state transitions; the sink is a list append, not a production I/O callback.

## 2. Existing independent registries

```sh
git fetch --no-tags https://github.com/NousResearch/hermes-agent.git a5b86b81e1ed8605d74c3246b3e73f4ec16b72d2
python -IB prototype/ownership/probe.py -v
```

Use a disposable Hermes development environment. The optional probe loads `browser/handoff.py` from the pinned #180056 Git object (checks the blob ID) alongside this checkout's `browser/screen_lease.py` from #173122 at `12d6ac231d`. It uses a temporary profile, no live tab or credentials. It does not fetch or execute the rest of the handoff PR.

**A passing probe reproduces the gap, not the fix.** Both acquisition orders currently succeed independently, and releasing one leaves the other held. The probe checks each registry's own guard. It does not demonstrate access to a real tab or exposure of secrets. The proposed model instead permits only one winner when a trusted binding establishes overlap.

Not covered: distributed locks, authentication, real input cancellation, capture transport, or erasing already delivered frames. The tests do not grant device access or prove runtime enforcement.