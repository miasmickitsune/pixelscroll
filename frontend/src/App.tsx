import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import {
  Activity, ArrowLeft, ArrowRight, AudioLines, BookOpen, Check,
  Download, FileText, Film, FolderOpen, Image as ImageIcon, Info,
  Layers3, LayoutDashboard, Menu, Plus, Search, Settings2, ShieldCheck,
  Trash2, Upload, WandSparkles, X,
} from 'lucide-react';
import CharacterPanel from './features/characters/CharacterPanel';
import BeatPanel from './features/beats/BeatPanel';
import ImagePanel from './features/images/ImagePanel';
import AudioVideoPanel from './features/audio-video/AudioVideoPanel';
import PixelscrollMark from './components/PixelscrollMark';
import VoiceAudition from './components/VoiceAudition';
import { version as uiVersion } from '../package.json';
import {
  api, formatRelativeDate, genreLabels,
  type Diagnostics, type Genre, type Project, type ProjectSettings, type RuntimeStatus,
} from './api';

type Page = 'projects' | 'settings' | 'about';
type Stage = 'overview' | 'setup' | 'characters' | 'beats' | 'images' | 'audio-video';

const stages: { id: Exclude<Stage, 'overview'>; label: string; description: string; icon: typeof Settings2 }[] = [
  { id: 'setup', label: 'Setup', description: 'Project settings and output preferences', icon: Settings2 },
  { id: 'characters', label: 'Characters', description: 'Visual identities and voice profiles', icon: BookOpen },
  { id: 'beats', label: 'Script & beats', description: 'Narration, scenes and story structure', icon: FileText },
  { id: 'images', label: 'Images', description: 'Prompts, illustrations and image versions', icon: ImageIcon },
  { id: 'audio-video', label: 'Audio & video', description: 'Narration, assembly and export', icon: Film },
];

