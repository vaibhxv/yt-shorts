"""Forced word alignment with WhisperX.

Kokoro doesn't output word timestamps, so we run WhisperX over the
concatenated voice.wav. We then walk the returned words and assign each one
to a beat by comparing the word's midpoint to the per-beat (start, end)
ranges produced by the TTS step. This avoids drift if WhisperX's word
boundaries don't land exactly on our synthetic 160 ms pauses.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from app.core.schemas import ScriptRequest
from app.pipeline.tts import TTSResult

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Word:
    text: str
    start_s: float
    end_s: float
    beat_index: int


def align_words(tts: TTSResult, script: ScriptRequest, work: Path) -> list[Word]:
    """Return per-word timestamps tied to beat indices.

    Args:
        tts: output of synthesize_beats (gives us per-beat time ranges)
        script: original request (needed only for fallback heuristic if
            alignment fails)
        work: per-job tmp dir (we drop a debug JSON of the alignment here)
    """

    try:
        import torch
        import whisperx
    except ImportError as e:  # pragma: no cover
        raise RuntimeError(
            "WhisperX not installed. Install with: pip install -e '.[ml]'"
        ) from e

    device = "cuda" if torch.cuda.is_available() else "cpu"
    # int8 on CPU, float16 on GPU - fits 6 GB cards comfortably for 'small'.
    compute_type = "float16" if device == "cuda" else "int8"

    from app.core.config import settings

    model_size = settings.whisper_model or "small"
    log.info(
        "loading whisperx model=%s device=%s compute=%s",
        model_size,
        device,
        compute_type,
    )
    # 'small' is the default for 6 GB cards; tune via WHISPER_MODEL env var.
    # Transcription quality only needs to be good enough to anchor word
    # timestamps, not perfect.
    asr_model = whisperx.load_model(
        model_size, device=device, compute_type=compute_type, language="en"
    )

    audio = whisperx.load_audio(str(tts.combined_wav))
    asr_result = asr_model.transcribe(audio, batch_size=16, language="en")

    align_model, metadata = whisperx.load_align_model(
        language_code="en", device=device
    )
    aligned = whisperx.align(
        asr_result["segments"],
        align_model,
        metadata,
        audio,
        device,
        return_char_alignments=False,
    )

    words: list[Word] = []
    for seg in aligned.get("segments", []):
        for w in seg.get("words", []):
            text = (w.get("word") or "").strip()
            start = w.get("start")
            end = w.get("end")
            if not text or start is None or end is None:
                continue
            beat_idx = _beat_for_time((start + end) / 2.0, tts)
            words.append(Word(text=text, start_s=float(start), end_s=float(end),
                              beat_index=beat_idx))

    if not words:
        log.warning("WhisperX returned no words; falling back to even-split heuristic")
        words = _fallback_even_split(script, tts)

    # Debug dump.
    try:
        import json

        (work / "alignment.json").write_text(
            json.dumps(
                [
                    {
                        "text": w.text,
                        "start": w.start_s,
                        "end": w.end_s,
                        "beat": w.beat_index,
                    }
                    for w in words
                ],
                indent=2,
            )
        )
    except Exception:  # noqa: BLE001
        pass

    return words


def _beat_for_time(t: float, tts: TTSResult) -> int:
    for b in tts.beats:
        if b.start_s <= t < b.end_s:
            return b.index
    # Past the end (rounding); attribute to the last beat.
    return tts.beats[-1].index


def _fallback_even_split(script: ScriptRequest, tts: TTSResult) -> list[Word]:
    """If WhisperX is unavailable, evenly distribute words across each beat.

    The result is visually fine for short clips even though it isn't true
    forced alignment; this keeps the pipeline functional when running on a
    box without WhisperX.
    """
    out: list[Word] = []
    for beat, timing in zip(script.beats, tts.beats):
        tokens = [t for t in beat.text.split() if t]
        if not tokens:
            continue
        slot = timing.duration / len(tokens)
        for i, tok in enumerate(tokens):
            s = timing.start_s + i * slot
            e = s + slot * 0.95
            out.append(Word(text=tok, start_s=s, end_s=e, beat_index=timing.index))
    return out
