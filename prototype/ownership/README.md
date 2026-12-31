# Who owns this screen?

Executable discussion fixture for [Hermes #180128](https://github.com/NousResearch/hermes-agent/issues/180128). This branch adds only this directory on top of the [screen/browser integration reference](https://github.com/ssttevee/hermes-agent/commit/bcd264784b433a7ed86c5c23264af3dc863e9fdb). No gateway changes or plugin installation. Run from the repository root.

## Outcomes and run history

Run `python -B -m unittest discover -s prototype/ownership -v` for the policy and outcome tests. These extend the [suggestion on #180128](https://github.com/NousResearch/hermes-agent/issues/180128#issuecomment-8254793222). They do not change either PR.

`execute(step, ticket, send)` models one run. The host assigns a stable, unique step ID per intent. A normal return from the simulated adapter means it has confirmed the action, not merely queued it. Ambiguous delivery must raise. The result has a `status` and optional `value`:

| Status | Meaning | Repeating the same step ID |
|---|---|---|
| `rejected` | Not dispatched; no valid ticket | Requires fresh admission |
| `pending` | Already dispatched, awaiting completion | Never sends again |
| `confirmed` | Adapter confirmed and ownership stayed valid | Status only, no cached payload |
| `unknown` | Ownership changed after dispatch or the reply was lost | Suppress result; inspect state before deciding what to do |

The dispatch record marks the point of no return. The adapter runs outside the lock. A takeover followed by immediate hand-back still invalidates a delayed receipt. For example: `dispatch → take → done → unknown`. There is no automatic retry. A different step ID is a new intent, not permission to replay an uncertain action.

`events` returns immutable snapshots with sequence, monotonic time, surface, profile, resource generation, epoch and run-local actor number or step ID. Use non-sensitive identifiers. The fixture keeps the plan separate and excludes raw holder tokens, action payloads and exception details from events. This is an in-memory example, not a durable audit log, crash recovery or exactly-once execution. The original `dispatch` method remains a synchronous recorder for admission tests only.

## Joint retest: #180056 at e5dd00cd4 with #173122 at 12d6ac231

Use an isolated Hermes development environment with pytest and both commits available. No browser, model, device, server listener or credentials needed. The script exports the Browser Screen commit plus the handoff module only, and uses a temporary profile. It does not merge the full PRs.

```sh
git fetch --no-tags https://github.com/NousResearch/hermes-agent.git 12d6ac231d416ad5fb808dd2a4f3f2d81329556e e5dd00cd4d856f7b5aa6c255ba7381aad09af384
bash prototype/ownership/replay.sh baseline    # expected nonzero: 5 failing assertions
bash prototype/ownership/replay.sh candidate   # expected: all 9 pass
```

`joint.py` exercises the real handoff registry, file-backed screen lease and one in-process gateway acquisition. Four baseline cases pass (ordinary viewer replacement, screen first, stale Done, preserving an unrelated holder). The failing cases include two views of the same takeover: direct acquisition and RPC. Other checks cover release by the second viewer, bare release and a viewer arriving between the handoff check and write. That last test schedules two real writes in a deterministic order, not a timing benchmark.

`screen.patch` and `handoff.patch` are paired sketches, **not a deployment**. The screen change defaults to normal viewer replacement, but checks exclusive acquisition inside the existing file lock. Superseding an exclusive grant needs the exact prior owner and epoch. The handoff change opts in. Both ends must support the new arguments; the handoff PR's old test double does not. Ordinary bare release cannot terminate an exclusive grant. An explicit operator recovery policy, mixed-version deployments, expiry, multiple simultaneous targets and actual stream privacy still need separate review. Preserving an unrelated holder is not proof that both targets are independently protected.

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

## 2. Historical reproduction before the bridge (a5b86b81)

```sh
git fetch --no-tags https://github.com/NousResearch/hermes-agent.git a5b86b81e1ed8605d74c3246b3e73f4ec16b72d2
python -IB prototype/ownership/probe.py -v
```

Use a disposable Hermes development environment. The optional probe loads `browser/handoff.py` from the pinned #180056 Git object (checks the blob ID) alongside this checkout's `browser/screen_lease.py` from #173122 at `12d6ac231d`. It uses a temporary profile, no live tab or credentials. It does not fetch or execute the rest of the handoff PR.

**A passing probe reproduces the gap, not the fix.** Both acquisition orders currently succeed independently, and releasing one leaves the other held. The probe checks each registry's own guard. It does not demonstrate access to a real tab or exposure of secrets. The proposed model instead permits only one winner when a trusted binding establishes overlap.

Not covered: distributed locks, authentication, real input cancellation, capture transport, or erasing already delivered frames. The tests do not grant device access or prove runtime enforcement.