function App() {
  const [page, setPage] = useState<Page>('projects');
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProject, setActiveProject] = useState<Project | null>(null);
  const [stage, setStage] = useState<Stage>('overview');
  const [diagnostics, setDiagnostics] = useState<Diagnostics | null>(null);
  const [runtime, setRuntime] = useState<RuntimeStatus | null>(null);
  const [runtimeError, setRuntimeError] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [toast, setToast] = useState('');
  const restoreInputRef = useRef<HTMLInputElement>(null);
  const legacyInputRef = useRef<HTMLInputElement>(null);
  const thumbnailInputRef = useRef<HTMLInputElement>(null);
  const thumbnailTargetRef = useRef<Project | null>(null);
  const [thumbnailBusyId, setThumbnailBusyId] = useState<string | null>(null);

  const refreshProjects = useCallback(async () => {
    const items = await api.listProjects();
    setProjects(items);
    return items;
  }, []);

  useEffect(() => {
    let alive = true;
    api.listProjects()
      .then((items) => {
        if (alive) setProjects(items);
      })
      .catch((reason: Error) => { if (alive) setError(reason.message); })
      .finally(() => { if (alive) setLoading(false); });
    api.runtime()
      .then((localRuntime) => { if (alive) { setRuntime(localRuntime); setRuntimeError(''); } })
      .catch((reason: Error) => { if (alive) setRuntimeError(reason.message); });
    return () => { alive = false; };
  }, []);

  // Diagnostics launches FFmpeg probes; load them only on the About screen,
  // not concurrently with cold-start project and runtime requests.
  useEffect(() => {
    if (page !== 'about' || diagnostics) return;
    let alive = true;
    api.diagnostics()
      .then((system) => { if (alive) setDiagnostics(system); })
      .catch((reason: Error) => { if (alive) setError(reason.message); });
    return () => { alive = false; };
  }, [page, diagnostics]);

  useEffect(() => {
    if (!toast) return;
    const id = window.setTimeout(() => setToast(''), 2800);
    return () => window.clearTimeout(id);
  }, [toast]);

  useEffect(() => {
    if (runtime?.state !== 'running' && runtime?.state !== 'queued') return;
    const id = window.setInterval(() => {
      api.runtime().then((status) => { setRuntime(status); setRuntimeError(''); })
        .catch((reason: Error) => setRuntimeError(reason.message));
    }, 1000);
    return () => window.clearInterval(id);
  }, [runtime?.state]);

  const filteredProjects = useMemo(() => {
    const q = search.trim().toLowerCase();
    return projects.filter((project) => !q || project.title.toLowerCase().includes(q) || genreLabels[project.genre].toLowerCase().includes(q));
  }, [projects, search]);

  const openProject = async (project: Project) => {
    try {
      const full = await api.getProject(project.id);
      setActiveProject(full);
      setStage('overview');
      setPage('projects');
      setSidebarOpen(false);
      setError('');
    } catch (reason) {
      setError((reason as Error).message);
    }
  };

  const createProject = async (payload: { title: string; genre: Genre; mode?: 'single_narrator' | 'multi_voice' }) => {
    try {
      const created = await api.createProject(payload);
      await refreshProjects();
      setActiveProject(created);
      setStage('overview');
      setPage('projects');
      setCreateOpen(false);
      setToast('Project created');
      setError('');
    } catch (reason) {
      setError((reason as Error).message);
    }
  };

  const deleteProject = async () => {
    if (!activeProject) return;
    const confirmed = window.confirm(`Delete “${activeProject.title}” and all of its local project files? This cannot be undone.`);
    if (!confirmed) return;
    try {
      await api.deleteProject(activeProject.id);
      setActiveProject(null);
      setStage('overview');
      await refreshProjects();
      setToast('Project deleted');
    } catch (reason) {
      setError((reason as Error).message);
    }
  };

  const backupProject = (project: Project) => {
    const link = document.createElement('a');
    link.href = api.backupUrl(project.id);
    document.body.appendChild(link);
    link.click();
    link.remove();
    setToast('Backup download started');
    setError('');
  };

  const restoreBackup = async (file?: File) => {
    if (!file) return;
    try {
      const restored = await api.restoreBackup(file);
      await refreshProjects();
      setActiveProject(restored);
      setPage('projects');
      setStage('overview');
      setToast(restored.restored_with_new_id ? 'Backup restored as a new project' : 'Backup restored');
      setError('');
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      if (restoreInputRef.current) restoreInputRef.current.value = '';
    }
  };

  const importLegacyProject = async (file?: File) => {
    if (!file) return;
    try {
      const imported = await api.importLegacyProject(file);
      await refreshProjects();
      setActiveProject(imported);
      setPage('projects');
      setStage('overview');
      setToast('Legacy project imported');
      setError('');
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      if (legacyInputRef.current) legacyInputRef.current.value = '';
    }
  };

  const chooseThumbnail = (project: Project) => {
    if (thumbnailBusyId) return;
    thumbnailTargetRef.current = project;
    if (thumbnailInputRef.current) {
      thumbnailInputRef.current.value = '';
      thumbnailInputRef.current.click();
    }
  };

  const uploadThumbnail = async (file?: File) => {
    const project = thumbnailTargetRef.current;
    thumbnailTargetRef.current = null;
    if (!project || !file) return; // Canceling the picker must not show "Uploading".
    setThumbnailBusyId(project.id);
    try {
      const updated = await api.uploadThumbnail(project.id, file);
      await refreshProjects();
      setActiveProject((previous) => previous?.id === project.id ? updated : previous);
      setToast('Project thumbnail saved');
      setError('');
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setThumbnailBusyId(null);
    }
  };

  const removeThumbnail = async (project: Project) => {
    if (thumbnailBusyId) return;
    setThumbnailBusyId(project.id);
    try {
      const updated = await api.removeThumbnail(project.id);
      await refreshProjects();
      setActiveProject((previous) => previous?.id === project.id ? updated : previous);
      setToast('Thumbnail removed');
      setError('');
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setThumbnailBusyId(null);
    }
  };

  const saveSettings = async (settings: Partial<ProjectSettings>) => {
    if (!activeProject) return;
    try {
      const updated = await api.updateSettings(activeProject.id, settings);
      setActiveProject(updated);
      await refreshProjects();
      setToast('Settings saved');
    } catch (reason) {
      setError((reason as Error).message);
    }
  };

  const goHome = (target: Page) => {
    setPage(target);
    setActiveProject(null);
    setStage('overview');
    setSidebarOpen(false);
  };

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
        <div className="brand-lockup">
          <div className="brand-mark"><PixelscrollMark className="brand-image" aria-hidden="true" /></div>
          <div className="brand-name">pixelscroll<span>STUDIO</span></div>
          <button className="icon-button sidebar-close" onClick={() => setSidebarOpen(false)} aria-label="Close menu"><X size={17} /></button>
        </div>

        <div className="nav-label sidebar-section-first">LIBRARY</div>
        <nav className="primary-nav">
          <button className={`nav-item ${page === 'projects' ? 'active' : ''}`} onClick={() => { setSearch(''); goHome('projects'); }}><FolderOpen size={17} />Projects<span className="nav-count">{projects.length}</span></button>
        </nav>

        <div className="nav-label nav-label-spaced">FILTER BY FORMAT</div>
        <div className="library-shortcuts">
          <button className={search.toLowerCase() === 'storyteller' ? 'active' : ''} aria-pressed={search.toLowerCase() === 'storyteller'} onClick={() => { setSearch('storyteller'); goHome('projects'); }}><span className="genre-dot dot-story" />Storyteller</button>
          <button className={search.toLowerCase() === 'explainer' ? 'active' : ''} aria-pressed={search.toLowerCase() === 'explainer'} onClick={() => { setSearch('explainer'); goHome('projects'); }}><span className="genre-dot dot-explainer" />Explainer</button>
          <button className={search.toLowerCase() === 'comic' ? 'active' : ''} aria-pressed={search.toLowerCase() === 'comic'} onClick={() => { setSearch('comic'); goHome('projects'); }}><span className="genre-dot dot-comic" />Comic dub</button>
          <button className={search === '' ? 'active' : ''} aria-pressed={search === ''} onClick={() => { setSearch(''); goHome('projects'); }}><span className="genre-dot dot-all" />All formats</button>
        </div>

        <div className="sidebar-bottom">
          <div className="nav-label">APPLICATION</div>
          <button className={`nav-item ${page === 'settings' ? 'active' : ''}`} onClick={() => { setPage('settings'); setActiveProject(null); setSidebarOpen(false); }}><Settings2 size={17} />Local tools</button>
          <button className={`nav-item ${page === 'about' ? 'active' : ''}`} onClick={() => { setPage('about'); setActiveProject(null); setSidebarOpen(false); }}><Info size={17} />About</button>
        </div>
      </aside>

      {sidebarOpen && <button className="sidebar-scrim" onClick={() => setSidebarOpen(false)} aria-label="Close navigation" />}

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button className="icon-button mobile-menu" onClick={() => setSidebarOpen(true)} aria-label="Open menu"><Menu size={19} /></button>
            <div className="breadcrumbs"><strong>{activeProject ? activeProject.title : page === 'settings' ? 'Local tools' : page === 'about' ? 'About' : 'Projects'}</strong></div>
          </div>
        </header>

        <div className="content-scroll">
          {error && <div className="alert alert-error"><ShieldCheck size={16} /><span>{error}</span><button onClick={() => setError('')} aria-label="Dismiss error"><X size={15} /></button></div>}
          {loading ? <LoadingState /> : activeProject ? (
            <ProjectWorkspace project={activeProject} stage={stage} setStage={setStage} onBack={() => { setActiveProject(null); setStage('overview'); }} onDelete={deleteProject} onBackup={() => backupProject(activeProject)} onSaveSettings={saveSettings}
              onChooseThumbnail={() => chooseThumbnail(activeProject)}
              onRemoveThumbnail={() => void removeThumbnail(activeProject)} thumbnailBusy={thumbnailBusyId === activeProject.id} />
          ) : page === 'settings' ? (
            <LocalToolsPage
              runtime={runtime}
              runtimeError={runtimeError}
              onRefresh={async () => {
                try {
                  setRuntime(await api.runtime());
                  setRuntimeError('');
                  setToast('Local tools status refreshed');
                } catch (reason) { setRuntimeError((reason as Error).message); }
              }}
              onInstall={async () => {
                try {
                  setRuntime(await api.installRuntime());
                  setToast('Local setup started');
                  setError('');
                } catch (reason) { setError((reason as Error).message); }
              }}
            />
          ) : page === 'about' ? (
            <AboutPage
              diagnostics={diagnostics}
              onRefresh={async () => {
                try {
                  setDiagnostics(await api.diagnostics());
                  setToast('Diagnostics refreshed');
                } catch (reason) { setError((reason as Error).message); }
              }}
            />
          ) : (
            <ProjectsPage
              projects={filteredProjects}
              totalProjects={projects.length}
              search={search}
              setSearch={setSearch}
              onCreate={() => setCreateOpen(true)}
              onOpen={openProject}
              onChooseThumbnail={chooseThumbnail}
              thumbnailBusyId={thumbnailBusyId}
              onRestore={() => restoreInputRef.current?.click()}
              onImportLegacy={() => legacyInputRef.current?.click()}
            />
          )}
        </div>
      </main>

      <input ref={restoreInputRef} type="file" accept=".pixelscroll,application/zip" hidden onChange={(event) => restoreBackup(event.target.files?.[0])} />
      <input ref={legacyInputRef} type="file" accept=".zip,application/zip" hidden onChange={(event) => importLegacyProject(event.target.files?.[0])} />
      <input ref={thumbnailInputRef} type="file" accept="image/png,image/jpeg,image/webp" hidden aria-label="Choose project thumbnail"
        onChange={(event) => { const file = event.currentTarget.files?.[0]; event.currentTarget.value = ''; void uploadThumbnail(file); }} />
      {createOpen && <CreateProjectModal onClose={() => setCreateOpen(false)} onCreate={createProject} />}
      {toast && <div className="toast"><Check size={16} />{toast}</div>}
    </div>
  );
}

