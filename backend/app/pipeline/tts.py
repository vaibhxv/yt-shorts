"""Kokoro-82M TTS wrapper.

Synthesizes one WAV per beat and concatenates them into a single
``voice.wav``. Beat offsets within the combined timeline are returned so
downstream steps (alignment, captions, b-roll PiP windowing) can map a beat
index to (start_s, end_s).

Kokoro produces 24 kHz mono audio. We do not resample; ffmpeg handles the
final mux.
"""

from __future__ import annotations

import logging
import wave
from dataclasses import dataclass
from pathlib import Path

from app.core.schemas import ScriptRequest

log = logging.getLogger(__name__)

KOKORO_SR = 24_000


@dataclass(frozen=True)
class BeatTiming:
    index: int
    text: str
    start_s: float
    end_s: float

    @property
    def duration(self) -> float:
        return self.end_s - self.start_s


@dataclass(frozen=True)
class TTSResult:
    combined_wav: Path
    sample_rate: int
    total_duration: float
    beats: tuple[BeatTiming, ...]


def synthesize_beats(script: ScriptRequest, work: Path) -> TTSResult:
    """Synthesize the full script via Kokoro and return per-beat timings."""

    # Import locally so the API can boot without ML deps installed.
    try:
        import numpy as np
        import soundfile as sf
        from kokoro import KModel, KPipeline
    except ImportError as e:  # pragma: no cover - depends on optional extras
        raise RuntimeError(
            "Kokoro TTS deps not installed. Install with: pip install -e '.[ml]'"
        ) from e

    voice = script.voice
    # Pipeline lang code is 'a' (American English) for af_* / am_* voices and
    # 'b' (British English) for bf_* / bm_*. We allow-listed these in schemas.
    lang_code = "b" if voice.startswith(("bf_", "bm_")) else "a"

    log.info("loading Kokoro model (voice=%s, lang=%s)", voice, lang_code)
    model = KModel().eval()
    pipeline = KPipeline(lang_code=lang_code, model=model)

    out_dir = work / "tts"
    out_dir.mkdir(parents=True, exist_ok=True)

    beat_paths: list[Path] = []
    beat_durations: list[float] = []

    for i, beat in enumerate(script.beats):
        beat_wav = out_dir / f"beat_{i:03d}.wav"
        # KPipeline yields (graphemes, phonemes, audio_tensor) chunks. We
        # collect all chunks for one beat into a single buffer so we know its
        # exact duration before writing.
        chunks: list[np.ndarray] = []
        for _gs, _ps, audio in pipeline(beat.text, voice=voice, speed=1.0):
            # audio is a torch.Tensor on CPU per Kokoro convention.
            arr = audio.detach().cpu().numpy() if hasattr(audio, "detach") else audio
            arr = np.asarray(arr, dtype="float32").reshape(-1)
            chunks.append(arr)

        if not chunks:
            raise RuntimeError(f"Kokoro returned no audio for beat {i}: {beat.text!r}")

        full = np.concatenate(chunks)
        # Add a short pause (160 ms) after each beat so the captions don't
        # bleed across sentence boundaries.
        pause = np.zeros(int(KOKORO_SR * 0.16), dtype="float32")
        full = np.concatenate([full, pause])

        sf.write(str(beat_wav), full, KOKORO_SR, subtype="PCM_16")
        beat_paths.append(beat_wav)
        beat_durations.append(len(full) / KOKORO_SR)
        log.debug("beat %d -> %.2fs (%s)", i, beat_durations[-1], beat_wav.name)

    combined = work / "voice.wav"
    _concat_wavs(beat_paths, combined)

    # Compute beat offsets along the combined timeline.
    timings: list[BeatTiming] = []
    cursor = 0.0
    for i, (beat, dur) in enumerate(zip(script.beats, beat_durations)):
        timings.append(
            BeatTiming(index=i, text=beat.text, start_s=cursor, end_s=cursor + dur)
        )
        cursor += dur

    return TTSResult(
        combined_wav=combined,
        sample_rate=KOKORO_SR,
        total_duration=cursor,
        beats=tuple(timings),
    )


def _concat_wavs(parts: list[Path], out: Path) -> None:
    """Concatenate same-format WAVs using the stdlib (no ffmpeg dependency)."""

    if not parts:
        raise ValueError("no wavs to concatenate")

    with wave.open(str(parts[0]), "rb") as first:
        params = first.getparams()
    with wave.open(str(out), "wb") as writer:
        writer.setparams(params)
        for p in parts:
            with wave.open(str(p), "rb") as r:
                if r.getparams()[:3] != params[:3]:
                    raise RuntimeError(
                        f"WAV format mismatch for {p}; cannot concatenate"
                    )
                writer.writeframes(r.readframes(r.getnframes()))
