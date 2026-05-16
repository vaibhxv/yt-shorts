# Background gameplay clips

Drop your own MP4 clips into the theme folder you want to use. The pipeline picks one randomly per job, seeks to a random offset, loops to match the voiceover length, and center-crops to 1080x1920.

```
backend/assets/backgrounds/
  minecraft/   <- minecraft parkour, walking, mining loops
  subway/      <- subway surfers gameplay loops
  gta/         <- GTA driving / first-person loops
```

## Requirements

- Format: MP4 (H.264) is easiest. MOV/WebM will also work via ffmpeg.
- Length: at least 60 seconds. Shorts are usually under 60s, so this gives the random-offset picker headroom.
- Resolution: any. The pipeline will scale and center-crop. 1080p or higher looks best.
- Audio: ignored. The pipeline strips the background audio and uses Kokoro TTS as the only audio track.

## Copyright

Do not commit copyrighted material to the repo. The `.gitignore` in each subfolder excludes media files. Source your clips from:

- Your own captures (OBS / built-in screen recorder)
- Creative-commons gameplay channels (search "no copyright minecraft parkour")
- Stock-footage sites that license for derivative video

## Quick test

After adding at least one clip per theme you intend to use, you can verify ffmpeg can read it:

```
ffprobe -hide_banner backend/assets/backgrounds/minecraft/yourclip.mp4
```
