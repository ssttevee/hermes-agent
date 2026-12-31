"""Contract for the actual two browser modules, not the in-memory model."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class Joint(unittest.TestCase):
    def setUp(self):
        from browser import handoff, screen_lease
        self.h = handoff
        self.s = screen_lease
        self.assertIs(handoff._screen_lease_module(), screen_lease)
        self.addCleanup(screen_lease.release)
        self.addCleanup(handoff.HANDOFF_REGISTRY.clear_all)

    def create(self):
        return self.h.HANDOFF_REGISTRY.create(task_id='task', target_id='tab', reason='fixture')[0]

    def test_screen_first(self):
        self.s.acquire('viewer', target_id='tab')
        with self.assertRaises(self.h.HandoffConflictError):
            self.create()
        self.assertEqual(self.s.get().viewer_id, 'viewer')

    def test_handoff_first(self):
        grant = self.create()
        self.assertTrue(grant.owns_screen_lease)
        self.assertTrue(self.h.is_secret_entry_streaming_blocked('viewer', target_id='tab'))
        self.assertTrue(self.s.human_holds())
        try:
            self.s.acquire('viewer', target_id='tab')
        except self.s.HumanHasControl:
            pass
        self.assertEqual(self.s.get().viewer_id, grant.handoff_id)

    def test_second_viewer_release(self):
        grant = self.create()
        try:
            self.s.acquire('viewer', target_id='tab')
        except self.s.HumanHasControl:
            pass
        self.s.release('viewer')
        self.assertTrue(grant.is_active())
        self.assertTrue(self.h.active_handoff_refusal('task', target_id='tab'))
        with self.assertRaises(self.s.HumanHasControl):
            self.s.assert_agent_may_act()
        grant.complete()
        self.s.assert_agent_may_act()

    def test_stale_done(self):
        first = self.create()
        second = self.create()
        self.assertFalse(first.complete())
        self.assertEqual(self.s.get().viewer_id, second.handoff_id)
        self.assertTrue(second.complete())
        self.s.assert_agent_may_act()

    def test_unscoped_release_cannot_end_handoff(self):
        grant = self.create()
        self.s.release()
        self.assertEqual(self.s.get().viewer_id, grant.handoff_id)
        self.assertTrue(grant.complete())

    def test_unrelated_holder_preserved(self):
        self.s.acquire('viewer', target_id='other')
        g = self.create()
        self.assertFalse(g.owns_screen_lease)
        g.complete()
        self.assertEqual(self.s.get().viewer_id, 'viewer')

    def test_gateway_reports_conflict(self):
        from tests.tui_gateway.test_browser_screen_methods import _Peer, _rpc
        from tui_gateway import server
        grant = self.create()
        peer = _Peer()
        result = _rpc(server, peer, 'browser.control.acquire', {'target_id': 'tab'})
        self.assertEqual(result.get('error', {}).get('data', {}).get('code'), 'human_has_control')
        self.assertEqual(self.s.get().viewer_id, grant.handoff_id)
        self.assertTrue(grant.complete())

    def test_normal_viewer_replacement(self):
        self.s.acquire('one', target_id='tab')
        self.assertEqual(self.s.acquire('two', target_id='tab').viewer_id, 'two')

    def test_viewer_arrives_between_check_and_acquire(self):
        # Deterministic interleaving, using the real lease for both writes.
        original = self.s.acquire
        def interleave(*args, **kwargs):
            original('racing', target_id='tab')
            return original(*args, **kwargs)
        with patch.object(self.s, 'acquire', interleave):
            with self.assertRaises(self.h.HandoffConflictError):
                self.create()
        self.assertEqual(self.s.get().viewer_id, 'racing')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.pop('HERMES_PROFILE', None)
        os.environ['HERMES_HOME'] = tmp
        sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve()))
        from hermes_constants import get_hermes_home
        if get_hermes_home().resolve() != Path(tmp).resolve():
            raise RuntimeError('Not using disposable home')
        unittest.main()
