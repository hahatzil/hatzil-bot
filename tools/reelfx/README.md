# reelfx: animated reels made in advance

Each format is an HTML page (`formats/*.html`) whose look is a pure function of time `t`.
`render.js` steps through the frames with Playwright, `sfx.py` adds synthesized sound effects,
and the bot lays the song under them when it sends the reel (draft field `"reel_file"`).

```
node tools/reelfx/render.js tools/reelfx/formats/chat.html /tmp/chat.mp4
python3 tools/reelfx/sfx.py /tmp/chat.mp4 media/formats/<id>-reel.mp4
```
Then a draft with `"reel_file": "media/formats/<id>-reel.mp4"` and optional `"music"` goes out as a reel
with the usual reel buttons (song swap, silent, manual upload).

Formats so far: `chat` (WhatsApp group reacting), `voice` (voice-note player with running captions),
`news` (TV breaking news with ticker), `pov` (big captions with cuts over a photo).
Rules: a hook on screen in the first second, motion all the time, the joke lands before the end card.
