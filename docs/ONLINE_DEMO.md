# Put the demo online

The code is ready. Only the account is missing, and that must be yours.

**Where:** [Streamlit Community Cloud](https://share.streamlit.io). It is free and works straight
from this GitHub repository. Hugging Face needs a paid plan for this kind of app, and Render's
free plan has too little memory.

**How it works.** A free host runs one program and keeps nothing when it stops. So
`online/streamlit_app.py` builds a small copy of everything each time it starts: a private
PostgreSQL, 500 simulated people, a model trained on them, and the API. `packages.txt` tells the
host to install PostgreSQL.

## Steps, after everything is merged into `main`

1. Open https://share.streamlit.io and sign in with GitHub.
2. Choose **Create app**, then **Yup, I have an app**.
3. Repository: `chandni-melwani/transactiq`. Branch: `main`. File: `online/streamlit_app.py`.
4. In **Advanced settings**, choose Python **3.12**. No secrets are needed.
5. Deploy. Installing takes a few minutes. After that, each start takes a minute or more.

## What to know

- It was tested in a container with one processor core and 2.7 GB of memory: it started in about
  50 seconds and used about 1 GB. It has not been tried on Streamlit's own servers, which may be
  slower and have an older PostgreSQL.
- It sleeps after 12 hours without visitors. The next visitor wakes it with a button and waits
  for a fresh start.
- Everyone shares one copy, and decisions disappear when it restarts. Notes are switched off so
  strangers cannot leave text for each other.
- Its model learned from fewer people than the main one, so the main results do not apply to it.
- Visitors reach only the dashboard. The API and database listen inside the host only.
