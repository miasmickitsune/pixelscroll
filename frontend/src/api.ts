export type Genre = 'storyteller' | 'explainer' | 'comic';
export type ProjectMode = 'single_narrator' | 'multi_voice';
export type Framing = 'fit' | 'fill';
export type PageOrientation = 'portrait' | 'landscape';

export interface ProjectSettings {
  narrator_voice_id: string;
  narrator_speed?: number;
  burn_subtitles: boolean;
  video_zoom: number;
  framing: Framing;
  subtitle_size: number;
  images_per_group: number;
  page_orient: PageOrientation;
}

export interface Project {
  id: string;
  title: string;
  genre: Genre;
  mode: ProjectMode;
  project_path: string;
  created_at: string;
  updated_at: string;
  has_thumbnail: boolean;
  thumbnail_version?: string | null;
  settings?: ProjectSettings;
  character_count?: number;
  beat_count?: number;
  restored_with_new_id?: boolean;
}

export interface Character {
  id: string;
  name: string;
  description: string;
  key_traits: string;
  voice_id: string | null;
  voice_speed: number;
  reference_image: string | null;
  created_at: string;
  updated_at: string;
}

export interface Beat {
  id: string;
  text: string;
  scene_description: string;
  character_ids: string[];
  primary_character_id: string | null;
  kind: 'beat' | 'intro' | 'outro';
  hold_sec: number;
  extra_scene_descriptions: string[];
  image_unit_id: string | null;
  hold_image: boolean;
  duration_sec: number | null;
  audio_status: string;
  image_status: string;
  sort_order: number;
}

export interface ImagePlanCharacter {
  id: string;
  name: string;
  has_sheet: boolean;
  reference_image: string | null;
  prompt: string;
}

export interface ImageVersion {
  version: number;
  path: string;
  active: boolean;
  created_at?: string;
}

export interface ImageUnit {
  unit_id: string;
  index: number;
  lead_beat_id: string;
  beat_ids: string[];
  kind: 'beat' | 'intro' | 'outro';
  text_lines: string[];
  scene_descriptions: string[];
  character_ids: string[];
  characters: { id: string; name: string }[];
  hold_sec: number | null;
  active_image: string | null;
  active_version: number | null;
  versions: ImageVersion[];
  prompt: string;
}

export interface SavedArtStyle {
  id: string;
  name: string;
  style: string;
  created_at: string;
  updated_at: string;
}

export interface ImagePlan {
  project_id: string;
  genre: Genre;
  style: string;
  style_presets: { id: string; name: string; style: string }[];
  opening_message: string;
  story_overview: string;
  characters: ImagePlanCharacter[];
  units: ImageUnit[];
}


export interface AudioAsset {
  beat_id: string;
  text: string;
  kind: 'beat' | 'intro' | 'outro';
  duration_sec: number | null;
  audio_status: 'pending' | 'done' | 'failed' | string;
  audio_error: string | null;
  audio_available: boolean;
  audio_current: boolean;
  audio_url: string | null;
  sort_order: number;
}

export interface JobEvent {
  event_index: number;
  level: 'info' | 'warning' | 'error' | 'success' | string;
  message: string;
  created_at: string;
}

export interface JobStatus {
  id: string;
  kind: 'audio' | 'video' | 'full_pipeline' | string;
  state: 'pending' | 'running' | 'paused' | 'done' | 'error' | 'interrupted' | string;
  progress: number;
  message: string;
  error: string | null;
  created_at: string;
  updated_at: string;
  logs: JobEvent[];
}

export interface VideoInfo {
  available: boolean;
  path: string | null;
  size_bytes: number;
  updated_at?: number;
  url?: string;
}

export interface RuntimeComponent {
  installed: boolean;
  path: string | null;
  version?: string;
  ffprobe_path?: string | null;
  error?: string | null;
}

export interface RuntimeLog {
  time: string;
  level: string;
  message: string;
}

export interface RuntimeStatus {
  state: 'not_installed' | 'queued' | 'running' | 'installed' | 'failed' | 'interrupted' | string;
  stage: string;
  progress: number;
  message: string;
  error: string | null;
  components: {
    uv: RuntimeComponent;
    python: RuntimeComponent;
    narration: RuntimeComponent;
    ffmpeg: RuntimeComponent;
    webview2: RuntimeComponent;
  };
  installed: boolean;
  desktop_ready: boolean;
  supported_platform: boolean;
  can_install: boolean;
  estimated_download: string;
  logs: RuntimeLog[];
}

