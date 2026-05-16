import type { ScriptRequest, VideoType } from './api';

const EXPLAINER: ScriptRequest = {
  type: 'explainer',
  title: 'Why the Roman Empire actually fell',
  voice: 'af_heart',
  background: 'minecraft',
  caption_style: 'tiktok_bold_center',
  beats: [
    {
      text: "The Roman Empire didn't fall in a day.",
      broll_prompt: 'roman colosseum',
    },
    {
      text: 'Inflation, plagues, and corruption ate it from the inside.',
      broll_prompt: null,
    },
    {
      text: 'By the time Odoacer arrived, the lights had already gone out.',
      broll_prompt: 'medieval ruins',
    },
  ],
};

const CLIPPING: ScriptRequest = {
  type: 'clipping',
  title: 'Mr Beast on staying focused',
  voice: 'am_michael',
  background: 'subway',
  caption_style: 'tiktok_bold_center',
  beats: [
    {
      text: 'If you want to win, you have to outwork everyone in the room.',
    },
    {
      text: 'I sleep four hours, edit for twelve, and ship every single day.',
    },
    {
      text: "It's not magic. It's just relentless reps.",
    },
  ],
};

export function exampleFor(type: VideoType): ScriptRequest {
  return type === 'explainer' ? EXPLAINER : CLIPPING;
}

export function prettyJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}
