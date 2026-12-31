<p align="center"><img src="assets/audiobridge.png" width="72" alt="AudioBridge logo"></p>

# AudioBridge

A local desktop workspace for preparing, inspecting, and editing research audio.
Built with Python, Qt, NumPy, SciPy, and FFmpeg.

**[Windows installer and releases](https://github.com/Tabish-B/AudioBridge/releases)** · [User guide](docs/USER_GUIDE.md) · [Methods](docs/METHODS.md) · [Changelog](CHANGELOG.md)

![AudioBridge V4 audio editor](docs/editor.png)

## Explore, select, export

| Workspace | What you can do |
| --- | --- |
| **Audio editor** | Inspect waveforms, spectrograms, Mel spectrograms, and MFCCs. Configure FFT, hop, window, frequency, and dB ranges; focus the spectrogram in a linked window; inspect stereo channels; export PNGs or numeric features with settings. |
| **Region editing** | Zoom, drag a selection, enter timestamps, listen to the selection, export a clip, or split at the cursor. |
| **IPA converter · trial** | Review Hindi predictions and dialect pronunciations in the workspace, with local dictionaries and ELAN export. |
| **ELAN statistics** | Measure orthographic, IPA, and nonstandard Devanagari annotation coverage across a folder of EAF files. |
| **SPT export** | Export monologue or dialogue ELAN transcriptions as DOCX, PDF, or both, with project credits and optional editorial marks. |
| **Conversion studio** | Batch-export WAV, FLAC, MP3, AIFF, or a supported original container. |
| **Signal checks** | Review levels and quiet sections for one recording or scan the full queue; export a CSV report. |

Source recordings stay intact. Processing runs locally; edits write new files.

## Run locally

Install **Python 3.9–3.12** and **FFmpeg/FFprobe**, then:

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python audio_converter.py
```

On macOS, install FFmpeg with `brew install ffmpeg`; on Ubuntu/Debian, use `sudo apt install ffmpeg`.
Windows users can run from source with Python and FFmpeg, or build the guided installer using [the packaging instructions](docs/DEVELOPMENT.md#windows-installer). The installer bundles the Python application and FFmpeg. A successful [Windows installer workflow](https://github.com/Tabish-B/AudioBridge/actions/workflows/windows-installer.yml) provides a downloadable setup artifact.

## Start with a recording

Add a file in **Conversion studio**, then open **Audio editor**. Drag across the plot to select audio, or type start/end seconds. Choose a spectral view, open **Spectral settings**, and apply your parameters.

[Editing and shortcuts →](docs/USER_GUIDE.md) · [Spectral definitions and limits →](docs/METHODS.md) · [Development and checks →](docs/DEVELOPMENT.md)

The screenshots use generated test audio. Whole-file feature views are time summaries; close-up waveform windows are decoded separately. AudioBridge does not run an ML repair or transcription model.

## License

[MIT](LICENSE). Qt/PySide6 and FFmpeg retain their own licenses. The bundled Noto fonts use the [SIL Open Font License](assets/spt/fonts/OFL.txt). macOS is the validated platform; the Windows installer build steps are in [Development](docs/DEVELOPMENT.md#windows-installer).

Built by [Tabish Butt](https://github.com/Tabish-B).
