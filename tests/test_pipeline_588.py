"""pipeline (GitHub #588): a job's steps drawn as a CI pipeline. Each step gets a state with its own icon shape (passed,
running, waiting in line, failed, not started), the job a badge with its state in words, what it is and how long it
has run; a failed job keeps its steps with the failed one marked. The steps, their words and their order are the
same as before (STAGES, STAGE, STAGE_NEXT). The functions run in Node, cut from ui/app.js."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')

PART = JS[JS.index('  // pipeline (GitHub #588)'):]
PART = PART[:PART.index('\n  }\n', PART.index('  function stageList(job) {')) + 4]

SCRIPT = r"""
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const T = s => s, ago = n => n + ' s';
const STAGES = {upload: ['encrypting', 'preparing', 'waiting_console', 'console_connected', 'transferring', 'uploaded']};
const STAGE = {encrypting: 'Encrypting', preparing: 'Preparing', waiting_console: 'Waiting for Data Transfer',
  console_connected: 'PS5 connected', transferring: 'Sending your save', uploaded: 'Your save is back on the PS5'};
const STAGE_AT = {key_queue_wait: 'waiting_console'}, STAGE_NEXT = {transferring: 'Next: Save Garage sends your save'};
""" + "%s" + r"""
const job = (o) => Object.assign({kind: 'upload', encrypts: true}, o);
const states = html => [...html.matchAll(/class="pl-st pl-st-([a-z]+)/g)].map(m => m[1]);
console.log(JSON.stringify({
  running: states(stageList(job({status: 'running', stage: 'transferring', stageElapsed: 12}))),
  waiting: states(stageList(job({status: 'running', stage: 'key_queue_wait'}))),
  failed: states(stageList(job({status: 'error', stage: 'console_connected'}))),
  done: states(stageList(job({status: 'done', stage: 'uploaded'}))),
  head: pipeHead(job({status: 'running', stage: 'key_queue_wait', elapsed: 75}), 'Waiting in the GarlicSaves queue'),
  next: stageList(job({status: 'running', stage: 'waiting_console'})),
  noEnc: states(stageList(job({status: 'running', stage: 'preparing', encrypts: false}))),
}));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Steps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(['node', '-e', SCRIPT % PART], capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr)
        cls.r = json.loads(out.stdout)

    def test_each_step_has_its_state(self):
        P, R, W, F, C = 'passed', 'running', 'pending', 'failed', 'created'
        self.assertEqual(self.r['running'], [P, P, P, P, R, C])
        self.assertEqual(self.r['waiting'], [P, P, W, C, C, C])      # a queue wait is "waiting in line", not running
        self.assertEqual(self.r['failed'], [P, P, P, F, C, C])
        self.assertEqual(self.r['done'], [P] * 6)
        self.assertEqual(self.r['noEnc'], [R, C, C, C, C])          # the same steps as before: no encrypting when it doesn't

    def test_the_badge(self):
        h = self.r['head']
        self.assertIn('pl-b-pending', h)
        self.assertIn('Waiting in line', h)
        self.assertIn('Send back', h)
        self.assertIn('75 s', h)
        self.assertIn('<div class="stage">Waiting in the GarlicSaves queue</div>', h)

    def test_the_words_of_steps_to_come_stay(self):
        self.assertIn('Next: Save Garage sends your save', self.r['next'])
        self.assertIn('aria-current="step"', self.r['next'])


class Page(unittest.TestCase):
    def test_every_job_box_has_it(self):
        self.assertIn('html = `<div class="job pl-job">${pipeHead(job, stage)}', JS)
        self.assertIn('html = `<div class="job ok pl-job">${pipeHead(job, stage)}${stageList(job)}', JS)
        self.assertIn('`<div class="job pl-job pl-job-failed">${pipeHead(job, \'\')}${stageList(job)}</div>`', JS)

    def test_shapes_not_only_colour_and_motion_can_stop(self):
        for st in ('passed', 'running', 'pending', 'failed'):
            self.assertRegex(PART, r"%s: '<path" % st)
        self.assertIn('@media (prefers-reduced-motion: reduce) { .pl-st-running .pl-pi svg { animation: none; } }', CSS)
        self.assertIn('@media (forced-colors: active) { .stages.pl-pipe li::after { background: CanvasText; } }', CSS)

    def test_top_to_bottom_on_a_phone(self):
        self.assertRegex(CSS, r'@media \(max-width: 640px\) \{\s*\.stages\.pl-pipe \{ flex-direction: column;')


if __name__ == '__main__':
    unittest.main()
