# Recording the demo GIF

[`demo.gif`](demo.gif) shows the one thing that matters most: an answer, and the real lines behind it. It was
recorded on the live site on 2026-12-27 by a script that controlled the browser. The mouse pointer is drawn
in, and the wait for the answer was shortened from 3 seconds to 1.

This is how to record a new one by hand, for example after the design has changed. It takes about 25 seconds.

## Before you record

1. Open https://gitfamiliar.pages.dev/zaidbinshams/delete-your-github a minute early, so that the server is
   awake.
2. If the page has no guide yet, press **Write the guide** once. It is then saved.
3. Ask the question below once, to see that the answer is good today. Reload the page afterwards.
4. Make the browser window about 1280 × 800, with the zoom at 100% and no bookmarks bar. The code then opens
   beside the chat.

## What to do

| Seconds | Do this | It shows |
| --- | --- | --- |
| 0–3 | Start on the home page. Click `zaidbinshams/delete-your-github`. | No login, no setup |
| 3–8 | Scroll slowly past the guide to **What to read first**, then back up. | The guide |
| 8–12 | Ask: `What happens when too much of a roast fails validation?` | A question only the code can answer |
| 12–16 | Wait for the answer. Cut most of the waiting out later. | Claims with citations |
| 16–22 | Click the citation of `roaster.py`. Rest on the highlighted lines. | The proof |
| 22–25 | Click **View on GitHub**, or stop on the highlighted lines. | The lines are real |

Move the mouse slowly and pause for a second after each click.

## Record it

On Ubuntu, press `Print`, choose the camera instead of the picture, and select the browser window's area.
The video is saved in the `Screencasts` folder inside `Videos`.

`ffmpeg` turns it into a small GIF, 900 pixels wide and with 12 pictures a second. Install it once:

```bash
sudo apt install ffmpeg
```

Then run this from the repo's folder, with the name of your video:

```bash
ffmpeg -i ~/Videos/Screencasts/YOUR-VIDEO -vf "fps=12,scale=900:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" docs/demo.gif
```

To cut out the waiting, record two videos or trim it first in a video editor. Keep the GIF under 10 MB, so
that the README loads quickly. If it is larger, use `fps=8` or `scale=720`.

## Put it in the README

Save it as `docs/demo.gif`, in place of the old one. The [README](../README.md) shows it at the top.
