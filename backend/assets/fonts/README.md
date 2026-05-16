# Caption fonts

The caption renderer references `Inter-Black.ttf` by default. Place an OFL-licensed copy here:

```
backend/assets/fonts/Inter-Black.ttf
```

You can download it from the official Inter release: https://github.com/rsms/inter/releases (look for `Inter-4.x.zip`, copy `Inter-Black.ttf` from the `Inter Desktop` folder).

If the file is missing the pipeline falls back to a system sans-serif (`Arial Black` on Windows/mac, `DejaVu Sans Bold` on Linux). You will get a warning in the job log but the video still renders.
