import unittest

import support  # noqa: F401
import premerge
import scope


class ScopeTests(unittest.TestCase):
    def test_release_head_does_the_work_and_gives_the_version(self):
        self.assertEqual(scope.decide('release/6.0.0', 'release/'), {'release': True, 'version': '6.0.0'})
        self.assertEqual(scope.decide('release/6.0.0-test-regression', 'release/'), {'release': True, 'version': '6.0.0-test-regression'})

    def test_other_heads_do_not(self):
        for head in ('feat/x', 'develop', 'hotfix/6.0.1', 'releases/6.0.0', ''):
            self.assertEqual(scope.decide(head, 'release/'), {'release': False, 'version': ''}, head)

    def test_release_branch_without_a_version_is_an_error(self):
        with self.assertRaises(scope.ScopeError):
            scope.decide('release/next', 'release/')

    def test_empty_prefix_never_matches(self):
        self.assertFalse(scope.decide('release/6.0.0', '')['release'])


def run(status, conclusion=None, id=1):
    return {'id': id, 'status': status, 'conclusion': conclusion}


class Clock:
    def __init__(self): self.now = 0.0
    def __call__(self): return self.now
    def sleep(self, seconds): self.now += seconds


class JudgeTests(unittest.TestCase):
    def test_no_run_yet_is_pending(self):
        self.assertEqual(premerge.judge([])[0], 'pending')

    def test_running_is_pending(self):
        self.assertEqual(premerge.judge([run('in_progress')])[0], 'pending')

    def test_success_passes(self):
        self.assertEqual(premerge.judge([run('completed', 'success')])[0], 'success')

    def test_anything_else_fails(self):
        for conclusion in ('failure', 'cancelled', 'skipped', 'timed_out', 'neutral'):
            self.assertEqual(premerge.judge([run('completed', conclusion)])[0], 'failed', conclusion)

    def test_a_rerun_replaces_the_older_run(self):
        runs = [run('completed', 'failure', 1), run('completed', 'success', 2)]
        self.assertEqual(premerge.judge(runs)[0], 'success')
        self.assertEqual(premerge.judge(list(reversed(runs)))[0], 'success')


class WaitTests(unittest.TestCase):
    def wait(self, answers, timeout=100):
        clock, queue = Clock(), list(answers)
        premerge.wait(lambda: queue.pop(0) if len(queue) > 1 else queue[0], 'pipeline / Result', timeout, 10, clock.sleep, clock)
        return clock.now

    def test_waits_until_it_passes(self):
        self.assertEqual(self.wait([[], [run('queued')], [run('completed', 'success')]]), 20)

    def test_fails_at_once_when_it_failed(self):
        with self.assertRaisesRegex(premerge.PremergeError, 'did not pass'):
            self.wait([[run('completed', 'failure')]])

    def test_gives_up_at_the_deadline_and_says_so(self):
        with self.assertRaisesRegex(premerge.PremergeError, 'did not finish within'):
            self.wait([[run('in_progress')]], timeout=60)


if __name__ == '__main__':
    unittest.main()
