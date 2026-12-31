# Using AudioBridge V4

[← Project overview](../README.md) · [Spectral methods](METHODS.md)

## Conversion studio

Add files, import the supported files directly inside a folder, or drag files onto the window. Import notices identify duplicate, missing, and unsupported files. Decode errors identify the recording that failed; they don't remove other queued files.

Choose the output format separately from processing settings:

| Format | Encoding |
| --- | --- |
| WAV | Uncompressed 16-bit or 24-bit PCM |
| FLAC | Lossless 16-bit or 24-bit |
| MP3 | LAME quality level 2 |
| AIFF | Uncompressed 16-bit or 24-bit PCM |
| Keep original | Re-encode into WAV, FLAC, MP3, M4A, AAC, AIFF/AIF, or Opus, matching the source container |

**Keep source settings** preserves sample rate and channels; PCM depth is selected separately for WAV, FLAC, and AIFF. The settings summary shows the selected depth. For MP3 and other lossy outputs, PCM depth is disabled because those codecs don't use PCM bit depth. **ASR input** sets 16 kHz, mono, and 16-bit PCM where applicable. **Archive** sets 48 kHz and 24-bit while keeping source channels. Resampling does not recover lost information. Lossy exports are re-encoded; a preserved container is not a byte-for-byte copy.

Exports default to `~/Downloads/AudioBridge`. Existing batch outputs receive numbered names. If the destination is unavailable, choose another folder and retry; the queue is retained. FFmpeg codecs depend on your installation. OGG is accepted as input but isn't offered as an export in this build.

## Audio editor

Use the sidebar or the compact page picker, or click **Advanced editor** in the studio. The editor and studio share one selected recording, playback state, and plot.

- **Navigate:** Full recording shows the whole file. Choose a time window to reveal the horizontal scrollbar. Use + / − or Ctrl/Command + mouse wheel for continuous zoom.
- **Inspect close up:** waveform windows of 30 seconds or less are decoded separately after a short debounce. Longer views use the whole-file envelope.
- **Select:** drag in either direction across the plot. The highlight and start/end fields stay in sync. A single click moves the cursor.
- **Enter times:** start/end fields use seconds with six displayed decimals. Export rounds those timestamps to source sample boundaries.
- **Play selection:** prepares a temporary 24-bit PCM clip containing only the selected samples. The full recording stays loaded separately. The main Play button and Space pause/resume the clip; seeking or clearing the selection returns to the full source.
- **Export selection:** writes the highlighted region using the current export settings. Choose a new filename; existing files are rejected.
- **Split at cursor:** writes two files into the selected folder. Existing names receive a numbered split suffix. Both halves are prepared before publication; the original is untouched.

Lossless exports preserve the selected sample boundaries before any requested resampling. Lossy encoders can add padding. Selection playback uses temporary disk space and can take a moment to prepare for large regions. There is no destructive delete, overwrite-source operation, undo stack, or automatic session recovery in V4.

## Spectral views

Choose **Spectrogram**, **Mel spectrogram**, or **MFCC**. Open **Spectral settings**, then **Apply analysis settings**. **Focus view** opens a resizable window with its own time zoom and horizontal scroll; its playback cursor and click-to-seek action stay linked to the main editor. Hover over the image to read time, frequency or coefficient, feature value, and analyzed channel.

For stereo audio, choose **Mix**, **Left**, or **Right** as the spectral input. The waveform remains a separate left/right display. The spectral views default to a mono mix, which can cancel out-of-phase channels; choose a channel to inspect it independently.

**Export view PNG** saves the full-recording image with time and frequency/coefficient axes. **Export features** saves an NPZ archive containing the feature matrix, time-bin centers, frequency/coefficient axis, and JSON analysis settings. Spectrogram and Mel values are stored in dB; MFCC values are stored as coefficients. The PNG remains a rendered image, not a numeric feature matrix.

Stereo waveform previews show left and right channels in separate aligned lanes with per-channel peak and RMS levels. The spectral views use a mono mix. A low left/right correlation raises a polarity and mono-compatibility review cue; it does not alter the recording.

