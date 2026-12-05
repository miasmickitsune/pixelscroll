import { useEffect, useRef, useState } from 'react';
import { Play } from 'lucide-react';
import { api } from '../api';

export default function VoiceAudition({ voice, speed }: { voice: string; speed: number }) {
  const [text, setText] = useState('The old door opened slowly. Beyond it, a world I had never imagined was waiting.');
  const [sample, setSample] = useState<{ url: string; label: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const requestRef = useRef<AbortController | null>(null);
  const urlRef = useRef<string | null>(null);
  useEffect(() => () => {
    requestRef.current?.abort();
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
  }, []);
  const audition = async () => {
    const controller = new AbortController();
    requestRef.current = controller;
    setBusy(true); setError(''); setSample(null);
    if (urlRef.current) { URL.revokeObjectURL(urlRef.current); urlRef.current = null; }
    try {
      const blob = await api.auditionVoice(text.trim(), voice, speed, controller.signal);
      if (controller.signal.aborted) return;
      const url = URL.createObjectURL(blob);
      urlRef.current = url;
      setSample({ url, label: `${voice} · ${speed.toFixed(2)}×` });
    } catch (reason) {
      if (!controller.signal.aborted) setError((reason as Error).message);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  };
  return <div className="voice-audition">
    <div className="field-divider" />
    <label className="field-label">Audition sample
      <textarea className="story-textarea" rows={3} maxLength={500} value={text}
        onChange={event => setText(event.target.value)} disabled={busy} />
    </label>
    <div className="field-hint">Preview the current voice and speed without saving settings or changing narration files. Uses local tools.</div>
    <button type="button" className="secondary-button small-button" disabled={busy || !text.trim()} onClick={() => void audition()}>
      <Play size={14} />{busy ? 'Generating sample…' : 'Generate voice sample'}
    </button>
    {error && <div className="story-alert story-alert-error">{error}</div>}
    {sample && <div><div className="field-hint">Last sample · {sample.label}{sample.label !== `${voice} · ${speed.toFixed(2)}×` ? ' · Previous settings' : ''}</div><audio controls src={sample.url} /></div>}
  </div>;
}
