# Named screens — prototype for [#173814](https://github.com/NousResearch/hermes-agent/issues/173814)

Built on [#168134](https://github.com/NousResearch/hermes-agent/pull/168134) at `1c564a2fd25c49406bca36156b46b381412d6b55`. Review [the implementation alone](https://github.com/ssttevee/hermes-agent/commit/3a255788838bd19028a2d21a65376cafc3f0a282) or [the separate integration harness](https://github.com/ssttevee/hermes-agent/commit/29a68ee08760168f1930d6fb090f1deb5f14e090). This branch is for discussion, not a production release.

| Default: Camofox during takeover | Additional: Android provider, watch only |
| --- | --- |
| ![Default screen, locked until hand-back](pane.png) | ![Synthetic blue Android framebuffer](android.png) |

These are Chromium harness captures, not packaged Electron. The Android image is deliberately a solid test color; no phone content is included.

A plugin can offer `watch_targets(profile_key)` even when it returns false from `serves`. Return a mapping of local ID to (label, revision, async RFB opener) only for authorized profiles. Use a stable opaque ID, change revision on rebinding and pin the resource in the opener. Do not return endpoints. `display.watchList` enumerates; `display.watchObserve` mints a single-use ticket for the existing display WebSocket without issuing a control identity. The serving process checks the profile, registry generation and target revision on dial and after open. Live revalidation runs every 500 ms, not instantaneously. Any registry change currently invalidates watches in scope. No fallback to default. Extra displays do not acquire/release the default lease, stamp activity or route agent tools. They cannot be started/stopped via default APIs. An authenticated viewer can see everything the source shows. Not credential privacy.

The UI discovers on mount; reopen to discover added providers. Hand back control before switching. No menu for old gateways or empty inventories. No named thumbnail, control, per-target grants or simultaneous panes. Prototype labels are English. Before upstream work: discuss the API with maintainers, localize labels, review polling versus invalidation events, test packaged Electron/OAuth and run full project CI.

## Verification

87 targeted Python tests passed with pinned pytest 9.1.1 (tests/bots/desktop/test_{watch_targets,bot_desktop_screen_provider,bot_desktop_rfb_filter_limits,bot_desktop_lease}.py, tests/hermes_cli/test_display_ws_{relay,ticket,drop_keeps_lease,sandbox_reach}.py and tests/tui_gateway/contracts/test_generated.py). Generated bindings checked with `python scripts/gen_gateway_contracts.py --check`. Desktop: pnpm 12.15.0 frozen install, `pnpm --dir apps/desktop exec vitest run --project ui src/plugins/hermes-bots/screen-` (67 passed), `pnpm --dir apps/desktop run typecheck`, targeted oxlint.

## Harness

Use a private disposable Docker bench only. Based on ssttevee/hermes-screen-rfb commit c1e4689b64d1f8f0e16deb0b544cd4adc092d478 tests/run.sh. Set CORE_HOST to the patched checkout and PLUGIN_HOST to the RFB checkout. Additionally bind ssttevee/hermes-screen-android d4066490598ddb9e3e4c2671de92607b4f917cd4 at /android:ro. Use pytest 9.1.1. After creating the disposable example.com tab and disconnecting browser egress, run these steps instead of that script’s pytest and following commands:

```sh
run cp /android/tests/fixture.py /tmp/fixture
run chmod 700 /tmp/fixture
run cp /core/prototype/view.mjs /work/ui/
run env PYTHONPATH=/core:/work/py:/ ESBUILD_BINARY_PATH=/tmp/esbuild timeout 45 python -u /core/prototype/proof.py
run tar -C /work -cf - pane.png android.png | tar -xf -
```

This mounts the actual React BotScreenPane and noVNC in Chromium. SDK routes, appearance and host shell are fixtures. RPC handlers run in process via stdio; display data uses real Uvicorn WebSockets. The default is the real Camofox browser via the RFB plugin. The additional display is the Android provider fed a solid-blue synthetic ADB fixture, not a phone. The harness checks selection before the default starts, disabled switching during takeover, hand-back, repeat selection, same tab identity, and no additional lease operations.