| Control | Effect |
| --- | --- |
| FFT size | 256–8192 samples; changes frequency/time resolution |
| Hop length | 64 samples through FFT size; sets spacing between frames |
| Window | Hann, Hamming, Blackman, or Rectangular |
| Min/max frequency | Restricts the analyzed/displayed band; max 0 follows display Nyquist |
| dB bounds | Controls color mapping in spectrogram and Mel views |
| Linear/log frequency | Controls the standard spectrogram axis; logarithmic view excludes DC |
| Mel bands | 8–128 triangular filters |
| MFCC count | Number of coefficients, including coefficient 0; cannot exceed Mel bands |

Mel has its own frequency spacing. MFCC uses a coefficient axis and a signed coefficient color scale, so linear/log and dB controls are disabled when they don't apply. If Mel bands are narrower than the available FFT bins, increase FFT size, reduce the band count, or widen the frequency range.

Parameter changes are applied together in a background worker. An older result cannot replace a newer request. The visible legend describes the last applied analysis, not un-applied edits in the controls. See [Methods](METHODS.md) before comparing these views with another feature extractor.

## Measurements and dataset tools

**Signal checks** measures duration, rate, channels, peak/RMS in dBFS, crest factor, near-full-scale samples, and quiet-window percentage. Choose the selected recording or full queue; export the same results as CSV. Flags use explicit screening thresholds and are not speech detection or an ASR quality score.

After conversion, the footer lists the verified output codec, sample rate, and channel count for each successful file.

## Create a time-linked IPA tier

Open **IPA alignment** from the sidebar, choose **Open ELAN file and add IPA tier**, then select an `.eaf` file. Select a timed source tier and use **Copy all source text** to copy its annotation text as one space-separated transcription. Paste the complete IPA transcription, distribute it into proposed blocks, and review each block before saving.

**Automatic · phonetic matching** compares the IPA words with approximate Hindi pronunciations of the source words. It preserves token order and allows extra or missing words without spreading the count difference across the recording. Highlighted rows contain uncertain matches or gaps. Dialect pronunciations and repeated phrases can still produce incorrect boundaries, including in unhighlighted rows. Review the split against the recording.

**Exact · one IPA line per source block** accepts a researcher-prepared line for each source annotation. The line count must match the block count. Blank lines represent empty blocks.

To review an already misplaced IPA tier, open the EAF, select the original timed Devanagari tier, then use **Load text from an existing IPA tier**. This also reads IPA tiers linked through symbolic associations. Distribute the combined text and review the boundaries. Save it under a new tier name to retain the original for comparison.

The output is saved as a new EAF. Choose whether the IPA tier appears immediately after the selected source tier (the default) or at the end of the tier list. Its IPA tier is a one-to-one symbolic association child of the selected source tier, so each IPA block inherits the corresponding source annotation's time interval. Existing tiers and timing are retained. The tool does not acoustically align individual IPA words within each Devanagari interval.

## Convert Devanagari to IPA

Open **IPA converter · trial** and choose **Open ELAN file**. AudioBridge previews broad Hindi IPA for each timed block. Use the arrow beside **Source transcription** to inspect the file, switch tiers or edit pasted text. Hover over an amber ellipsis for the source word, block and serial number.

Choose **Review words** to see the word number and source block. Enter a correction in **Update IPA** or leave it blank to use **Generated IPA**. Marked words require a manual entry before export. Fill marked gaps manually. **Done** returns to the preview with your edits. **Copy IPA** includes predicted pronunciations. An ellipsis marks a missing pronunciation. Fill those gaps before exporting. **Export new EAF** adds the new tier after the source by default. Change the name or placement under **Tier settings**. Keep the original recording nearby to verify dialect pronunciations.

The dictionary lives at `~/.audiobridge/pronunciations.json`. **Edit dictionary** opens its JSON, which can be backed up or transferred between computers. The default profiles are `Standard Hindi` and `Custom dialect`. Use **New dialect profile** to keep separate dictionaries for different dialects. Each word maps to a list of IPA strings. Multiple alternatives require review. Optional `_mappings` override consonant or nukta mappings for a profile, for example

