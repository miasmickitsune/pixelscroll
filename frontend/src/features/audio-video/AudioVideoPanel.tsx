import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle, AudioLines, Check, CircleAlert, Clapperboard, Download,
  Film, Pause, Play, RefreshCw, RotateCcw, Sparkles, Volume2, X,
} from 'lucide-react';
import { api, type AudioAsset, type ImagePlan, type JobStatus, type Project, type VideoInfo } from '../../api';

type GenerationKind = 'audio' | 'video' | 'full';

function isActive(state?: string) {
  return state === 'pending' || state === 'running';
}

function formatDuration(value: number | null | undefined) {
  if (value == null || !Number.isFinite(value)) return '—';
  const total = Math.max(0, Math.round(value));
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return minutes ? `${minutes}:${String(seconds).padStart(2, '0')}` : `${seconds}s`;
}

function formatBytes(value: number) {
  if (!value) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const index = Math.min(units.length - 1, Math.floor(Math.log(value) / Math.log(1024)));
  return `${(value / 1024 ** index).toFixed(index ? 1 : 0)} ${units[index]}`;
}

export default function AudioVideoPanel({ project }: { project: Project }) {
  const [audio, setAudio] = useState<AudioAsset[]>([]);
  const [video, setVideo] = useState<VideoInfo | null>(null);
  const [plan, setPlan] = useState<ImagePlan | null>(null);
  const [job, setJob] = useState<JobStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [force, setForce] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);

  const refresh = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      const [audioItems, videoInfo, imagePlan, latestJob] = await Promise.all([
        api.listAudioAssets(project.id),
        api.getVideoInfo(project.id),
        api.getImagePlan(project.id),
        api.getLatestJob(project.id),
      ]);
      setAudio(audioItems);
      setVideo(videoInfo);
      setPlan(imagePlan);
      setJob(latestJob);
      setError('');
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      if (!quiet) setLoading(false);
    }
  }, [project.id]);

  useEffect(() => { void refresh(); }, [refresh]);

  const activeJobId = job?.id;
  const activeJob = isActive(job?.state);
  useEffect(() => {
    if (!activeJobId || !activeJob) return;
    const timer = window.setInterval(async () => {
      try {
        const latest = await api.getJob(project.id, activeJobId);
        setJob(latest);
        if (!isActive(latest.state)) {
          await refresh(true);
          setRefreshKey(Date.now());
          if (latest.state === 'done') setNotice('Production job completed');
          else if (latest.state === 'error') setError(latest.error || latest.message || 'Production job failed');
          else if (latest.state === 'paused') setNotice('Production paused safely');
        }
      } catch (reason) {
        setError((reason as Error).message);
      }
    }, 1500);
    return () => window.clearInterval(timer);
  }, [activeJobId, activeJob, project.id, refresh]);

  const missingImages = useMemo(() => plan?.units.filter((unit) => !unit.active_image).length ?? 0, [plan]);
  const missingAudio = useMemo(() => audio.filter((item) => item.kind === 'beat' && !item.audio_current).length, [audio]);
  const totalDuration = useMemo(() => audio.reduce((sum, item) => sum + (item.duration_sec ?? 0), 0), [audio]);
  const active = isActive(job?.state);

  const start = async (kind: GenerationKind) => {
    setStarting(true);
    setError('');
    setNotice('');
    try {
      const created = await api.startGeneration(project.id, kind, force);
      setJob(created);
      setNotice(kind === 'full' ? 'Video production started' : kind === 'audio' ? 'Narration generation started' : 'Video rendering started');
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setStarting(false);
    }
  };

  const regenerateBeat = async (beatId: string) => {
    setStarting(true);
    setError('');
    setNotice('');
    try {
      const created = await api.startGeneration(project.id, 'audio', true, [beatId]);
      setJob(created);
      setNotice('Selected narration is being regenerated');
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setStarting(false);
    }
  };

  const pause = async () => {
    if (!job) return;
    try {
      const updated = await api.pauseJob(project.id, job.id);
      setJob(updated);
      setNotice('Pause requested. The current operation will finish its safe checkpoint.');
    } catch (reason) {
      setError((reason as Error).message);
    }
  };

  if (loading && !plan) {
    return <div className="workspace-content story-panel"><div className="story-loading">Preparing production workspace…</div></div>;
  }

  return (
    <div className="workspace-content story-panel production-panel">
      <div className="panel-heading story-panel-heading">
        <div>
          <div className="eyebrow">STEP 05 · PRODUCTION</div>
          <h2>Audio & video</h2>
          <p>Generate local narration, assemble your illustrations and export the finished story.</p>
        </div>
        <div className="story-heading-actions">
          <button className="secondary-button small-button" onClick={() => void refresh()} disabled={loading || active}><RefreshCw size={14} />Refresh</button>
        </div>
      </div>

      {error && <div className="story-alert story-alert-error"><CircleAlert size={14} />{error}<button onClick={() => setError('')} aria-label="Dismiss"><X size={14} /></button></div>}
      {notice && <div className="story-alert story-alert-success"><Check size={14} />{notice}<button onClick={() => setNotice('')} aria-label="Dismiss"><X size={14} /></button></div>}

      <div className="production-summary-grid">
        <div className="production-summary-card"><div className="production-summary-icon"><AudioLines size={17} /></div><div><strong>{audio.filter((item) => item.kind === 'beat' && item.audio_current).length}/{audio.filter((item) => item.kind === 'beat').length}</strong><span>Narration ready</span></div></div>
        <div className="production-summary-card"><div className="production-summary-icon"><Film size={17} /></div><div><strong>{plan ? `${plan.units.length - missingImages}/${plan.units.length}` : '—'}</strong><span>Images ready</span></div></div>
        <div className="production-summary-card"><div className="production-summary-icon"><Clapperboard size={17} /></div><div><strong>{video?.available ? 'Ready' : 'Not rendered'}</strong><span>Final video</span></div></div>
        <div className="production-summary-card"><div className="production-summary-icon"><Volume2 size={17} /></div><div><strong>{formatDuration(totalDuration)}</strong><span>Narration duration</span></div></div>
      </div>

      <section className="production-action-card">
        <div className="production-action-copy">
          <div className="eyebrow">PRODUCTION CONTROL</div>
          <h3>{active ? (job?.kind === 'audio' ? 'Generating narration' : job?.kind === 'video' ? 'Rendering your video' : 'Making your video') : 'Ready when you are.'}</h3>
          <p>{active ? job?.message : 'Pixelscroll checks what has changed and reuses completed work whenever possible.'}</p>
        </div>
        <div className="production-action-buttons">
          {active ? (
            <button className="secondary-button" onClick={() => void pause()}><Pause size={15} />Pause safely</button>
          ) : (
            <button className="primary-button" onClick={() => void start('full')} disabled={starting || !audio.length || missingImages > 0}>
              {starting ? <span className="button-spinner" /> : <Play size={16} fill="currentColor" />}
              {starting ? 'Starting…' : 'Make video'}
            </button>
          )}
          {video?.available && !active && <a className="secondary-button" href={api.videoDownloadUrl(project.id)}><Download size={15} />Download MP4</a>}
        </div>
        <label className="production-force-toggle"><input type="checkbox" checked={force} onChange={(event) => setForce(event.target.checked)} disabled={active} /><span>Redo everything from scratch</span></label>
        {missingImages > 0 && <div className="production-warning"><AlertTriangle size={15} />{missingImages} image unit{missingImages === 1 ? '' : 's'} still need an illustration. Upload them in Image Studio before rendering.</div>}
        {missingAudio > 0 && <div className="production-warning"><AlertTriangle size={15} />{missingAudio} narration track{missingAudio === 1 ? '' : 's'} missing or out of date. Make video will generate current narration first.</div>}
        {job && <div className="production-job">
          <div className="production-job-top"><span className={`job-state state-${job.state}`}>{job.state.replace('_', ' ')}</span><strong>{Math.round(job.progress * 100)}%</strong></div>
          <div className="production-progress"><div style={{ width: `${Math.max(0, Math.min(100, job.progress * 100))}%` }} /></div>
          <div className="production-job-message">{job.message}</div>
          {job.error && <div className="production-job-error">{job.error}</div>}
          {job.logs.length > 0 && <details className="production-log"><summary>Production log ({job.logs.length})</summary><div>{job.logs.map((event) => <p className={`log-${event.level}`} key={`${job.id}-${event.event_index}`}><time>{new Date(event.created_at).toLocaleTimeString()}</time>{event.message}</p>)}</div></details>}
        </div>}
        <div className="production-secondary-actions">
          <button className="text-button" onClick={() => void start('audio')} disabled={starting || active || !audio.length}><AudioLines size={14} />Narration only</button>
          <button className="text-button" onClick={() => void start('video')} disabled={starting || active || !audio.length || missingImages > 0 || missingAudio > 0}><Film size={14} />Video only</button>
          <span>Current settings · cached work reused</span>
        </div>
      </section>

      <div className="production-content-grid">
        <section className="settings-card production-audio-card">
          <div className="settings-card-heading"><div className="settings-heading-icon"><AudioLines size={17} /></div><div><h3>Generated narration</h3><p>Preview individual voice tracks and check their status.</p></div></div>
          {audio.length ? <div className="production-audio-list">{audio.map((item, index) => <article className="production-audio-row" key={item.beat_id}>
            <div className="production-audio-index">{String(index + 1).padStart(2, '0')}</div>
            <div className="production-audio-copy"><strong>{item.kind === 'beat' ? item.text || 'Untitled narration' : `${item.kind === 'intro' ? 'Opening' : 'Closing'} card`}</strong><span>{item.kind === 'beat' ? `Beat ${item.sort_order + 1}` : 'Silent title card'} · {formatDuration(item.duration_sec)}</span>{item.audio_error && <em>{item.audio_error}</em>}</div>
            <span className={`asset-status ${item.kind !== 'beat' || item.audio_current ? 'status-done' : item.audio_status === 'failed' ? 'status-failed' : 'status-pending'}`}>{item.kind !== 'beat' ? 'Silent' : item.audio_current ? 'Ready' : item.audio_status === 'failed' ? 'Retry needed' : item.audio_available ? 'Out of date' : item.audio_status}</span>
            {item.audio_available && <audio controls preload="none" src={api.audioUrl(project.id, item.beat_id)} />}
            {item.kind === 'beat' && <button className="text-button production-regenerate" onClick={() => void regenerateBeat(item.beat_id)} disabled={starting || active}>{item.audio_available ? <RotateCcw size={12} /> : <AudioLines size={12} />}{item.audio_available ? 'Regenerate' : 'Generate'}</button>}
          </article>)}</div> : <div className="story-empty compact-empty"><div className="story-empty-icon"><AudioLines size={21} /></div><h3>No narration beats</h3><p>Import a beat sheet before generating audio.</p></div>}
        </section>

        <section className="settings-card production-video-card">
          <div className="settings-card-heading"><div className="settings-heading-icon"><Film size={17} /></div><div><h3>Video preview</h3><p>Your latest completed export.</p></div></div>
          {video?.available ? <>
            <div className="production-video-frame"><video key={`${video.updated_at ?? 0}-${refreshKey}`} controls preload="metadata" src={api.videoPreviewUrl(project.id, `${video.updated_at ?? 0}-${refreshKey}`)} /></div>
            <div className="production-video-meta"><span>{video.updated_at ? `Exported ${new Date(video.updated_at * 1000).toLocaleString()}` : 'MP4 export'}</span><strong>{formatBytes(video.size_bytes)}</strong></div>
            <button className="text-button" onClick={() => { setRefreshKey(Date.now()); void refresh(true); }}><RefreshCw size={13} />Reload latest preview</button>
            <a className="secondary-button production-download" href={api.videoDownloadUrl(project.id)}><Download size={14} />Download video</a>
          </> : <div className="production-video-empty"><div className="video-empty-mark"><Film size={26} /></div><strong>No video exported yet</strong><span>Once narration and illustrations are ready, make your first video.</span><Sparkles size={16} /></div>}
        </section>
      </div>
      <div className="story-footnote"><RotateCcw size={14} />Jobs are stored in the project database. If the app closes during production, run the same action again to reuse completed work.</div>
    </div>
  );
}
