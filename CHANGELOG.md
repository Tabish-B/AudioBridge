# Changelog

## 4.4.1

- Restore Command+O and Command+Shift+O for opening files and folders on macOS.
- Return keyboard focus to the waveform when clicked after editing timestamps.
- Prevent repeated shortcut actions when a key is held down and protect text entry during editing.

## 4.4.0

- Align IPA to ELAN blocks using approximate pronunciation matching or one line per block. Review estimated boundaries against the recording, especially for dialect speech.
- Load existing IPA tiers for realignment and flag uncertain matches.
- Preview IPA alongside a collapsible source, inspect missing pronunciations on hover and edit words without losing the generated IPA.
- Recognize common Devanagari, Orthographic and Dialect Script tier names across ELAN tools.
- Refresh navigation and action icons and improve Retina rendering in the studio.

## 4.3.1

- Increased the SPT university watermark to 16% and softened footer logos to 78% opacity.
- Refined SPT header spacing and started IPA on a new page in DOCX and PDF.
- Bolded project and researcher names in SPT credits.

## 4.3.0

- Added batch SPT export to DOCX and PDF with monologue and dialogue layouts.
- Added project credits, footer logos, a university watermark, and a boxed sample identifier.
- Added optional editorial Devanagari and IPA group marks, with explicit sentence punctuation used for major IPA boundaries.

## 4.2.0

- Added an experimental Devanagari-to-IPA workspace with manual review, dialect dictionaries, and ELAN export.
- Added folder-level ELAN statistics with tier classification, overlap-aware durations, and CSV export.
- Refreshed navigation, shared controls, audio plots, and research workspace layouts.
- Corrected Mel spectrogram hover values to follow the displayed bands.

## 4.1.1 — 2026-12-15

- Corrected the project name in Windows installer metadata and the license notice.
- Included third-party license notices and bundled FFmpeg build information with Windows installations.

## 4.1.0 — 2026-11-26

- Combined selected-file and queue signal checks in one workflow with a shared CSV report.
- Removed the basic interval annotation page; use ELAN for linguistic annotation.
- Added verified output codec, sample rate, and channel details after conversion.
- Added separate stereo waveform lanes, per-channel levels, and a mono-cancellation review cue.

## Unreleased

- Added a dedicated IPA alignment page beneath Signal checks, refreshed primary actions with consistent line icons, and clarified the navigation path.
- Added a reviewable workflow to distribute a full IPA transcription across an EAF's timed blocks and save it as a linked tier without changing the source file.
- Made PCM bit-depth state visible in the output summary and clarified when a selected codec doesn't use PCM depth.
- Added full-recording PNG export for spectrogram, Mel, and MFCC views, with time/value axes and analysis metadata.
- Kept playback and file shortcuts available when dropdowns or time controls have focus; text entry keeps its normal key behavior.
- Replaced the private macOS system-font alias with explicit UI and Indic fallback fonts.
- Regenerated app icons at native sizes to remove the soft color fringe around their edges.
- Marked Retina icon scale factors so macOS can select the correct high-resolution Dock bitmap.

## 4.0.0 — 2026-11-17

- Added a dedicated audio editor with configurable FFT size, hop length, window, frequency and dB ranges, and linear/logarithmic frequency display.
- Added Mel spectrogram and MFCC views with explicit processing conventions and appropriate axes/legends.
- Added continuous zoom, decoded close-up waveform windows, drag selection, and editable selection timestamps.
- Added exact-region playback through temporary PCM clips, selected-region export, and two-file splitting at the cursor.
- Added staged region exports and exclusive destination creation; sources and existing outputs are preserved.
- Used the supplied analysis and edge-case designs for source properties, import notices, destination errors, empty-state controls, and offline help.
- Separated the editor view, plot, controls, playback, and numeric processing into focused modules.
- Added numerical reference tests, editing/interaction tests, expanded-control reflow tests, and reproducible lint/format checks.
- Replaced the long README with a concise overview, fresh screenshots, and separate usage, methods, and development guides.

## 3.0.0 — 2026-11-17

- Added a separate output-format selector for WAV, FLAC, MP3, AIFF, and supported original audio containers.
- Made ASR settings optional; the default keeps source sample rate and channels.
- Replaced the two-minute preview cutoff with streamed whole-recording waveform and spectrogram summaries.
- Added zoomed time windows, horizontal scrolling, absolute time labels, and playback following.
- Added spectrogram frequency labels and an explicit power-density color legend.
- Made the studio reflow at smaller widths, with a compact page picker and vertical scrolling.
- Replaced duplicate sidebar actions with dataset audits and manual segment annotations, including CSV export.
- Added a shared version string, updated screenshots and documentation, and regression coverage for these changes.

## Earlier development

Earlier GUI work was committed directly to the repository without release tags or GitHub release entries.
