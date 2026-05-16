import type { VideoType } from '../lib/api';

interface Props {
  value: VideoType;
  onChange: (v: VideoType) => void;
  disabled?: boolean;
}

const OPTIONS: { id: VideoType; label: string; sub: string }[] = [
  {
    id: 'explainer',
    label: 'Explainer',
    sub: 'A short script that teaches one idea, beat by beat',
  },
  {
    id: 'clipping',
    label: 'Clipping',
    sub: 'A high-energy clip-style monologue with no b-roll',
  },
];

export function TypePicker({ value, onChange, disabled }: Props) {
  return (
    <div className="grid sm:grid-cols-2 gap-3">
      {OPTIONS.map((o) => {
        const active = o.id === value;
        return (
          <button
            type="button"
            key={o.id}
            disabled={disabled}
            onClick={() => onChange(o.id)}
            className={
              'text-left rounded-2xl border p-4 transition ' +
              (active
                ? 'border-brand-500/70 bg-brand-500/10 shadow-glow'
                : 'border-ink-700 bg-ink-800/60 hover:border-ink-500')
            }
          >
            <div className="font-semibold text-ink-100">{o.label}</div>
            <div className="text-xs text-ink-400 mt-1">{o.sub}</div>
          </button>
        );
      })}
    </div>
  );
}
