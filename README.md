# ToolTrack

ToolTrack is a workshop inventory and lending demo. It includes a Streamlit
interface for publishing, plus the original standard-library web app.

## Run locally

Install dependencies and run the Streamlit app:

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Without Supabase secrets, a local Streamlit run uses `tooltrack_data.json` and
the demo accounts (password: `ToolTrack123!`). This local mode is for
development only; uploaded photos are stored in `tooltrack_images/`.

To use Supabase locally, create `.streamlit/secrets.toml` from
[`.streamlit/secrets.toml.example`](./.streamlit/secrets.toml.example) and fill
in your Supabase project URL, service-role key, and bootstrap administrator
credentials. Keep the service-role key private. Streamlit Community Cloud
requires Supabase secrets configured in the app's **Settings → Secrets**;
without them, the app stops with a setup error instead of using local storage.

The original local web version remains available with `python app.py`.

## Publish on Streamlit Community Cloud

1. Create a Supabase project.
2. In the Supabase SQL Editor, run [`supabase_setup.sql`](./supabase_setup.sql).
   This creates the private application-state table and the public tool-photo
   bucket. Tool photos are public; do not upload private images.
3. Push this repository to GitHub. Include `tooltrack_data.json` if you want its
   current inventory and activity to seed the new Supabase database.
4. Create an app at [share.streamlit.io](https://share.streamlit.io/), select
   this repository and branch, and set **Main file path** to
   `streamlit_app.py`.
5. In the app's **Settings → Secrets**, add the values shown in
   [`.streamlit/secrets.toml.example`](./.streamlit/secrets.toml.example):
   - `supabase.url`: your Supabase project URL.
   - `supabase.service_role_key`: the project's **service_role** key. Keep it
     only in Streamlit secrets; never commit it or expose it in the browser.
   - `bootstrap_admin.email` and `bootstrap_admin.password`: choose the first
     administrator's login. Use a unique password of at least 12 characters.
6. Deploy/reboot the Streamlit app.

On the first launch, ToolTrack copies the bundled local data into Supabase,
replaces the demo accounts with the administrator account configured in
Streamlit secrets, and keeps subsequent changes and uploaded photos in
Supabase. Borrowers create their own accounts from the sign-in screen. The
bootstrap administrator credentials are only used when initializing an empty
database; changing those secrets later does not change an existing account's
password.

The database row is protected by RLS and accessed only by the server-side
service-role key. The app currently stores its state as one JSON document, so
this is intended for a small demo/workshop deployment rather than high-volume
concurrent use. For a larger deployment, move the state to normalized tables
and add transactional updates.

## Data and deployment notes

- Streamlit Community Cloud's local filesystem is not persistent. Supabase is
  used for the inventory, accounts, loans, history, maintenance, and photos.
- User passwords are stored as salted PBKDF2 hashes, not plaintext.
- On Streamlit Community Cloud, the admin account is created from Streamlit
  secrets, not the repository's demo credentials.
- This app provides application-level role checks; do not publish the
  Supabase service-role key or grant direct browser access to the state table.
- The Streamlit version supports keyboard/manual tool ID entry. Camera barcode
  scanning from the original browser app is not included in this conversion.
