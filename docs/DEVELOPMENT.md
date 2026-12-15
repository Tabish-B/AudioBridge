# Development

## Local checks

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m unittest discover -s tests -v
```

Qt playback tests are muted and need an available media backend. macOS uses the native AVFoundation backend. Other platforms use Qt's default backend; headless Linux tests use the offscreen platform. macOS is the validated platform for this release.

## Responsibilities

| Module | Responsibility |
| --- | --- |
| `converter/spectral.py` | Validated parameters, streaming STFT, Mel filters, MFCC, raster mapping |
| `converter/preview.py` | Bounded whole-file decode and display summaries |
| `converter/waveform.py` | Close-up waveform decode |
| `converter/regions.py` | Sample bounds, staged export, exclusive publication, two-part split |
| `ui/editor_panel.py` | Editor view and signals |
| `ui/audio_plot.py` | Painting, selection gestures, zoom gestures |
| `ui/spectral_export.py` | Full-recording spectral PNG with axes and analysis metadata |
| `ui/spectral_controls.py`, `ui/region_controls.py` | Input controls and validation boundaries |
| `ui/region_playback.py` | Temporary selection clips and media lifecycle |
| `ui/studio.py` | Application layout, queued work, player coordination, and dataset workflows |

Numeric processing doesn't import Qt. Workers return data through queued Qt signals; UI changes stay on the main thread. Preview requests include immutable settings so stale work cannot replace a newer parameter choice. Detail requests are debounced. The window still coordinates several workflows; separating the existing signal-check page further is reasonable future cleanup, not a claim of a finished plugin architecture.

## Validation

Tests cover numerical STFT agreement across arbitrary chunks, known-tone PSD scaling, Mel and MFCC conventions, invalid settings, content beyond two minutes, exact lossless trims and splits, collision protection, codec round trips, region playback, drag selection, reflow at 420–1400 px, and editor/worker interactions. Linting checks undefined/unused names, import order, and common error-prone Python patterns. They don't establish platform compatibility or replace user testing.

## Screenshots

```bash
python examples/capture_studio.py
```

Screenshots render the actual Qt widgets offscreen with generated audio; they do not contain private recordings or model results. App version is defined in `version.py`.

## Branding assets

`assets/icons/AppIcon.appiconset` contains native-size, antialiased rounded PNGs for the Qt runtime and macOS packaging. Its 1x/2x scale metadata is applied by `ui/resources.py` so Qt can choose the appropriate Retina bitmap. `assets/audiobridge.png` is the same vector-drawn mark at 512 px, used in the sidebar and README; `assets/icons/AudioBridge.ico` provides Windows icon sizes. Regenerate all icon files with `python tools/generate_icons.py`; rendering each size directly avoids soft edges from repeatedly resizing a small raster source. The selected supplied splash art is `assets/splash.png`, center-cropped at display time for a desktop startup panel. It closes when the workspace is ready, with no forced delay. `ui/resources.py` resolves these paths for source and bundled runtimes.

On macOS, the UI requests Helvetica Neue with explicit Indic and emoji fallback families instead of the private `.AppleSystemUIFont` alias. The stylesheet sets text size and color without overriding the selected font family.

## Windows installer

Build the installer on Windows 10 or 11 (64-bit). PyInstaller builds for the operating system it runs on, so this package cannot be produced from macOS.

To build it on GitHub, run the **Windows installer** workflow from the Actions tab. The workflow installs FFmpeg and Inno Setup on a temporary Windows runner, packages the setup executable, installs it silently, checks the bundled FFmpeg tools, and starts the app for a short smoke test. Download the `AudioBridge-Windows-Installer` artifact from a successful run. Artifacts are kept for 30 days.

Install Python 3.12, Inno Setup 6, and a redistributable FFmpeg build. Keep `ffmpeg.exe`, `ffprobe.exe`, and any DLLs shipped with that build together in a folder. In PowerShell, from the repository root, run:

```powershell
$env:AUDIOBRIDGE_FFMPEG_DIR = 'C:\tools\ffmpeg\bin'
.\packaging\windows\build-installer.ps1
```

The script creates a Python build environment, packages AudioBridge and FFmpeg, then uses Inno Setup to produce `dist\installer\AudioBridge-Setup-<version>.exe`. The wizard displays the MIT license for acceptance, installs for the current user, creates a Start menu shortcut (and an optional desktop shortcut), and offers to launch AudioBridge when setup finishes. The installed app has no Python or FFmpeg installation step.

The installer includes third-party license texts, notices from the installed Python packages, and the output of the bundled FFmpeg build's version and license commands in the `Third-party licenses` folder. The GitHub workflow uses gyan.dev's GPLv3 build. For distribution, retain the corresponding source and build information for the exact FFmpeg binary and its included libraries. Review the [FFmpeg licensing guidance](https://ffmpeg.org/legal.html) and [Qt licensing terms](https://doc.qt.io/qt-6/licensing.html) for the components you distribute.
