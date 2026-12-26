# Telephone release plan

Baseline [70cc009](https://github.com/RafalW3bCraft/wadjet-tech/tree/70cc0091ea80be01b8a404c7a4c526dad7c842d8). Work from the `twilio-conversation-relay` branch. This is a plan. The interactive outbound mode described below still needs implementation.

## 1. Prove the inbound phone demo first

- Follow [the deployment guide](twilio-deployment.md). Verify an active, eligible Twilio account, AI/ML onboarding, voice-capable number and the public HTTPS origin. [Trial restrictions](https://www.twilio.com/docs/usage/trials/try-out-voice) block ConversationRelay. Recheck the number after any account change.
- Check that the actual number points to POST `/twilio/voice`. Expect a signed WebSocket at `/twilio/relay` and a signed POST at `/twilio/complete`. Check the selected NVIDIA model with fictional data. Keep the public dial link disabled until a phone acceptance test succeeds.
- Make the webhook reliably available after idle periods. Test time to first TwiML against [Twilio's 15-second limit](https://www.twilio.com/docs/usage/webhooks/webhooks-connection-overrides). [Render Free](https://render.com/docs/free) can take about a minute to wake. Plan an always-available endpoint and database continuity before inviting callers. Keep the existing demo on one process while session state is in memory.
- With fresh permission, test a fictional appointment by phone. Verify the AI disclosure, permission to process speech, interruption, correction, final spoken result and hangup. Separately test refusal and provider outage offline. No real patient data.
- Release evidence should include the branch revision, date, webhook timing, masked call reference, final outcome and total charge. Do not log speech, phone numbers or keys in public artifacts.

## 2. Add a separate interactive outbound mode

1. Keep **Voice message** in `wadjet_tech/api/accounts.py` for playback and optional keypad acknowledgement. Add **Interactive AI call** to `workspace.js` only when readiness checks pass. Show the specific task, recipient, provider, data handling, duration and maximum cost before explicit confirmation. A chat response can propose a draft only.
2. Extend `mc_calls` in `accounts.sql` with a unique request ID, mode, allowed task, consent timestamp, expiry, separate delivery and task outcomes, and a reserved budget. Store minimal task data with a deletion deadline. Lock the reviewed revision and reserve once. Block calls if the destination, credit, geographic permission, provider eligibility, fee ceiling or consent check fails. Never silently extend a short plan.
3. Give Twilio a signed answer endpoint for this mode. Correlate the pending request with its CallSid, even if a callback beats the create response. Use a separate relay handler that loads the approved task and rejects missing, expired or mismatched jobs. The existing handler always creates a fictional appointment. Keep that isolated.
4. Start with one task, asking for confirmation or a preferred callback time. Disclose automation, obtain consent, clarify one ambiguous answer, allow corrections and end on withdrawal. Cancel interrupted speech and discard stale model output. Require explicit confirmation of the result. Do not execute arbitrary model-suggested actions. Persist a request to stop future contact separately from ending this session.
5. Add signed [call progress callbacks](https://www.twilio.com/docs/voice/api/call-resource) for initiated, ringing, answered and completed. Handle duplicates and out-of-order events, and reconcile via provider lookup. A completed call alone proves neither acknowledgement nor task success. Refund a rejected request once. An uncertain submission stays pending review without a second dial.
6. Show the same final state in user history and admin diagnostics. Use a disposable local database to test roles, quota, duplicate clicks, callback races, restart recovery, no-answer, busy, failed, declined and completed outcomes.

## 3. Verify the other integrations independently

- **CALL-E** — Keep the hosted single-target `/v2/calls` path separate from the historical CLI adapter. Compare its idempotency key, closed result schema and pending-result polling with the [server SDK](https://github.com/CALLE-AI/server-sdk-python). Confirm billing limits, retention and authorization before any live use. Keep direct recipient calls single-provider. For saved personal destinations, only switch with prior consent and a definite balance rejection.
- **AssemblyAI** — Test an explicitly reviewed synthetic recording through `media.py`, including denial, timeout and deletion. ConversationRelay handles its own live speech input and output.
- **Email** — Exercise `alerts.py` with a mock transport and disposable database. Check opt-in, deduplication, sender readiness and failures without delivering mail.

## 4. Verify before release

Use Python 3.13 with no production settings or credentials. Set `WADJET_TEST_DSN` to a disposable local PostgreSQL database to include the workspace tests. Check for skips. Run the recorded harness without CSV input. Exclude the real CALL-E acceptance tests.

```sh
uv run --frozen --extra dev pytest tests/unit tests/integration tests/test_workspace.py
uv run --frozen python -m eval.run_eval
uv run --frozen python -m eval.check_demo_listeners
```

Run the browser checks in `eval/check_workspace.py` and `eval/check_roles.py` only with their isolated local fixtures. Verify the deployed SHA separately from the branch tip. Keep outbound interactive mode disabled until a separately approved, cost-bounded test verifies both sides of a conversation.

For [Track 1](https://twilio.devpost.com/rules), provide a working inbound number, reproducible public licensed source, test instructions, a description of changes and a short public demo video. Keep the judged flow available through the end of judging.

## Reference implementations

- [Twilio Python relay sample](https://github.com/twilio-samples/ai-phone-agent-conversation-relay-python) shows setup, final prompts, streaming and interruption events. Retain Wadjet's provider, consent checks and constrained actions.
- [Twilio outbound blueprint](https://github.com/twilio-samples/consumer-ai-agent-blueprint/blob/main/src/custom-routes/functions/place-outbound-call/index.ts) shows an answer URL and call-progress callbacks. A single-party Wadjet interaction can use ConversationRelay directly without adding the blueprint's conference infrastructure.
