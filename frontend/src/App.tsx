import { useCallback, useEffect, useMemo, useState } from 'react';
import { JobProgress } from './components/JobProgress';
import { JsonEditor } from './components/JsonEditor';
import { TypePicker } from './components/TypePicker';
import { createJob, getSchema, VideoType } from './lib/api';
import { exampleFor, prettyJson } from './lib/examples';

type Stage =
  | { kind: 'edit' }
  | { kind: 'submitting' }
  | { kind: 'tracking'; jobId: string }
  | { kind: 'error'; message: string };

export default function App() {
  const [videoType, setVideoType] = useState<VideoType>('explainer');
  const [json, setJson] = useState<string>(prettyJson(exampleFor('explainer')));
  const [schema, setSchema] = useState<object | null>(null);
  const [stage, setStage] = useState<Stage>({ kind: 'edit' });

  // Fetch the JSON Schema once for in-editor validation.
  useEffect(() => {
    getSchema()
      .then(setSchema)
      .catch((e) => console.warn('schema fetch failed', e));
  }, []);

  // Pre-fill the editor when the user picks a different type, but only if
  // they haven't customized it (i.e. the current text still matches the
  // previous example verbatim).
  const onTypeChange = useCallback(
    (next: VideoType) => {
      const previousExample = prettyJson(exampleFor(videoType));
      setVideoType(next);
      if (json.trim() === previousExample.trim()) {
        setJson(prettyJson(exampleFor(next)));
      }
    },
    [json, videoType],
  );

  const parsed = useMemo(() => {
    try {
      return { ok: true as const, value: JSON.parse(json) };
    } catch (e) {
      return { ok: false as const, error: e instanceof Error ? e.message : String(e) };
    }
  }, [json]);

  const onSubmit = useCallback(async () => {
    if (!parsed.ok) return;
    setStage({ kind: 'submitting' });
    try {
      const { id } = await createJob(parsed.value);
      setStage({ kind: 'tracking', jobId: id });
    } catch (e) {
      setStage({ kind: 'error', message: e instanceof Error ? e.message : String(e) });
    }
  }, [parsed]);

  const onReset = useCallback(() => {
    setJson(prettyJson(exampleFor(videoType)));
    setStage({ kind: 'edit' });
  }, [videoType]);

  return (
    <div className="min-h-full flex flex-col">
      <header className="border-b border-ink-700/60 backdrop-blur bg-ink-900/50 sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="size-9 rounded-xl bg-brand-500/20 border border-brand-500/40 grid place-items-center">
              <span className="text-brand-400 font-black">YS</span>
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-tight">ytshorts-gen</h1>
              <p className="text-xs text-ink-400">
                Kokoro TTS + gameplay loop + Pexels b-roll + ffmpeg, all local
              </p>
            </div>
          </div>
          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="text-xs text-ink-400 hover:text-ink-100"
          >
            API docs &rarr;
          </a>
        </div>
      </header>

      <main className="flex-1 max-w-6xl mx-auto w-full px-6 py-8 grid lg:grid-cols-[1fr_22rem] gap-6">
        <section className="space-y-6">
          <div className="card p-5 space-y-4">
            <div>
              <div className="label mb-2">1. Video type</div>
              <TypePicker
                value={videoType}
                onChange={onTypeChange}
                disabled={stage.kind === 'submitting' || stage.kind === 'tracking'}
              />
            </div>
          </div>

          <div className="card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="label">2. Paste your script JSON</div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  className="btn-secondary text-xs px-3 py-1.5"
                  onClick={() => setJson(prettyJson(exampleFor(videoType)))}
                  disabled={stage.kind === 'submitting' || stage.kind === 'tracking'}
                >
                  Reset to example
                </button>
                <button
                  type="button"
                  className="btn-secondary text-xs px-3 py-1.5"
                  onClick={() => {
                    if (parsed.ok) {
                      setJson(prettyJson(parsed.value));
                    }
                  }}
                  disabled={!parsed.ok}
                >
                  Format
                </button>
              </div>
            </div>

            <p className="text-xs text-ink-400">
              The shape below is enforced by the backend. Generate it with your favorite
              LLM and paste it here. Inline schema validation runs as you type. The
              optional <code className="text-ink-200">broll_prompt</code> on each beat
              is used as a Pexels stock-footage search query (set
              <code className="text-ink-200"> PEXELS_API_KEY</code> in <code className="text-ink-200">backend/.env</code>);
              omit it to use only the gameplay background.
            </p>

            <JsonEditor value={json} onChange={setJson} schema={schema} height={460} />

            {!parsed.ok && (
              <div className="text-xs text-accent-400">
                JSON parse error: {parsed.error}
              </div>
            )}
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              className="btn-primary"
              disabled={
                !parsed.ok ||
                stage.kind === 'submitting' ||
                stage.kind === 'tracking'
              }
              onClick={onSubmit}
            >
              {stage.kind === 'submitting' ? 'Submitting...' : 'Generate Short'}
            </button>
            {(stage.kind === 'tracking' || stage.kind === 'error') && (
              <button type="button" className="btn-secondary" onClick={onReset}>
                Start another
              </button>
            )}
          </div>

          {stage.kind === 'error' && (
            <div className="card p-4 text-sm text-accent-400">
              <div className="label text-accent-400 mb-1">Submit failed</div>
              {stage.message}
            </div>
          )}
        </section>

        <aside className="space-y-6">
          {stage.kind === 'tracking' ? (
            <JobProgress jobId={stage.jobId} />
          ) : (
            <div className="card p-5 space-y-4">
              <div>
                <div className="label mb-1">Output format</div>
                <p className="text-sm text-ink-200">
                  1080 x 1920, H.264 + AAC, with bold central captions burned in.
                </p>
              </div>
              <hr className="border-ink-700" />
              <div className="space-y-2">
                <div className="label">Pipeline</div>
                <ul className="text-xs text-ink-300 space-y-1.5 list-disc list-inside">
                  <li>Kokoro-82M synthesizes the voiceover</li>
                  <li>WhisperX aligns words for caption timing</li>
                  <li>Random gameplay loop becomes the background</li>
                  <li>
                    Pexels b-roll fetched per beat with a{' '}
                    <code className="text-ink-200">broll_prompt</code> (optional)
                  </li>
                  <li>ffmpeg composes + burns captions + muxes audio</li>
                </ul>
              </div>
              <hr className="border-ink-700" />
              <div className="space-y-2">
                <div className="label">Tips for good shorts</div>
                <ul className="text-xs text-ink-300 space-y-1.5 list-disc list-inside">
                  <li>Open with a hook in the first 2 seconds</li>
                  <li>Keep beats under 15 words each</li>
                  <li>Use 1-3 word b-roll queries that match a real noun</li>
                  <li>Vary background clips so videos don't feel repeated</li>
                </ul>
              </div>
            </div>
          )}
        </aside>
      </main>

      <footer className="border-t border-ink-700/60 py-6 text-center text-xs text-ink-400">
        100% local. No external API calls. Bring your own gameplay clips.
      </footer>
    </div>
  );
}
