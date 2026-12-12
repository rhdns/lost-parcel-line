# Lost Parcel Line

Lost Parcel Line is a short, voice-first mystery. A caller reaches Ada, a fictional AI station keeper, and checks records and interviews station staff to work out who should collect an unlabelled parcel. Callers can ask in their own words, interrupt a spoken response, repeat the last reply, or request a recap of clues already heard.

Twilio Conversation Relay handles telephony, speech recognition and speech playback. Short commands such as “ledger,” “say that again,” and “interview Ivo” are handled locally. A language model maps other final caller transcripts to game actions. The game controls its clues and resolution. If the model is unavailable, Ada still recognizes simple commands. The server keeps puzzle state in memory for each connection and does not record calls or log transcripts. Transcripts that need model classification are sent to the configured model provider.

## Run locally

Use Python 3.11 or newer. Install dependencies with `python -m pip install -r requirements.txt`, then run `python -m uvicorn app:app --host 127.0.0.1 --port 8000`. The health endpoint is at `/health`. Run `python -m unittest -v` for the game and protocol tests.

## Connect a phone number

1. Deploy the service behind an HTTPS endpoint with WebSocket support. Start it with `python -m uvicorn app:app --host 0.0.0.0 --port 8000 --ws-max-size 65536`, adjusting the port for the host.
2. Set `PUBLIC_ORIGIN` to the HTTPS origin without a path. Store the Twilio account auth token as `TWILIO_AUTH_TOKEN` and the OpenAI API key as `OPENAI_API_KEY` in the hosting provider's secret settings. Set `OPENAI_MODEL` if your account uses a different chat model with JSON output support.
3. Enable Conversation Relay in Twilio, then configure an inbound Twilio Voice number with an HTTP POST webhook at `/voice` on that origin. This returns TwiML pointing to the signed WebSocket endpoint at `/relay`.
4. Dial the number. Ask “What did the sender write down?” and “Can you put the sign painter on the line?” During a reply, say “repeat that” to hear it again. Ask for a recap, then name the recipient.

[Twilio Conversation Relay onboarding](https://www.twilio.com/docs/voice/conversationrelay/onboarding)
