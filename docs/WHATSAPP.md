# WhatsApp connector

The code is ready and tested with made-up messages. It has never talked to real WhatsApp.

## What you need to do

1. Create a Meta developer account and an app with the WhatsApp product. Meta may charge for messages; check its current prices.
2. Host the API (not Streamlit) on a service with an https address: `uvicorn app.main:app --app-dir backend`, after `pip install -r backend/requirements.txt`.
3. In that host's secret settings, fill in `WHATSAPP_VERIFY_TOKEN` (a password you make up), `WHATSAPP_APP_SECRET`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID` and `GEMINI_API_KEY`. Never put them in a file in this project.
4. In the Meta app, set the callback address to `https://your-host/api/whatsapp`, use the same verify token, and subscribe to `messages`.

## Limits

Text only (no voice notes yet), each message is answered on its own, and answers use the same catalog as the site.
