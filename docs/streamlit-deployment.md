# Hosted web demonstration

Deploy **`streamlit_app.py`** for a public demonstration. The existing `app.py`
is the more extensive local, single-user interface; it shares a working
directory and should not be exposed as an anonymous multi-user service.

## What visitors can do

- Open the app in a browser without installing Python.
- Generate a rural distribution, urban MV/LV, or transmission example without an API key.
- Enter a natural-language request using a provider key, or a separately enabled demonstration account.
- View the model, inspect fresh electrical checks, and download OpenDSS/MATPOWER files.

Each browser session receives a separate temporary workspace and memory. Model
configuration uses request-local context, not process-wide environment changes.
The hosted workflow accepts one ordinary model per request, with an explicit
size of at most 300 buses. It does not silently shrink larger requests. It
uses the package's requirement compiler, engineering generators, validation
and permitted repair tools. Broad response searches, batch campaigns, file
ingestion and the unrestricted conversational tool menu stay in the local app.

## Deploy on Streamlit Community Cloud

1. Push the prepared source to the GitHub repository, including `streamlit_app.py`,
   `requirements.txt`, `packages.txt`, `.streamlit/config.toml`, and `src/`.
2. Sign in at [Streamlit Community Cloud](https://share.streamlit.io/) and choose **Create app**.
3. Select the following values:

   | Setting | Value |
   |---|---|
   | Repository | `ZachariahZhou/GridGen-Agents` |
   | Branch | `main` |
   | Main file path | `streamlit_app.py` |
   | Python version | `3.12` |

4. Leave secrets empty for quick examples and visitor-provided keys. Optionally
   configure the `[demo]` settings below in **Advanced settings**.
5. Click **Deploy**. Use the URL returned by Streamlit and confirm the app's
   sharing setting is public before distributing it to readers.

You may request a memorable subdomain such as `gridgen-agents` if available.
This repository does not claim that a particular `streamlit.app` address has
been allocated or deployed. Add a README app badge only after the URL exists.

Official instructions: [deployment](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy),
[dependencies](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies),
[secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management),
and [sharing](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app).

## Model API configuration

By default the app uses the DashScope compatible endpoint shown in the UI.
Visitors supply a model identifier enabled in their account and a key for that
endpoint. No developer `.env` key is inherited by a visitor request.

To change the provider, set its endpoint and default model in Streamlit Secrets:

```toml
[demo]
model = "YOUR_ENABLED_MODEL"
base_url = "https://YOUR_PROVIDER/compatible/v1"
shared_key_enabled = false
api_key = ""
access_code = ""
```

For invited readers who should not supply their own key, explicitly enable a
shared demonstration key and set a nonempty access code. Both are required:

```toml
[demo]
model = "YOUR_ENABLED_MODEL"
base_url = "https://YOUR_PROVIDER/compatible/v1"
shared_key_enabled = true
api_key = "SET_IN_STREAMLIT_SECRETS_ONLY"
access_code = "SET_A_PRIVATE_DEMONSTRATION_CODE"
```

Share that code with intended visitors through your own channel. Model requests
are billed by the configured provider. The app serializes active jobs and
limits runs per session, but a browser-session counter is not an account-wide
billing limit; configure a provider spending limit when sharing a funded key.
Do not commit `.env`, real `secrets.toml`, keys, or access codes. The checked-in
`secrets.toml.example` is an empty template.

## Local deployment check

```bash
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

The page starts without secrets. Quick examples run real solvers and then
reload the exported models. API access is needed only when a visitor explicitly
submits a natural-language request. No provider calls are needed for the local
software tests in `tests/test_web_demo.py`.

## Persistence and scope

Download models before leaving. Browser reconnection, app sleep or a deployment
restart can end the session or remove temporary storage. This demo provides
browser-session isolation rather than an authenticated persistent user account.
Temporary files remain on the host until its temporary storage is reclaimed;
the service is intended for small synthetic examples, not private uploaded data
or a durable model archive. Use a dedicated deployment for sustained workloads.

Source deployment and solver checks are separate from manuscript experiments.
No feeder dataset or baseline implementation is uploaded as part of this app.
