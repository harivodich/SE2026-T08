"""Regression checks for false-green gates and trusted release target selection."""

import copy
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from scripts.ci import checks
from scripts.ci.gate import APPLICATION_CHECKS, BUILD_CHECKS, CORE_CHECKS, WEB_CHECKS, PG_CHECKS, evaluate, target_branch


def results(*names):
    return {name: {'result': 'success'} for name in names}


class CiGateTest(unittest.TestCase):
    def setUp(self):
        self.develop = results(*(CORE_CHECKS + WEB_CHECKS + PG_CHECKS + BUILD_CHECKS))
        self.develop['release-readiness'] = {'result': 'skipped'}

    def test_increment_success_requires_all_core_and_web_jobs(self):
        self.assertEqual(evaluate('ci', 'develop', self.develop), [])
        for name in CORE_CHECKS + WEB_CHECKS + PG_CHECKS + BUILD_CHECKS:
            broken = copy.deepcopy(self.develop)
            del broken[name]
            self.assertIn(f'{name}: missing', evaluate('ci', 'develop', broken))

    def test_failure_cancel_skip_unknown_and_empty_never_pass(self):
        for name in CORE_CHECKS + WEB_CHECKS + PG_CHECKS + BUILD_CHECKS:
            for status in ('failure', 'cancelled', 'skipped', 'neutral', '', None):
                with self.subTest(name=name, status=status):
                    broken = copy.deepcopy(self.develop)
                    broken[name] = {'result': status}
                    self.assertIn(f'{name}: {status or "missing"}', evaluate('ci', 'develop', broken))
        self.assertTrue(evaluate('ci', 'develop', {}))

    def test_main_requires_successful_release_gate(self):
        self.assertTrue(evaluate('ci', 'main', self.develop))
        ready = dict(self.develop, **{'release-readiness': {'result': 'success'}})
        self.assertEqual(evaluate('ci', 'main', ready), [])
        for status in ('failure', 'cancelled', 'skipped'):
            ready['release-readiness']['result'] = status
            self.assertTrue(evaluate('ci', 'main', ready))

    def test_current_data_only_increment_is_not_release_ready(self):
        failures = evaluate('release', 'main', self.develop)
        for name in set(APPLICATION_CHECKS) - set(PG_CHECKS) - set(BUILD_CHECKS):
            self.assertIn(f'{name}: missing', failures)

    def test_all_application_checks_required_not_only_file_presence(self):
        ready = results(*(CORE_CHECKS + WEB_CHECKS + APPLICATION_CHECKS))
        self.assertEqual(evaluate('release', 'main', ready), [])
        for name in APPLICATION_CHECKS:
            for status in ('failure', 'cancelled', 'skipped'):
                broken = copy.deepcopy(ready)
                broken[name]['result'] = status
                self.assertTrue(evaluate('release', 'main', broken))
        for name in WEB_CHECKS:
            broken = copy.deepcopy(ready)
            del broken[name]
            self.assertIn(f'{name}: missing', evaluate('release', 'main', broken))
        self.assertTrue(evaluate('release', 'develop', ready))

    def test_develop_skip_must_be_explicit(self):
        del self.develop['release-readiness']
        self.assertTrue(evaluate('ci', 'develop', self.develop))

    def test_workflow_connects_web_jobs_to_required_gate(self):
        source = (Path(__file__).resolve().parents[2] / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        headers = list(re.finditer(r'(?m)^  ([a-z][a-z0-9-]+):\s*$', source))
        jobs = {match.group(1): source[match.end():headers[index + 1].start() if index + 1 < len(headers) else None]
                for index, match in enumerate(headers)}
        for name in WEB_CHECKS + PG_CHECKS:
            self.assertIn(name, jobs)
            self.assertRegex(jobs['ci-gate'], rf'(?m)^    needs: \[[^\n]*\b{re.escape(name)}\b[^\n]*\]$')
        self.assertRegex(jobs['docker-smoke'], r'(?m)^    needs: test$')
        self.assertFalse((Path(__file__).resolve().parents[2] / '.github/workflows/web-backend.yml').exists())

    def test_evaluator_regressions_are_mandatory_in_required_data_job(self):
        required = {'test_evaluation.py', 'test_evaluation_boundary.py',
                    'test_evaluation_tables.py', 'test_evaluation_diagnostics.py',
                    'test_evaluation_final_protocol.py'}
        self.assertIn('evaluation', checks.SUITES)
        folder, pattern, mandatory = checks.SUITES['evaluation']
        self.assertTrue(required <= mandatory)
        root = Path(__file__).resolve().parents[2]
        self.assertTrue(required <= {path.name for path in (root / folder).glob(pattern)})
        source = (root / '.github/workflows/ci.yml').read_text(encoding='utf8')
        data_job = source.split('\n  data:\n', 1)[1].split('\n  data-pdf:\n', 1)[0]
        self.assertIn('run: python -m scripts.ci.checks tests evaluation', data_job)

    def test_missing_holdout_inventory_fails_before_running(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / 'tests/unit'
            directory.mkdir(parents=True)
            for name in ('test_data_values.py', 'test_data_integration.py',
                         'test_data_d21.py', 'test_data_d22.py'):
                (directory / name).touch()
            with patch.object(checks, 'ROOT', root):
                with self.assertRaisesRegex(ValueError, 'Missing mandatory test files.*test_data_holdout_source'):
                    checks.run_tests('data')

    def test_missing_evaluation_inventory_fails_before_running(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'tests/unit').mkdir(parents=True)
            with patch.object(checks, 'ROOT', root):
                with self.assertRaisesRegex(ValueError, 'Missing mandatory test files'):
                    checks.run_tests('evaluation')

    def test_release_jobs_are_wired_and_use_tested_artifact_and_actual_provider(self):
        source = (Path(__file__).resolve().parents[2] / '.github/workflows/ci.yml').read_text(encoding='utf8')
        headers = list(re.finditer(r'(?m)^  ([a-z][a-z0-9-]+):\s*$', source))
        jobs = {m.group(1): source[m.end():headers[i + 1].start() if i + 1 < len(headers) else None]
                for i, m in enumerate(headers)}
        for name in APPLICATION_CHECKS:
            self.assertIn(name, jobs)
            self.assertRegex(jobs['release-readiness'], rf'(?m)^    needs: \[[^\n]*\b{re.escape(name)}\b[^\n]*\]$')
        self.assertIn('scripts.ci.application capture', jobs['test'])
        self.assertIn('scripts.ci.application smoke', jobs['application-artifact'])
        self.assertNotIn('mvn', jobs['application-artifact'])
        self.assertIn('scripts.ci.parity', jobs['parity'])
        self.assertIn('scripts.ci.native_e2e', jobs['e2e'])
        self.assertIn('scripts.ci.acceptance', jobs['e2e'])
        self.assertIn('postgres:16.6', jobs['e2e'])

    def test_ai_and_pdf_success_are_required_on_develop_and_main(self):
        for branch in ('develop', 'main'):
            baseline = dict(self.develop, **{'release-readiness': {
                'result': 'skipped' if branch == 'develop' else 'success'}})
            for name in ('ai', 'data-pdf'):
                for status in (None, 'failure', 'cancelled', 'skipped'):
                    broken = copy.deepcopy(baseline)
                    if status is None:
                        broken.pop(name, None)
                    else:
                        broken[name] = {'result': status}
                    self.assertTrue(evaluate('ci', branch, broken), (branch, name, status))

    def test_pr_base_is_authority_even_if_head_is_named_main(self):
        event = {'pull_request': {'base': {'ref': 'develop'}, 'head': {'ref': 'main'}}}
        self.assertEqual(target_branch('pull_request', 'refs/pull/17/merge', event), 'develop')
        event['pull_request']['base']['ref'] = 'main'
        self.assertEqual(target_branch('pull_request', 'refs/pull/17/merge', event), 'main')

    def test_push_and_dispatch_ignore_untrusted_input_branch(self):
        for event in ('push', 'workflow_dispatch'):
            payload = {'inputs': {'branch': 'develop'}}
            self.assertEqual(target_branch(event, 'refs/heads/main', payload), 'main')
            self.assertEqual(target_branch(event, 'refs/heads/develop', payload), 'develop')

    def test_unknown_events_tags_and_branches_fail_closed(self):
        for event, ref, payload in (
            ('pull_request_target', 'refs/heads/main', {}),
            ('workflow_run', 'refs/heads/main', {}),
            ('push', 'refs/tags/RELEASE_VietDoc_1.0.0', {}),
            ('workflow_dispatch', 'refs/heads/feature/main', {}),
            ('pull_request', 'refs/pull/1/merge', {}),
        ):
            with self.subTest(event=event, ref=ref):
                with self.assertRaises(ValueError):
                    target_branch(event, ref, payload)

    def test_empty_test_discovery_cannot_report_success(self):
        with patch.object(unittest.defaultTestLoader, 'discover', return_value=unittest.TestSuite()):
            with self.assertRaisesRegex(ValueError, 'No tests discovered'):
                checks.run_tests('data')

    def test_missing_mandatory_suite_file_fails_before_running(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'tests/unit').mkdir(parents=True)
            with patch.object(checks, 'ROOT', root):
                with self.assertRaisesRegex(ValueError, 'Missing mandatory test files'):
                    checks.run_tests('data')


class DataPdfRunnerTest(unittest.TestCase):
    def probe(self, name, outcomes, *, separate_pdf=False, tools=True):
        executed = []
        cases = []
        for test_id, outcome in outcomes:
            def body(test_id=test_id, outcome=outcome):
                executed.append(test_id)
                if outcome == 'skip':
                    raise unittest.SkipTest('probe dependency unavailable')
                if outcome == 'fail':
                    raise AssertionError('probe PDF mismatch')
            case = unittest.FunctionTestCase(body)
            case.id = lambda test_id=test_id: test_id
            cases.append(case)
        output = StringIO()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'test_cases.py').touch()
            config = {name: ('.', 'test_cases.py', {'test_cases.py'})}
            with patch.object(checks, 'ROOT', root), patch.object(checks, 'SUITES', config), \
                 patch.object(checks, 'MINIMUM_TESTS', {name: 1}), \
                 patch.object(checks.shutil, 'which', return_value='/tool' if tools else None), \
                 patch.object(unittest.defaultTestLoader, 'discover', return_value=unittest.TestSuite(cases)), \
                 patch.dict(checks.os.environ, {'GITHUB_STEP_SUMMARY': ''}), \
                 redirect_stdout(output), redirect_stderr(StringIO()):
                status = checks.run_tests(name, separate_pdf=separate_pdf)
        return status, json.loads(output.getvalue()), executed

    def test_portable_suite_delegates_pdf_explicitly_and_keeps_canonical_skip(self):
        cases = [(checks.PDF_TEST, 'fail'), (checks.CANONICAL_TEST, 'skip'), ('portable', 'pass')]
        status, report, executed = self.probe('data', cases, separate_pdf=True, tools=False)
        self.assertEqual(status, 0)
        self.assertEqual(report['delegated_to_pdf_job'], [checks.PDF_TEST])
        self.assertEqual((report['discovered'], report['selected'], report['run_count']), (3, 2, 2))
        self.assertNotIn(checks.PDF_TEST, executed)
        self.assertEqual(len(report['skipped']), 1)

    def test_default_data_suite_rejects_pdf_skip(self):
        status, report, _ = self.probe('data', [(checks.PDF_TEST, 'skip')])
        self.assertEqual(status, 1)
        self.assertEqual(report['delegated_to_pdf_job'], [])

    def test_portable_suite_still_rejects_other_skips_and_failures(self):
        for outcome in ('skip', 'fail'):
            with self.subTest(outcome=outcome):
                status, _, _ = self.probe('data', [(checks.PDF_TEST, 'pass'), ('portable', outcome)],
                                          separate_pdf=True)
                self.assertEqual(status, 1)

    def test_evaluation_suite_rejects_failures_and_skips(self):
        for outcome in ('pass', 'skip', 'fail'):
            with self.subTest(outcome=outcome):
                status, report, executed = self.probe('evaluation', [('oracle', outcome)])
                self.assertEqual(status, 0 if outcome == 'pass' else 1)
                self.assertEqual(executed, ['oracle'])
                self.assertEqual(report['run_count'], 1)

    def test_pdf_job_requires_tools_before_discovery(self):
        with self.assertRaisesRegex(ValueError, 'Missing required PDF tools: pdfinfo, pdfimages, pdftoppm'):
            self.probe('pdf', [(checks.PDF_TEST, 'pass')], tools=False)

    def test_pdf_job_executes_only_pdf_and_rejects_skip_or_mismatch(self):
        for outcome in ('pass', 'skip', 'fail'):
            with self.subTest(outcome=outcome):
                status, report, executed = self.probe('pdf', [(checks.PDF_TEST, outcome), ('other', 'fail')])
                self.assertEqual(status, 0 if outcome == 'pass' else 1)
                self.assertEqual(executed, [checks.PDF_TEST])
                self.assertEqual((report['selected'], report['run_count']), (1, 1))

    def test_missing_or_duplicate_pdf_test_cannot_be_delegated(self):
        for cases in ([('other', 'pass')], [(checks.PDF_TEST, 'pass')] * 2):
            for name in ('data', 'pdf'):
                with self.subTest(name=name, cases=cases), \
                     self.assertRaisesRegex(ValueError, 'exactly one mandatory PDF'):
                    self.probe(name, cases, separate_pdf=name == 'data')

    def test_pdf_delegation_cannot_be_used_for_other_suites(self):
        with self.assertRaisesRegex(ValueError, 'only valid for the Data suite'):
            checks.run_tests('contracts', separate_pdf=True)


if __name__ == '__main__':
    unittest.main()