function LoadingState() {
  return <div className="loading-state"><div className="loading-mark"><PixelscrollMark className="brand-image" aria-hidden="true" /></div><div className="loading-line" /><span>Opening your workspace…</span></div>;
}

function ProjectsPage({ projects, totalProjects, search, setSearch, onCreate, onOpen, onChooseThumbnail, thumbnailBusyId, onRestore, onImportLegacy }: {
  projects: Project[]; totalProjects: number; search: string; setSearch: (value: string) => void;
  onCreate: () => void; onOpen: (project: Project) => void; onChooseThumbnail: (project: Project) => void; thumbnailBusyId: string | null; onRestore: () => void; onImportLegacy: () => void;
}) {
  const searchRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const handleShortcut = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener('keydown', handleShortcut);
    return () => window.removeEventListener('keydown', handleShortcut);
  }, []);

  return (
    <div className="page-container page-enter projects-page">
      <section className="library-header">
        <div className="library-heading-copy">
          <div className="eyebrow">LIBRARY</div>
          <h1>Projects</h1>
          <p>Your stories, explainers and comic dubs.</p>
        </div>
        <div className="library-actions">
          <button className="primary-button" onClick={onCreate}><Plus size={16} />New project</button>
          <button className="secondary-button" onClick={onRestore}><Upload size={15} />Restore backup</button>
          <button className="secondary-button" onClick={onImportLegacy}><FolderOpen size={15} />Import legacy</button>
        </div>
      </section>

      <section className="projects-section">
        <div className="section-heading">
          <div className="project-list-heading">
            <h2>{search ? 'Matching projects' : 'All projects'}</h2>
            <span>{search ? `${projects.length} of ${totalProjects}` : `${totalProjects}`} {totalProjects === 1 ? 'project' : 'projects'}</span>
          </div>
          <div className="section-actions">
            <label className="search-box"><Search size={15} /><input ref={searchRef} value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search projects" /><kbd>Ctrl K</kbd></label>
          </div>
        </div>
        {projects.length ? <div className="project-grid">{projects.map((project, index) => <ProjectCard key={project.id} project={project} index={index} onOpen={onOpen} onChooseThumbnail={onChooseThumbnail} thumbnailBusy={thumbnailBusyId === project.id} />)}</div> : (
          <div className="empty-state"><div className="empty-icon"><FolderOpen size={24} /></div><h3>{search ? 'No matching projects' : 'No projects yet'}</h3><p>{search ? 'Try a different name or format.' : 'Create a project to organise its script, images, narration and final video.'}</p>{!search && <button className="primary-button" onClick={onCreate}><Plus size={16} />Create your first project</button>}</div>
        )}
      </section>
    </div>
  );
}