export interface Diagnostics {
  app_version: string;
  executable_path: string;
  python_version: string;
  python_supported_for_release: boolean;
  platform: string;
  ffmpeg_available: boolean;
  ffmpeg_path: string | null;
  ffmpeg_subtitles_available: boolean;
  ffmpeg_libx264_available: boolean;
  ffprobe_available: boolean;
  ffprobe_path: string | null;
  numpy_available: boolean;
  soundfile_available: boolean;
  kokoro_available: boolean;
  webview2_platform_check_required: boolean;
  webview2_available: boolean;
  webview2_version: string | null;
  data_root: string;
}

const API_BASE = '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const options: RequestInit = {
    ...init,
    headers: {
      ...(init?.body && !(init.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  };
  let response = await fetch(`${API_BASE}${path}`, options);
  // GETs may fail transiently while the local desktop backend finishes first launch.
  // Retrying POST/PATCH/PUT here could duplicate data, so they are never retried.
  if ((!init?.method || init.method.toUpperCase() === 'GET') && [500, 502, 503].includes(response.status)) {
    await new Promise((resolve) => setTimeout(resolve, 450));
    response = await fetch(`${API_BASE}${path}`, options);
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const payload = await response.json();
      message = payload.detail ?? message;
    } catch {
      // Keep the HTTP status message when the response is not JSON.
    }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string; app: string; version: string }>('/health'),
  diagnostics: () => request<Diagnostics>('/system/diagnostics'),
  runtime: () => request<RuntimeStatus>('/system/runtime'),
  installRuntime: () => request<RuntimeStatus>('/system/runtime/install', { method: 'POST' }),
  listProjects: () => request<Project[]>('/projects'),
  createProject: (payload: { title: string; genre: Genre; mode?: ProjectMode }) =>
    request<Project>('/projects', { method: 'POST', body: JSON.stringify(payload) }),
  getProject: (id: string) => request<Project>(`/projects/${encodeURIComponent(id)}`),
  thumbnailUrl: (id: string, version?: string | null) => `${API_BASE}/projects/${encodeURIComponent(id)}/thumbnail${version ? `?v=${encodeURIComponent(version)}` : ''}`,
  uploadThumbnail: async (id: string, file: File): Promise<Project> => {
    const form = new FormData(); form.append('file', file);
    const response = await fetch(`${API_BASE}/projects/${encodeURIComponent(id)}/thumbnail`, { method: 'POST', body: form });
    if (!response.ok) { let message = `Thumbnail upload failed (${response.status})`; try { message = (await response.json()).detail ?? message; } catch { /* Keep status. */ } throw new Error(message); }
    return response.json() as Promise<Project>;
  },
  removeThumbnail: (id: string) => request<Project>(`/projects/${encodeURIComponent(id)}/thumbnail`, { method: 'DELETE' }),
  updateSettings: (id: string, payload: Partial<ProjectSettings>) =>
    request<Project>(`/projects/${encodeURIComponent(id)}/settings`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteProject: (id: string) =>
    request<{ id: string; status: string }>(`/projects/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  listCharacters: (id: string) => request<Character[]>(`/projects/${encodeURIComponent(id)}/characters`),
  createCharacter: (id: string, payload: Omit<Character, 'id' | 'reference_image' | 'created_at' | 'updated_at'>) =>
    request<Character>(`/projects/${encodeURIComponent(id)}/characters`, { method: 'POST', body: JSON.stringify(payload) }),
  updateCharacter: (id: string, characterId: string, payload: Partial<Character>) =>
    request<Character>(`/projects/${encodeURIComponent(id)}/characters/${encodeURIComponent(characterId)}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteCharacter: (id: string, characterId: string) =>
    request<{ id: string; status: string }>(`/projects/${encodeURIComponent(id)}/characters/${encodeURIComponent(characterId)}`, { method: 'DELETE' }),
  uploadCharacterSheet: async (id: string, characterId: string, file: File): Promise<Character> => {
    const form = new FormData(); form.append('file', file);
    const response = await fetch(`${API_BASE}/projects/${encodeURIComponent(id)}/characters/${encodeURIComponent(characterId)}/reference-image`, { method: 'POST', body: form });
    if (!response.ok) { let message = `Upload failed (${response.status})`; try { message = (await response.json()).detail ?? message; } catch { /* Keep status. */ } throw new Error(message); }
    return response.json() as Promise<Character>;
  },
  characterSheetUrl: (id: string, characterId: string, updatedAt?: string) => `${API_BASE}/projects/${encodeURIComponent(id)}/characters/${encodeURIComponent(characterId)}/reference-image${updatedAt ? `?v=${encodeURIComponent(updatedAt)}` : ''}`,
  importArtStyles: (payload: unknown) => request<{ imported: number; skipped: number; renamed: number }>('/art-styles/import', { method: 'POST', body: JSON.stringify(payload) }),
  listArtStyles: () => request<SavedArtStyle[]>('/art-styles'),
  createArtStyle: (name: string, style: string) => request<SavedArtStyle>('/art-styles', { method: 'POST', body: JSON.stringify({ name, style }) }),
  updateArtStyle: (id: string, name: string, style: string) => request<SavedArtStyle>(`/art-styles/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify({ name, style }) }),
  duplicateArtStyle: (id: string) => request<SavedArtStyle>(`/art-styles/${encodeURIComponent(id)}/duplicate`, { method: 'POST' }),
  deleteArtStyle: (id: string) => request<{ id: string; status: string }>(`/art-styles/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  getImagePlan: (id: string) => request<ImagePlan>(`/projects/${encodeURIComponent(id)}/images/plan`),
  saveImageStyle: (id: string, style: string) => request<ImagePlan>(`/projects/${encodeURIComponent(id)}/images/style`, { method: 'PUT', body: JSON.stringify({ style }) }),
  imageUnitUrl: (id: string, unitId: string, cacheKey?: string | number) => `${API_BASE}/projects/${encodeURIComponent(id)}/image-units/${encodeURIComponent(unitId)}/image${cacheKey ? `?v=${encodeURIComponent(String(cacheKey))}` : ''}`,
  uploadUnitImage: async (id: string, unitId: string, file: File, missingOnly = false): Promise<{ unit_id: string; lead_beat_id: string; version: number; path: string; status: string }> => {
    const form = new FormData(); form.append('file', file);
    const response = await fetch(`${API_BASE}/projects/${encodeURIComponent(id)}/image-units/${encodeURIComponent(unitId)}/image?missing_only=${missingOnly}`, { method: 'POST', body: form });
    if (!response.ok) { let message = `Upload failed (${response.status})`; try { message = (await response.json()).detail ?? message; } catch { /* Keep status. */ } throw new Error(message); }
    return response.json();
  },
  getImageVersions: (id: string, unitId: string) => request<{ unit_id: string; versions: ImageVersion[] }>(`/projects/${encodeURIComponent(id)}/image-units/${encodeURIComponent(unitId)}/versions`),
  selectImageVersion: (id: string, unitId: string, version: number) => request<{ unit_id: string; active_version: number; status: string }>(`/projects/${encodeURIComponent(id)}/image-units/${encodeURIComponent(unitId)}/select-version`, { method: 'POST', body: JSON.stringify({ version }) }),
  bulkUploadImages: async (id: string, startUnitId: string, files: File[]): Promise<{ uploaded: number; assignments: { unit_id: string; lead_beat_id: string; version: number; path: string; status: string }[] }> => {
    const form = new FormData(); files.forEach((file) => form.append('files', file));
    const response = await fetch(`${API_BASE}/projects/${encodeURIComponent(id)}/images/bulk?start_unit_id=${encodeURIComponent(startUnitId)}`, { method: 'POST', body: form });
    if (!response.ok) { let message = `Bulk upload failed (${response.status})`; try { message = (await response.json()).detail ?? message; } catch { /* Keep status. */ } throw new Error(message); }
    return response.json();
  },
  listBeats: (id: string) => request<Beat[]>(`/projects/${encodeURIComponent(id)}/beats`),
  createBeat: (id: string, payload: Partial<Beat>) => request<Beat>(`/projects/${encodeURIComponent(id)}/beats`, { method: 'POST', body: JSON.stringify(payload) }),
  updateBeat: (id: string, beatId: string, payload: Record<string, unknown>) => request<Beat>(`/projects/${encodeURIComponent(id)}/beats/${encodeURIComponent(beatId)}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteBeat: (id: string, beatId: string) => request<{ id: string; status: string }>(`/projects/${encodeURIComponent(id)}/beats/${encodeURIComponent(beatId)}`, { method: 'DELETE' }),
  reorderBeats: (id: string, beatIds: string[]) => request<{ beats: Beat[] }>(`/projects/${encodeURIComponent(id)}/beats/order`, { method: 'PUT', body: JSON.stringify({ beat_ids: beatIds }) }),
  ingestBeatJson: (id: string, rawJson: string) => request<{ created_characters: number; appended_beats: number; characters: Character[]; beats: Beat[] }>(`/projects/${encodeURIComponent(id)}/beats/ingest-json`, { method: 'POST', body: JSON.stringify({ raw_json: rawJson }) }),
  applyGrouping: (id: string, perImage: number, orient: 'portrait' | 'landscape') => request<{ project: Project; beats: Beat[] }>(`/projects/${encodeURIComponent(id)}/grouping`, { method: 'POST', body: JSON.stringify({ per_image: perImage, orient }) }),
  getScriptPrompt: (genre: Genre) => request<{ prompt: string }>(`/prompts/script-to-json?genre=${encodeURIComponent(genre)}`),
  auditionVoice: async (text: string, voice_id: string, speed: number, signal?: AbortSignal): Promise<Blob> => {
    const response = await fetch(`${API_BASE}/narration/audition`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, voice_id, speed }), signal });
    if (!response.ok) {
      let message = `Voice audition failed (${response.status})`;
      try { const detail = (await response.json()).detail; if (typeof detail === 'string') message = detail; } catch { /* keep status */ }
      throw new Error(message);
    }
    return response.blob();
  },
  listAudioAssets: (id: string) => request<AudioAsset[]>(`/projects/${encodeURIComponent(id)}/audio`),
  audioUrl: (id: string, beatId: string) => `${API_BASE}/projects/${encodeURIComponent(id)}/beats/${encodeURIComponent(beatId)}/audio`,
  getVideoInfo: (id: string) => request<VideoInfo>(`/projects/${encodeURIComponent(id)}/video`),
  videoPreviewUrl: (id: string, cacheKey?: string | number) => `${API_BASE}/projects/${encodeURIComponent(id)}/video/preview${cacheKey ? `?v=${encodeURIComponent(String(cacheKey))}` : ''}`,
  videoDownloadUrl: (id: string) => `${API_BASE}/projects/${encodeURIComponent(id)}/video/download`,
  getLatestJob: (id: string) => request<JobStatus | null>(`/projects/${encodeURIComponent(id)}/jobs/latest`),
  getJob: (id: string, jobId: string) => request<JobStatus>(`/projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}`),
  pauseJob: (id: string, jobId: string) => request<JobStatus>(`/projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/pause`, { method: 'POST' }),
  startGeneration: (id: string, kind: 'audio' | 'video' | 'full', force = false, beatIds?: string[]) => request<JobStatus>(`/projects/${encodeURIComponent(id)}/generate/${kind}`, { method: 'POST', body: JSON.stringify({ force, ...(beatIds?.length ? { beat_ids: beatIds } : {}) }) }),
  backupUrl: (id: string) => `${API_BASE}/projects/${encodeURIComponent(id)}/backup`,
  importLegacyProject: async (file: File): Promise<Project> => {
    const form = new FormData();
    form.append('file', file);
    const response = await fetch(`${API_BASE}/projects/import-legacy`, { method: 'POST', body: form });
    if (!response.ok) {
      let message = `Legacy import failed (${response.status})`;
      try { message = (await response.json()).detail ?? message; } catch { /* Keep status message. */ }
      throw new Error(message);
    }
    return response.json() as Promise<Project>;
  },
  restoreBackup: async (file: File): Promise<Project> => {
    const form = new FormData();
    form.append('file', file);
    const response = await fetch(`${API_BASE}/projects/restore`, { method: 'POST', body: form });
    if (!response.ok) {
      let message = `Restore failed (${response.status})`;
      try { message = (await response.json()).detail ?? message; } catch { /* Keep status message. */ }
      throw new Error(message);
    }
    return response.json() as Promise<Project>;
  },
};

export const genreLabels: Record<Genre, string> = {
  storyteller: 'Storyteller',
  explainer: 'Explainer',
  comic: 'Comic dub',
};

export function formatRelativeDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Recently updated';
  const days = Math.max(0, Math.floor((Date.now() - date.getTime()) / 86_400_000));
  if (days === 0) return 'Updated today';
  if (days === 1) return 'Updated yesterday';
  if (days < 7) return `Updated ${days} days ago`;
  return `Updated ${date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}`;
}
