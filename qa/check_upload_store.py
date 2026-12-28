"""Durability, cold-start recovery, credential boundaries and storage outages. No real services."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flask import Flask
from werkzeug.exceptions import HTTPException, ServiceUnavailable
import upload_store as store


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class FakeStorage:
    def __init__(self):
        self.files = {}
        self.calls = []
        self.outage = False

    def open(self, request, timeout):
        self.calls.append(request)
        if self.outage:
            raise URLError('simulated outage')
        path = request.full_url.split('/storage/v1/object/', 1)[1]
        if path == 'list/test-private':
            options = json.loads(request.data)
            prefix = options['prefix']
            rows = [{'name': name, 'id': name} for name in sorted(self.files)
                    if '/' not in name and name.startswith(prefix)]
            offset = options['offset']
            return Response(json.dumps(rows[offset:offset + options['limit']]).encode())
        if request.method == 'DELETE':
            for key in json.loads(request.data)['prefixes']:
                self.files.pop(key, None)
            return Response(b'[]')
        key = path.split('/', 1)[1]
        if request.method == 'POST':
            self.files[key] = request.data
            return Response(b'{}')
        if key not in self.files:
            raise HTTPError(request.full_url, 400, 'missing', {}, io.BytesIO(b'{"statusCode":"404"}'))
        return Response(self.files[key])


class UploadStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.app = Flask(__name__)
        self.app.config.update(UPLOAD_BACKEND='supabase', UPLOAD_FOLDER=str(self.root),
            SUPABASE_URL='https://qa-project.supabase.co', SUPABASE_STORAGE_KEY='sb_secret_' + 'q' * 40,
            SUPABASE_STORAGE_BUCKET='test-private')
        self.context = self.app.app_context()
        self.context.push()
        self.backend = FakeStorage()
        self.mock = patch.object(store, 'build_opener', return_value=self.backend)
        self.mock.start()

    def tearDown(self):
        self.mock.stop()
        self.context.pop()
        self.directory.cleanup()

    def test_cold_start_all_namespaces(self):
        for namespace in ('avatars', 'profile-evidence', 'batches', 'documents', 'chat', 'submissions',
                          'submissions/feedback', 'councils/minutes', 'councils/decisions',
                          'report-rounds', 'report-submissions'):
            with self.subTest(namespace=namespace):
                path = self.root / namespace / 'unique.pdf'
                store.write_upload(path, b'private bytes')
                path.unlink()
                self.assertEqual(store.hydrate_upload(path).read_bytes(), b'private bytes')
                store.delete_upload(path)
                self.assertFalse(path.exists())
                self.assertNotIn(namespace + '/unique.pdf', self.backend.files)

    def test_windows_linux_and_relative_references_survive_new_machine(self):
        self.backend.files['submissions/report.pdf'] = b'report'
        for value in ('uploads/submissions/report.pdf', 'static/uploads/submissions/report.pdf',
                      '/tmp/hou-s-rims/uploads/submissions/report.pdf',
                      'D:\\HOU-S-RIMS\\uploads\\submissions\\report.pdf'):
            self.assertEqual(store.stored_upload(value).read_bytes(), b'report')

    def test_no_credentials_in_bearer_for_new_secret_keys(self):
        store.write_upload(self.root / 'proof.pdf', b'proof')
        request = self.backend.calls[-1]
        self.assertEqual(request.headers['Apikey'], self.app.config['SUPABASE_STORAGE_KEY'])
        self.assertNotIn('Authorization', request.headers)
        self.assertEqual(request.headers['X-upsert'], 'true')
        self.app.config['SUPABASE_STORAGE_KEY'] = 'eyJ' + 'q' * 50
        store.hydrate_upload(self.root / 'proof.pdf', refresh=True)
        self.assertEqual(self.backend.calls[-1].headers['Authorization'], 'Bearer eyJ' + 'q' * 50)

    def test_remote_outage_cannot_succeed_from_cache(self):
        path = self.root / 'proof.pdf'
        self.backend.outage = True
        with self.assertRaises(ServiceUnavailable):
            store.write_upload(path, b'uncommitted')
        self.assertFalse(path.exists())
        self.assertFalse(self.backend.files)

    def test_missing_is_distinct_from_denied_or_outage(self):
        self.assertFalse(store.hydrate_upload(self.root / 'missing.pdf').exists())
        denied = HTTPError('https://qa-project.supabase.co/', 403, 'denied', {}, io.BytesIO(b'{}'))
        with patch.object(self.backend, 'open', side_effect=denied):
            with self.assertRaises(ServiceUnavailable):
                store.hydrate_upload(self.root / 'missing.pdf')

    def test_path_traversal_makes_no_storage_request(self):
        outside = self.root.parent / 'outside-proof'
        for value in ('uploads/../../outside-proof', 'uploads/../outside-proof',
                      'uploads/../../Windows/System32/config/SAM'):
            with self.assertRaises((ValueError, HTTPException)):
                store.stored_upload(value)
        with self.assertRaises(ValueError):
            store.write_upload(outside, b'no')
        self.assertFalse(self.backend.calls)

    def test_no_file_listing_traversal(self):
        with patch.object(store, '_request', return_value=b'[{"name":"../outside","id":"test"}]'):
            with self.assertRaises(ServiceUnavailable):
                store.list_uploads()

    def test_listing_pagination(self):
        self.backend.files.update({f'data{i:04d}.meta.json': b'{}' for i in range(1002)})
        self.assertEqual(len(store.list_uploads()), 1002)
        self.assertEqual(len(self.backend.calls), 2)

    def test_cache_refresh_observes_other_worker_delete(self):
        path = self.root / 'dataset.meta.json'
        store.write_upload(path, b'{"version":1}')
        del self.backend.files[path.name]
        self.assertFalse(store.hydrate_upload(path, refresh=True).exists())

    def test_serverless_configuration_rejects_local_only_or_public_key(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                store.configure_uploads(Flask('qa'), True)
        common = dict(UPLOAD_BACKEND='supabase', SUPABASE_URL='https://qa-project.supabase.co',
                      SUPABASE_SECRET_KEY='sb_secret_' + 'q' * 40, UPLOAD_ROOT=str(self.root))
        for replacement in ({'SUPABASE_SECRET_KEY': 'sb_publishable_' + 'q' * 40},
                            {'SUPABASE_URL': 'https://attacker.example'},
                            {'SUPABASE_URL': 'https://qa-project.supabase.co@attacker.example'},
                            {'SUPABASE_STORAGE_BUCKET': '../private'}):
            with patch.dict(os.environ, {**common, **replacement}, clear=True):
                with self.assertRaises(RuntimeError):
                    store.configure_uploads(Flask('qa'), True)
        with patch.dict(os.environ, common, clear=True):
            app = Flask('qa')
            store.configure_uploads(app, True)
            self.assertEqual(app.config['UPLOAD_BACKEND'], 'supabase')

    def test_signed_upload_is_scoped_and_never_upserts(self):
        with patch.object(self.backend,'open',return_value=Response(b'{"url":"/object/upload/sign/test-private/batch-staging/20/file?token=upload-only"}')):
            url=store.signed_upload_url(self.root/'batch-staging/20/file')
        self.assertEqual(url,'https://qa-project.supabase.co/storage/v1/object/upload/sign/test-private/batch-staging/20/file?token=upload-only')
        with patch.object(store,'_request',return_value=b'{"url":"https://attacker.example/upload?token=bad"}'):
            with self.assertRaises(ServiceUnavailable):store.signed_upload_url(self.root/'batch-staging/20/file')

    def test_staged_read_is_bounded_by_the_claimed_size(self):
        self.backend.files['batch-staging/20/file']=b'abcdef'
        self.assertEqual(store.read_staged_upload(self.root/'batch-staging/20/file',6),b'abcdef')
        with self.assertRaises(ServiceUnavailable):store.read_staged_upload(self.root/'batch-staging/20/file',3)

    def test_redirects_cannot_forward_backend_secret(self):
        self.assertIsNone(store._NoRedirect().redirect_request(None, None, 302, '', {}, 'https://attacker.example'))


if __name__ == '__main__':
    unittest.main()