function ProjectCard({ project, index, onOpen, onChooseThumbnail, thumbnailBusy }: {
  project: Project; index: number; onOpen: (project: Project) => void;
  onChooseThumbnail: (project: Project) => void; thumbnailBusy: boolean;
}) {
  const genreClass = project.genre === 'storyteller' ? 'cover-story' : project.genre === 'explainer' ? 'cover-explainer' : 'cover-comic';
  return (
    <article className="project-card">
      <button type="button" className="project-card-open" onClick={() => onOpen(project)} aria-label={`Open ${project.title}`}>
        <div className={`project-cover ${genreClass}`}>
          {project.has_thumbnail ? <img className="project-thumbnail" src={api.thumbnailUrl(project.id, project.thumbnail_version)} alt="" loading="lazy" /> : (
            project.genre === 'storyteller' ? <StoryCover /> : project.genre === 'explainer' ? <ExplainerCover /> : <ComicCover />
          )}
          <div className="cover-topline"><span className="cover-kind">{genreLabels[project.genre]}</span><span className="cover-index">{String(index + 1).padStart(2, '0')}</span></div>
          <div className="cover-bottomline"><span>PIXELSCROLL PROJECT</span><span><ArrowUpRightIcon /></span></div>
        </div>
        <div className="project-card-info"><div className="project-card-title"><h3>{project.title}</h3><span className="project-card-arrow"><ArrowRight size={14} /></span></div><div className="project-card-meta"><span>{genreLabels[project.genre]}</span><i /> <span>{formatRelativeDate(project.updated_at)}</span></div><div className="project-card-footer"><span className="project-mode">{project.mode === 'single_narrator' ? 'Single narrator' : 'Multi-voice'}</span><span className="open-project">Open project <ArrowRight size={13} /></span></div></div>
      </button>
      <button type="button" className="project-thumbnail-action" disabled={thumbnailBusy} onClick={() => onChooseThumbnail(project)}
        title={project.has_thumbnail ? 'Replace project thumbnail' : 'Add project thumbnail'} aria-label={`${project.has_thumbnail ? 'Replace' : 'Add'} thumbnail for ${project.title}`}>
        <ImageIcon size={13} />{thumbnailBusy ? 'Uploading…' : project.has_thumbnail ? 'Change cover' : 'Add cover'}
      </button>
    </article>
  );
}

function ArrowUpRightIcon() { return <ArrowRight size={13} className="arrow-diagonal" />; }
function StoryCover() { return <div className="story-cover-art"><div className="story-moon" /><div className="story-ridge ridge-one" /><div className="story-ridge ridge-two" /><div className="story-ridge ridge-three" /><div className="story-tower" /></div>; }
function ExplainerCover() { return <div className="explainer-cover-art"><div className="explainer-node node-one">01</div><div className="explainer-node node-two">02</div><div className="explainer-node node-three">03</div><div className="explainer-connector connector-one" /><div className="explainer-connector connector-two" /><div className="explainer-spark" /></div>; }
function ComicCover() { return <div className="comic-cover-art"><div className="comic-panel panel-one"><span /><i /></div><div className="comic-panel panel-two"><span /><i /></div><div className="comic-panel panel-three"><span /><i /></div></div>; }

function ProjectWorkspace({ project, stage, setStage, onBack, onDelete, onBackup, onSaveSettings, onChooseThumbnail, onRemoveThumbnail, thumbnailBusy }: {
  project: Project; stage: Stage; setStage: (stage: Stage) => void; onBack: () => void;
  onDelete: () => void; onBackup: () => void; onSaveSettings: (settings: Partial<ProjectSettings>) => Promise<void>;
  onChooseThumbnail: () => void; onRemoveThumbnail: () => void; thumbnailBusy: boolean;
}) {
  return (
    <div className="page-container workspace-page page-enter">
      <button className="back-link" onClick={onBack}><ArrowLeft size={15} />All projects</button>
      <div className="project-heading-row"><div><div className="eyebrow">{genreLabels[project.genre].toUpperCase()} PROJECT</div><h1>{project.title}</h1><p>Created {new Date(project.created_at).toLocaleDateString(undefined, { month: 'long', day: 'numeric', year: 'numeric' })}</p></div><div className="project-heading-actions"><button className="secondary-button small-button" onClick={onChooseThumbnail} disabled={thumbnailBusy}><ImageIcon size={15} />{thumbnailBusy ? 'Uploading…' : project.has_thumbnail ? 'Change thumbnail' : 'Add thumbnail'}</button>{project.has_thumbnail && <button className="icon-button danger-hover" title="Remove thumbnail" aria-label="Remove thumbnail" disabled={thumbnailBusy} onClick={onRemoveThumbnail}><X size={16} /></button>}<button className="secondary-button small-button" onClick={onBackup}><Download size={15} />Backup</button><button className="icon-button danger-hover" onClick={onDelete} title="Delete project"><Trash2 size={17} /></button></div></div>
      <div className="stage-navigation"><button className={`stage-tab ${stage === 'overview' ? 'selected' : ''}`} onClick={() => setStage('overview')}><LayoutDashboard size={16} /><span>Overview</span></button>{stages.map((item, index) => <button key={item.id} className={`stage-tab ${stage === item.id ? 'selected' : ''}`} onClick={() => setStage(item.id)}><item.icon size={16} /><span>{item.label}</span><small>{String(index + 1).padStart(2, '0')}</small></button>)}</div>
      {stage === 'overview' ? <ProjectOverview project={project} setStage={setStage} /> : stage === 'setup' ? <SetupPanel project={project} onSave={onSaveSettings} /> : stage === 'characters' ? <CharacterPanel project={project} /> : stage === 'beats' ? <BeatPanel project={project} /> : stage === 'images' ? <ImagePanel project={project} /> : <AudioVideoPanel project={project} />}
    </div>
  );
}

