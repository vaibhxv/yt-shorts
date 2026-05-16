// Minimal fetch wrapper. The Vite dev server proxies /api -> :8000.

export type VideoType = 'explainer' | 'clipping';

export type BackgroundTheme = 'minecraft' | 'subway' | 'gta';

export type CaptionStyle = 'tiktok_bold_center' | 'tiktok_bold_bottom';

export interface Beat {
  text: string;
  broll_prompt?: string | null;
}

export interface ScriptRequest {
  type: VideoType;
  title: string;
  voice: string;
  background: BackgroundTheme;
  caption_style?: CaptionStyle;
  beats: Beat[];
}

export type JobStatusValue = 'pending' | 'running' | 'done' | 'failed';

export type JobProgressStep =
  | 'queued'
  | 'tts'
  | 'align'
  | 'broll'
  | 'background'
  | 'captions'
  | 'compose'
  | 'done';

export interface JobStatus {
  id: string;
  status: JobStatusValue;
  step: JobProgressStep;
  progress: number;
  message: string;
  error: string | null;
  created_at: string;
  updated_at: string;
  has_video: boolean;
}

async function jsonOrThrow<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = '';
    try {
      const body = await res.json();
      detail = body?.detail ? JSON.stringify(body.detail) : '';
    } catch {
      detail = await res.text();
    }
    throw new Error(`HTTP ${res.status}: ${detail || res.statusText}`);
  }
  return (await res.json()) as T;
}

export async function createJob(script: ScriptRequest): Promise<{ id: string }> {
  const res = await fetch('/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(script),
  });
  return jsonOrThrow<{ id: string }>(res);
}

export async function getJob(id: string): Promise<JobStatus> {
  const res = await fetch(`/api/jobs/${encodeURIComponent(id)}`);
  return jsonOrThrow<JobStatus>(res);
}

export async function getSchema(): Promise<object> {
  const res = await fetch('/api/schema');
  return jsonOrThrow<object>(res);
}

export function videoUrl(id: string): string {
  return `/api/jobs/${encodeURIComponent(id)}/video`;
}

export const STEP_LABELS: Record<JobProgressStep, string> = {
  queued: 'Queued',
  tts: 'Synthesizing voiceover',
  align: 'Aligning words',
  broll: 'Fetching b-roll',
  background: 'Preparing background',
  captions: 'Building captions',
  compose: 'Composing final video',
  done: 'Done',
};
