"""Run history is separate from the immutable plan; simulated dispatch only."""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, asdict
from threading import Event

from contract import Authority


class Outcomes(unittest.TestCase):
    def setUp(self):
        self.a = Authority()
        self.a.bind('tab', 'A', 'desktop', 'browser', 'tab')
        self.a.bind('viewer', 'B', 'desktop')
        self.a.bind('remote', 'A', 'other')
        self.sent = []

    def cycle(self):
        self.a.done(self.a.take('viewer', 'private-holder-token', private=True))

    def test_before_dispatch(self):
        ticket = self.a.prepare('tab')
        self.cycle()
        r = self.a.execute('step-1', ticket, self.sent.append)
        self.assertEqual(r.status, 'rejected')
        self.assertEqual(self.sent, [])
        fresh = self.a.prepare('tab')
        self.assertEqual(self.a.execute('step-1', fresh, self.sent.append).status, 'confirmed')
        self.assertEqual(self.sent, ['tab'])

    def test_during_dispatch_and_replay(self):
        def submit(surface):
            self.sent.append(surface)
            self.cycle()
            return 'stale-private-result'
        r = self.a.execute('step-2', self.a.prepare('tab'), submit)
        self.assertEqual((r.status, r.value), ('unknown', None))
        again = self.a.execute('step-2', self.a.prepare('tab'), self.sent.append)
        self.assertEqual(again.status, 'unknown')
        self.assertEqual(self.sent, ['tab'])
        self.assertNotIn('stale-private-result', str(self.a.events))

    def test_no_replay_on_lost_reply(self):
        def lost(surface):
            self.sent.append(surface)
            raise TimeoutError('private data')
        for _ in range(2):
            r = self.a.execute('step-3', self.a.prepare('tab'), lost)
            self.assertEqual(r.status, 'unknown')
        self.assertEqual(self.sent, ['tab'])
        self.assertNotIn('private data', str(self.a.events))

    def test_parallel_duplicate_and_unrelated_takeover(self):
        def send(surface):
            self.sent.append(surface)
            r = self.a.execute('step-4', self.a.prepare('remote'), self.sent.append)
            self.assertEqual(r.status, 'pending')
            self.cycle()
            return 'receipt'
        r = self.a.execute('step-4', self.a.prepare('remote'), send)
        self.assertEqual((r.status, r.value), ('confirmed', 'receipt'))
        duplicate = self.a.execute('step-4', self.a.prepare('remote'), self.sent.append)
        self.assertEqual((duplicate.status, duplicate.value), ('confirmed', None))
        self.assertEqual(self.sent, ['remote'])

    def test_replacement_discards_observation(self):
        def observe(_):
            self.a.replace('viewer')
            return 'old pixels'
        r = self.a.execute('shot', self.a.prepare('tab', observe=True), observe)
        self.assertEqual((r.status, r.value), ('unknown', None))

    def test_history_is_immutable_and_separate(self):
        plan = ('step-5',)
        before = self.a.events
        self.cycle()
        self.a.execute(plan[0], self.a.prepare('tab'), self.sent.append)
        self.assertEqual(before, ())
        events = self.a.events
        self.assertEqual([e.kind for e in events], ['take', 'done', 'dispatch', 'confirmed'])
        self.assertEqual(events[0].actor, events[1].actor)
        self.assertEqual(events[0].profile, 'B')
        self.assertLess(events[0].epoch, events[1].epoch)
        self.assertNotIn('private-holder-token', json.dumps([asdict(e) for e in events]))
        with self.assertRaises(FrozenInstanceError):
            events[0].kind = 'forged'
        self.assertEqual(plan, ('step-5',))

    def test_takeover_while_waiting_for_reply(self):
        dispatched, release = Event(), Event()

        def submit(surface):
            self.sent.append(surface)
            dispatched.set()
            if not release.wait(5):
                raise TimeoutError
            return 'old receipt'

        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.a.execute, 'submit', self.a.prepare('tab'), submit)
            try:
                self.assertTrue(dispatched.wait(5))
                self.cycle()
                self.assertFalse(future.done())
            finally:
                release.set()
            result = future.result(timeout=5)
        self.assertEqual((result.status, result.value), ('unknown', None))
        self.assertEqual([e.kind for e in self.a.events], ['dispatch', 'take', 'done', 'unknown'])
        self.assertEqual(self.sent, ['tab'])


if __name__ == '__main__':
    unittest.main()