function ProjectOverview({ project, setStage }: { project: Project; setStage: (stage: Stage) => void }) {
  const [counts, setCounts] = useState({ characters: project.character_count ?? 0, beats: project.beat_count ?? 0 });
  useEffect(() => {
    let current = true;
    api.getProject(project.id).then((fresh) => {
      if (current) setCounts({ characters: fresh.character_count ?? 0, beats: fresh.beat_count ?? 0 });
    }).catch(() => undefined);
    return () => { current = false; };
  }, [project.id]);
  return <div className="workspace-content"><div className="workspace-intro"><div><div className="eyebrow">PROJECT WORKSPACE</div><h2>Let's make something.</h2><p>Your production steps are organised below. Start with project settings, then build your story from the inside out.</p></div><div className="project-progress"><div className="progress-ring"><span>{counts.beats}</span></div><div><strong>{counts.beats ? 'Story structure added' : 'Ready for your first beat'}</strong><span>{counts.characters} characters · {counts.beats} beats</span></div></div></div><div className="stage-card-grid">{stages.map((item, index) => <button className="stage-card" key={item.id} onClick={() => setStage(item.id)}><div className="stage-card-top"><div className={`stage-icon stage-icon-${index}`}><item.icon size={19} /></div><span className="stage-number">{String(index + 1).padStart(2, '0')}</span></div><h3>{item.label}</h3><p>{item.description}</p><div className="stage-card-bottom"><span>Open step</span><ArrowRight size={15} /></div></button>)}</div></div>;
}

