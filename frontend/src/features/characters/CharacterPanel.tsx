import { useEffect, useRef, useState } from 'react';
import { BookOpen, Check, ImagePlus, Mic2, Pencil, Plus, RefreshCw, Trash2, Upload, UserRound, X } from 'lucide-react';
import { api, type Character, type Project } from '../../api';
import VoiceAudition from '../../components/VoiceAudition';

type CharacterDraft = {
  name: string;
  description: string;
  key_traits: string;
  voice_id: string;
  voice_speed: number;
};

const emptyDraft: CharacterDraft = {
  name: '', description: '', key_traits: '', voice_id: '', voice_speed: 1,
};

const voiceGroups = [
  { label: 'American female', voices: [['af_heart', 'Heart'], ['af_bella', 'Bella'], ['af_nova', 'Nova'], ['af_sarah', 'Sarah'], ['af_alloy', 'Alloy'], ['af_jessica', 'Jessica'], ['af_kore', 'Kore'], ['af_nicole', 'Nicole'], ['af_river', 'River'], ['af_sky', 'Sky']] },
  { label: 'American male', voices: [['am_adam', 'Adam'], ['am_echo', 'Echo'], ['am_eric', 'Eric'], ['am_fenrir', 'Fenrir'], ['am_liam', 'Liam'], ['am_michael', 'Michael'], ['am_onyx', 'Onyx'], ['am_puck', 'Puck']] },
  { label: 'British female', voices: [['bf_alice', 'Alice'], ['bf_emma', 'Emma'], ['bf_isabella', 'Isabella'], ['bf_lily', 'Lily']] },
  { label: 'British male', voices: [['bm_daniel', 'Daniel'], ['bm_fable', 'Fable'], ['bm_george', 'George'], ['bm_lewis', 'Lewis']] },
] as const;

