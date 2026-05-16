import { useEffect, useState } from 'react';
import { getJob, JobStatus, STEP_LABELS, videoUrl } from '../lib/api';

interface Props {
  jobId: string;
  onDone?: (status: JobStatus) => void;
}

const STEP_ORDER = [
  'queued',
  'tts',
  'align',
  'broll',
  'background',
  'captions',
  'compose',
  'done',
] as const;

export function JobProgress({ jobId, onDone }: Props) {
  const [status, setStatus] = useState<JobStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function tick() {
      try {
        const s = await getJob(jobId);
        if (cancelled) return;
        setStatus(s);
        if (s.status === 'done') {
          onDone?.(s);
          return;
        }
        if (s.status === 'failed') {
          return;
        }
      } catch (e) {
        setErr(e instanceof Error ? e.message : String(e));
      }
      if (!cancelled) {
        timer = window.setTimeout(tick, 1000);
      }
    }

    tick();

    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [jobId, onDone]);

  if (err) {
    return (
      <div className="card p-5 text-accent-400">
        <div className="label mb-1">Polling error</div>
        <div className="text-sm">{err}</div>
      </div>
    );
  }

  if (!status) {
    return (
      <div className="card p-5 text-ink-300">
        <div className="label mb-1">Starting</div>
        Waiting for the first status update...
      </div>
    );
  }

  const pct = Math.round((status.progress ?? 0) * 100);
  const currentStepIdx = STEP_ORDER.indexOf(status.step);

  return (
    <div className="card p-5 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <div className="label">Job</div>
          <div className="font-mono text-xs text-ink-300 break-all">{status.id}</div>
        </div>
        <span className={statusChip(status.status)}>
          {status.status === 'done'
            ? 'Done'
            : status.status === 'failed'
            ? 'Failed'
            : status.status === 'running'
            ? 'Running'
            : 'Queued'}
        </span>
      </div>

      <div>
        <div className="flex justify-between items-baseline mb-1">
          <span className="text-sm font-medium text-ink-100">
            {STEP_LABELS[status.step]}
          </span>
          <span className="text-xs text-ink-400">{pct}%</span>
        </div>
        <div className="h-2 bg-ink-700 rounded-full overflow-hidden">
          <div
            className="h-full bg-brand-500 transition-all duration-500"
            style={{ width: `${pct}%` }}
          />
        </div>
        {status.message && (
          <div className="text-xs text-ink-400 mt-2">{status.message}</div>
        )}
      </div>

      <ol className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
        {STEP_ORDER.filter((s) => s !== 'queued').map((step, i) => {
          const idx = i + 1;
          const reached = currentStepIdx >= idx;
          const active = status.step === step && status.status === 'running';
          return (
            <li
              key={step}
              className={
                'rounded-lg px-3 py-2 border ' +
                (active
                  ? 'border-brand-500/60 bg-brand-500/10 text-brand-400'
                  : reached
                  ? 'border-ink-600 bg-ink-700 text-ink-100'
                  : 'border-ink-700 bg-ink-800/40 text-ink-400')
              }
            >
              {STEP_LABELS[step]}
            </li>
          );
        })}
      </ol>

      {status.status === 'failed' && status.error && (
        <div className="rounded-lg bg-accent-500/10 border border-accent-500/40 p-3 text-sm text-accent-400">
          <div className="label text-accent-400 mb-1">Error</div>
          <pre className="whitespace-pre-wrap text-xs">{status.error}</pre>
        </div>
      )}

      {status.status === 'done' && status.has_video && (
        <div className="pt-2">
          <video
            controls
            playsInline
            preload="metadata"
            src={videoUrl(status.id)}
            className="w-full max-w-[360px] aspect-[9/16] mx-auto rounded-xl bg-black"
          />
          <div className="text-center mt-3">
            <a className="btn-secondary" href={videoUrl(status.id)} download>
              Download MP4
            </a>
          </div>
        </div>
      )}
    </div>
  );
}

function statusChip(status: JobStatus['status']): string {
  if (status === 'done') return 'chip bg-green-500/15 border-green-500/40 text-green-400';
  if (status === 'failed') return 'chip bg-accent-500/15 border-accent-500/40 text-accent-400';
  if (status === 'running') return 'chip-active';
  return 'chip-default';
}