function SetupPanel({ project, onSave }: { project: Project; onSave: (settings: Partial<ProjectSettings>) => Promise<void> }) {
  const initial = project.settings ?? { narrator_voice_id: 'af_heart', burn_subtitles: true, video_zoom: 0.05, framing: 'fit' as const, subtitle_size: 42, images_per_group: project.genre === 'comic' ? 3 : 1, page_orient: 'portrait' as const };
  const [settings, setSettings] = useState<ProjectSettings>(initial);
  const [saving, setSaving] = useState(false);
  const set = <K extends keyof ProjectSettings>(key: K, value: ProjectSettings[K]) => setSettings((current) => ({ ...current, [key]: value }));
  const save = async () => { setSaving(true); try { await onSave(settings); } finally { setSaving(false); } };
  return <div className="workspace-content"><div className="panel-heading"><div><div className="eyebrow">STEP 01 · CONFIGURATION</div><h2>Project setup</h2><p>Set the defaults that will guide narration and video production.</p></div><button className="primary-button small-button" onClick={save} disabled={saving}>{saving ? <span className="button-spinner" /> : <Check size={15} />}{saving ? 'Saving…' : 'Save changes'}</button></div><div className="settings-layout"><div className="settings-main"><section className="settings-card"><div className="settings-card-heading"><div className="settings-heading-icon"><AudioLines size={17} /></div><div><h3>Narration</h3><p>Choose the default English voice for this project.</p></div></div><label className="field-label" htmlFor="voice-select">Default narrator voice</label><select id="voice-select" className="select-control" value={settings.narrator_voice_id} onChange={(event) => set('narrator_voice_id', event.target.value)}><optgroup label="American female"><option value="af_heart">Heart</option><option value="af_bella">Bella</option><option value="af_nova">Nova</option><option value="af_sarah">Sarah</option><option value="af_alloy">Alloy</option></optgroup><optgroup label="American male"><option value="am_adam">Adam</option><option value="am_michael">Michael</option><option value="am_echo">Echo</option><option value="am_onyx">Onyx</option></optgroup><optgroup label="British female"><option value="bf_emma">Emma</option><option value="bf_alice">Alice</option><option value="bf_lily">Lily</option></optgroup><optgroup label="British male"><option value="bm_george">George</option><option value="bm_daniel">Daniel</option><option value="bm_lewis">Lewis</option></optgroup></select><div className="field-divider" /><div className="range-field"><div className="range-heading"><label className="field-label" htmlFor="narrator-speed">Narrator speed</label><strong>{(settings.narrator_speed ?? 1).toFixed(2)}×</strong></div><input id="narrator-speed" type="range" min="0.5" max="2" step="0.05" value={settings.narrator_speed ?? 1} onChange={event => set('narrator_speed', Number(event.target.value))} /><div className="range-labels"><span>0.5× · slower</span><span>2× · faster</span></div><button type="button" className="text-button" onClick={() => set('narrator_speed', 1)}>Reset to 1.00×</button><div className="field-hint">Applies to single narration and multi-voice beats without an assigned character voice. Existing character voice speeds are preserved. Save changes to update production.</div></div><VoiceAudition voice={settings.narrator_voice_id} speed={settings.narrator_speed ?? 1} /></section><section className="settings-card"><div className="settings-card-heading"><div className="settings-heading-icon"><Film size={17} /></div><div><h3>Video output</h3><p>Control the look and movement of still illustrations.</p></div></div><div className="field-row"><div><label className="field-label" htmlFor="framing">Image framing</label><div className="field-hint">Fit preserves the whole image; Fill crops to the frame.</div></div><select id="framing" className="select-control compact-select" value={settings.framing} onChange={(event) => set('framing', event.target.value as ProjectSettings['framing'])}><option value="fit">Fit · blurred sides</option><option value="fill">Fill · crop</option></select></div><div className="field-divider" /><div className="range-field"><div className="range-heading"><label className="field-label" htmlFor="zoom">Camera motion</label><strong>{Math.round(settings.video_zoom * 100)}%</strong></div><input id="zoom" type="range" min="0" max="15" step="1" value={Math.round(settings.video_zoom * 100)} onChange={(event) => set('video_zoom', Number(event.target.value) / 100)} /><div className="range-labels"><span>Off</span><span>Smooth motion · try 4–6%</span></div></div><div className="field-divider" /><div className="field-row"><div><label className="field-label" htmlFor="subtitle-size">Subtitle size</label><div className="field-hint">Pixel size on a 1080p canvas.</div></div><div className="number-input-wrap"><input id="subtitle-size" type="number" min="20" max="80" value={settings.subtitle_size} onChange={(event) => set('subtitle_size', Math.min(80, Math.max(20, Number(event.target.value) || 20)))} /><span>px</span></div></div><div className="field-divider" /><label className="toggle-row"><div><strong>Burn subtitles into video</strong><span>Render captions directly into the exported MP4.</span></div><button className={`toggle ${settings.burn_subtitles ? 'on' : ''}`} role="switch" aria-checked={settings.burn_subtitles} onClick={() => set('burn_subtitles', !settings.burn_subtitles)}><span /></button></label></section></div><aside className="settings-side"><section className="settings-card compact-card"><div className="settings-card-heading"><div className="settings-heading-icon"><Layers3 size={17} /></div><div><h3>Image grouping</h3><p>How many narration beats share one illustration?</p></div></div><label className="field-label" htmlFor="grouping">Beats per image</label><select id="grouping" className="select-control" value={settings.images_per_group} onChange={(event) => set('images_per_group', Number(event.target.value))}><option value={1}>1 beat</option><option value={2}>2 beats</option><option value={3}>3 beats</option><option value={4}>4 beats</option></select><div className="field-hint">Grouping can be adjusted later without rewriting your script.</div>{settings.images_per_group > 1 && <><div className="field-divider" /><label className="field-label" htmlFor="orientation">Page orientation</label><select id="orientation" className="select-control" value={settings.page_orient} onChange={(event) => set('page_orient', event.target.value as ProjectSettings['page_orient'])}><option value="portrait">Portrait · vertical scroll</option><option value="landscape">Landscape · slow zoom</option></select></>}</section></aside></div></div>;
}

function LocalToolsPage({ runtime, runtimeError, onRefresh, onInstall }: {
  runtime: RuntimeStatus | null;
  runtimeError: string;
  onRefresh: () => void;
  onInstall: () => void;
}) {
  const running = runtime?.state === 'running' || runtime?.state === 'queued';
  const failed = runtime?.state === 'failed';
  const components = runtime?.components;
  return <div className="page-container page-enter">
    <div className="page-title-block">
      <div className="eyebrow">PRODUCTION</div>
      <h1>Local tools</h1>
      <p>Install and maintain the components used for narration and video export.</p>
    </div>
    <div className="local-tools-layout">
      <section className="settings-card runtime-setup-card">
        <div className="settings-card-heading">
          <div className="settings-heading-icon"><WandSparkles size={17} /></div>
          <div><h3>Production runtime</h3><p>Kokoro narration, Python and FFmpeg.</p></div>
          <span className={`runtime-state-pill ${runtime?.installed ? 'ready' : running ? 'working' : failed ? 'needs-setup' : ''}`}>
            {runtime?.installed ? 'Ready' : running ? 'Installing' : failed ? 'Setup failed' : runtime?.state === 'needs_repair' ? 'Repair required' : runtime ? 'Setup required' : 'Checking'}
          </span>
          <button className="icon-button refresh-button" onClick={onRefresh} title="Refresh local tool status" aria-label="Refresh local tool status"><Activity size={16} /></button>
        </div>
        {runtimeError && <div className="runtime-error" role="alert">
          <span>Could not refresh local tools: {runtimeError}. Your project library is still available.</span>
          <button className="secondary-button small-button" onClick={onRefresh}>Retry</button>
        </div>}
        {runtime ? <>
          <div className="runtime-progress-copy">
            <strong>{runtime.message}</strong>
            <span>{running ? `${Math.round(runtime.progress)}%` : runtime.installed ? 'All required components are ready.' : runtime.supported_platform ? runtime.estimated_download : 'Automatic setup is currently supported on Windows 10/11 x64.'}</span>
          </div>
          <div className="runtime-progress-track"><div className={`runtime-progress-fill ${running ? 'is-running' : ''}`} style={{ width: `${Math.max(0, Math.min(100, runtime.progress))}%` }} /></div>
          <div className="runtime-components">
            <RuntimeComponentRow label="uv package manager" item={components?.uv} />
            <RuntimeComponentRow label="Managed Python 3.11" item={components?.python} />
            <RuntimeComponentRow label="Kokoro English narration" item={components?.narration} />
            <RuntimeComponentRow label="FFmpeg + FFprobe" item={components?.ffmpeg} />
            <RuntimeComponentRow label="Microsoft WebView2 desktop runtime" item={components?.webview2} />
          </div>
          {runtime.error && <div className="runtime-error"><ShieldCheck size={15} /><span>{runtime.error}</span></div>}
          <div className="runtime-actions">
            <button className="primary-button" onClick={onInstall} disabled={running || !runtime.can_install}>
              {running ? <span className="button-spinner" /> : <Download size={15} />}
              {running ? 'Setting up tools…' : runtime.installed || runtime.state === 'needs_repair' ? 'Repair local tools' : 'Install local tools'}
            </button>
            <span>Downloads are verified before installation.</span>
          </div>
          {runtime.logs?.length > 0 && <details className="runtime-log-details">
            <summary>Installation log · {runtime.logs.length} entries</summary>
            <div className="runtime-log-list">{runtime.logs.slice(-12).map((entry, index) => <div key={`${entry.time}-${index}`}><time>{new Date(entry.time).toLocaleTimeString()}</time><span>{entry.message}</span></div>)}</div>
          </details>}
        </> : <div className="empty-diagnostics">{runtimeError ? 'Local tool status is temporarily unavailable. Use Retry above.' : 'Checking local tool status…'}</div>}
      </section>
    </div>
  </div>;
}

