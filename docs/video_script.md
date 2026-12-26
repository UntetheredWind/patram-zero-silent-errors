# The video, 3 minutes at most

The picture is recorded by a script, so that nobody has to click and speak at the same time. You only add your voice.

## 1. The picture

```bash
python scripts/record_demo.py --bill photo.jpg --team "Team name" --repo "github.com/..."
```

It clicks through the real demo at speaking pace and writes to `outputs/video/`:
- `demo.mp4`: 1920 x 1080, no sound
- `voice.md`: what to say and when, with the numbers of this very recording
- `demo.srt`: subtitles

`--bill` adds a live reading through BharatGen's API. The page is sent there, so use a synthetic bill. Without `--bill` that scene is left out. Everything on screen is real; only the wait for the API
is cut, and the picture says so.

## 2. The voice, about 20 minutes

1. Read `voice.md` aloud twice, with a watch. One scene at a time.
2. Record in a quiet room, phone or headset about a hand's width from the mouth. One file per scene is easiest: a slip then costs one scene, not the whole take.
3. Speak a little slower than feels natural, and leave half a second of silence at both ends.

## 3. Put together, about 20 minutes

In Clipchamp, which comes with Windows 11 (or any other editor):
1. New video, import `demo.mp4` and the voice files.
2. Put each voice file at the start time given in `voice.md`. If your voice is longer than the scene, split the picture and slow that part down a little.
3. Import `demo.srt` as subtitles if the editor can, or upload it on YouTube.
4. Export at 1080p. **Check the length: 3:00 at most.**

## What the scenes show

| Scene | Why it is there |
|---|---|
| An ordinary invoice, one of 36 values is wrong and nothing says so | The problem |
| The bill's own sums find and correct it | How it works |
| One misread, then 100 | It is not a prepared trick |
| The bill itself is wrong | It does not "repair" the paper |
| A new bill, read live through the API | It works on a page the demo has never seen |
| Blurred bill: known supplier, saved before, Hindi, Excel | What a shop gets from it |
| `evaluate.py --check` | The results, computed again in front of the viewer |
| One that got past us | We show our errors |

## Before you upload

- Show only example bills and synthetic bills. No pharmacy bill, no account name, no API key.
- Watch it once with sound and once without. Listen for numbers that differ from the picture.
- Open the link in a private window: it must play without signing in.
