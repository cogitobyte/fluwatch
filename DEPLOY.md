# Deploying EpiTrend on Streamlit Community Cloud

This gives you a public link (`https://<your-name>.streamlit.app`) to the hospital surge-planning app.

**On the public link:**
- Each visitor's hospitals and uploads live only in their own browser session, in memory. Nothing is written
  to disk, no visitor sees another's data, and it's all gone when the tab closes.
- The two demo hospitals load read-only from `data/demo/`.
- The app never downloads country-level data. It uses the CDC files committed in `data/raw/` (to late
  October 2026). To refresh them, see "Refreshing the country-level data" in the README, then commit and push.

**What you need:** a GitHub account, and this project committed in git (it is).

| Thing | Value |
|---|---|
| Python version (local, tested) | **3.10.8**: pick **3.10** on Streamlit Cloud |
| Entry point | `app/dashboard.py` |
| Packages | `requirements.txt` (exact versions; the saved models need these) |
| Secret | `FLUWATCH_CLOUD = "1"` |

---

## 1. Create a GitHub repository and push

1. Go to <https://github.com/new>.
2. **Repository name:** e.g. `fluwatch`. **Private** is fine (Streamlit can deploy private repos).
3. Don't tick "Add a README", ".gitignore" or "license" (the project already has them).
4. Click **Create repository**.
5. In a terminal in the project folder, run (replace `<you>` with your GitHub username):

   ```
   git remote add origin https://github.com/<you>/fluwatch.git
   git branch -M main
   git push -u origin main
   ```

   The first push asks you to sign in to GitHub in the browser.
6. Refresh the GitHub page. You should see `app/`, `src/`, `data/`, `models/`, `requirements.txt` and
   `DEPLOY.md`. You should **not** see `data/hospitals/`: it's local only (`.gitignore`).

## 2. Sign in to Streamlit Community Cloud

1. Go to <https://share.streamlit.io>.
2. Click **Continue with GitHub** and sign in.
3. When asked, **authorize Streamlit** to access your GitHub account. For a private repo, allow access to
   private repositories (or to this one repo).

## 3. Create the app

1. Click **Create app** (top right).
2. Choose **"Deploy a public app from GitHub"** (or "Yup, I have an app").
3. Fill in:
   - **Repository:** `<you>/fluwatch`
   - **Branch:** `main`
   - **Main file path:** `app/dashboard.py`
   - **App URL** (optional): e.g. `fluwatch-demo`, which gives `https://fluwatch-demo.streamlit.app`
4. Click **Advanced settings**.
5. **Python version:** **3.10**.

## 4. Add the secret

Still in **Advanced settings**, in the **Secrets** box, paste exactly:

```toml
FLUWATCH_CLOUD = "1"
```

Click **Save**. (The app also detects Streamlit Cloud by itself. The secret makes it certain.)

## 5. Deploy

1. Click **Deploy**.
2. The first build installs the packages: about 3–5 minutes. The log on the right shows progress. When it
   finishes, the app opens.
3. Check it: on **Home**, click **Get started**, then the sample file **demo_general_hospital.csv**, then
   **Upload this file →**. Step 2 should tick through five steps (213 weeks, all checks passed, normal line
   2.8% · High line 4.8%). Click **See your forecast →**: Forecast should show **Elevated, 89% sure**.
   Click **4 Prepare** in the step bar: it should show **+23 flu visits**.
4. Copy the link from the browser's address bar (`https://….streamlit.app`). That's your public link.

### If it fails

- **Where the logs are:** on the app page, click **Manage app** (bottom right). The log panel shows the
  install and the running app. You can also find the app on <https://share.streamlit.io>, click **⋮**,
  then **Logs**.
- **"ModuleNotFoundError" or install errors:** check the Python version is 3.10 (**⋮ → Settings →
  General**; changing it redeploys). The pinned versions in `requirements.txt` are tested on 3.10.
- **"Something went wrong while drawing this page":** the real error is in the log (lines starting with
  `[EpiTrend] page error`).
- **Model won't load (`InconsistentVersionWarning`, unpickling errors):** scikit-learn/numpy differ
  from the pinned versions. Don't change `requirements.txt` versions without retraining (`python run.py demo`
  and the Phase 1 pipeline).
- **The app is asleep:** free apps sleep after a few days without visits. Open the link and click
  **"Yes, get this app back up"**. It takes about a minute. Open it once before the demo.
- **After changing code:** commit and `git push`. The app redeploys by itself within a minute or two.
  If not, use **⋮ → Reboot app**.
- **Out of memory / "resource limits":** reboot the app (**⋮ → Reboot app**). Each visitor's data is in
  memory, so many visitors at once use more of it.

## Running in cloud mode on your own computer

To see exactly what visitors get (nothing saved to disk):

```
# PowerShell
$env:FLUWATCH_CLOUD = "1"; python run.py app
# Git Bash
FLUWATCH_CLOUD=1 python run.py app
```

Without the variable, the app saves hospitals to `data/hospitals/` as before.