function AboutPage({ diagnostics, onRefresh }: {
  diagnostics: Diagnostics | null;
  onRefresh: () => void;
}) {
  return <div className="page-container page-enter">
    <div className="page-title-block">
      <div className="eyebrow">APPLICATION</div>
      <h1>About</h1>
      <p>Product information and technical details.</p>
    </div>
    <div className="about-layout">
      <section className="about-card about-product-card">
        <div className="about-product-top">
          <div className="brand-mark"><PixelscrollMark className="brand-image" aria-hidden="true" /></div>
          <div><h2>Pixelscroll</h2><span>UI {uiVersion} · Engine {diagnostics?.app_version ?? "checking…"} · Personal edition</span></div>
        </div>
        <p>Organise scripts, visual references, narration and video production in one desktop workspace. Image generation remains a manual step in ChatGPT.</p>
        {diagnostics && diagnostics.app_version !== uiVersion && <div className="runtime-error"><span>Version mismatch: this frontend is {uiVersion}, but the running backend is {diagnostics.app_version}. Close all Pixelscroll windows and check the executable path below.</span></div>}
        <div className="about-facts">
          <div><span>Application</span><strong>Windows desktop</strong></div>
          <div><span>Project formats</span><strong>Storyteller · Explainer · Comic dub</strong></div>
        </div>
        {diagnostics && <div className="data-path"><span>RUNNING EXECUTABLE</span><code>{diagnostics.executable_path}</code></div>}
        {diagnostics && <div className="data-path"><span>PROJECT DATA DIRECTORY</span><code>{diagnostics.data_root}</code></div>}
      </section>

      <section className="about-card about-diagnostics-card">
        <div className="about-card-heading">
          <div><h2>System diagnostics</h2><p>Detected software and media capabilities.</p></div>
          <button className="icon-button refresh-button" onClick={onRefresh} title="Refresh diagnostics" aria-label="Refresh diagnostics"><Activity size={16} /></button>
        </div>
        {diagnostics ? <details className="about-diagnostics-details">
          <summary>View technical details</summary>
          <div className="diagnostic-list">
            <DiagnosticRow label="Application Python" value={diagnostics.python_version} good={diagnostics.python_supported_for_release} detail={diagnostics.python_supported_for_release ? 'Release target' : 'Packaged release target is Python 3.11'} />
            <DiagnosticRow label="FFmpeg" value={diagnostics.ffmpeg_available ? 'Available' : 'Not detected'} good={diagnostics.ffmpeg_available} detail={diagnostics.ffmpeg_path ?? 'Install local tools to add FFmpeg.'} />
            <DiagnosticRow label="Subtitle filter (libass)" value={diagnostics.ffmpeg_subtitles_available ? 'Available' : 'Missing'} good={diagnostics.ffmpeg_subtitles_available} detail="Required when burning ASS subtitles into the video." />
            <DiagnosticRow label="H.264 encoder" value={diagnostics.ffmpeg_libx264_available ? 'Available' : 'Missing'} good={diagnostics.ffmpeg_libx264_available} detail="libx264 is required for the MP4 export pipeline." />
            <DiagnosticRow label="FFprobe" value={diagnostics.ffprobe_available ? 'Available' : 'Not detected'} good={diagnostics.ffprobe_available} detail={diagnostics.ffprobe_path ?? 'Not installed or not on PATH'} />
            <DiagnosticRow label="Kokoro audio engine" value={diagnostics.kokoro_available && diagnostics.numpy_available && diagnostics.soundfile_available ? 'Installed' : 'Not installed'} good={diagnostics.kokoro_available && diagnostics.numpy_available && diagnostics.soundfile_available} detail={diagnostics.kokoro_available && diagnostics.numpy_available && diagnostics.soundfile_available ? 'Narration environment detected' : 'Install local tools to add narration.'} />
            <DiagnosticRow label="Desktop runtime" value={diagnostics.webview2_available ? 'Available' : diagnostics.webview2_platform_check_required ? 'Missing' : 'Not applicable'} good={diagnostics.webview2_available} detail={diagnostics.webview2_version ? `Microsoft WebView2 ${diagnostics.webview2_version}` : diagnostics.webview2_platform_check_required ? 'The desktop launcher checks WebView2 at startup.' : 'WebView2 is only required for the Windows desktop app.'} />
          </div>
        </details> : <div className="empty-diagnostics">System diagnostics are unavailable. Refresh to try again.</div>}
      </section>
    </div>
  </div>;
}

