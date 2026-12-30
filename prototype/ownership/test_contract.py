"""Black-box scenarios for the proposed policy, not production enforcement."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from contract import Authority


class Contract(unittest.TestCase):
    def setUp(self):
        self.a = Authority()
        self.a.bind('desktop', 'profile-a', 'display')
        self.a.bind('screen', 'profile-a', 'display', 'browser', 'tab')
        self.a.bind('handoff', 'profile-a', 'display', 'browser', 'tab')
        self.a.bind('peer', 'profile-b', 'display')
        self.a.bind('remote', 'profile-a', 'other', 'browser', 'tab')
        self.sent = []

    def test_both_orders(self):
        for first, second in [('screen', 'handoff'), ('handoff', 'screen')]:
            grant = self.a.take(first, 'owner')
            self.assertIsNone(self.a.take(second, 'other'))
            self.assertIsNone(self.a.prepare(second))
            self.assertTrue(self.a.done(grant))
            self.assertIsNotNone(self.a.prepare(second))

    def test_simultaneous_requests(self):
        barrier = Barrier(2)
        def take(name):
            barrier.wait(timeout=5)
            return self.a.take(name, name)
        with ThreadPoolExecutor(2) as pool:
            winners = list(pool.map(take, ['screen', 'handoff']))
        self.assertEqual(sum(g is not None for g in winners), 1)

    def test_shared_desktop_across_profiles(self):
        g = self.a.take('peer', 'operator')
        self.assertIsNone(self.a.take('screen', 'browser-user'))
        self.assertIsNone(self.a.prepare('handoff'))
        self.assertTrue(self.a.done(g))
        self.assertIsNotNone(self.a.prepare('desktop'))

    def test_independent_browser(self):
        pending = self.a.prepare('remote')
        self.a.take('handoff', 'operator', private=True)
        self.assertTrue(self.a.dispatch(pending, self.sent.append))
        self.assertEqual(self.sent, ['remote'])
        self.assertIsNotNone(self.a.take('remote', 'other'))

    def test_late_approval_after_handback(self):
        old = self.a.prepare('screen')
        self.a.done(self.a.take('peer', 'operator'))
        self.assertFalse(self.a.dispatch(old, self.sent.append))
        self.assertEqual(self.sent, [])
        fresh = self.a.prepare('screen')
        self.assertTrue(self.a.dispatch(fresh, self.sent.append))
        self.assertFalse(self.a.dispatch(fresh, self.sent.append))
        self.assertEqual(self.sent, ['screen'])

    def test_pause_resume_does_not_rearm(self):
        old = self.a.prepare('screen')
        self.a.pause('handoff')
        self.assertIsNone(self.a.prepare('peer'))
        self.a.resume('handoff')
        self.assertFalse(self.a.dispatch(old, self.sent.append))
        self.assertIsNotNone(self.a.prepare('screen'))
        self.assertEqual(self.sent, [])

    def test_replacement_invalidates_aliases_and_done(self):
        old = self.a.take('handoff', 'same')
        self.a.replace('screen')
        fresh = self.a.take('handoff', 'same')
        self.assertIsNotNone(fresh)
        self.assertFalse(self.a.done(old))
        self.assertIsNone(self.a.prepare('screen'))
        self.assertTrue(self.a.done(fresh))

    def test_old_done_same_holder(self):
        old = self.a.take('handoff', 'same')
        self.a.done(old)
        current = self.a.take('handoff', 'same')
        self.assertFalse(self.a.done(old))
        self.assertTrue(self.a.done(current))

    def test_private_view_and_completion(self):
        queued = self.a.prepare('desktop', observe=True)
        g = self.a.take('handoff', 'operator', private=True)
        for view in ('screen', 'peer', 'desktop', 'handoff'):
            self.assertIsNone(self.a.prepare(view, observe=True))
        self.assertTrue(self.a.done(g))
        self.assertFalse(self.a.dispatch(queued, self.sent.append))
        self.assertEqual(self.sent, [])
        self.assertIsNotNone(self.a.prepare('screen', observe=True))

    def test_public_observation_is_not_control(self):
        g = self.a.take('screen', 'one')
        self.assertIsNotNone(self.a.prepare('peer', observe=True))
        self.assertIsNone(self.a.prepare('peer'))
        self.assertTrue(self.a.done(g))

    def test_disconnect_and_timeout_are_not_done(self):
        for reason in ('disconnect', 'timeout'):
            g = self.a.take('handoff', 'operator', private=True)
            self.a.interrupt(g, reason)
            self.assertFalse(self.a.done(g))
            self.assertIsNone(self.a.prepare('screen'))
            self.assertIsNone(self.a.prepare('peer', observe=True))
            self.a.resume('handoff')

    def test_unknown_resource(self):
        self.assertIsNone(self.a.prepare('unknown'))
        self.assertIsNone(self.a.take('unknown', 'operator'))

    def test_release_does_not_override_parent_pause(self):
        g = self.a.take('handoff', 'operator')
        self.a.pause('peer')
        self.assertFalse(self.a.done(g))
        self.assertIsNone(self.a.prepare('screen'))
        self.a.resume('peer')
        self.assertIsNotNone(self.a.prepare('screen'))

    def test_replacing_desktop_invalidates_pending_tab_input(self):
        pending = self.a.prepare('screen')
        self.a.replace('peer')
        self.assertFalse(self.a.dispatch(pending, self.sent.append))
        self.assertEqual(self.sent, [])

    def test_copied_holder_fields_are_not_authority(self):
        from dataclasses import replace
        g = self.a.take('screen', 'operator')
        self.assertFalse(self.a.done(replace(g)))
        self.assertIsNone(self.a.prepare('peer'))
        self.assertTrue(self.a.done(g))


if __name__ == '__main__':
    unittest.main()
