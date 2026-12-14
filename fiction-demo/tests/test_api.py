"""Transport/state tests using only a localhost OpenAI-compatible stub."""
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from fiction_demo import engine, provider

FIXTURES = json.loads((Path(__file__).resolve().parents[1] / 'examples/fixtures.json').read_text())


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name) / 'api-simulated'
        self.payloads = []
        self.responses = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                owner.payloads.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                if self.path != '/v1/chat/completions':
                    self.send_error(404)
                    return
                code, response = owner.responses.pop(0)
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(response).encode())

        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        env = patch.dict('os.environ', {'FICTION_API_BASE': f'http://127.0.0.1:{self.server.server_port}/v1',
                                        'FICTION_API_KEY': 'local-test-not-a-secret'})
        env.start()
        self.addCleanup(env.stop)
        engine.create_run(self.run, FIXTURES['brief'], provider='api', model='local-stub', max_tokens=400000)

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def queue(self, data, finish='stop', usage=123):
        self.responses.append((200, {'choices': [{'message': {'content': json.dumps(data, ensure_ascii=False)},
                                                'finish_reason': finish}], 'usage': {'total_tokens': usage}}))

    def test_api_runs_end_to_end_and_stops_at_both_gates(self):
        self.queue(FIXTURES['design'])
        state = engine.advance(self.run)
        self.assertEqual(state['phase'], 'awaiting_design_review')
        with self.assertRaises(engine.WorkflowError):
            engine.advance(self.run)
        self.assertEqual(len(self.payloads), 1)
        engine.approve(self.run, 'design', state['active']['design'], 'Simulated approval only')
        self.queue(FIXTURES['sample'])
        state = engine.advance(self.run)
        self.assertEqual(state['phase'], 'awaiting_sample_review')
        with self.assertRaises(engine.WorkflowError):
            engine.advance(self.run)
        engine.approve(self.run, 'sample', state['active']['sample'], 'Simulated approval only')
        for scene in FIXTURES['scenes']:
            self.queue(scene)
            engine.advance(self.run)
        self.queue(FIXTURES['review'])
        state = engine.advance(self.run)
        self.assertEqual(state['phase'], 'awaiting_final_review')
        self.assertEqual(state['budget']['reported_tokens'], 5 * 123)
        self.assertEqual(len(self.payloads), 5)
        self.assertTrue(all(p['model'] == 'local-stub' and p['max_tokens'] == 6000 for p in self.payloads))
        result = engine.export(self.run, Path(self.temp.name) / 'export.md')
        self.assertFalse(result['human_final_review'])
        self.assertNotIn('local-test-not-a-secret', (self.run / 'state.json').read_text())

    def test_failed_request_requires_explicit_retry_and_charges_again(self):
        self.responses.append((429, {'error': 'do not leak provider internals'}))
        with self.assertRaises(engine.WorkflowError):
            engine.advance(self.run)
        before = engine.status(self.run)
        self.assertEqual(before['pending']['status'], 'failed')
        self.assertEqual(before['budget']['usage_unknown_calls'], 1)
        with self.assertRaises(engine.WorkflowError):
            engine.advance(self.run)
        self.assertEqual(len(self.payloads), 1)
        self.queue(FIXTURES['design'])
        after = engine.retry(self.run)
        self.assertEqual(after['phase'], 'awaiting_design_review')
        self.assertEqual(after['budget']['calls'], 2)
        self.assertEqual(after['budget']['reserved_tokens'], 2 * before['budget']['reserved_tokens'])
        self.assertEqual(len(self.payloads), 2)

    def test_inflight_crash_state_is_not_automatically_replayed(self):
        with patch.object(provider, 'call', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                engine.advance(self.run)
        before = engine.status(self.run)
        self.assertEqual(before['pending']['status'], 'inflight')
        with self.assertRaises(engine.WorkflowError):
            engine.advance(self.run)
        self.assertEqual(self.payloads, [])
        engine.cancel(self.run)
        self.assertEqual(engine.status(self.run)['budget']['calls'], 1)

    def test_invalid_or_truncated_output_does_not_pass_gate(self):
        self.queue({'wrong': True})
        with self.assertRaises(engine.WorkflowError):
            engine.advance(self.run)
        self.assertEqual(engine.status(self.run)['active'], {})
        self.assertTrue(list((self.run / 'responses').glob('*.txt')))
        engine.cancel(self.run)
        self.queue(FIXTURES['design'], finish='length')
        with self.assertRaises(engine.WorkflowError):
            engine.advance(self.run)
        self.assertEqual(engine.status(self.run)['phase'], 'design_ready')
        self.assertEqual(engine.status(self.run)['budget']['reported_tokens'], 246)

    def test_missing_usage_stays_explicitly_unknown(self):
        self.queue(FIXTURES['design'], usage=None)
        state = engine.advance(self.run)
        self.assertEqual(state['budget']['reported_tokens'], 0)
        self.assertEqual(state['budget']['usage_unknown_calls'], 1)

    def test_null_usage_envelope_is_accepted_as_unknown(self):
        self.responses.append((200, {'choices': [{'message': {'content': json.dumps(FIXTURES['design'])},
                                                  'finish_reason': 'stop'}], 'usage': None}))
        state = engine.advance(self.run)
        self.assertEqual(state['phase'], 'awaiting_design_review')
        self.assertEqual(state['budget']['usage_unknown_calls'], 1)

    def test_insecure_remote_api_is_rejected_before_reservation(self):
        with patch.dict('os.environ', {'FICTION_API_BASE': 'http://example.com/v1'}):
            with self.assertRaises(engine.WorkflowError):
                engine.advance(self.run)
        self.assertEqual(engine.status(self.run)['budget']['calls'], 0)
        self.assertEqual(self.payloads, [])


if __name__ == '__main__':
    unittest.main()
