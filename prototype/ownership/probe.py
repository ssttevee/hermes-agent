"""Exercise the independent lease APIs, with no actual browser or user data."""
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
HANDOFF = 'a5b86b81e1ed8605d74c3246b3e73f4ec16b72d2'
BLOB = '1e81c8d7ba34b83cf972bac9bac24aa6174370d4'


def load_handoff():
    ref = HANDOFF + ':browser/handoff.py'
    def git(*args):
        return subprocess.check_output(['git', '-C', str(ROOT), *args])
    if git('rev-parse', ref).decode().strip() != BLOB:
        raise RuntimeError('unexpected handoff source')
    module = types.ModuleType('handoff_fixture')
    sys.modules[module.__name__] = module
    exec(compile(git('cat-file', 'blob', BLOB), ref, 'exec'), module.__dict__)
    return module


class IndependentRegistries(unittest.TestCase):
    def test_both_orders(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ), patch.object(sys, 'path', sys.path.copy()):
            os.environ.pop('HERMES_PROFILE', None)
            os.environ['HERMES_HOME'] = tmp
            sys.path.insert(0, str(ROOT))
            from browser import screen_lease as screen
            from hermes_constants import get_hermes_home
            self.assertEqual(get_hermes_home().resolve(), Path(tmp).resolve())
            handoff = load_handoff()
            for screen_first in (False, True):
                with self.subTest(screen_first=screen_first):
                    if screen_first:
                        screen.acquire('viewer', target_id='tab')
                    grant, _ = handoff.HANDOFF_REGISTRY.create(task_id='task', reason='test')
                    self.assertTrue(handoff.active_handoff_refusal('task'))
                    if not screen_first:
                        self.assertEqual(screen.assert_agent_may_act().holder, 'agent')
                        screen.acquire('viewer', target_id='tab')
                    self.assertTrue(screen.human_holds() and grant.is_active())
                    if screen_first:
                        screen.release('viewer')
                        self.assertTrue(grant.is_active())
                        grant.complete()
                    else:
                        grant.complete()
                        self.assertTrue(screen.human_holds())
                        screen.release('viewer')
                    self.assertFalse(screen.human_holds() or grant.is_active())
                    print('Observed independent control: screen_first =', screen_first)


if __name__ == '__main__':
    unittest.main()
