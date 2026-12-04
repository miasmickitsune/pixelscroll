import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, Clipboard, Copy, Download, FileImage, ImagePlus, Pencil, Plus, RefreshCw, Sparkles, Trash2, Upload, X } from 'lucide-react';
import { api, type ImagePlan, type ImageUnit, type Project, type SavedArtStyle } from '../../api';

type Tab = 'style' | 'characters' | 'scenes';
type SortMode = 'download' | 'filename';

export default function ImagePanel({ project }: { project: Project }) {
  const [plan, setPlan] = useState<ImagePlan | null>(null);
  const [style, setStyle] = useState('');
  const [styleMode, setStyleMode] = useState('custom');
  const [customDraft, setCustomDraft] = useState('');
  const [savedStyles, setSavedStyles] = useState<SavedArtStyle[]>([]);
  const [libraryError, setLibraryError] = useState('');
  const [libraryBusy, setLibraryBusy] = useState(false);
  const [libraryEditor, setLibraryEditor] = useState(false);
  const [editingStyleId, setEditingStyleId] = useState<string | null>(null);
  const [libraryName, setLibraryName] = useState('');
  const [libraryDescription, setLibraryDescription] = useState('');
  const [tab, setTab] = useState<Tab>('style');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [uploadingUnit, setUploadingUnit] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [batchSize, setBatchSize] = useState(5);
  const [replaceFilled, setReplaceFilled] = useState(false);
  const [proceduralBatch, setProceduralBatch] = useState(false);
  const [pendingUploads, setPendingUploads] = useState<{file: File; unit: ImageUnit}[]>([]);
  const styleFileRef = useRef<HTMLInputElement>(null);
  const [bulkStart, setBulkStart] = useState('');
  const [sortMode, setSortMode] = useState<SortMode>('download');
  const [versionUnit, setVersionUnit] = useState<string | null>(null);
  const bulkInputRef = useRef<HTMLInputElement>(null);

  const load = async (advance = false) => {
    setLoading(true); setError('');
    try {
      const result = await api.getImagePlan(project.id);
      setPlan(result);
      setStyle(result.style);
      const matchingPreset = result.style_presets.find((preset) => preset.style === result.style);
      const matchingSaved = savedStyles.find((item) => item.style === result.style);
      setStyleMode(matchingPreset?.id ?? (matchingSaved ? `saved:${matchingSaved.id}` : 'custom'));
      setCustomDraft(matchingPreset ? '' : result.style);
      setBulkStart((current) => !advance && current && result.units.some((unit) => unit.unit_id === current && (replaceFilled || !unit.active_image)) ? current : (result.units.find((unit) => !unit.active_image)?.unit_id ?? ''));
    } catch (reason) { setError((reason as Error).message); }
    finally { setLoading(false); }
  };

  const refreshLibrary = async () => {
    try {
      const styles = await api.listArtStyles();
      setSavedStyles(styles);
      setLibraryError('');
    } catch (reason) { setLibraryError((reason as Error).message); }
  };

  useEffect(() => { void load(); void refreshLibrary(); }, [project.id]);

  // Library retrieval can finish after the image plan. Reconcile the selected
  // label only while there are no unsaved project edits.
  useEffect(() => {
    if (!plan || !savedStyles.length || style.trim() !== plan.style) return;
    if (plan.style_presets.some((preset) => preset.style === plan.style)) return;
    const matching = savedStyles.find((item) => item.style === plan.style);
    if (matching) setStyleMode(`saved:${matching.id}`);
    else setStyleMode((current) => current.startsWith('saved:') ? 'custom' : current);
  }, [savedStyles, plan?.style]);

  const missingUnits = useMemo(() => plan?.units.filter((unit) => !unit.active_image) ?? [], [plan]);
  const styleIsDirty = Boolean(plan && style.trim() !== plan.style);

  const selectStyle = (choice: string) => {
    if (!plan) return;
    if (styleMode === 'custom') setCustomDraft(style);
    setStyleMode(choice);
    if (choice.startsWith('saved:')) {
      const saved = savedStyles.find((item) => item.id === choice.slice(6));
      if (saved) setStyle(saved.style);
    } else if (choice === 'custom') {
      setStyle(styleMode === 'custom' ? style : customDraft);
    } else {
      const preset = plan.style_presets.find((item) => item.id === choice);
      if (preset) setStyle(preset.style);
    }
  };

  const editStyle = (value: string) => {
    setStyle(value);
    setStyleMode('custom');
    setCustomDraft(value);
  };

  const copyText = async (value: string, label: string) => {
    try { await navigator.clipboard.writeText(value); setNotice(`${label} copied`); setError(''); }
    catch { setError('Clipboard access was unavailable. Select and copy the prompt manually.'); }
  };

  const saveStyle = async () => {
    setBusy(true); setError('');
    try {
      const result = await api.saveImageStyle(project.id, style);
      setPlan(result);
      setStyle(result.style);
      const matchingPreset = result.style_presets.find((preset) => preset.style === result.style);
      const matchingSaved = savedStyles.find((item) => item.style === result.style);
      setStyleMode(matchingPreset?.id ?? (matchingSaved ? `saved:${matchingSaved.id}` : 'custom'));
      if (!matchingPreset) setCustomDraft(result.style);
      setNotice('Art style saved. Image and character prompts have been updated.');
    }
    catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  };

  const importStyles = async (file?: File) => {
    if (!file) return;
    setLibraryBusy(true); setLibraryError('');
    try {
      if (file.size > 10 * 1024 * 1024) throw new Error('Style JSON must be 10 MB or smaller.');
      const payload: unknown = JSON.parse((await file.text()).replace(/^\uFEFF/, ''));
      const result = await api.importArtStyles(payload);
      await refreshLibrary();
      setNotice(`Styles imported: ${result.imported}, duplicates skipped: ${result.skipped}, renamed: ${result.renamed}. Existing projects unchanged.`);
    } catch (reason) { setLibraryError((reason as Error).message); }
    finally { setLibraryBusy(false); }
  };
  const exportStyles = (items: SavedArtStyle[], filename: string) => {
    const data = items.map(({name, style}) => ({name, description: style}));
    const blob = new Blob([JSON.stringify(data.length === 1 ? data[0] : data, null, 2)], {type: 'application/json'});
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a'); anchor.href = url; anchor.download = filename;
    document.body.appendChild(anchor); anchor.click(); anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const newSavedStyle = () => {
    setEditingStyleId(null);
    setLibraryName('');
    setLibraryDescription(style);
    setLibraryEditor(true);
    setLibraryError('');
  };

  const editSavedStyle = (item: SavedArtStyle) => {
    setEditingStyleId(item.id);
    setLibraryName(item.name);
    setLibraryDescription(item.style);
    setLibraryEditor(true);
    setLibraryError('');
  };

  const saveLibraryEntry = async () => {
    if (!libraryName.trim() || !libraryDescription.trim()) return;
    setLibraryBusy(true); setLibraryError('');
    try {
      if (editingStyleId) {
        await api.updateArtStyle(editingStyleId, libraryName, libraryDescription);
        setNotice('Saved style updated in your library. Existing projects are unchanged.');
      } else {
        await api.createArtStyle(libraryName, libraryDescription);
        setNotice('Style saved to your library. Select it and save project prompts to apply it.');
      }
      setLibraryEditor(false);
      await refreshLibrary();
    } catch (reason) { setLibraryError((reason as Error).message); }
    finally { setLibraryBusy(false); }
  };

  const duplicateSavedStyle = async (item: SavedArtStyle) => {
    setLibraryBusy(true); setLibraryError('');
    try {
      await api.duplicateArtStyle(item.id);
      await refreshLibrary();
      setNotice(`Duplicated ${item.name} in your style library.`);
    } catch (reason) { setLibraryError((reason as Error).message); }
    finally { setLibraryBusy(false); }
  };

  const removeSavedStyle = async (item: SavedArtStyle) => {
    if (!window.confirm(`Delete the saved style "${item.name}"? Existing projects will keep their art direction.`)) return;
    setLibraryBusy(true); setLibraryError('');
    try {
      await api.deleteArtStyle(item.id);
      if (styleMode === `saved:${item.id}`) setStyleMode('custom');
      if (editingStyleId === item.id) setLibraryEditor(false);
      await refreshLibrary();
      setNotice('Saved style removed. Existing projects are unchanged.');
    } catch (reason) { setLibraryError((reason as Error).message); }
    finally { setLibraryBusy(false); }
  };

  const applySavedStyle = (item: SavedArtStyle) => {
    selectStyle(`saved:${item.id}`);
    setNotice(`Selected ${item.name}. Click Save & update prompts to apply it to this project.`);
  };

  const uploadUnit = async (unit: ImageUnit, file?: File) => {
    if (!file) return;
    setUploadingUnit(unit.unit_id); setError('');
    try { const result = await api.uploadUnitImage(project.id, unit.unit_id, file); await load(); setNotice(`Image ${result.version > 1 ? `version ${result.version}` : ''} uploaded for image unit ${unit.index}`); }
    catch (reason) { setError((reason as Error).message); }
    finally { setUploadingUnit(null); }
  };

  const uploadCharacterSheet = async (characterId: string, file?: File) => {
    if (!file) return;
    setUploadingUnit(characterId); setError('');
    try { await api.uploadCharacterSheet(project.id, characterId, file); await load(); setNotice('Character design sheet uploaded'); }
    catch (reason) { setError((reason as Error).message); }
    finally { setUploadingUnit(null); }
  };

  const showVersions = async (unit: ImageUnit) => {
    setVersionUnit(versionUnit === unit.unit_id ? null : unit.unit_id);
    if (versionUnit === unit.unit_id) return;
    try {
      const result = await api.getImageVersions(project.id, unit.unit_id);
      setPlan((current) => current ? ({ ...current, units: current.units.map((item) => item.unit_id === unit.unit_id ? { ...item, versions: result.versions } : item) }) : current);
    } catch (reason) { setError((reason as Error).message); }
  };

  const chooseVersion = async (unit: ImageUnit, version: number) => {
    setBusy(true); setError('');
    try { await api.selectImageVersion(project.id, unit.unit_id, version); await load(); setNotice(`Version ${version} selected`); }
    catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  };

  const buildBatchPrompt = () => {
    const units = (plan?.units ?? []).filter((unit) => !unit.active_image).slice(0, batchSize);
    if (!units.length) { setNotice('There are no missing scene images to batch.'); return; }
    const attached = [...new Set(units.flatMap((unit) => unit.characters.map((character) => character.name)))];
    const text = `Generate the following ${units.length} images as ${units.length} SEPARATE images, in this order. Do not combine them into one image. Keep every character identical to their attached design sheets and the art style unchanged across all of them.\n\n${units.map((unit) => `IMAGE ${String(unit.index).padStart(3, '0')}:\n${unit.prompt}`).join('\n\n')}\n\nAttach the design sheets for: ${attached.length ? attached.join(', ') : 'no characters'}. The numbers are absolute project image slots, not text to draw. Resume at the first unfinished slot when I say "continue"; do not regenerate completed slots.`;
    const workflow = `Treat each numbered prompt below as an independent generation task. Read and isolate one numbered prompt at a time; request ONE image for that slot, never a collage of separate slots. Internal panels requested within one slot are intentional. Inspect each output against its prompt and character references if you can access it; only mark it complete when a distinct correct image exists. Use canonical references first, and use the previous approved image only when the location or scene continues. Keep the project slot number in the response or filename if supported, never in the artwork. Continue with the next unfinished slot if supported, otherwise stop and report which slots remain. If generated files are accessible, provide a ZIP with numbered filenames; otherwise leave separate outputs for manual download. Do not claim a verification, filename, or ZIP that you cannot actually provide.\n\n`;
    void copyText((proceduralBatch ? workflow : '') + text, `${units.length}-image batch prompt`);
  };

  const buildCharacterBatchPrompt = () => {
    const characters = (plan?.characters ?? []).filter((character) => !character.has_sheet).slice(0, batchSize);
    if (!characters.length) { setNotice('All character design sheets are already uploaded.'); return; }
    const text = `Create ${characters.length} SEPARATE character design sheet images, one per character, in this order. Do not combine characters into one image. Use the same art style for all of them.\n\n${characters.map((character, index) => `CHARACTER ${index + 1}:\n${character.prompt}`).join('\n\n')}\n\nGenerate as many as you can in one reply. If you cannot make them all, I will say "continue".`;
    void copyText(text, `${characters.length}-character batch prompt`);
  };

  const handleBulkFiles = (fileList: FileList | null) => {
    if (!fileList?.length || !bulkStart || !plan || busy) return;
    const files = Array.from(fileList);
    files.sort((a, b) => (sortMode === 'download' ? a.lastModified - b.lastModified : 0) || a.name.localeCompare(b.name, undefined, { numeric: true }));
    const start = plan.units.findIndex(unit => unit.unit_id === bulkStart);
    if (start < 0) { setError('Select a valid starting slot.'); return; }
    const available = plan.units.slice(start).filter(unit => replaceFilled || !unit.active_image);
    if (files.length > available.length) { setError(`Only ${available.length} eligible slots remain; choose fewer files.`); return; }
    setError(''); setPendingUploads(files.map((file, index) => ({file, unit: available[index]})));
  };

  const confirmBulkUpload = async () => {
    if (!pendingUploads.length || busy) return;
    setBusy(true); setError('');
    let completed = 0;
    let failure = '';
    try {
      for (const {file, unit} of pendingUploads) {
        await api.uploadUnitImage(project.id, unit.unit_id, file, !replaceFilled);
        completed++;
      }
      setNotice(`${completed} images uploaded. Starting slot advanced to the next missing image.`);
    } catch (reason) { failure = `${completed} of ${pendingUploads.length} uploaded. Stopped: ${(reason as Error).message}. Recheck remaining filenames and slots before retrying.`; }
    finally {
      setPendingUploads([]);
      await load(true);
      if (failure) setError(failure);
      setBusy(false);
      if (bulkInputRef.current) bulkInputRef.current.value = '';
    }
  };

  if (loading && !plan) return <div className="workspace-content story-panel"><div className="story-loading">Preparing image production plan…</div></div>;

  return (
    <div className="workspace-content story-panel image-panel">
      <div className="panel-heading story-panel-heading">
        <div><div className="eyebrow">STEP 04 · CHATGPT IMAGE WORKFLOW</div><h2>Image studio</h2><p>Prepare prompts, create illustrations in ChatGPT manually, then bring the images back into your project.</p></div>
        <div className="story-heading-actions"><button className="secondary-button small-button" onClick={() => void load()} disabled={loading || busy || !!pendingUploads.length}><RefreshCw size={14} />Refresh plan</button></div>
      </div>
      {error && <div className="story-alert story-alert-error">{error}<button onClick={() => setError('')} aria-label="Dismiss"><X size={14} /></button></div>}
      {notice && <div className="story-alert story-alert-success"><Check size={14} />{notice}<button onClick={() => setNotice('')} aria-label="Dismiss"><X size={14} /></button></div>}
      {!plan ? <div className="story-empty"><div className="story-empty-icon"><FileImage size={23} /></div><h3>Image plan unavailable</h3><p>Check that this project has a saved beat sheet and try refreshing.</p><button className="secondary-button small-button" onClick={() => void load()}><RefreshCw size={14} />Try again</button></div> : <>
        <div className="image-progress-strip"><div><strong>{plan.units.length}</strong><span>Image units</span></div><div><strong>{plan.characters.length}</strong><span>Characters</span></div><div><strong>{plan.units.length - missingUnits.length}/{plan.units.length}</strong><span>Images uploaded</span></div><div className="image-progress-track"><div style={{ width: `${plan.units.length ? ((plan.units.length - missingUnits.length) / plan.units.length) * 100 : 0}%` }} /></div></div>
        <div className="story-tabs image-tabs"><button className={tab === 'style' ? 'selected' : ''} onClick={() => setTab('style')}><Sparkles size={14} />Style & setup</button><button className={tab === 'characters' ? 'selected' : ''} onClick={() => setTab('characters')}><ImagePlus size={14} />Character sheets <span>{plan.characters.filter((item) => item.has_sheet).length}/{plan.characters.length}</span></button><button className={tab === 'scenes' ? 'selected' : ''} onClick={() => setTab('scenes')}><FileImage size={14} />Scene images <span>{missingUnits.length} missing</span></button></div>

        {tab === 'style' && <>
          <div className="image-style-layout">
          <section className="settings-card image-style-card"><div className="settings-card-heading"><div className="settings-heading-icon"><Sparkles size={17} /></div><div><h3>Art direction</h3><p>Use natural-language art direction. Keep it consistent throughout the project.</p></div></div>
            <label className="field-label" htmlFor="image-style-preset">Art style</label>
            <select id="image-style-preset" className="select-control" value={styleMode} onChange={(event) => selectStyle(event.target.value)} disabled={busy}>
              <option value="custom">Custom description</option>
              <optgroup label="Built-in presets">{plan.style_presets.map((preset) => <option key={preset.id} value={preset.id}>{preset.name}</option>)}</optgroup>
              {savedStyles.length > 0 && <optgroup label="My saved styles">{savedStyles.map((item) => <option key={item.id} value={`saved:${item.id}`}>{item.name}</option>)}</optgroup>}
            </select>
            <p className="field-hint">Choose a built-in or saved style, or edit the description to make a variation. Changes apply only after you save project prompts.</p>
            <label className="field-label image-style-label" htmlFor="image-style">Art style description</label>
            <textarea id="image-style" className="story-textarea image-style-textarea" rows={5} value={style} onChange={(event) => editStyle(event.target.value)} disabled={busy} maxLength={4000} placeholder="Example: Hand-painted storybook gouache, muted blue-green palette, warm amber lighting, subtle paper texture, no lettering or watermarks." />
            <div className="image-style-footer">
              <span>{style.length}/4,000 characters{styleIsDirty ? ' · Unsaved changes' : ' · Saved'}</span>
              <button className="primary-button small-button" onClick={() => void saveStyle()} disabled={busy || !style.trim() || style.length > 4000 || !styleIsDirty}><Check size={14} />Save &amp; update prompts</button>
            </div>
          </section>
          <aside className="settings-card image-context-card"><h3>ChatGPT session setup</h3><p>Start one ChatGPT conversation for this project. Copy these messages in order to establish consistent visual context.</p><button className="secondary-button small-button" onClick={() => void copyText(plan.opening_message, 'Opening message')}><Clipboard size={14} />Copy opening message</button><button className="secondary-button small-button" onClick={() => void copyText(plan.story_overview, 'Story overview')}><Clipboard size={14} />Copy story overview</button><div className="field-divider" /><div className="field-hint">Attach the relevant character design sheets when generating each image. Reattach a sheet if a long chat starts drifting.</div></aside>
          </div>
          <section className="settings-card image-library-card">
            <div className="image-library-heading">
              <div><h3>My saved styles</h3><p>Reusable across projects. Editing or deleting a saved style never changes existing project prompts.</p></div>
              <div className="image-library-actions"><button className="secondary-button small-button" onClick={() => styleFileRef.current?.click()} disabled={libraryBusy}><Upload size={14} />Import JSON</button><input ref={styleFileRef} type="file" accept=".json,application/json" hidden onChange={(event) => { const file = event.currentTarget.files?.[0]; event.currentTarget.value = ''; void importStyles(file); }} /><button className="secondary-button small-button" disabled={libraryBusy || !savedStyles.length} onClick={() => exportStyles(savedStyles, 'pixelscroll-styles.json')}><Download size={14} />Export all</button><button className="secondary-button small-button" onClick={newSavedStyle} disabled={libraryBusy}><Plus size={14} />Save as new style</button></div>
            </div>
            {libraryError && <div className="story-alert story-alert-error">{libraryError}<button onClick={() => void refreshLibrary()} aria-label="Retry loading styles"><RefreshCw size={14} /></button></div>}
            {savedStyles.length ? <div className="image-library-list">{savedStyles.map((item) => <div className="image-library-entry" key={item.id}>
              <div className="image-library-info"><strong>{item.name}</strong><p>{item.style}</p></div>
              <div className="image-library-actions">
                <button className="secondary-button small-button" onClick={() => applySavedStyle(item)} disabled={libraryBusy || busy}>Use</button>
                <button className="text-button" title="Export JSON" aria-label={`Export ${item.name}`} onClick={() => exportStyles([item], 'pixelscroll-style.json')} disabled={libraryBusy}><Download size={14} /></button><button className="text-button" aria-label={`Edit ${item.name}`} title="Edit style" onClick={() => editSavedStyle(item)} disabled={libraryBusy}><Pencil size={14} /></button>
                <button className="text-button" aria-label={`Duplicate ${item.name}`} title="Duplicate style" onClick={() => void duplicateSavedStyle(item)} disabled={libraryBusy}><Copy size={14} /></button>
                <button className="text-button" aria-label={`Delete ${item.name}`} title="Delete style" onClick={() => void removeSavedStyle(item)} disabled={libraryBusy}><Trash2 size={14} /></button>
              </div>
            </div>)}</div> : <p className="image-library-empty">No saved styles yet. Save your current description as a named style to reuse it in other projects.</p>}
            {libraryEditor && <div className="image-library-editor">
              <div className="image-library-editor-heading"><strong>{editingStyleId ? 'Edit saved style' : 'Save new style'}</strong><button className="text-button" title="Cancel" aria-label="Cancel style edit" onClick={() => setLibraryEditor(false)}><X size={14} /></button></div>
              <label className="field-label" htmlFor="style-library-name">Name</label>
              <input id="style-library-name" className="input-control" maxLength={80} value={libraryName} onChange={(event) => setLibraryName(event.target.value)} placeholder="e.g. Soft watercolor storybook" disabled={libraryBusy} />
              <label className="field-label" htmlFor="style-library-description">Description</label>
              <textarea id="style-library-description" className="story-textarea" rows={5} maxLength={4000} value={libraryDescription} onChange={(event) => setLibraryDescription(event.target.value)} disabled={libraryBusy} />
              <div className="image-library-editor-footer"><span>{libraryDescription.length}/4,000</span><button className="primary-button small-button" onClick={() => void saveLibraryEntry()} disabled={libraryBusy || !libraryName.trim() || !libraryDescription.trim()}><Check size={14} />{editingStyleId ? 'Save changes' : 'Add to library'}</button></div>
            </div>}
          </section>
        </>}

        {tab === 'characters' && <>
          <div className="image-batch-toolbar"><div><h3>Character design sheets</h3><p>Generate one reference sheet per character, then upload it here.</p></div><div className="image-batch-controls"><label><span>Batch size</span><select className="select-control compact-select" value={batchSize} onChange={(event) => setBatchSize(Number(event.target.value))}>{Array.from({ length: 20 }, (_, i) => i + 1).map((n) => <option key={n} value={n}>{n}</option>)}</select></label><button className="secondary-button small-button" onClick={buildCharacterBatchPrompt}><Clipboard size={13} />Copy missing batch prompt</button></div></div>
          {plan.characters.length ? <div className="image-character-grid">{plan.characters.map((character) => <article className="image-character-card" key={character.id}><div className="image-character-preview">{character.has_sheet ? <img src={api.characterSheetUrl(project.id, character.id)} alt={`${character.name} design sheet`} /> : <div><ImagePlus size={25} /><span>No design sheet</span></div>}</div><div className="image-character-body"><div className="image-character-title"><strong>{character.name}</strong><span className={character.has_sheet ? 'asset-status status-done' : 'asset-status status-pending'}>{character.has_sheet ? 'Ready' : 'Missing'}</span></div><button className="text-button" onClick={() => void copyText(character.prompt, `${character.name} sheet prompt`)}><Clipboard size={13} />Copy sheet prompt</button><label className="secondary-button small-button image-upload-label"><Upload size={13} />{uploadingUnit === character.id ? 'Uploading…' : character.has_sheet ? 'Replace sheet' : 'Upload sheet'}<input type="file" accept="image/png,image/jpeg,image/webp" disabled={uploadingUnit === character.id} onChange={(event) => { const file = event.currentTarget.files?.[0]; event.currentTarget.value = ''; if (file) void uploadCharacterSheet(character.id, file); }} /></label></div></article>)}</div> : <div className="story-empty"><div className="story-empty-icon"><ImagePlus size={23} /></div><h3>No character sheets needed</h3><p>This project currently has no character profiles. You can continue with scene illustrations.</p></div>}
        </>}

        {tab === 'scenes' && <>
          <div className="image-batch-toolbar"><div><h3>Scene illustrations</h3><p>{missingUnits.length} image units still need an illustration.</p></div><div className="image-batch-controls"><label><span>Batch size</span><select className="select-control compact-select" value={batchSize} onChange={(event) => setBatchSize(Number(event.target.value))}>{[1,2,3,4,5,6,8,10,12,15,20].map((n) => <option key={n} value={n}>{n}</option>)}</select></label><button className="secondary-button small-button" onClick={buildBatchPrompt} disabled={!missingUnits.length}><Clipboard size={13} />Copy next batch prompt</button></div></div>
          <label className="field-hint"><input type="checkbox" checked={proceduralBatch} onChange={event => setProceduralBatch(event.target.checked)} /> Experimental sequential batch instructions (try 3–5 images; external tool behavior is not guaranteed)</label>
          <section className="settings-card bulk-upload-card"><div className="bulk-upload-heading"><div><strong>Bulk upload images in order</strong><span>Select multiple ChatGPT downloads and assign them to consecutive image units.</span></div><button className="secondary-button small-button" onClick={() => bulkInputRef.current?.click()} disabled={busy || !bulkStart || !!pendingUploads.length}><Upload size={13} />Choose images</button></div><div className="bulk-upload-controls"><label><span>Starting at</span><select className="select-control" value={bulkStart} disabled={busy || !!pendingUploads.length} onChange={(event) => setBulkStart(event.target.value)}><option value="" disabled>No eligible slot selected</option>{plan.units.filter(unit => replaceFilled || !unit.active_image).map((unit) => <option key={unit.unit_id} value={unit.unit_id}>Image {unit.index} · {unit.kind === 'beat' ? `Beat ${unit.beat_ids[0]}` : `${unit.kind} card`}{unit.active_image ? ' · replace' : ' · missing'}</option>)}</select></label><label><span>File order</span><select className="select-control" value={sortMode} disabled={busy || !!pendingUploads.length} onChange={(event) => setSortMode(event.target.value as SortMode)}><option value="download">Download time</option><option value="filename">Filename</option></select></label></div><input ref={bulkInputRef} type="file" accept="image/png,image/jpeg,image/webp" multiple hidden onChange={(event) => { const selected = event.currentTarget.files; void handleBulkFiles(selected); event.currentTarget.value = ''; }} /><div className="field-hint">Download time uses the file's modified timestamp. Verify the filename-to-slot mapping before confirming.</div><label className="field-hint"><input type="checkbox" disabled={busy || !!pendingUploads.length} checked={replaceFilled} onChange={event => { const replace = event.target.checked; setReplaceFilled(replace); setBulkStart(plan.units.find(unit => !unit.active_image)?.unit_id ?? (replace ? plan.units[0]?.unit_id ?? '' : '')); }} /> Allow replacement of existing images (creates new versions)</label>{pendingUploads.length > 0 && <div className="image-library-editor"><strong>Confirm upload mapping</strong>{pendingUploads.map(({file, unit}) => <p key={unit.unit_id}>Image {String(unit.index).padStart(3,'0')}: {file.name}{unit.active_image ? ' · replace' : ''}</p>)}<div className="image-library-actions"><button className="secondary-button small-button" disabled={busy} onClick={() => setPendingUploads([])}>Cancel</button><button className="primary-button small-button" disabled={busy} onClick={() => void confirmBulkUpload()}>{busy ? 'Uploading…' : 'Confirm upload'}</button></div></div>}</section>
          {plan.units.length ? <div className="image-unit-list">{plan.units.map((unit) => <ImageUnitCard key={unit.unit_id} project={project} unit={unit} uploading={busy || uploadingUnit === unit.unit_id} busy={busy} versionsOpen={versionUnit === unit.unit_id} onUpload={(file) => void uploadUnit(unit, file)} onCopy={() => void copyText(`IMAGE ${String(unit.index).padStart(3,'0')} (identifier only; do not draw):\n${unit.prompt}`, `Image ${unit.index} prompt`)} onVersions={() => void showVersions(unit)} onSelectVersion={(version) => void chooseVersion(unit, version)} />)}</div> : <div className="story-empty"><div className="story-empty-icon"><FileImage size={23} /></div><h3>No image units yet</h3><p>Import a script JSON beat sheet first. Pixelscroll will create one image unit per beat or group.</p></div>}
        </>}
      </>}
      <div className="story-footnote"><Download size={14} />Images are created in ChatGPT manually. Pixelscroll only manages prompts, local uploads and version history.</div>
    </div>
  );
}

function ImageUnitCard({ project, unit, uploading, busy, versionsOpen, onUpload, onCopy, onVersions, onSelectVersion }: {
  project: Project; unit: ImageUnit; uploading: boolean; busy: boolean; versionsOpen: boolean;
  onUpload: (file: File) => void; onCopy: () => void; onVersions: () => void; onSelectVersion: (version: number) => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  return <article className="image-unit-card"><div className="image-unit-preview">{unit.active_image ? <img src={api.imageUnitUrl(project.id, unit.unit_id, unit.active_version ?? 1)} alt={`Image unit ${unit.index}`} /> : <div className="image-unit-missing"><FileImage size={26} /><span>Illustration not uploaded</span></div>}<span className="image-unit-number">IMAGE {String(unit.index).padStart(2,'0')}</span>{unit.active_version && <span className="image-version-tag">v{unit.active_version}</span>}</div><div className="image-unit-content"><div className="image-unit-meta"><span>{unit.kind === 'beat' ? unit.beat_ids.length > 1 ? `BEATS ${unit.index} · ${unit.beat_ids.length} PANELS` : `BEAT ${unit.index}` : `${unit.kind.toUpperCase()} CARD`}</span><span className={unit.active_image ? 'asset-status status-done' : 'asset-status status-pending'}>{unit.active_image ? 'Image ready' : 'Missing image'}</span></div><div className="image-unit-lines">{unit.text_lines.map((line, index) => <p key={`${unit.unit_id}-${index}`}>{line}</p>)}</div><div className="image-unit-characters">{unit.characters.length ? `Attach sheets: ${unit.characters.map((character) => character.name).join(', ')}` : 'No character sheets required'}</div><div className="image-unit-actions"><button className="secondary-button small-button" onClick={onCopy}><Clipboard size={13} />Copy prompt</button><button className="secondary-button small-button" onClick={() => fileRef.current?.click()} disabled={uploading}>{uploading ? 'Uploading…' : <><Upload size={13} />{unit.active_image ? 'Replace image' : 'Upload image'}</>}</button>{unit.versions.length > 0 && <button className="text-button" onClick={onVersions}>Versions ({unit.versions.length})</button>}<input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(event) => { const file = event.target.files?.[0]; if (file) onUpload(file); event.currentTarget.value = ''; }} /></div>{versionsOpen && <div className="image-version-list">{unit.versions.map((version) => <div key={version.version}><span>Version {version.version}{version.active ? ' · Active' : ''}</span>{version.active ? <Check size={13} /> : <button className="text-button" onClick={() => onSelectVersion(version.version)} disabled={busy}>Use this version</button>}</div>)}</div>}<details className="image-prompt-details"><summary>View image prompt</summary><pre>{unit.prompt}</pre></details></div></article>;
}