```json
{
  "Custom dialect": {"पानी": ["paːniː"]},
  "_mappings": {"Custom dialect": {"nukta": {"क": "q"}}}
}
```

The Hindi profile uses a small reference list and heuristic schwa deletion. Its predictions have not been validated on a representative corpus. Unknown words and unsupported symbols require review. Custom mappings use the same Hindi schwa heuristics, so use dictionary entries for dialect-specific exceptions. Text alone cannot establish a speaker's exact pronunciation. Non-Devanagari text and punctuation are retained as entered. No acoustic alignment or automatic dialect identification is performed.

### Evaluate pronunciation accuracy

Prepare held-out expert transcriptions and predictions using the same phoneme tokenization. Each line of a JSONL file should contain a profile and two arrays of phoneme tokens, for example

```json
{"profile":"Standard Hindi","reference":["p","aː","n","iː"],"prediction":["p","aː","n","iː"]}
```

Run `python tools/evaluate_ipa.py evaluation.jsonl` to obtain phoneme error rate (PER) per profile. Keep multi-character phonemes such as `kʰ` together. Use recordings or speakers excluded from dictionary development when measuring generalization. This script compares supplied tokens and does not infer phoneme boundaries.

The tool cannot reliably identify dialect pronunciations from standard-looking spellings. For dialect work, select the relevant custom profile and verify against the recording. A saved pronunciation applies to every matching spelling in that profile, so review context-dependent variants separately.

## Supplementary Preservation Transcription

Open **SPT export** from the sidebar. Select EAF files or a folder of EAF files, including subfolders. Choose monologue or dialogue and assign the standard Devanagari, IPA, and optional dialect-specific tiers. For dialogue, assign the tiers for P1 and P2 separately or select shared tiers with explicit `P1:` and `P2:` labels on every turn. Explicit speaker numbers in tier names, participant labels, or shared text can suggest the dialogue layout. Check the assignments; tier names must match across the batch.

Use **Edit project details** to review the project credits and optionally replace the bundled logos. Choose DOCX, PDF, or both, select an output folder, and export. Each output uses the EAF filename without its extension. Existing files are never overwritten. The results table reports failures for individual samples.

The standard transcription appears in spaced paragraphs, followed by the complete IPA section. Dialect entries appear in brackets alongside a uniquely matching standard spelling within the overlapping EAF block. Matching ignores nukta differences for placement only and retains both original spellings. Ambiguous matches go at the end of the overlapping block. Entries without an overlapping block go at the end of the transcription. Review these placements against the EAF. Dialogue uses left and right columns for P1 and P2, with turns ordered by EAF times. Timestamps are not printed. Standard text, dialect marks, and IPA use distinct colors. The source EAF remains unchanged. The optional danda setting adds editorial । marks to unpunctuated standard blocks. The optional IPA setting adds | at unmarked IPA block ends. In IPA, | denotes a minor prosodic group and ‖ a major group. Block boundaries may differ from prosodic boundaries, so review these marks before publication. Nirmala UI is used for Devanagari when installed, with bundled Noto Sans Devanagari as the fallback. IPA uses Noto Sans. Turn it off for a verbatim text export. The optional faint university watermark appears behind the text.

## ELAN folder statistics

Open **ELAN statistics**, choose a folder, and scan. Subfolders are included by default. Assign each exact tier ID to Orthographic, IPA, Nonstandard Devanagari, or Ignore, then calculate. Suggested categories come from tier names and should be checked. Assignments apply to the same tier ID across the folder.

Covered time is the union of nonempty annotation intervals within each category and file. Summed time adds each annotation duration, including overlaps. Totals add the per-file measurements. Tier counts are file-tier instances. Reference annotations inherit their nearest timed ancestor's interval, so symbolic subdivisions can share the same time span. The timeline end is the greatest resolved annotation end, not the media duration. Unresolved times and unreadable files are reported. Export CSV for per-file counts and durations in milliseconds.
