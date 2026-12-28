# The video, 3 minutes at most

A script records the picture and speaks the words. Each scene lasts as long as its line, so the two stay together.

## 1. One command

```bash
env -u PATRAM_API_KEY uv run --isolated --no-project --python 3.12 --with kokoro --with pip --with "torch==2.8.*" --with playwright --with numpy --with pillow --with opencv-python-headless \
  python -u scripts/record_demo.py --voice --team "The Second Reading" --repo "github.com/UntetheredWind/patram-zero-silent-errors"
```

It walks the eight-step tour on the real demo and writes to `outputs/video/`:
- `demo.mp4`: 1920 x 1080, with the voice. This is the file to upload.
- `demo_silent.mp4`: the same picture without sound
- `voice.md`: what is said and when, with the numbers of this very recording
- `demo.srt`: subtitles

It takes about seven minutes. It needs ffmpeg, and Microsoft Edge or Google Chrome.

The voice is made by Kokoro (an open text-to-speech model) on this computer. The words are not sent anywhere. The first run downloads the model.

At the end it prints a table: one row per scene, with the seconds of speech and of silence. It stops with an error if the film would be longer than 2:58.

Without `--bill`, step 8 only shows the form for your own bill, and nothing is sent anywhere. With `--bill photo.jpg` the bill is read live through BharatGen's API (needs a key, so leave out `env -u PATRAM_API_KEY`).
The page is sent there, so use a synthetic bill. Everything on screen is real; only the wait for the API is cut, and the picture says so.

## 2. The words, scene by scene

Times are from the last recording, which is 2:44 long. They move by a few seconds from run to run, so go by `voice.md`. The words in [brackets] are what the page did in that run: the digit to change and the hundred misreads are drawn
by chance.

| From | On screen | Said |
|---|---|---|
| 0:00 | An ordinary invoice, "Patram alone" ringed | A wrong number can reach your books in four ways. Patram 1.5 read this invoice. One value is wrong, and nothing says so. |
| 0:09 | Step 1, "A misread, caught": the corrected line | First, Patram misreads. Here the sums did not fit, and another of Patram's own readings showed the right amount. So the number is corrected, and the page says so. |
| 0:20 | Step 2, "Fool it yourself": one digit changed, the line ringed | Now we do it by hand. One digit is changed, as if Patram had misread it. [It is caught and corrected.] |
| 0:27 | "Try 100 misreads", the counts ringed | Now a hundred misreads, one at a time. [72] corrected, [28] held for a person, [none] got through. |
| 0:35 | Step 3, "The bill itself is wrong": the misprinted sum | Second, the bill itself is wrong. Patram read it right, but the printed sum does not work out. We correct nothing: that is between you and the seller. All 30 new misprinted bills were held back. |
| 0:49 | Step 4, "A trick on the page": the warning | Third, the paper is not what it seems. A line on this invoice gives orders to AI readers. Patram did not follow it, and the page warns you. |
| 0:59 | Step 5, "Is the seller registered?": the GST portal box | No sum can tell whether this GSTIN belongs to this seller. So you search the GST portal and paste its answer, and the page compares. |
| 1:08 | The portal's "invalid" answer pasted and compared, the warning ringed | Tried on the real portal, it called our made-up number invalid, and the page warns. |
| 1:14 | Step 6, "A slip while fixing": the sum that no longer works out, Save greyed out | Fourth, the person fixing it slips. Somebody typed too much into the total. The sums run again on what was typed, and the bill cannot be saved until someone has looked. |
| 1:26 | Step 7, "What still gets past us": "the same mistake in both readings" ringed | Now, what still gets past us. Patram reads every bill twice, and sometimes it makes the same mistake both times. We plant that here, a hundred times, one value at a time. |
| 1:37 | The counts ringed, and which fields got through | [22] corrected, [61] held for a person, [17] got through. Where no sum touches a value, like a date or a code, the mistake passes. That is why we do not claim zero. |
| 1:49 | Step 8, "Your own bill": the form | Last, your own bill. Add a Patram API key, and a photo or a PDF. Patram reads it live, with no GPU. |
| 1:58 | The table of `evaluate.py --check` | These are the results. Ten tests. For each one we froze our rules before Patram read it, and scored once. |
| 2:05 | The "All" row ringed | In all, 23,832 values. Patram alone got 1,054 wrong, with no warning. Our checks stopped more than four in five of those: 185 still got through. And 90.7% of all values needed no person. |
| 2:22 | The row of the 84 outside invoices ringed | On 84 invoices we did not make ourselves, none got past us. |
| 2:27 | "Same as the published numbers" ringed | One command recomputes every number here. |
| 2:30 | A card: 3 of 111 | One more number. Asked to mark its own doubts, Patram marked only 3 of 111 wrong values. |
| 2:37 | Closing card with team and repository | So let the bill prove it. Patram reads. The bill checks. A person looks only where it matters. |

With `--bill`, the words for step 8 change to what the page found on your bill, and the video gets longer.

## 3. Your own voice instead

1. Record the picture without `--voice`: `python scripts/record_demo.py --pace 2.7 --team "The Second Reading" --repo "github.com/UntetheredWind/patram-zero-silent-errors"`. Without `--pace 2.7` the film is about 3:34, which is too long.
2. Read `voice.md` aloud twice, with a watch. One scene at a time.
3. Record in a quiet room, phone or headset about a hand's width from the mouth. One file per scene is easiest: a slip then costs one scene, not the whole take.
4. In iMovie on a Mac, Clipchamp on Windows 11, or any other editor: import `demo.mp4` and your files, and put each file at the start time given in `voice.md`. If your voice is longer than the scene, slow that part of the picture down a little.
5. Import `demo.srt` as subtitles if the editor can, or upload it on YouTube. Export at 1080p.

## Before you upload

- Watch it once with sound and once without. Listen for numbers that differ from the picture, and for words said wrongly.
- **Check the length: 3:00 at most.**
- The team name on the last picture is "The Second Reading".
- Show only example bills and synthetic bills. No pharmacy bill, no account name, no API key.
- The repository is public before you send the link, and the video link opens in a private window without signing in.
