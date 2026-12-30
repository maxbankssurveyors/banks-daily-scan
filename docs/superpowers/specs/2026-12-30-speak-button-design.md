# Speak button on report answers

Approved by Maxwell, 30 Dec 2026.

**Why:** typing is the slow part of answering report questions. Speaking is quicker. It is an optional extra: the answer
buttons stay as they are, and nobody has to use it.

**What staff see:** a Speak button by each typed box on a report pack: typed answers (one at a time and the full list),
"A short point, in your words", and Site visit notes. Press Speak, talk, press Stop. The words are added after anything
already in the box. The person checks them, then saves as now.

**Rules**
- Speaking never saves an answer as final, ticks one or moves on. It only puts text in the box, exactly as typing does.
- Audio is never stored by us: not in KV, D1, SharePoint or logs. The transcript is never logged either.
- The browser only ever talks to the board. The Worker asks the speech service.
- Staff sign-in and the same-site check apply, as for every `/api` address.
- Recording stops after a minute of silence, after 10 minutes, or when its box leaves the page, and says why.
- Words that arrive when their box is not on the page are held until the person goes back to it.
- No button where it cannot work: a locked pack, a browser with no microphone support, or the demo (unless a test turns it on).

**Contract between the page and the Worker**
- `GET /api/speech` -> `{"on": true|false}`: whether the Worker has the speech service. Off: the page shows no Speak button.
- `POST /api/speech`, `Content-Type: audio/wav`, body one WAV: 16 kHz, mono, 16-bit PCM, 55 seconds at most
  -> `200 {"text": "..."}` (`""` when nothing was heard), or the board's usual `{"error": "plain message"}`.
- Longer speech is cut by the page into clips, sent as it goes, and put in the box in the order spoken.

**Approaches**
1. Speech through the Worker (picked): we choose the provider, the same in every browser, one small server address.
   First built on Azure; changed to Cloudflare's Workers AI the same day, as Maxwell did not want to pay. It is free up to
   about 3.5 hours a day and needs no new account or key, but it does not promise processing in the UK as Azure did.
2. The browser's own speech recognition: nothing to set up, but the browser decides where the audio goes.
3. Windows key + H only: nothing to build, but people must remember it.

**Not included:** live words while speaking, commands ("tick that"), other boxes on the board, saved recordings.
