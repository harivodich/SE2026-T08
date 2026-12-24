"""Release false-green controls; fictional packets never represent measured quality."""
import hashlib
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET
import zipfile

from scripts.ci import acceptance, application, native_e2e


class MaintenanceDeltaTest(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = self.root / 'docs/reviews/v1-acceptance'
        self.base.mkdir(parents=True)
        self.index = self.base / 'index.json'
        service = self.root / 'src/vietdoc/pipeline/service.py'
        validator = self.root / 'scripts/ci/acceptance.py'
        service.parent.mkdir(parents=True)
        validator.parent.mkdir(parents=True)
        service.write_bytes(b'fictional old service')
        validator.write_bytes(b'fictional old validator')
        self.packet = dict(source_files=acceptance.fingerprint(self.root), candidate_id='fictional',
            jar_sha256='a'*64, release_manifest_sha256='b'*64, candidate_pins={'fixture': 'fixed'})
        self.index.write_text(json.dumps(self.packet))
        old_service, old_validator = application.sha(service), application.sha(validator)
        service.write_bytes(b'fictional reviewed service')
        validator.write_bytes(Path(acceptance.__file__).read_bytes())
        self.current = acceptance.fingerprint(self.root)
        for name, value in [('MAINTENANCE_BASELINE', application.sha(self.index)),
                            ('MAINTENANCE_SERVICE', (old_service, application.sha(service))),
                            ('MAINTENANCE_VALIDATOR_BASELINE', old_validator)]:
            patcher = patch.object(acceptance, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.native = dict(version=1, status='PASS', actual_native_provider=True, quality_acceptance=False,
            candidate_id='fictional', jar_sha256='a'*64, release_manifest_sha256='b'*64,
            candidate_pins={'fixture':'fixed'}, source_files=self.current, cases=[])
        for i, kind in enumerate(('receipt', 'invoice')):
            self.native['cases'].append(dict(type=kind, state='SUCCEEDED', ocr_version='test-native-tesseract',
                document_id=f'00000000-0000-4000-8000-{i+1:012d}',
                run_id=f'00000000-0000-4000-8000-{i+3:012d}',
                input_sha256=str(i)*64, canonical_sha256='c'*64, export_sha256='d'*64,
                metadata_projection_exact=True, strict_response_valid=True,
                canonical_promotion_verified=True, review_approve_export=True, evidence_text_entries=2))
        self.certificate = dict(version=1, baseline_index_sha256=application.sha(self.index),
                                source_files=self.current, native={'path':'maintenance-native.json', 'sha256':''})
        self.publish()

    def publish(self):
        native = self.base / 'maintenance-native.json'
        native.write_text(json.dumps(self.native))
        self.certificate['native']['sha256'] = application.sha(native)
        (self.base / 'maintenance-20261203.json').write_text(json.dumps(self.certificate))

    def test_exact_delta_reuses_only_historical_qualification(self):
        self.assertEqual(acceptance.maintenance_source(self.index, self.packet, self.root, self.current),
                         self.packet['source_files'])

    def test_unreviewed_runtime_delta_is_rejected(self):
        for changed in ('src/vietdoc/added.py', 'src/vietdoc/pipeline/service.py', 'specs/contracts/new.json'):
            with self.subTest(changed=changed):
                current = dict(self.current, **{changed:'f'*64})
                self.certificate['source_files'] = self.native['source_files'] = current
                self.publish()
                with self.assertRaises(ValueError):
                    acceptance.maintenance_source(self.index, self.packet, self.root, current)

    def test_failed_replayed_or_non_exercising_native_cases_are_rejected(self):
        case = self.native['cases'][1]
        for key, value in [('state','FAILED'), ('ocr_version','fixture-tesseract'),
                           ('document_id',self.native['cases'][0]['document_id']),
                           ('run_id','not-a-uuid'), ('input_sha256','x'*64),
                           ('metadata_projection_exact',False), ('review_approve_export',1),
                           ('evidence_text_entries',True)]:
            with self.subTest(key=key):
                old = case[key]
                case[key] = value
                self.publish()
                with self.assertRaises(ValueError):
                    acceptance.maintenance_source(self.index, self.packet, self.root, self.current)
                case[key] = old
        for case in self.native['cases']: case['evidence_text_entries'] = 0
        self.publish()
        with self.assertRaisesRegex(ValueError,'did not exercise'):
            acceptance.maintenance_source(self.index, self.packet, self.root, self.current)

    def test_rebound_or_mock_native_receipt_is_rejected(self):
        for key, value in [('actual_native_provider',False), ('source_files',self.packet['source_files']),
                           ('candidate_id','other'), ('jar_sha256','0'*64), ('quality_acceptance',True),
                           ('cases',[self.native['cases'][0]]), ('candidate_pins',{})]:
            with self.subTest(key=key):
                old = self.native[key]
                self.native[key] = value
                self.publish()
                with self.assertRaises(ValueError):
                    acceptance.maintenance_source(self.index, self.packet, self.root, self.current)
                self.native[key] = old

    def test_missing_tampered_or_unsafe_certificate_is_rejected(self):
        path = self.base / 'maintenance-20261203.json'
        for raw in ['{}', '{"version":1,"version":1}', None]:
            if raw is None: path.unlink()
            else: path.write_text(raw)
            with self.assertRaises((ValueError, OSError)):
                acceptance.maintenance_source(self.index, self.packet, self.root, self.current)
        for location in ('../outside.json', '/absolute.json', 'C:\\outside.json'):
            self.certificate['native']['path'] = location
            self.publish()
            with self.assertRaises(ValueError):
                acceptance.maintenance_source(self.index, self.packet, self.root, self.current)


def test_release_fingerprint_tracks_native_provisioner_and_build_context(tmp_path):
    provisioner = tmp_path/'scripts/provision_vietocr_runtime.py'
    provisioner.parent.mkdir()
    provisioner.write_text('fictional source')
    context = tmp_path/'.dockerignore'
    context.write_text('**\n!src/**\n')
    first = acceptance.fingerprint(tmp_path)
    assert set(first) == {'scripts/provision_vietocr_runtime.py', '.dockerignore'}
    context.write_text('**\n!src/**\n!secrets/**\n')
    assert acceptance.fingerprint(tmp_path)['.dockerignore'] != first['.dockerignore']
    provisioner.write_text('changed fictional build source')
    assert acceptance.fingerprint(tmp_path)['scripts/provision_vietocr_runtime.py'] != first['scripts/provision_vietocr_runtime.py']


class ReviewUiReleaseTest(unittest.TestCase):
    def setUp(self):
        base = acceptance.ROOT / 'docs/reviews/v1-acceptance'
        self.packet = acceptance.read(base / 'index.json')
        self.cert = acceptance.read(base / 'review-ui-20261224.json')
        self.current = dict(self.packet['source_files'])
        self.current['backend/src/main/resources/static/app.js'] = application.sha(
            acceptance.ROOT / 'backend/src/main/resources/static/app.js')
        self.current['scripts/ci/acceptance.py'] = application.sha(Path(acceptance.__file__))

    def verify(self):
        return acceptance.review_jar(self.packet, self.current, self.cert)

    def test_bound_ui_replay(self):
        self.assertEqual(self.verify(), self.cert['replay']['jar_sha256'])
        self.assertNotEqual(self.verify(), self.packet['jar_sha256'])

    def test_no_other_inventory_change_can_reuse_replay(self):
        for name in ('backend/src/main/resources/static/app.js', 'scripts/ci/acceptance.py',
                     'src/vietdoc/pipeline/service.py', 'extra.py', '.github/workflows/ci.yml'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                acceptance.review_jar(self.packet, {**self.current, name: '0'*64}, self.cert)
        del self.current['backend/pom.xml']
        with self.assertRaises(ValueError):
            self.verify()

    def test_changed_or_incomplete_replay_fails(self):
        for key in ('source_files', 'browser', 'cpu_bundle', 'process_restart', 'cases',
                    'backup_restore', 'jar_sha256', 'database', 'release_manifest_sha256'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                evidence = copy.deepcopy(self.cert)
                del evidence['replay'][key]
                acceptance.review_jar(self.packet, self.current, evidence)
        self.cert['validator_sha256'] = '0'*64
        with self.assertRaises(ValueError):
            self.verify()


class NativeCommandTest(unittest.TestCase):
    def test_browser_handoff_binds_session_and_removes_private_credentials(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as raw:
            root=Path(raw)
            def browser(_):
                session=json.loads((root/'browser-private.json').read_text())
                self.assertEqual(session['password'],'fictional-test-password')
                report={k:session[k] for k in ('nonce','candidate_id','source_sha','jar_sha256')}
                report.update(status='PASS',actual_native_provider=True,checks=list(acceptance.BROWSER_CHECKS),
                    document_id='00000000-0000-4000-8000-000000000001',
                    export_id='00000000-0000-4000-8000-000000000002',export_sha256='0'*64)
                (root/'browser-result.json').write_text(json.dumps(report))
            with patch.object(native_e2e.time,'sleep',side_effect=browser):
                result=native_e2e.await_browser_review(root,18080,'fictional-test-password',
                    [SimpleNamespace(poll=lambda:None)],candidate_id='fictional',source_sha='a'*40,jar_sha256='b'*64)
            self.assertEqual(result['status'],'PASS')
            self.assertFalse((root/'browser-private.json').exists())
            self.assertNotIn('fictional-test-password',json.dumps(result))
            private=root/'browser-private.json';private.write_text('existing fictional file')
            with self.assertRaises(FileExistsError):
                native_e2e.await_browser_review(root,18080,'fictional',[],candidate_id='fictional',
                    source_sha='a'*40,jar_sha256='b'*64)
            self.assertEqual(private.read_text(),'existing fictional file')

    def test_schema_decoder_needs_an_explicit_matching_release_selection(self):
        with tempfile.TemporaryDirectory() as raw:
            root=Path(raw);config=root/'config.yaml';config.write_text('fictional')
            snapshot=root/'snapshot';snapshot.mkdir();(snapshot/'manifest.json').write_text('fictional')
            settings={'config':str(config),'config-sha256':native_e2e.sha(config),
                      'snapshot':str(snapshot),'snapshot-manifest-sha256':native_e2e.sha(snapshot/'manifest.json'),
                      'decoding-profile':'xgrammar-json-schema.v1'}
            path=root/'settings.json';path.write_text(json.dumps(settings))
            command,_=native_e2e.compute_command(18090,path)
            self.assertIn('--decoding-profile',command)
            selection=root/'extractor.json'
            payload=dict(config_sha256=settings['config-sha256'],snapshot_manifest_sha256=settings['snapshot-manifest-sha256'],
                         run_manifest_sha256=None)
            selection.write_text(json.dumps(payload))
            release=SimpleNamespace(files=[SimpleNamespace(path='extractor.json')],file=lambda _:selection)
            with self.assertRaisesRegex(ValueError,'selection does not match pins'):
                native_e2e.preflight_candidate(release,settings)
            payload['decoding_profile']=settings['decoding-profile'];selection.write_text(json.dumps(payload))
            native_e2e.preflight_candidate(release,settings)
            settings['decoding-profile']='unknown';path.write_text(json.dumps(settings))
            with self.assertRaises(ValueError):
                native_e2e.candidate_options(path)

    def test_native_ocr_identity_rechecks_frozen_release_bytes(self):
        from vietdoc.ml.release_manifest import load_release
        with tempfile.TemporaryDirectory() as raw:
            root=Path(raw)/'fictional';root.mkdir()
            (root/'ocr').mkdir();(root/'ocr/weight.bin').write_bytes(b'fictional test bytes')
            (root/'pipeline.json').write_text(json.dumps(dict(ocr_artifact_version=2)))
            files=[dict(path=p.relative_to(root).as_posix(),sha256=application.sha(p),size_bytes=p.stat().st_size)
                   for p in [root/'pipeline.json',root/'ocr/weight.bin']]
            (root/'manifest.json').write_text(json.dumps(dict(manifest_version=1,pipeline_manifest_id='fictional',files=files)))
            release=load_release(root.parent,'fictional')
            identity=native_e2e.ocr_identity(release,'test-native-tesseract-v2')
            self.assertEqual(identity['files']['ocr/weight.bin']['sha256'],application.sha(root/'ocr/weight.bin'))
            (root/'ocr/weight.bin').write_bytes(b'changed after release validation')
            with self.assertRaisesRegex(ValueError,'release bytes changed'):
                native_e2e.ocr_identity(release,'test-native-tesseract-v2')

    def test_review_replay_reuses_key_and_exact_response_across_restart(self):
        class Client:
            def __init__(self):
                self.calls = []
            def request(self, method, path, expected, **kwargs):
                self.calls.append((method, path, expected, kwargs))
                return b'{"id":"original-revision"}'
        client = Client()
        payload = {'expected_document_version': 1}
        response, raw, key = native_e2e.review_replay(client, '/documents/one/review', payload)
        self.assertEqual(response['id'], 'original-revision')
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(client.calls[0][3]['headers'], client.calls[1][3]['headers'])
        restarted = Client()
        native_e2e.review_replay(restarted, '/documents/one/review', payload, key=key, original=raw)
        self.assertEqual(len(restarted.calls), 1)
        with self.assertRaisesRegex(ValueError, 'replay changed'):
            native_e2e.review_replay(restarted, '/documents/one/review', payload,
                                     key=key, original=b'{"id":"other"}')

    def test_remote_database_is_rejected_before_creating_runtime_files(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw) / 'should-not-exist'
            with self.assertRaisesRegex(ValueError, 'loopback PostgreSQL'):
                native_e2e.run(Path('missing.jar'), root, 'jdbc:postgresql://production.example:5432/business',
                               'java', 'a' * 40)
            self.assertFalse(root.exists())

    def test_default_is_actual_runtime_and_candidate_never_silently_falls_back(self):
        command, extractor = native_e2e.compute_command(18090)
        self.assertEqual(extractor, 'b0')
        self.assertIn('vietdoc.entrypoints.api.app:create_runtime_app', command)
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / 'candidate.json'
            path.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'explicit config'):
                native_e2e.compute_command(18090, path)
            settings = {'config': '/fixed/config.yaml', 'config-sha256': 'a' * 64,
                        'snapshot': '/fixed/snapshot', 'snapshot-manifest-sha256': 'b' * 64}
            path.write_text(json.dumps(settings))
            command, extractor = native_e2e.compute_command(18090, path)
            self.assertEqual(extractor, 'qwen-local')
            self.assertIn('scripts.serve_compute_candidate', command)
            self.assertIn('a' * 64, command)
            settings['arbitrary-python-command'] = 'bad'
            path.write_text(json.dumps(settings))
            with self.assertRaises(ValueError):native_e2e.compute_command(18090, path)

    def test_explicit_release_requires_manifest_pin_before_runtime_directory(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            with self.assertRaisesRegex(ValueError, 'pinned release manifest'):
                native_e2e.run(Path('missing.jar'), root / 'run',
                    'jdbc:postgresql://127.0.0.1:5432/isolated', 'java', 'a' * 40,
                    models=root / 'models')
            self.assertFalse((root / 'run').exists())
            release = root / 'models' / 'candidate'
            release.mkdir(parents=True)
            (release / 'manifest.json').write_text('fictional manifest')
            with self.assertRaisesRegex(ValueError, 'manifest missing or changed'):
                native_e2e.run(Path('missing.jar'), root / 'run',
                    'jdbc:postgresql://127.0.0.1:5432/isolated', 'java', 'a' * 40,
                    models=root / 'models', manifest_id='candidate',
                    release_manifest_sha256='0' * 64)
            self.assertFalse((root / 'run').exists())

    def test_candidate_preflight_rejects_changed_pins_and_selection(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            config = root / 'config.yaml'
            config.write_text('fictional config')
            snapshot = root / 'snapshot'
            snapshot.mkdir()
            (snapshot / 'manifest.json').write_text('fictional snapshot')
            selection = root / 'extractor.json'
            settings = {'config': str(config), 'config-sha256': native_e2e.sha(config),
                        'snapshot': str(snapshot),
                        'snapshot-manifest-sha256': native_e2e.sha(snapshot / 'manifest.json')}
            selected = dict(config_sha256=settings['config-sha256'],
                            snapshot_manifest_sha256=settings['snapshot-manifest-sha256'],
                            run_manifest_sha256=None)
            selection.write_text(json.dumps(selected))
            release = SimpleNamespace(files=[SimpleNamespace(path='extractor.json')],
                                      file=lambda name: selection)
            native_e2e.preflight_candidate(release, settings)
            config.write_text('changed config')
            with self.assertRaisesRegex(ValueError, 'config pin mismatch'):
                native_e2e.preflight_candidate(release, settings)
            config.write_text('fictional config')
            selected['config_sha256'] = 'b' * 64
            selection.write_text(json.dumps(selected))
            with self.assertRaisesRegex(ValueError, 'selection does not match pins'):
                native_e2e.preflight_candidate(release, settings)

    def test_readiness_retries_only_transient_status(self):
        class Process:
            def poll(self):return None
        class Client:
            calls = 0
            def json(self, method, path):
                self.calls += 1
                if self.calls == 1:raise native_e2e.HttpStatusMismatch(method, path, 200, 503)
                return {'status': 'READY'}
        client = Client()
        self.assertEqual('READY', native_e2e.wait_ready(client, '/health/ready', [Process()],
                                                       timeout=2, poll_seconds=0)['status'])
        self.assertEqual(2, client.calls)
        class Unauthorized(Client):
            def json(self, method, path):
                raise native_e2e.HttpStatusMismatch(method, path, 200, 401)
        with self.assertRaises(native_e2e.HttpStatusMismatch):
            native_e2e.wait_ready(Unauthorized(), '/health/ready', [Process()],
                                 timeout=2, poll_seconds=0)


class ArtifactEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.reports = self.root / 'surefire-reports'
        self.reports.mkdir()
        self.xml = self.reports / 'TEST-required.xml'
        suite = ET.Element('testsuite', tests=str(sum(application.MINIMUM_COUNTS.values())), failures='0', errors='0', skipped='0')
        for name in sorted(application.REQUIRED_TESTS):
            for index in range(application.MINIMUM_COUNTS[name]):
                ET.SubElement(suite, 'testcase', classname='fixture.' + name, name=f'fictionalCase{index}')
        ET.ElementTree(suite).write(self.xml)
        self.jar = self.root / 'app.jar'
        resources = application.ROOT / 'backend/src/main/resources'
        with zipfile.ZipFile(self.jar, 'w') as bundle:
            paths = [resources / name for name in application.ASSETS]
            paths += list((resources / 'contracts').glob('*.schema.json'))
            paths += list((resources / 'db/migration').glob('*.sql'))
            for path in paths:bundle.write(path, 'BOOT-INF/classes/' + path.relative_to(resources).as_posix())
        self.receipt = self.root / 'receipt.json'
        self.sha = 'a' * 40

    def test_capture_verify_then_reject_rebuilt_or_modified_bytes(self):
        application.capture(self.jar, self.reports, self.sha, self.receipt)
        application.verify(self.jar, self.reports, self.receipt, self.sha)
        self.jar.write_bytes(self.jar.read_bytes() + b'changed')
        with self.assertRaisesRegex(ValueError, 'JAR bytes'):
            application.verify(self.jar, self.reports, self.receipt, self.sha)

    def test_changed_source_or_junit_cannot_reuse_receipt(self):
        application.capture(self.jar, self.reports, self.sha, self.receipt)
        with self.assertRaisesRegex(ValueError, 'source SHA'):
            application.verify(self.jar, self.reports, self.receipt, 'b' * 40)
        self.xml.write_text('<testsuite tests="0" failures="0" errors="0" skipped="0"/>')
        with self.assertRaisesRegex(ValueError, 'Empty'):
            application.verify(self.jar, self.reports, self.receipt, self.sha)

    def test_failure_skip_or_missing_required_class_cannot_pass(self):
        original = self.xml.read_bytes()
        for state in ('failures', 'errors', 'skipped'):
            tree = ET.fromstring(original)
            tree.set(state, '1')
            ET.ElementTree(tree).write(self.xml)
            with self.assertRaises(ValueError):application.reports(self.reports)
        tree = ET.fromstring(original)
        tree[0].set('classname', 'fixture.UnrelatedTest')
        ET.ElementTree(tree).write(self.xml)
        with self.assertRaisesRegex(ValueError, 'inventory shrank'):
            application.reports(self.reports)


class QualityPacketTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'src/vietdoc').mkdir(parents=True)
        (self.root / 'src/vietdoc/fictional.py').write_text('fictional source inventory')
        self.ids = [f'{kind}/{metric}' for kind in ('receipt', 'invoice') for metric in acceptance.METRICS]
        self.documents = {
            'policy': dict(status='frozen', final_open_permitted=True,
                minimums={key: float(acceptance.MINIMUMS[key.split('/')[1]]) for key in self.ids},
                population=dict(base_documents=200,bases_per_type=100,families=4,bases_per_family=50,
                                variants=['clean','mild','crop','unreadable'])),
            'quality': {key: dict(value=0.99, support=400,numerator=396,denominator=400) for key in self.ids},
            'candidate_e2e': dict(status='PASS', actual_native_provider=True, database='PostgreSQL',
                                  candidate_id='fictional-unit-test', extractor='qwen-local',
                                  cases=[dict(type='receipt', state='SUCCEEDED'),
                                         dict(type='invoice', state='SUCCEEDED')])}
        self.packet = dict(version=1, status='accepted', final_status='completed', candidate_id='fictional-unit-test',
            source_files=acceptance.fingerprint(self.root), reports={}, checks=[dict(id=key, report='quality',
                value_pointer='/' + key.replace('/', '~1') + '/value',
                support_pointer='/' + key.replace('/', '~1') + '/support') for key in self.ids])
        self.packet.update(source_sha='a' * 40, jar_sha256='b' * 64,
            release_manifest_sha256='c' * 64,
            candidate_pins={'config-sha256': 'd' * 64, 'snapshot-manifest-sha256': 'e' * 64,
                            'run-manifest-sha256': 'f' * 64, 'ocr-artifact-version': '2'})
        self.jar=self.root/'backend/target/vietdoc-backend-1.0.0.jar'
        self.jar.parent.mkdir(parents=True)
        self.jar.write_bytes(b'fictional unit artifact; not a runnable application')
        self.packet['jar_sha256']=application.sha(self.jar)
        self.documents['candidate_e2e'].update(
            source_sha=self.packet['source_sha'], jar_sha256=self.packet['jar_sha256'],
            source_files=copy.deepcopy(self.packet['source_files']),
            model_release=self.packet['candidate_id'],
            release_manifest_sha256=self.packet['release_manifest_sha256'],
            candidate_pins=copy.deepcopy(self.packet['candidate_pins']))
        self.documents['candidate_e2e'].update(
            process_restart=dict(status='PASS',replayed_reviews=2),
            backup_restore=dict(status='PASS',documents=2,same_jar_sha256=self.packet['jar_sha256']))
        self.documents['candidate_e2e']['browser']=dict(status='PASS',actual_native_provider=True,
            candidate_id=self.packet['candidate_id'],source_sha=self.packet['source_sha'],
            jar_sha256=self.packet['jar_sha256'],document_id='00000000-0000-4000-8000-000000000001',
            export_id='00000000-0000-4000-8000-000000000002',export_sha256='0'*64,checks=['native-upload','edit-revision',
                'rerun-preserves-head','adopt-revision','history-read-only',
                'required-field-blocks-approval','approve-export'])
        evaluator=hashlib.sha256().hexdigest()  # This fictional source root contains no evaluator files.
        manifest='1'*64
        self.documents['custody']=dict(artifact_version='vietdoc.holdout-custody-packet.v1',purpose='holdout',
            counts=dict(bases=200,samples=800,bases_by_type={'receipt':100,'invoice':100},
                        bases_by_family={f'fictional-{n}':50 for n in range(4)}),
            files={'dataset/manifest.json':dict(sha256=manifest)})
        self.documents['final_protocol']=dict(artifact_version='vietdoc.final-evaluation-pins.v1',
            dataset_manifest=dict(path='dataset/manifest.json',sha256=manifest),evaluator_source_sha256=evaluator,
            candidates={'M1':dict(config=[dict(sha256='d'*64)],model=[dict(sha256='e'*64),dict(sha256='f'*64)],
                                 release=[dict(sha256='c'*64)],source=[dict(sha256='3'*64)],ocr=[dict(sha256='4'*64)])})
        provenance=dict(config_file_sha256='d'*64,snapshot_manifest_sha256='e'*64,
                        run_manifest_sha256='f'*64,output_semantics='serving-raw-schema-and-evidence.v1')
        self.documents['final_controls']=dict(artifact_version='vietdoc.frozen-final-controls.v1',
            decision=dict(actor='fictional-unit-test',authority_reference='not a real approval',final_open_permitted=True),
            prediction_provenance={'M1':provenance})
        self.documents['final_scores']=dict(status='scored_frozen_final',manifest_sha256=manifest,
            evaluator_source_sha256=evaluator,candidates={'M1':'5'*64},
            evaluation_population=dict(selection='final',sample_ids=[f'fictional-{n}' for n in range(800)]))
        self.documents['quality'].update(inputs=dict(manifest_sha256=manifest,evaluator_source_sha256=evaluator,
            predictions_sha256='5'*64,prediction_metadata=copy.deepcopy(provenance)),
            population=dict(split_counts={'final':800}))
        metrics=self.documents['quality']
        quality=dict(inputs=metrics['inputs'],population=metrics['population'],scalar={},slices={})
        raw_schema={'inputs':copy.deepcopy(metrics['inputs'])}
        checks=[]
        for kind in ('receipt','invoice'):
            quality['scalar'][kind]={'normalized_exact_match':metrics[kind+'/present_scalar_em']}
            quality['scalar'][kind+'/total_amount']={'normalized_exact_match':metrics[kind+'/total_em']}
            quality['slices']['type/'+kind]={'tables':{metric:metrics[kind+'/'+metric] for metric in
                ('matched_cell_accuracy','exact_row_accuracy')}}
            raw_schema[kind]={'raw_schema_validity':metrics[kind+'/raw_schema_validity']}
            locations={
                'raw_schema_validity':('raw_schema',f'/{kind}/raw_schema_validity'),
                'present_scalar_em':('quality',f'/scalar/{kind}/normalized_exact_match'),
                'total_em':('quality',f'/scalar/{kind}~1total_amount/normalized_exact_match'),
                'matched_cell_accuracy':('quality',f'/slices/type~1{kind}/tables/matched_cell_accuracy'),
                'exact_row_accuracy':('quality',f'/slices/type~1{kind}/tables/exact_row_accuracy')}
            checks.extend(dict(id=kind+'/'+metric,report=report,value_pointer=path+'/value',
                support_pointer=path+'/support') for metric,(report,path) in locations.items())
        self.documents['quality'],self.documents['raw_schema']=quality,raw_schema
        self.packet['checks']=checks
        members=[dict(sample_id=f'fictional-{n}',base_id=f'base-{n//4}',family_id=f'fictional-{n//200}',
            document_type='receipt' if n<400 else 'invoice',split='final',quality='clean' if n%4==0 else 'bounded')
            for n in range(800)]
        self.documents['final_manifest']=dict(samples=members)
        manifest=hashlib.sha256(json.dumps(self.documents['final_manifest']).encode()).hexdigest()
        self.documents['final_protocol']['dataset_manifest']['sha256']=manifest
        self.documents['custody']['files']['dataset/manifest.json']['sha256']=manifest
        self.documents['final_scores']['manifest_sha256']=manifest
        self.documents['quality']['inputs']['manifest_sha256']=manifest
        self.documents['raw_schema']['inputs']['manifest_sha256']=manifest
        self.documents['quality']['samples']=[dict(sample_id=s['sample_id'],document_type=s['document_type']) for s in members]
        self.documents['raw_schema']['sample_ids']=[s['sample_id'] for s in members]
        self.documents['ocr_identity']=dict(version='vietdoc.native-ocr-identity.v1',ocr_version='fictional-native-tesseract-v2',
            artifact_version=2,release_manifest_sha256=self.packet['release_manifest_sha256'],
            pipeline_profile_sha256='6'*64,files={'ocr/fictional.bin':dict(sha256='7'*64,size_bytes=1)})
        self.documents['candidate_e2e']['ocr_identity']=copy.deepcopy(self.documents['ocr_identity'])
        for case in self.documents['candidate_e2e']['cases']:case['ocr_version']=self.documents['ocr_identity']['ocr_version']
        ocr_digest=hashlib.sha256(json.dumps(self.documents['ocr_identity']).encode()).hexdigest()
        self.documents['final_protocol']['candidates']['M1']['ocr']=[dict(sha256=ocr_digest)]
        self.documents['final_controls']['prediction_provenance']['M1']['ocr_identity_sha256']=ocr_digest
        self.documents['quality']['inputs']['prediction_metadata']['ocr_identity_sha256']=ocr_digest
        self.refresh_source_freeze()
        self.index = self.root / 'index.json'

    def refresh_source_freeze(self):
        self.documents['source_inventory']=copy.deepcopy(self.packet['source_files'])
        digest=hashlib.sha256(json.dumps(self.documents['source_inventory']).encode()).hexdigest()
        self.documents['final_protocol']['candidates']['M1']['source']=[dict(sha256=digest)]

    def publish(self):
        def write(name):
            data=self.documents[name]
            raw = json.dumps(data).encode()
            (self.root / (name + '.json')).write_bytes(raw)
            self.packet['reports'][name] = dict(path=name + '.json', sha256=hashlib.sha256(raw).hexdigest())
        for name in ('policy','custody','final_protocol'):write(name)
        refs=self.packet['reports']
        self.documents['final_controls'].update(protocol_sha256=refs['final_protocol']['sha256'],
            policy=refs['policy'],custody=refs['custody'],source_files=self.packet['source_files'])
        write('final_controls')
        self.documents['final_scores']['final_protocol']=dict(protocol_sha256=refs['final_protocol']['sha256'],
            freeze_sha256=refs['final_controls']['sha256'],policy_sha256=refs['policy']['sha256'],
            custody_sha256=refs['custody']['sha256'],selection='final')
        for name in self.documents:write(name)
        self.index.write_text(json.dumps(self.packet))

    def test_positive_packet_and_missing_packet(self):
        with self.assertRaisesRegex(ValueError, 'V1_NOT_READY'):
            acceptance.check(self.index, self.root)
        self.publish()
        self.assertEqual(acceptance.check(self.index, self.root)['per_type_checks'], 10)

    def test_missing_or_rebound_browser_cannot_satisfy_release(self):
        original=copy.deepcopy(self.documents['candidate_e2e']['browser'])
        for key,value in (('status','NOT_RUN'),('actual_native_provider',False),('candidate_id','other'),
                          ('jar_sha256','0'*64),('source_sha','0'*40),('checks',[])):
            with self.subTest(key=key):
                self.documents['candidate_e2e']['browser']=dict(original,**{key:value})
                self.publish()
                with self.assertRaisesRegex(ValueError,'browser'):
                    acceptance.check(self.index,self.root)
        self.documents['candidate_e2e'].pop('browser')
        self.publish()
        with self.assertRaisesRegex(ValueError,'browser'):acceptance.check(self.index,self.root)

    def test_decoder_selection_is_bound_and_unknown_profiles_rejected(self):
        for profile, valid in (('greedy.v1', True), ('xgrammar-json-schema.v1', True), ('unknown', False)):
            with self.subTest(profile=profile):
                self.packet['candidate_pins']['decoding-profile']=profile
                self.documents['candidate_e2e']['candidate_pins']=copy.deepcopy(self.packet['candidate_pins'])
                self.publish()
                if valid:
                    self.assertEqual(acceptance.check(self.index,self.root)['status'],'PASS')
                else:
                    with self.assertRaises(ValueError):acceptance.check(self.index,self.root)

    def test_proposed_policy_or_b0_fixture_is_not_model_acceptance(self):
        self.documents['policy']['status'] = 'proposed'
        self.publish()
        with self.assertRaisesRegex(ValueError, 'policy/final-open'):
            acceptance.check(self.index, self.root)
        self.documents['policy']['status'] = 'frozen'
        self.documents['candidate_e2e']['extractor'] = 'b0'
        self.publish()
        with self.assertRaisesRegex(ValueError, 'actual accepted model'):
            acceptance.check(self.index, self.root)

    def test_failed_missing_and_duplicate_e2e_cases_cannot_pass(self):
        for cases in (
                [dict(type='receipt', state='FAILED'), dict(type='invoice', state='SUCCEEDED')],
                [dict(type='receipt'), dict(type='invoice')],
                [dict(type='receipt', state='SUCCEEDED'), dict(type='invoice', state='SUCCEEDED'),
                 dict(type='receipt', state='SUCCEEDED')]):
            with self.subTest(cases=cases):
                self.documents['candidate_e2e']['cases'] = cases
                self.publish()
                with self.assertRaisesRegex(ValueError, 'E2E cases'):
                    acceptance.check(self.index, self.root)

    def test_e2e_source_jar_release_and_config_must_match_frozen_packet(self):
        original = copy.deepcopy(self.documents['candidate_e2e'])
        for key in ('source_sha', 'source_files', 'jar_sha256', 'model_release', 'release_manifest_sha256', 'candidate_pins'):
            for missing in (False, True):
                with self.subTest(key=key, missing=missing):
                    self.documents['candidate_e2e'] = copy.deepcopy(original)
                    if missing:
                        self.documents['candidate_e2e'].pop(key)
                    else:
                        self.documents['candidate_e2e'][key] = 'wrong'
                    self.publish()
                    with self.assertRaisesRegex(ValueError, 'E2E provenance'):
                        acceptance.check(self.index, self.root)

    def test_runtime_dependency_and_release_tooling_changes_invalidate_packet(self):
        for name in ('pyproject.toml', '.github/workflows/ci.yml', 'scripts/ci/acceptance.py',
                     'scripts/serve_compute_candidate.py','infra/qwen-inference.Dockerfile','backend/pom.xml'):
            with self.subTest(name=name):
                path = self.root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('frozen fictional bytes')
                self.packet['source_files'] = acceptance.fingerprint(self.root)
                self.documents['candidate_e2e']['source_files']=copy.deepcopy(self.packet['source_files'])
                self.refresh_source_freeze()
                self.publish()
                self.assertEqual(acceptance.check(self.index, self.root)['status'], 'PASS')
                path.write_text('changed fictional bytes')
                with self.assertRaisesRegex(ValueError, 'source changed'):
                    acceptance.check(self.index, self.root)

    def test_raw_schema_failure_or_zero_support_or_bool_support_cannot_pass(self):
        key = 'receipt/raw_schema_validity'
        for value, support in ((0, 10), (None, 10), (1, 0), (1, True)):
            self.documents['raw_schema']['receipt']['raw_schema_validity'] = dict(value=value, support=support)
            self.publish()
            with self.assertRaises(ValueError):acceptance.check(self.index, self.root)

    def test_weaker_policy_tiny_population_and_untrained_candidate_cannot_pass(self):
        mutations = [
            lambda: self.documents['policy']['minimums'].update({'receipt/raw_schema_validity':0.85}),
            lambda: self.documents['policy']['population'].update(base_documents=2),
            lambda: self.documents['raw_schema']['receipt']['raw_schema_validity'].update(support=10),
            lambda: self.packet['candidate_pins'].update({'run-manifest-sha256':None}),
            lambda: self.documents['candidate_e2e']['process_restart'].update(status='NOT_RUN'),
            lambda: self.documents['candidate_e2e']['backup_restore'].update(status='NOT_RUN'),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                documents,packet=copy.deepcopy(self.documents),copy.deepcopy(self.packet)
                mutate();self.publish()
                with self.assertRaises(ValueError):acceptance.check(self.index,self.root)
                self.documents,self.packet=documents,packet

    def test_rebound_but_unrelated_final_scores_cannot_pass(self):
        mutations=[
            lambda:self.documents['final_controls']['decision'].update(final_open_permitted=False),
            lambda:self.documents['final_controls']['prediction_provenance']['M1'].update(run_manifest_sha256='0'*64),
            lambda:self.documents['final_protocol']['dataset_manifest'].update(sha256='0'*64),
            lambda:self.documents['final_protocol'].update(evaluator_source_sha256='0'*64),
            lambda:self.documents['quality']['inputs'].update(predictions_sha256='0'*64),
            lambda:self.documents['final_scores']['evaluation_population'].update(selection='dev'),
            lambda:self.documents['custody']['counts'].update(samples=80),
            lambda:self.documents['final_scores'].update(status='prepared_not_frozen'),
        ]
        for mutate in mutations:
            documents,packet=copy.deepcopy(self.documents),copy.deepcopy(self.packet)
            with self.subTest(mutation=mutate):
                mutate();self.publish()
                with self.assertRaisesRegex(ValueError,'frozen final'):
                    acceptance.check(self.index,self.root)
            self.documents,self.packet=documents,packet

    def test_passing_value_must_match_its_own_counts(self):
        self.documents['raw_schema']['receipt']['raw_schema_validity']['numerator']=0
        self.publish()
        with self.assertRaisesRegex(ValueError,'counts'):
            acceptance.check(self.index,self.root)

    def test_passing_other_type_metric_cannot_hide_receipt_failure(self):
        self.documents['raw_schema']['receipt']['raw_schema_validity'].update(value=.5,numerator=200)
        check=next(c for c in self.packet['checks'] if c['id']=='receipt/raw_schema_validity')
        check.update(value_pointer='/invoice/raw_schema_validity/value',support_pointer='/invoice/raw_schema_validity/support')
        self.publish()
        with self.assertRaisesRegex(ValueError,'metric mapping'):
            acceptance.check(self.index,self.root)

    def test_raw_validity_cannot_shrink_denominator_while_claiming_all_case_support(self):
        self.documents['raw_schema']['receipt']['raw_schema_validity'].update(numerator=99,denominator=100)
        self.publish()
        with self.assertRaisesRegex(ValueError,'counts'):
            acceptance.check(self.index,self.root)

    def test_frozen_source_ocr_and_exact_membership_cannot_be_rebound(self):
        mutations=[
            lambda:self.documents['final_protocol']['candidates']['M1']['source'][0].update(sha256='0'*64),
            lambda:self.documents['final_protocol']['candidates']['M1']['ocr'][0].update(sha256='0'*64),
            lambda:self.documents['final_scores']['evaluation_population']['sample_ids'].__setitem__(0,'another-final-id'),
        ]
        for mutate in mutations:
            documents,packet=copy.deepcopy(self.documents),copy.deepcopy(self.packet)
            with self.subTest(mutation=mutate):
                mutate();self.publish()
                with self.assertRaisesRegex(ValueError,'frozen final'):
                    acceptance.check(self.index,self.root)
            self.documents,self.packet=documents,packet

    def test_same_source_cannot_substitute_a_different_jar(self):
        self.publish()
        self.jar.write_bytes(b'different packaged artifact')
        with self.assertRaisesRegex(ValueError,'tested application artifact'):
            acceptance.check(self.index,self.root)

    def test_changed_report_source_missing_metric_and_path_escape_rejected(self):
        self.publish()
        (self.root / 'quality.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'bytes changed'):
            acceptance.check(self.index, self.root)
        self.publish()
        (self.root / 'src/vietdoc/new.py').write_text('new model implementation')
        with self.assertRaisesRegex(ValueError, 'source changed'):
            acceptance.check(self.index, self.root)
        self.packet['source_files'] = acceptance.fingerprint(self.root)
        self.packet['checks'].pop()
        self.publish()
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            acceptance.check(self.index, self.root)
        self.packet['reports']['quality']['path'] = '../quality.json'
        self.index.write_text(json.dumps(self.packet))
        with self.assertRaisesRegex(ValueError, 'Unsafe'):
            acceptance.check(self.index, self.root)


if __name__ == '__main__':
    unittest.main()
