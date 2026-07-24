# Media Test Fixtures

This directory contains deterministic, license-safe test fixtures for Plan 2
(Generation and Assembly services).

## How fixtures were generated

All fixtures are **programmatically generated** using standard Python libraries.
No copyrighted material, provider-generated content, or credential-bound outputs
are committed here.

Run the generator script to (re)create all fixtures:

```bash
cd Proj_Oryn
pip install Pillow  # for PNG generation
python tests/fixtures/media/generate_fixtures.py
```

## Contents

### `source/`

| File | Description | Generation method |
|---|---|---|
| `test_hero_1280x720.png` | 1280×720 PNG gradient image | `PIL.Image` blue-to-teal gradient |
| `narration.wav` | 3-second 440 Hz sine wave WAV (mono, 44100 Hz, 16-bit) | `wave` + `math.sin` |
| `score.wav` | 3-second 220 Hz sine wave WAV (mono, 44100 Hz, 16-bit) | `wave` + `math.sin` |
| `storyboard_valid.json` | Valid storyboard with grounded claims | Computed SHA-256 spans |
| `storyboard_invalid.json` | Storyboard with corrupted claim hash | Same as valid but SHA-256 set to `aaa...` |

### `expected/`

| File | Description |
|---|---|
| `ffprobe_assertions.json` | Expected ffprobe field values for the assembled MP4 output |

## Fixture rules

- Fixtures must be regeneratable from the generator script.
- No fixtures may contain API keys, tokens, or provider responses.
- No fixtures may be provider-generated or contain copyrighted content.
- The generator script documents exactly how each fixture was created.
