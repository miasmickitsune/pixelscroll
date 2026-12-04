"""Reusable named art-style library and backward-compatibility regression tests."""
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def test_library_crud_and_project_snapshot_independence(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "pixelscroll"))
    with TestClient(app) as client:
        project_a = client.post('/api/projects', json={'title':'First','genre':'storyteller'}).json()['id']
        project_b = client.post('/api/projects', json={'title':'Second','genre':'explainer'}).json()['id']
        assert client.get('/api/art-styles').json() == []
        created = client.post('/api/art-styles', json={'name':'  Neon Ink  ','style':'  Rich cyan and ruby outlines.  '})
        assert created.status_code == 201, created.text
        style = created.json()
        assert style['name'] == 'Neon Ink'
        assert style['style'] == 'Rich cyan and ruby outlines.'
        assert len(client.get('/api/art-styles').json()) == 1
        assert client.post('/api/art-styles', json={'name':'neon ink','style':'different'}).status_code == 409

        for project_id in (project_a, project_b):
            applied = client.put(f'/api/projects/{project_id}/images/style', json={'style': style['style']})
            assert applied.status_code == 200
            assert applied.json()['style'] == style['style']
            assert style['style'] in applied.json()['opening_message']

        updated = client.put(f"/api/art-styles/{style['id']}", json={'name':'Neon Ink V2','style':'Redrawn and different.'})
        assert updated.status_code == 200
        assert client.get(f'/api/projects/{project_a}/images/plan').json()['style'] == style['style']
        assert client.get(f'/api/projects/{project_b}/images/plan').json()['style'] == style['style']

        duplicate = client.post(f"/api/art-styles/{style['id']}/duplicate")
        assert duplicate.status_code == 201
        assert duplicate.json()['style'] == 'Redrawn and different.'
        assert duplicate.json()['id'] != style['id']
        assert len(client.get('/api/art-styles').json()) == 2

        assert client.delete(f"/api/art-styles/{style['id']}").status_code == 200
        assert client.get(f'/api/projects/{project_a}/images/plan').json()['style'] == style['style']
        assert client.delete(f"/api/art-styles/{style['id']}").status_code == 404
        assert client.put('/api/art-styles/does-not-exist', json={'name':'Any','style':'Any'}).status_code == 404
        assert client.post('/api/art-styles', json={'name':'  ','style':'Any'}).status_code in (400, 422)
        assert client.post('/api/art-styles', json={'name':'Any','style':'  '}).status_code in (400, 422)


def test_legacy_custom_style_import_once(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "pixelscroll"))
    with TestClient(app) as client:
        project = client.post('/api/projects', json={'title':'Old Story','genre':'storyteller'}).json()['id']
        old = 'Gouache paint and soft lavender accents, unique to this project.'
        assert client.put(f'/api/projects/{project}/images/style', json={'style':old}).status_code == 200
        # Emulate an upgrade: library has not been accessed yet and the project has a saved custom description.
        first = client.get('/api/art-styles')
        assert first.status_code == 200
        assert len(first.json()) == 1
        assert first.json()[0]['style'] == old
        assert first.json()[0]['name'].startswith('Imported')
        assert len(client.get('/api/art-styles').json()) == 1
        assert client.get(f'/api/projects/{project}/images/plan').json()['style'] == old
        # Library persists across independent launches.
    with TestClient(app) as client:
        styles = client.get('/api/art-styles').json()
        assert len(styles) == 1
        assert styles[0]['style'] == old


def test_builtin_styles_are_not_auto_imported(tmp_path: Path, monkeypatch):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path / 'pixelscroll'))
    with TestClient(app) as client:
        p = client.post('/api/projects', json={'title':'Default','genre':'comic'}).json()['id']
        builtin = client.get(f'/api/projects/{p}/images/plan').json()['style']
        client.put(f'/api/projects/{p}/images/style', json={'style':builtin})
        assert client.get('/api/art-styles').json() == []
