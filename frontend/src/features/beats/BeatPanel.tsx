import { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowDown, ArrowUp, Check, ChevronDown, Clipboard, FileJson, FilePlus2, Layers3, Plus, RefreshCw, Save, Trash2, WandSparkles, X } from 'lucide-react';
import { api, type Beat, type Character, type Project } from '../../api';

type Tab = 'editor' | 'import';

export default function BeatPanel({ project }: { project: Project }) {
  const [tab, setTab] = useState<Tab>('editor');
  const [beats, setBeats] = useState<Beat[]>([]);
  const [original, setOriginal] = useState<Beat[]>([]);
  const [characters, setCharacters] = useState<Character[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [rawJson, setRawJson] = useState('');
  const jsonFileRef = useRef<HTMLInputElement>(null);
  const [jsonFilename, setJsonFilename] = useState('');
  const [groupSize, setGroupSize] = useState(project.settings?.images_per_group ?? (project.genre === 'comic' ? 3 : 1));
  const [orientation, setOrientation] = useState<'portrait' | 'landscape'>(project.settings?.page_orient ?? 'portrait');
  const [expanded, setExpanded] = useState<string | null>(null);

  const load = async () => {
    setLoading(true); setError('');
    try {
      const [beatItems, characterItems] = await Promise.all([api.listBeats(project.id), api.listCharacters(project.id)]);
      setBeats(beatItems); setOriginal(beatItems); setCharacters(characterItems);
    } catch (reason) { setError((reason as Error).message); }
    finally { setLoading(false); }
  };

  useEffect(() => { void load(); }, [project.id]);
  useEffect(() => { setGroupSize(project.settings?.images_per_group ?? (project.genre === 'comic' ? 3 : 1)); setOrientation(project.settings?.page_orient ?? 'portrait'); }, [project.id, project.settings?.images_per_group, project.settings?.page_orient, project.genre]);

  const dirty = useMemo(() => JSON.stringify(beats) !== JSON.stringify(original), [beats, original]);
  const updateLocal = (id: string, patch: Partial<Beat>) => setBeats((items) => items.map((beat) => beat.id === id ? { ...beat, ...patch } : beat));

  const saveChanges = async () => {
    setSaving(true); setError('');
    try {
      const originalById = new Map(original.map((beat) => [beat.id, beat]));
      const originalOrder = original.map((beat) => beat.id).join('|');
      const currentOrder = beats.map((beat) => beat.id).join('|');
      if (originalOrder !== currentOrder) await api.reorderBeats(project.id, beats.map((beat) => beat.id));
      for (const beat of beats) {
        const before = originalById.get(beat.id);
        if (!before || JSON.stringify(before) === JSON.stringify(beat)) continue;
        await api.updateBeat(project.id, beat.id, {
          text: beat.text,
          scene_description: beat.scene_description,
          character_ids: beat.character_ids,
          primary_character_id: beat.primary_character_id,
          kind: beat.kind,
          hold_sec: beat.hold_sec,
          extra_scene_descriptions: beat.extra_scene_descriptions,
          share_previous_image: beat.hold_image,
        });
      }
      await load(); setNotice('Beat changes saved');
    } catch (reason) { setError((reason as Error).message); }
    finally { setSaving(false); }
  };

  const addBeat = async (kind: Beat['kind'] = 'beat') => {
    setSaving(true); setError('');
    try {
      const created = await api.createBeat(project.id, {
        kind,
        text: kind === 'intro' ? 'Opening title' : kind === 'outro' ? 'Closing title' : '',
        scene_description: '', hold_sec: 4, character_ids: [], extra_scene_descriptions: [],
      });
      await load(); setExpanded(created.id); setNotice(kind === 'beat' ? 'Beat added' : `${kind === 'intro' ? 'Intro' : 'Outro'} card added`);
    } catch (reason) { setError((reason as Error).message); }
    finally { setSaving(false); }
  };

  const removeBeat = async (beat: Beat) => {
    const label = beat.kind === 'beat' ? 'beat' : `${beat.kind} card`;
    if (!window.confirm(`Delete this ${label}? This cannot be undone.`)) return;
    setSaving(true); setError('');
    try { await api.deleteBeat(project.id, beat.id); await load(); setNotice('Beat removed'); }
    catch (reason) { setError((reason as Error).message); }
    finally { setSaving(false); }
  };

  const readJsonFile = async (file?: File) => {
    if (!file || saving) return;
    setError(''); setSaving(true);
    try {
      if (file.size > 20 * 1024 * 1024) throw new Error('Script JSON must be 20 MB or smaller.');
      const text = (await file.text()).replace(/^\uFEFF/, '');
      const data = JSON.parse(text);
      if (!data || !Array.isArray(data.beats) || !data.beats.length || data.beats.some((b: any) => !b || typeof b.text !== 'string' || !b.text.trim()) || (data.characters !== undefined && !Array.isArray(data.characters))) throw new Error('Expected a JSON object with a non-empty beats array containing narration text, and an optional characters array.');
      setRawJson(text); setJsonFilename(file.name); setNotice(`${file.name}: ${data.beats.length} beats ready to import. Review and apply below.`);
    } catch (reason) { setError((reason as Error).message); }
    finally { setSaving(false); }
  };

  const importJson = async () => {
    if (!rawJson.trim()) { setError('Paste the JSON returned by your beat-sheet assistant.'); return; }
    if (dirty) { setError('Save your beat edits before importing.'); return; }
    if (beats.length && !window.confirm(`Append this script to the existing ${beats.length} beats? This does not replace them.`)) return;
    setSaving(true); setError('');
    try {
      const result = await api.ingestBeatJson(project.id, rawJson);
      setBeats(result.beats); setOriginal(result.beats); setCharacters(result.characters);
      setRawJson(''); setJsonFilename(''); setTab('editor'); setNotice(`${result.appended_beats} beats added · ${result.created_characters} new characters created`);
    } catch (reason) { setError((reason as Error).message); }
    finally { setSaving(false); }
  };

  const loadPrompt = async () => {
    setSaving(true); setError('');
    try { const result = await api.getScriptPrompt(project.genre); await navigator.clipboard.writeText(result.prompt); setNotice('Prompt copied. Paste it into Claude, then add your script.'); }
    catch (reason) { setError((reason as Error).message); }
    finally { setSaving(false); }
  };

  const applyGrouping = async () => {
    setSaving(true); setError('');
    try {
      const result = await api.applyGrouping(project.id, groupSize, orientation);
      setBeats(result.beats); setOriginal(result.beats); setNotice(`Grouping applied: ${groupSize} ${groupSize === 1 ? 'beat' : 'beats'} per image`);
    } catch (reason) { setError((reason as Error).message); }
    finally { setSaving(false); }
  };

  const moveBeat = (index: number, direction: -1 | 1) => {
    const target = index + direction;
    if (target < 0 || target >= beats.length) return;
    setBeats((items) => {
      const next = [...items]; [next[index], next[target]] = [next[target], next[index]];
      return next.map((beat, sort_order) => ({ ...beat, sort_order }));
    });
    setNotice('Order changed locally. Save changes to persist it.');
  };

  const toggleCharacter = (beat: Beat, characterId: string) => {
    const ids = beat.character_ids.includes(characterId) ? beat.character_ids.filter((id) => id !== characterId) : [...beat.character_ids, characterId];
    const primary = beat.primary_character_id && ids.includes(beat.primary_character_id) ? beat.primary_character_id : ids[0] ?? null;
    updateLocal(beat.id, { character_ids: ids, primary_character_id: primary });
  };

  return (
    <div className="workspace-content story-panel beat-panel">
      <div className="panel-heading story-panel-heading">
        <div><div className="eyebrow">STEP 03 · STORY STRUCTURE</div><h2>Script & beats</h2><p>Turn your script into short narration units with clear visual direction.</p></div>
        <div className="story-heading-actions"><button className="secondary-button small-button" onClick={() => void load()} disabled={loading}><RefreshCw size={14} />Refresh</button>{tab === 'editor' && <button className="primary-button small-button" onClick={() => void saveChanges()} disabled={!dirty || saving}><Save size={14} />{saving ? 'Saving…' : 'Save edits'}</button>}</div>
      </div>
      {error && <div className="story-alert story-alert-error">{error}<button onClick={() => setError('')} aria-label="Dismiss"><X size={14} /></button></div>}
      {notice && <div className="story-alert story-alert-success"><Check size={14} />{notice}<button onClick={() => setNotice('')} aria-label="Dismiss"><X size={14} /></button></div>}

      <div className="story-tabs"><button className={tab === 'editor' ? 'selected' : ''} onClick={() => setTab('editor')}><FileTextIcon />Beat editor <span>{beats.length}</span></button><button className={tab === 'import' ? 'selected' : ''} onClick={() => setTab('import')}><FileJson size={14} />Import script JSON</button></div>

      {tab === 'import' ? (
        <div className="beat-import-layout">
          <section className="settings-card beat-import-card">
            <div className="settings-card-heading"><div className="settings-heading-icon"><WandSparkles size={17} /></div><div><h3>Convert your script into beats</h3><p>Use the prompt with Claude manually. No API key or website automation is used.</p></div></div>
            <div className="beat-import-actions"><button className="secondary-button small-button" onClick={() => void loadPrompt()} disabled={saving}><Clipboard size={14} />Copy {project.genre === 'comic' ? 'comic' : project.genre === 'explainer' ? 'explainer' : 'story'} prompt</button><span>Prompt template for this project type</span></div>
            <div className="field-hint" onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); void readJsonFile(event.dataTransfer.files[0]); }}>
              <button className="secondary-button small-button" disabled={saving} onClick={() => jsonFileRef.current?.click()}><FileJson size={14} />Choose JSON file</button> or drop a JSON file here.
              <input ref={jsonFileRef} type="file" accept=".json,application/json" hidden onChange={(event) => { const file = event.currentTarget.files?.[0]; event.currentTarget.value = ''; void readJsonFile(file); }} />
              {jsonFilename && <span> Loaded: {jsonFilename}</span>}
            </div>
            <label className="field-label" htmlFor="beat-json">Returned JSON</label>
            <textarea id="beat-json" className="story-textarea beat-json-area" value={rawJson} onChange={(event) => { setRawJson(event.target.value); setJsonFilename(''); }} placeholder={'Paste the JSON object here…\n\n{\n  "characters": [],\n  "beats": []\n}'} spellCheck={false} />
            <div className="beat-import-footer"><span>Import appends beats. Existing beats are not replaced.</span><button className="primary-button small-button" onClick={() => void importJson()} disabled={saving || !rawJson.trim()}>{saving ? 'Importing…' : 'Apply JSON'}<ArrowDown size={14} /></button></div>
          </section>
          <aside className="settings-card beat-import-help"><h3>Long scripts</h3><p>Process long stories in chunks in the same Claude conversation.</p><ol><li>Copy the prompt once.</li><li>Paste it into Claude with your first script chunk.</li><li>Apply the returned JSON here.</li><li>Send the next chunk in that same chat and append its JSON.</li></ol><div className="field-hint">Keep character name spelling consistent between chunks.</div></aside>
        </div>
      ) : (
        <>
          <section className="settings-card grouping-card">
            <div className="grouping-card-copy"><div className="settings-heading-icon"><Layers3 size={17} /></div><div><h3>Image grouping</h3><p>Group consecutive beats into one illustration or comic page.</p></div></div>
            <div className="grouping-controls"><label><span>Beats per image</span><select className="select-control compact-select" value={groupSize} onChange={(event) => setGroupSize(Number(event.target.value))}><option value={1}>1 beat</option><option value={2}>2 beats</option><option value={3}>3 beats</option><option value={4}>4 beats</option></select></label>{groupSize > 1 && <label><span>Page orientation</span><select className="select-control compact-select" value={orientation} onChange={(event) => setOrientation(event.target.value as 'portrait' | 'landscape')}><option value="portrait">Portrait · scroll</option><option value="landscape">Landscape · zoom</option></select></label>}<button className="secondary-button small-button" onClick={() => void applyGrouping()} disabled={saving}><Check size={13} />Apply grouping</button></div>
          </section>
          <div className="beat-list-heading"><div><div className="eyebrow">NARRATION & VISUALS</div><h3>{beats.length} {beats.length === 1 ? 'beat' : 'beats'}</h3></div><div className="beat-add-actions"><button className="secondary-button small-button" onClick={() => void addBeat('intro')} disabled={saving}><FilePlus2 size={13} />Intro card</button><button className="secondary-button small-button" onClick={() => void addBeat('outro')} disabled={saving}><FilePlus2 size={13} />Outro card</button><button className="primary-button small-button" onClick={() => void addBeat('beat')} disabled={saving}><Plus size={14} />Add beat</button></div></div>
          {loading ? <div className="story-loading">Loading beats…</div> : beats.length ? <div className="beat-list">
            {beats.map((beat, index) => {
              const isExpanded = expanded === beat.id;
              const groupMembers = beats.filter((item) => item.image_unit_id && item.image_unit_id === beat.image_unit_id).length;
              return <article className={`beat-card ${beat.kind !== 'beat' ? 'beat-card-title' : ''}`} key={beat.id}>
                <button className="beat-card-summary" onClick={() => setExpanded(isExpanded ? null : beat.id)} aria-expanded={isExpanded}>
                  <div className="beat-index">{String(index + 1).padStart(2, '0')}</div>
                  <div className="beat-summary-copy"><div className="beat-summary-meta"><span>{beat.kind === 'beat' ? `BEAT ${index + 1}` : `${beat.kind.toUpperCase()} CARD`}</span>{beat.hold_image && <em>SHARED IMAGE</em>}{groupMembers > 1 && !beat.hold_image && <em>{groupMembers} BEATS · 1 IMAGE</em>}</div><strong>{beat.text || (beat.kind === 'beat' ? 'Untitled narration beat' : 'Untitled title card')}</strong><span>{beat.scene_description || 'No visual description yet'}</span></div>
                  <div className="beat-summary-right"><span className={`asset-status status-${beat.image_status}`}>{beat.image_status === 'done' ? 'Image ready' : 'No image'}</span><ChevronDown size={16} className={isExpanded ? 'rotated' : ''} /></div>
                </button>
                {isExpanded && <div className="beat-editor-body">
                  <div className="beat-editor-topline"><span>{beat.kind === 'beat' ? 'NARRATION' : 'ON-SCREEN TITLE'}</span><div className="beat-order-actions"><button title="Move up" onClick={() => moveBeat(index, -1)} disabled={index === 0 || beats[index - 1].image_unit_id !== beat.image_unit_id || beat.kind !== 'beat' || beats[index - 1].kind !== 'beat'}><ArrowUp size={13} /></button><button title="Move down" onClick={() => moveBeat(index, 1)} disabled={index === beats.length - 1 || beats[index + 1].image_unit_id !== beat.image_unit_id || beat.kind !== 'beat' || beats[index + 1].kind !== 'beat'}><ArrowDown size={13} /></button><button title="Delete" className="danger-text" onClick={() => void removeBeat(beat)}><Trash2 size={13} /></button></div></div>
                  <label className="field-label" htmlFor={`beat-text-${beat.id}`}>{beat.kind === 'beat' ? 'Narration text' : 'Title text'}</label><textarea id={`beat-text-${beat.id}`} className="story-textarea" rows={2} value={beat.text} onChange={(event) => updateLocal(beat.id, { text: event.target.value })} placeholder="What the narrator says…" />
                  <label className="field-label" htmlFor={`beat-scene-${beat.id}`}>Visual scene description</label><textarea id={`beat-scene-${beat.id}`} className="story-textarea" rows={3} value={beat.scene_description} onChange={(event) => updateLocal(beat.id, { scene_description: event.target.value })} placeholder="Describe what the illustration should show: composition, action, setting and expressions…" />
                  {beat.kind === 'beat' && <>
                    <div className="field-divider" /><div className="beat-character-heading"><span>VISIBLE CHARACTERS</span><small>Select everyone visible in this scene.</small></div>
                    {characters.length ? <div className="beat-character-chips">{characters.map((character) => <label key={character.id} className={`beat-character-chip ${beat.character_ids.includes(character.id) ? 'selected' : ''}`}><input type="checkbox" checked={beat.character_ids.includes(character.id)} onChange={() => toggleCharacter(beat, character.id)} /><span>{character.name}</span></label>)}</div> : <div className="field-hint">Add character profiles in the Characters stage to assign them to beats.</div>}
                    {beat.character_ids.length > 0 && <div className="beat-primary-row"><label className="field-label" htmlFor={`primary-${beat.id}`}>Primary character</label><select id={`primary-${beat.id}`} className="select-control compact-select" value={beat.primary_character_id ?? ''} onChange={(event) => updateLocal(beat.id, { primary_character_id: event.target.value || null })}><option value="">No primary character</option>{characters.filter((character) => beat.character_ids.includes(character.id)).map((character) => <option key={character.id} value={character.id}>{character.name}</option>)}</select></div>}
                    <div className="field-divider" /><label className="field-label" htmlFor={`extras-${beat.id}`}>Additional shots (optional)</label><textarea id={`extras-${beat.id}`} className="story-textarea" rows={2} value={beat.extra_scene_descriptions.join('\n')} onChange={(event) => updateLocal(beat.id, { extra_scene_descriptions: event.target.value.split('\n').map((line) => line.trim()).filter(Boolean) })} placeholder="One additional visual moment per line…" />
                    {index > 0 && beats[index - 1].kind === 'beat' && <label className="beat-share-toggle"><input type="checkbox" checked={beat.hold_image} onChange={(event) => updateLocal(beat.id, { hold_image: event.target.checked })} /><span><strong>Share the previous beat's image</strong><small>Use the same illustration for this narration line.</small></span></label>}
                  </>}
                  {beat.kind !== 'beat' && <div className="beat-primary-row"><label className="field-label" htmlFor={`hold-${beat.id}`}>Display duration</label><div className="number-input-wrap"><input id={`hold-${beat.id}`} type="number" min="0.5" max="60" step="0.5" value={beat.hold_sec} onChange={(event) => updateLocal(beat.id, { hold_sec: Math.max(0.5, Math.min(60, Number(event.target.value) || 4)) })} /><span>sec</span></div></div>}
                </div>}
              </article>;
            })}
          </div> : <div className="story-empty"><div className="story-empty-icon"><FileTextIcon /></div><h3>No beats yet</h3><p>Import a script JSON beat sheet or add a beat manually to begin.</p><div className="story-empty-actions"><button className="primary-button small-button" onClick={() => setTab('import')}><FileJson size={14} />Import script JSON</button><button className="secondary-button small-button" onClick={() => void addBeat()}><Plus size={14} />Add beat</button></div></div>}
          {dirty && <div className="beat-sticky-save"><span>Unsaved beat changes</span><button className="primary-button small-button" onClick={() => void saveChanges()} disabled={saving}><Save size={14} />{saving ? 'Saving…' : 'Save edits'}</button></div>}
        </>
      )}
      <div className="story-footnote"><Layers3 size={14} />Image units keep grouped narration beats connected to the correct illustration. Intro and outro cards always receive their own image.</div>
    </div>
  );
}

function FileTextIcon() { return <FileJson size={14} />; }
