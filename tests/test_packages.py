from __future__ import annotations
import io
import json
import zipfile
from pathlib import Path
import pytest
from test_web import web_run, client_for
from sperm_tracker.cli import main
from sperm_tracker.evaluation.runner import evaluate_run


def zipped(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return out.getvalue()


def unpack(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_administrator_can_load_a_portable_package_without_web_writes(web_run, capsys):
    root, _, video = web_run
    with client_for(root) as source:
        package = source.get('/api/runs/tracking/bundle')
    assert package.status_code == 200
    bundle = root / 'portable.zip'
    bundle.write_bytes(package.content)
    target = root / 'published'
    assert main(['import', '--bundle', str(bundle), '--runs-dir', str(target)]) == 0
    imported = json.loads(capsys.readouterr().out)
    with client_for(target) as client:
        response = client.get(f"/api/runs/{imported['run']['id']}/video")
    assert response.content == video.read_bytes()


def test_portable_evaluation_keeps_comparison_group_without_detector_paths(web_run):
    root, tracking, _ = web_run
    path = tracking / 'manifest.json'
    manifest = json.loads(path.read_text(encoding='utf-8'))
    for kind, digit in [('detections_csv', '1'), ('frames_csv', '2')]:
        manifest['input_files'][kind] = {'path': f'C:/datasets/{kind}', 'sha256': digit * 64}
    path.write_text(json.dumps(manifest), encoding='utf-8')
    evaluate_run(tracking, root / 'evaluation')
    with client_for(root) as source:
        group = source.get('/api/runs').json()['runs'][0]['comparison_group']
        package = source.get('/api/runs/evaluation/bundle')
    assert package.status_code == 200
    target = root / 'published'
    with client_for(target) as client:
        response = client.post('/api/imports', content=package.content, headers={'Content-Type': 'application/zip'})
        assert response.status_code == 201
        assert client.get('/api/runs').json()['runs'][0]['comparison_group'] == group
    relocated = next(target.glob('*-tracking/manifest.json'))
    assert json.loads(relocated.read_text(encoding='utf-8'))['input_files']['detections_csv'] == {'sha256': '1' * 64}


@pytest.mark.parametrize('evaluated', [False, True])
def test_complete_package_roundtrip_preserves_results_and_originals(web_run, evaluated):
    root, run, video = web_run
    selected = 'tracking'
    if evaluated:
        evaluate_run(run, root / 'evaluation')
        selected = 'evaluation'
    before = {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    with client_for(root) as source:
        expected = source.get(f'/api/runs/{selected}').json()
        exported = source.get(f'/api/runs/{selected}/bundle')
    assert exported.status_code == 200
    assert exported.headers['content-type'] == 'application/zip'
    files = unpack(exported.content)
    assert json.loads(files['package.json'])['selected_run'] == selected
    assert files['video.mp4'] == video.read_bytes()
    metadata = b'\n'.join(content for name, content in files.items() if name.endswith('.json'))
    assert str(root).encode() not in metadata
    assert str(root).replace('\\', '\\\\').encode() not in metadata
    assert root.as_posix().encode() not in metadata
    config = json.loads(files['tracking/resolved-config.json'])
    assert config['inputs'] == {'video': 'video.mp4', 'reference_dir': 'reference-unavailable'}
    target = root / 'imports'
    with client_for(target) as client:
        imported_ids = []
        for _ in range(2):
            response = client.post('/api/imports', content=exported.content,
                                   headers={'Content-Type': 'application/zip', 'Origin': 'http://testserver'})
            assert response.status_code == 201, response.text
            result = response.json()
            run_id = result['run']['id']
            imported_ids.append(run_id)
            assert result['video_available'] is True
            actual = client.get(f'/api/runs/{run_id}').json()
            for field in ('metrics', 'tracks', 'observations', 'status', 'frame_count'):
                assert actual[field] == expected[field]
            assert client.get(f'/api/runs/{run_id}/video').content == video.read_bytes()
            assert client.get(f'/api/runs/{run_id}/bundle').status_code == 200
        assert imported_ids[0] == imported_ids[1]
        assert result['reused'] is True
        assert [row['id'] for row in client.get('/api/runs').json()['runs']] == imported_ids[:1]
    assert len([path for path in target.iterdir() if path.is_dir()]) == (2 if evaluated else 1)
    assert all(Path(p).read_bytes() == data for p, data in before.items())
    assert list(target.rglob('provenance/original/manifest.json'))


def test_missing_video_cannot_use_uploaded_external_path(web_run):
    root, _, _ = web_run
    with client_for(root) as source:
        files = unpack(source.get('/api/runs/tracking/bundle').content)
    del files['video.mp4']
    with client_for(root / 'imports') as client:
        response = client.post('/api/imports', content=zipped(files), headers={'Content-Type':'application/zip'})
        assert response.status_code == 201, response.text
        result = response.json()
        assert result['video_available'] is False
        assert client.get(f"/api/runs/{result['run']['id']}/video").status_code == 404


def test_evaluation_without_video_inherits_verified_original_from_tracking(web_run):
    root, run, video = web_run
    evaluate_run(run, root / 'evaluation')
    with client_for(root) as source:
        tracking = source.get('/api/runs/tracking/bundle').content
        evaluation = unpack(source.get('/api/runs/evaluation/bundle').content)
    del evaluation['video.mp4']
    with client_for(root / 'imports') as client:
        headers = {'Content-Type': 'application/zip'}
        pending = client.post('/api/imports', content=tracking, headers=headers).json()['run']['id']
        complete = client.post('/api/imports', content=zipped(evaluation), headers=headers).json()
        assert complete['video_available'] is True
        run_id = complete['run']['id']
        catalogue = client.get('/api/runs').json()
        assert [row['id'] for row in catalogue['runs']] == [run_id]
        assert catalogue['aliases'][pending] == run_id
        assert catalogue['runs'][0]['video_available'] is True
        assert client.get(f'/api/runs/{run_id}/video').content == video.read_bytes()
        assert client.get(f'/api/runs/{run_id}/frames/0/image').status_code == 200
        assert unpack(client.get(f'/api/runs/{run_id}/bundle').content)['video.mp4'] == video.read_bytes()
        repeated = client.post('/api/imports', content=tracking, headers=headers).json()
        assert repeated['reused'] is True and repeated['run']['id'] == run_id


@pytest.mark.parametrize('name', ['../escape', '/absolute', 'C:/absolute', 'tracking/../escape', 'tracking\\manifest.json'])
def test_unsafe_archive_paths_are_rejected_without_creating_runs(tmp_path, name):
    with client_for(tmp_path) as client:
        response = client.post('/api/imports', content=zipped({name:b'x'}), headers={'Content-Type':'application/zip'})
        assert response.status_code == 422
        assert isinstance(response.json()['detail'], str)
        assert client.get('/api/runs').json()['runs'] == []
    assert not list(tmp_path.glob('.import-*'))


def test_invalid_zip_and_foreign_origin_are_structured_errors(tmp_path):
    with client_for(tmp_path) as client:
        invalid = client.post('/api/imports', content=b'bad', headers={'Content-Type':'application/zip'})
        assert invalid.status_code == 422
        assert 'Escolha outro' in invalid.json()['detail']
        assert 'File is not a zip file' not in invalid.json()['detail']
        response = client.post('/api/imports', content=b'bad', headers={'Origin':'https://evil.example', 'Content-Type':'application/zip'})
        assert response.status_code == 403


def test_single_tracking_folder_supported_and_inconsistent_package_rejected(web_run):
    root, run, _ = web_run
    files = {f'ready/{p.name}': p.read_bytes() for p in run.iterdir()}
    with client_for(root / 'imports') as client:
        result = client.post('/api/imports', content=zipped(files), headers={'Content-Type':'application/zip'})
        assert result.status_code == 201, result.text
        files['ready/tracking-summary.json'] = b'{"observations":999}'
        response = client.post('/api/imports', content=zipped(files), headers={'Content-Type':'application/zip'})
        assert response.status_code == 422
        assert len(client.get('/api/runs').json()['runs']) == 1

@pytest.mark.parametrize('kind', ['duplicate', 'symlink', 'oversized', 'unknown-compression'])
def test_unsafe_zip_metadata_is_rejected(tmp_path, kind):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as archive:
        info = zipfile.ZipInfo('manifest.json')
        if kind == 'symlink':
            info.create_system = 3
            info.external_attr = 0o120777 << 16
        archive.writestr(info, b'{}')
        if kind == 'duplicate':
            archive.writestr('MANIFEST.JSON', b'{}')
    data = out.getvalue()
    if kind == 'oversized':
        # Central-directory uncompressed size is checked before extraction.
        data = bytearray(data)
        offset = data.index(b'PK\x01\x02')
        data[offset + 24:offset + 28] = (513 * 1024 * 1024).to_bytes(4, 'little')
    if kind == 'unknown-compression':
        data = bytearray(data)
        offset = data.index(b'PK\x01\x02')
        data[offset + 10:offset + 12] = (99).to_bytes(2, 'little')
    with client_for(tmp_path) as client:
        response = client.post('/api/imports', content=bytes(data), headers={'Content-Type':'application/zip'})
        assert response.status_code == 422
        assert client.get('/api/runs').json()['runs'] == []
    assert not list(tmp_path.glob('.import-*'))


def test_evaluation_provenance_must_match_uploaded_tracking(web_run):
    root, run, _ = web_run
    evaluate_run(run, root / 'evaluation')
    with client_for(root) as client:
        files = unpack(client.get('/api/runs/evaluation/bundle').content)
    config = json.loads(files['tracking/resolved-config.json'])
    config['video_id'] = 'unrelated'
    files['tracking/resolved-config.json'] = json.dumps(config).encode()
    with client_for(root / 'imports') as client:
        response = client.post('/api/imports', content=zipped(files), headers={'Content-Type':'application/zip'})
        assert response.status_code == 422
        assert client.get('/api/runs').json()['runs'] == []


def test_real_completed_tracking_folder_accepts_standard_extras(experiment):
    from sperm_tracker.cli import main
    experiment['config']['tracker'] = {'name': 'sort_style', 'iou_threshold': .3, 'max_age': 3, 'min_hits': 1}
    experiment['save']()
    output = experiment['output']
    assert main(['track', '--config', str(experiment['config_path']), '--output-dir', str(output)]) == 0
    assert {'detections.csv', 'frames.csv', 'track-lifecycle.csv'} <= {p.name for p in output.iterdir()}
    files = {f'completed/{p.name}': p.read_bytes() for p in output.iterdir()}
    with client_for(output.parent / 'imports') as client:
        response = client.post('/api/imports', content=zipped(files), headers={'Content-Type':'application/zip'})
        assert response.status_code == 201, response.text
        run_id = response.json()['run']['id']
        result = client.get(f'/api/runs/{run_id}').json()
        assert result['status'] == 'tracked' and result['frame_count'] == 3
        assert result['observations'] == 3
        files['completed/unrecognized.txt'] = b'not an allowed artifact'
        rejected = client.post('/api/imports', content=zipped(files), headers={'Content-Type':'application/zip'})
        assert rejected.status_code == 422
        assert len(client.get('/api/runs').json()['runs']) == 1


def test_import_validation_runs_outside_the_portal_event_loop(web_run, monkeypatch):
    import asyncio
    from sperm_tracker.web import app as web_app
    root, run, _ = web_run
    original_import = web_app.import_bundle
    on_event_loop = []
    def checked_import(*args):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            on_event_loop.append(False)
        else:
            on_event_loop.append(True)
        return original_import(*args)
    monkeypatch.setattr(web_app, 'import_bundle', checked_import)
    files = {p.name: p.read_bytes() for p in run.iterdir()}
    with client_for(root / 'imports') as client:
        response = client.post('/api/imports', content=zipped(files), headers={'Content-Type':'application/zip'})
        assert response.status_code == 201, response.text
    assert on_event_loop == [False], 'ZIP validation blocked the portal event loop'


@pytest.mark.parametrize('field,value', [
    ('frames', 2_000_000_000), ('frames', 0), ('frames', True), ('frames', 1.5),
    ('observations', 500_001), ('observations', -1), ('observations', True),
])
def test_resource_metadata_rejected_before_allocating_saved_frames(web_run, monkeypatch, field, value):
    from sperm_tracker.web.store import RunStore
    root, run, _ = web_run
    files = {p.name: p.read_bytes() for p in run.iterdir()}
    if field == 'frames':
        validation = json.loads(files['validation.json'])
        validation['video']['decoded_frame_count'] = value
        validation['counts']['frames'] = value
        config = json.loads(files['resolved-config.json'])
        config['expected_metadata']['frame_count'] = value
        files['validation.json'] = json.dumps(validation).encode()
        files['resolved-config.json'] = json.dumps(config).encode()
    else:
        summary = json.loads(files['tracking-summary.json'])
        summary['observations'] = value
        files['tracking-summary.json'] = json.dumps(summary).encode()
    def reject_allocation(*args):
        raise ValueError('GUARD: expensive saved-frame validation reached')
    monkeypatch.setattr(RunStore, 'get', reject_allocation)
    with client_for(root / 'imports') as client:
        response = client.post('/api/imports', content=zipped(files), headers={'Content-Type':'application/zip'})
        assert response.status_code == 422
        detail = response.json()['detail']
        assert 'GUARD' not in detail
        assert '100000' in detail and '500000' in detail


def test_actual_csv_rows_are_bounded_even_with_forged_low_summary(web_run, monkeypatch):
    from sperm_tracker.web import packages
    from sperm_tracker.web.store import RunStore
    root, run, _ = web_run
    files = {p.name: p.read_bytes() for p in run.iterdir()}
    summary = json.loads(files['tracking-summary.json'])
    summary['observations'] = 1
    files['tracking-summary.json'] = json.dumps(summary).encode()
    monkeypatch.setattr(packages, 'MAX_OBSERVATIONS', 2, raising=False)
    def reject_allocation(*args):
        raise ValueError('GUARD: expensive saved-frame validation reached')
    monkeypatch.setattr(RunStore, 'get', reject_allocation)
    with client_for(root / 'imports') as client:
        response = client.post('/api/imports', content=zipped(files), headers={'Content-Type':'application/zip'})
        assert response.status_code == 422
        detail = response.json()['detail']
        assert 'GUARD' not in detail and 'observações' in detail


def test_csv_parser_error_returns_validation_response(web_run):
    import csv
    root, run, _ = web_run
    files = {p.name: p.read_bytes() for p in run.iterdir()}
    # The built-in parser must reject excessive fields as a structured import error.
    files['tracks.csv'] = files['tracks.csv'].splitlines()[0] + b'\n' + b'x' * (csv.field_size_limit() + 1) + b'\n'
    with client_for(root / 'imports') as client:
        response = client.post('/api/imports', content=zipped(files), headers={'Content-Type':'application/zip'})
        assert response.status_code == 422
        assert isinstance(response.json()['detail'], str)
