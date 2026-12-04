"""Regressions for the Windows startup 500 and stale export previews."""
from pathlib import Path
from PIL import Image
from fastapi.testclient import TestClient
from app import runtime_manager
from app.main import app
from app.pipelines import assemble
from app.services import create_project


def test_managed_python_discovery_never_uses_rglob_stat(monkeypatch, tmp_path):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path / 'data'))
    version = tmp_path/'data'/'Runtime'/'python'/'cpython-3.11-windows-x86_64-none'
    version.mkdir(parents=True)
    (version/'python.exe').write_bytes(b'stub')

    def forbidden_rglob(self, *args, **kwargs):
        raise OSError(448, 'untrusted mount point')
    monkeypatch.setattr(Path, 'rglob', forbidden_rglob)
    assert runtime_manager.get_managed_python_path() == version/'python.exe'
    assert runtime_manager.runtime_status()['components']['python']['installed']


def test_managed_python_discovery_does_not_crash_on_denied_folder(monkeypatch, tmp_path):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path / 'data'))
    version = tmp_path/'data'/'Runtime'/'python'/'cpython-3.11-windows-x86_64-none'
    version.mkdir(parents=True)
    original_scandir = runtime_manager.os.scandir

    def block_managed_python(path):
        if str(path) == str(version):
            raise OSError(448, 'untrusted mount point')
        return original_scandir(path)
    monkeypatch.setattr(runtime_manager.os, 'scandir', block_managed_python)
    with TestClient(app) as client:
        response = client.get('/api/system/runtime')
    assert response.status_code == 200
    assert response.json()['components']['python']['installed'] is False


def test_preview_response_disables_cache(monkeypatch, tmp_path):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path/'data'))
    with TestClient(app) as client:
        project = client.post('/api/projects',json={'title':'Preview Cache Test','genre':'storyteller'}).json()
        output=Path(project['project_path'])/'video'/'exports'/'output.mp4'
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_bytes(b'test MP4 cache headers')
        response=client.get(f"/api/projects/{project['id']}/video/preview")
        assert response.status_code == 200
        assert response.headers['cache-control']=='no-store, max-age=0'
        info=client.get(f"/api/projects/{project['id']}/video").json()
        assert info['updated_at']>0


def test_motion_render_uses_oversampled_camera_frames(monkeypatch,tmp_path):
    image=tmp_path/'scene.png'
    Image.new('RGB',(640,360),(10,30,50)).save(image)
    output=tmp_path/'clip.mp4'
    commands=[]
    monkeypatch.setattr(assemble,'get_ffmpeg_executable',lambda:'ffmpeg')
    def fake_run(args,**kwargs):
        commands.append(args)
        output.write_bytes(b'x'*1024)
    monkeypatch.setattr(assemble,'_run',fake_run)
    assemble._render_clip(image, output, 60, 15, {'video_zoom':0.05,'framing':'fill'},'beat')
    graph=commands[0][commands[0].index('-filter_complex')+1]
    assert 'sense=source:eval=frame:interpolation=cubic' in graph
    assert ',format=yuv444p,perspective=' in graph
    assert assemble.CACHE_VERSION=='pixelscroll-v5-continuous-subpixel-camera'
