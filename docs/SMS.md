# Text messages (built, tested, OFF)

Texting is **not enabled and must stay off** until the director approves it and a provider account exists.

## Two switches, both required
1. Environment: `SMS_ENABLED=true` (plus `SMS_PROVIDER=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`).
2. Setting `sms_enabled` = true, and `sms_from_number` filled in.

If either is off, no text is created and queued texts are never sent.

## Rules built in
- **No opt-in, no text.** Staff record each person's opt-in (phone, who, how, the exact wording agreed to) under `/api/sms/consents`. Sources: signed form, website form, verbal (logged), reply START.
- **STOP always works**, even while texting is off: STOP, STOPALL, UNSUBSCRIBE, CANCEL, END, QUIT opt the number out immediately. START re-subscribes only people already recorded. HELP returns the help text. A STOP after a text was queued cancels that text.
- Every family text gets "Reply STOP to opt out." (setting `sms_footer`).
- Quiet hours and template approval apply exactly as for email.
- **Test mode** (on by default): texts go only to `test_mode_sms_recipients`, never to families.
- Only the last four digits of a phone number are shown in the app.

## Provider reply webhook
`POST /api/webhooks/sms-inbound`, header `X-Webhook-Secret` equal to setting `sms_webhook_secret`. Accepts JSON or form fields `From` and `Body` (Twilio style). Returns the reply text to send back.

## Before switching on (director checklist)
Approve a text template; record opt-ins; confirm wording with counsel (carrier and TCPA rules require clear consent and STOP handling); register the sending number with the provider; try it in test mode with staff phones; then turn on both switches.