export default function CharacterPanel({ project }: { project: Project }) {
  const [characters, setCharacters] = useState<Character[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [editing, setEditing] = useState<Character | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [draft, setDraft] = useState<CharacterDraft>(emptyDraft);
  const [sheetFile, setSheetFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const uploadTargetRef = useRef<string | null>(null);
  const [uploadTarget, setUploadTarget] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try { setCharacters(await api.listCharacters(project.id)); setError(''); }
    catch (reason) { setError((reason as Error).message); }
    finally { setLoading(false); }
  };

  useEffect(() => { void load(); }, [project.id]);

  const openCreate = () => {
    setEditing(null); setDraft(emptyDraft); setSheetFile(null); setFormOpen(true); setError('');
  };

  const openEdit = (character: Character) => {
    setEditing(character);
    setDraft({ name: character.name, description: character.description, key_traits: character.key_traits, voice_id: character.voice_id ?? '', voice_speed: character.voice_speed });
    setSheetFile(null); setFormOpen(true); setError('');
  };

  const saveCharacter = async () => {
    if (!draft.name.trim()) { setError('Enter a character name.'); return; }
    setBusy(true); setError('');
    try {
      const payload = { ...draft, name: draft.name.trim(), voice_id: draft.voice_id || null };
      const saved = editing
        ? await api.updateCharacter(project.id, editing.id, payload)
        : await api.createCharacter(project.id, payload);
      setEditing(saved);
      if (sheetFile) await api.uploadCharacterSheet(project.id, saved.id, sheetFile);
      await load(); setFormOpen(false); setNotice(editing ? 'Character updated' : 'Character added');
    } catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  };

  const uploadSheet = async (characterId: string, file: File) => {
    setUploadTarget(characterId); setError('');
    try { await api.uploadCharacterSheet(project.id, characterId, file); await load(); setNotice('Design sheet uploaded'); }
    catch (reason) { setError((reason as Error).message); }
    finally { setUploadTarget(null); }
  };

  const removeCharacter = async (character: Character) => {
    if (!window.confirm(`Remove ${character.name}? Its character assignment will also be cleared from beats.`)) return;
    setBusy(true); setError('');
    try { await api.deleteCharacter(project.id, character.id); await load(); setNotice('Character removed'); }
    catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  };

  const sectionName = project.genre === 'explainer' ? 'Mascot' : 'Characters';

  return (
    <div className="workspace-content story-panel">
      <div className="panel-heading story-panel-heading">
        <div><div className="eyebrow">STEP 02 · VISUAL IDENTITIES</div><h2>{sectionName}</h2><p>Define the people and recurring visual identities that appear in your story.</p></div>
        <div className="story-heading-actions"><button className="secondary-button small-button" onClick={() => void load()} disabled={loading}><RefreshCw size={14} />Refresh</button><button className="primary-button small-button" onClick={openCreate}><Plus size={15} />Add {project.genre === 'explainer' ? 'mascot' : 'character'}</button></div>
      </div>
      {error && <div className="story-alert story-alert-error">{error}<button onClick={() => setError('')} aria-label="Dismiss"><X size={14} /></button></div>}
      {notice && <div className="story-alert story-alert-success"><Check size={14} />{notice}<button onClick={() => setNotice('')} aria-label="Dismiss"><X size={14} /></button></div>}

      {loading ? <div className="story-loading">Loading character profiles…</div> : characters.length ? (
        <div className="character-grid">
          {characters.map((character) => (
            <article className="character-card" key={character.id}>
              <div className="character-card-visual">
                {character.reference_image ? <img src={api.characterSheetUrl(project.id, character.id, character.updated_at)} alt={`${character.name} design sheet`} /> : <div className="character-placeholder"><UserRound size={32} /><span>No design sheet yet</span></div>}
                <div className="character-visual-tag">{character.reference_image ? 'DESIGN SHEET' : 'REFERENCE NEEDED'}</div>
              </div>
              <div className="character-card-body">
                <div className="character-title-row"><h3>{character.name}</h3><span className="character-voice-pill"><Mic2 size={11} />{character.voice_id || 'Narrator voice'}</span></div>
                <p className="character-description">{character.description || 'No appearance description added yet.'}</p>
                {character.key_traits && <div className="character-traits"><span>KEY TRAITS</span>{character.key_traits}</div>}
                <div className="character-card-actions">
                  <button className="secondary-button small-button" onClick={() => openEdit(character)}><Pencil size={13} />Edit</button>
                  <button className="secondary-button small-button" onClick={() => { uploadTargetRef.current = character.id; if (fileInputRef.current) { fileInputRef.current.value = ''; fileInputRef.current.click(); } }} disabled={uploadTarget !== null}><Upload size={13} />{uploadTarget === character.id ? 'Uploading…' : 'Sheet'}</button>
                  <button className="icon-button danger-hover" title="Remove character" onClick={() => void removeCharacter(character)} disabled={busy}><Trash2 size={14} /></button>
                </div>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="story-empty"><div className="story-empty-icon"><BookOpen size={23} /></div><h3>No {sectionName.toLowerCase()} yet</h3><p>Add a character profile to keep appearances, reference sheets and optional narration voices organised.</p><button className="primary-button small-button" onClick={openCreate}><Plus size={14} />Add your first {sectionName.toLowerCase().replace(/s$/, '')}</button></div>
      )}

      <input ref={fileInputRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(event) => { const file = event.target.files?.[0]; const target = uploadTargetRef.current; uploadTargetRef.current = null; event.currentTarget.value = ''; if (target && file) void uploadSheet(target, file); }} />

      {formOpen && <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setFormOpen(false); }}>
        <section className="create-modal character-modal" role="dialog" aria-modal="true" aria-labelledby="character-form-title">
          <div className="modal-header"><div><div className="eyebrow">CHARACTER PROFILE</div><h2 id="character-form-title">{editing ? 'Edit character' : `Add ${sectionName.toLowerCase().replace(/s$/, '')}`}</h2><p>Keep visual details consistent across every illustration.</p></div><button className="icon-button" onClick={() => setFormOpen(false)} disabled={busy} aria-label="Close"><X size={17} /></button></div>
          <label className="field-label" htmlFor="character-name">Name</label><input id="character-name" className="text-input" value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} placeholder="e.g. Mira" maxLength={100} autoFocus />
          <label className="field-label" htmlFor="character-description">Appearance and description</label><textarea id="character-description" className="story-textarea" rows={4} value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} placeholder="Age, appearance, hairstyle, clothing, personality and other useful visual details…" />
          <label className="field-label" htmlFor="character-traits">Key visual traits</label><input id="character-traits" className="text-input" value={draft.key_traits} onChange={(event) => setDraft({ ...draft, key_traits: event.target.value })} placeholder="e.g. silver eye, cheek scar, red scarf" />
          {project.mode === 'multi_voice' && <><label className="field-label" htmlFor="character-voice">Narration voice</label><select id="character-voice" className="select-control" value={draft.voice_id} onChange={(event) => setDraft({ ...draft, voice_id: event.target.value })}><option value="">Use project narrator</option>{voiceGroups.map((group) => <optgroup key={group.label} label={group.label}>{group.voices.map(([id, name]: readonly [string, string]) => <option key={id} value={id}>{name}</option>)}</optgroup>)}</select><div className="field-divider" /><div className="field-row"><div><label className="field-label" htmlFor="character-speed">Voice speed</label><div className="field-hint">Applied when an explicit character voice is selected. Otherwise inherits narrator voice and speed.</div></div><div className="number-input-wrap"><input id="character-speed" disabled={!draft.voice_id} type="number" min="0.5" max="2" step="0.05" value={draft.voice_speed} onChange={(event) => setDraft({ ...draft, voice_speed: Math.max(0.5, Math.min(2, Number(event.target.value) || 1)) })} /><span>×</span></div></div><VoiceAudition voice={draft.voice_id || project.settings?.narrator_voice_id || "af_heart"} speed={draft.voice_id ? draft.voice_speed : project.settings?.narrator_speed ?? 1} /></>}
          <div className="field-divider" /><label className="field-label" htmlFor="character-sheet">Design sheet (optional)</label><input id="character-sheet" className="story-file-input" type="file" accept="image/png,image/jpeg,image/webp" onChange={(event) => setSheetFile(event.target.files?.[0] ?? null)} /><div className="field-hint">PNG, JPG or WebP · up to 25 MB. Previous sheets are preserved when replaced.</div>
          {error && <div className="story-alert story-alert-error">{error}</div>}
          <div className="modal-footer"><span>Changes are saved to this project.</span><button className="primary-button" onClick={() => void saveCharacter()} disabled={busy}>{busy ? <span className="button-spinner" /> : <Check size={15} />}{busy ? 'Saving…' : 'Save character'}</button></div>
        </section>
      </div>}
      <div className="story-footnote"><ImagePlus size={14} />Character sheets are visual references for your manual ChatGPT image workflow. Pixelscroll does not upload them to ChatGPT.</div>
    </div>
  );
}