function RuntimeComponentRow({ label, item }: {
  label: string;
  item?: RuntimeStatus['components']['uv'];
}) {
  const installed = Boolean(item?.installed);
  return <div className="runtime-component-row">
    <span className={`runtime-component-indicator ${installed ? 'ready' : ''}`} />
    <span className="runtime-component-label">{label}</span>
    <span className={`runtime-component-status ${installed ? 'ready' : ''}`}>{installed ? 'Installed' : 'Not installed'}</span>
  </div>;
}

function DiagnosticRow({ label, value, good, detail }: { label: string; value: string; good: boolean; detail: string }) {
  return <div className="diagnostic-row"><div className={`diagnostic-indicator ${good ? 'good' : 'pending'}`} /> <div className="diagnostic-copy"><strong>{label}</strong><span>{detail}</span></div><span className={`diagnostic-value ${good ? 'good-text' : ''}`}>{value}</span></div>;
}

function CreateProjectModal({ onClose, onCreate }: {
  onClose: () => void; onCreate: (payload: { title: string; genre: Genre; mode?: 'single_narrator' | 'multi_voice' }) => Promise<void>;
}) {
  const [title, setTitle] = useState('');
  const [genre, setGenre] = useState<Genre>('storyteller');
  const [mode, setMode] = useState<'single_narrator' | 'multi_voice'>('multi_voice');
  const [submitting, setSubmitting] = useState(false);
  const submit = async (event: FormEvent) => { event.preventDefault(); if (!title.trim()) return; setSubmitting(true); try { await onCreate({ title: title.trim(), genre, mode: genre === 'explainer' ? 'single_narrator' : mode }); } finally { setSubmitting(false); } };
  const selectGenre = (value: Genre) => { setGenre(value); if (value === 'explainer') setMode('single_narrator'); };
  return <div className="modal-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}><form className="create-modal" onSubmit={submit}><div className="modal-header"><div><div className="eyebrow">NEW CREATIVE PROJECT</div><h2>Start with an idea.</h2><p>Choose a format. You can adjust the details later.</p></div><button type="button" className="icon-button" onClick={onClose} aria-label="Close"><X size={18} /></button></div><label className="field-label" htmlFor="project-title">Project name</label><input id="project-title" className="text-input" autoFocus maxLength={120} placeholder="e.g. The Last Lighthouse" value={title} onChange={(event) => setTitle(event.target.value)} /><div className="field-label genre-label">Choose a format</div><div className="genre-options"><GenreOption selected={genre === 'storyteller'} onClick={() => selectGenre('storyteller')} icon={<BookOpen size={19} />} title="Storyteller" description="Illustrated story or visual novel" accent="violet" /><GenreOption selected={genre === 'explainer'} onClick={() => selectGenre('explainer')} icon={<WandSparkles size={19} />} title="Explainer" description="Clear visuals for ideas and facts" accent="blue" /><GenreOption selected={genre === 'comic'} onClick={() => selectGenre('comic')} icon={<Layers3 size={19} />} title="Comic dub" description="Multi-panel illustrated pages" accent="orange" /></div><div className="field-divider" /><div className="mode-row"><div><strong>Narration mode</strong><span>{genre === 'explainer' ? 'Explainers use one narrator by default.' : 'Choose how character voices are assigned.'}</span></div><div className="segmented-control"><button type="button" className={mode === 'single_narrator' ? 'selected' : ''} disabled={genre === 'explainer'} onClick={() => setMode('single_narrator')}>Single</button><button type="button" className={mode === 'multi_voice' ? 'selected' : ''} disabled={genre === 'explainer'} onClick={() => setMode('multi_voice')}>Multi-voice</button></div></div><div className="modal-footer"><button className="primary-button" type="submit" disabled={!title.trim() || submitting}>{submitting ? <span className="button-spinner" /> : <Plus size={16} />}{submitting ? 'Creating…' : 'Create project'}</button></div></form></div>;
}

function GenreOption({ selected, onClick, icon, title, description, accent }: { selected: boolean; onClick: () => void; icon: ReactNode; title: string; description: string; accent: string }) {
  return <button type="button" className={`genre-option ${selected ? 'selected' : ''}`} onClick={onClick}><div className={`genre-option-icon ${accent}`}>{icon}</div><div><strong>{title}</strong><span>{description}</span></div><span className="radio-indicator">{selected && <i />}</span></button>;
}

export default App;
