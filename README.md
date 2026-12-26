# SiteVoice — a phone agent that takes construction quantity notes hands-free

Call in, dictate measurements and site notes, get a checked quantity-takeoff
draft back.

Estimators on site have dirty hands and no keyboard. SiteVoice answers a real
phone call through Twilio ConversationRelay, asks structured questions from a
checklist (what element, dimensions, count, source), reads back every number
digit by digit for confirmation, and produces a takeoff draft where every
figure carries its source. Numbers the caller guessed are flagged as guessed,
never silently treated as measured. An unconfirmed number cannot enter the
draft.

Built for the Twilio Voice AI Hackathon (deadline 25 Jan 2027). The checklist
comes from a 24-skill operating system for a personal AI agent used daily for
residential construction estimating in Vietnam:
https://github.com/huuhau2797-ai/lean-context-kept-rules

## How it works

```
Caller <-> Twilio number <-> ConversationRelay (speech to text / text to speech)
                              <-> WebSocket JSON <-> this server (checklist engine)
```

- `POST /voice` returns TwiML that connects the call to `wss://HOST/relay`.
- ConversationRelay sends `setup`, `prompt`, `interrupt`, `dtmf` messages.
- The server answers with `text` tokens; Twilio speaks them.
- The interview engine (`sitevoice.py`) is deterministic and dependency-free:
  number parsing (digits or spoken digits), digit-by-digit readback,
  yes/no confirmation, source capture, guessed flag, quantity calculation,
  Markdown draft output.

## Run locally

```bash
pip install -r requirements.txt
PUBLIC_HOST=your-public-host.example python server.py
python -m pytest tests/ -q
```

Expose port 8080 over HTTPS/WSS (for example with a tunnel), then in the
Twilio Console point a voice number's webhook to `https://HOST/voice`.
ConversationRelay access is enabled per Twilio account in
Console > Voice > ConversationRelay.

## Try the interview without a phone

```python
from sitevoice import Session
s = Session()
print(s.greeting())
for line in ["ground floor wall", "four point two", "yes", "none",
             "two point seven", "yes", "one", "yes",
             "tape measure on site", "done"]:
    print(s.handle(line))
print(s.draft_markdown())
```

## Status

- Interview engine, server, tests: done.
- Live phone number: pending the account owner's Twilio trial number and
  ConversationRelay onboarding. No card is added by this project.

## License

MIT
