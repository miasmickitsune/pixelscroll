"""Workflow regression checks for 0.6.5."""
from io import BytesIO
from pathlib import Path
import sys

from fastapi.testclient import TestClient
from PIL import Image
from app.main import app
from app.story_services import get_prompt_text


def test_packaged_prompt_lookup(tmp_path, monkeypatch):
    # PyInstaller onedir stores resources under sys._MEIPASS.
    baseline = {genre: get_prompt_text(genre) for genre in ('storyteller', 'explainer', 'comic')}
    root = tmp_path / '_internal'
    (root / 'prompts').mkdir(parents=True)
    for genre, prompt in baseline.items():
        (root / 'prompts' / f'{genre}.txt').write_text(prompt, encoding='utf-8')
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, '_MEIPASS', str(root), raising=False)
    for genre, prompt in baseline.items():
        assert get_prompt_text(genre) == prompt


def test_style_import_collection_is_safe_and_repeatable(tmp_path, monkeypatch):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path / 'data'))
    with TestClient(app) as client:
        route = '/api/art-styles/import'
        first = client.post(route, json={'name': 'Ink', 'description': 'Blue ink'} )
        assert first.status_code == 200, first.text
        assert first.json() == {'imported': 1, 'skipped': 0, 'renamed': 0}
        batch = [{'name':'ink', 'description':'Blue ink'}, {'name':'Ink','description':'Gold ink'}]
        response = client.post(route, json=batch)
        assert response.status_code == 200, response.text
        assert response.json() == {'imported':1,'skipped':1,'renamed':1}
        assert client.post(route, json=batch).json() == {'imported':0,'skipped':2,'renamed':0}
        invalid = client.post(route, json=[{'name':'New','description':'New ink'}, {'name':'Invalid','description':''}])
        assert invalid.status_code == 400
        assert {(s['name'], s['style']) for s in client.get('/api/art-styles').json()} == {('Ink','Blue ink'), ('Ink (2)','Gold ink')}


def test_missing_only_upload_preserves_existing_version(tmp_path, monkeypatch):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path / 'data'))
    with TestClient(app) as client:
        project = client.post('/api/projects', json={'title':'Safe upload','genre':'storyteller'}).json()
        pid = project['id']
        beat = client.post(f'/api/projects/{pid}/beats', json={'text':'The door opens.', 'scene_description':'A door.'}).json()
        uid = beat['image_unit_id']
        endpoint = f'/api/projects/{pid}/image-units/{uid}/image'
        def upload(color, missing_only):
            image = BytesIO()
            Image.new('RGB', (64, 64), color).save(image, format='PNG')
            return client.post(endpoint, params={'missing_only':str(missing_only).lower()}, files={'file':('page.png',image.getvalue(),'image/png')})
        assert upload('blue', True).status_code == 200
        assert upload('red', True).status_code == 409
        plan = client.get(f'/api/projects/{pid}/images/plan').json()
        assert plan['units'][0]['active_version'] == 1
        assert upload('red', False).status_code == 200
        plan = client.get(f'/api/projects/{pid}/images/plan').json()
        assert plan['units'][0]['active_version'] == 2
        assert len(plan['units'][0]['versions']) == 2
