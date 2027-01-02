# Team test

## Put the site online (Streamlit Community Cloud)

1. Push your commits to GitHub. If the repository is public, everyone can read everything in it.
2. Make a report form (for example Google Forms) with the columns in `tester_sheet.csv`.
3. Go to share.streamlit.io, sign in with GitHub, choose **Create app**, then pick this repository, branch `main`, file `streamlit_app.py`.
4. Open **Advanced settings**, choose Python 3.12, and paste the settings below into **Secrets**, with your own values. Never put the key in a file in this project.

   ```toml
   GEMINI_API_KEY = "your key"
   GEMINI_MODEL = "gemini-3.5-flash-lite"
   REPORT_URL = "https://link-to-your-form"
   PUBLIC_URL = "https://your-app-name.streamlit.app"
   ```
5. Deploy. Then open the app's **Share** settings and check who can view it. Invite only your testers if you want it private.

Everyone's questions count against your one Gemini key. The app limits use, and falls back to catalog-only answers when the limit is reached.

## What to ask testers to do

- Ask 10 questions, mixing Hindi, English and Hinglish.
- Ask at least 2 about schemes we do not cover. The site should say it does not know, or label what it found as not reviewed.
- Ask 1 question by voice, on a phone.
- Open the source links and compare amounts and documents.
- Type no Aadhaar, bank or other personal details.

## What to count

Out of all questions asked: wrong answers, missing answers, and broken links.
