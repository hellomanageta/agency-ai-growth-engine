# agency-ai-growth-engine

An internal lead-automation engine for a marketing agency, built on **Google Apps Script + Gemini**,
with every prompt, template and workflow **version-controlled in GitHub**.

> Instead of paying per-task fees to third-party automation platforms like Zapier, which eat into
> agency margins, this runs on Google Workspace and the Gemini API at near-zero cost.
> A lead comes in, **Gemini** qualifies it, **Google Docs** generates a tailored proposal, **Gmail**
> sends it, **Google Chat** alerts the sales team, and **Looker Studio** updates live.

## Architecture

```mermaid
flowchart LR
    A[Website form / WhatsApp via n8n / any webhook] -->|POST JSON| B[Apps Script Web App]
    B --> C{Gemini qualifier<br/>prompt from GitHub}
    C -->|score + tailored pitch| D[Google Docs template -> proposal + PDF]
    D --> E[Gmail: sends proposal to lead, cc sales]
    C --> F[Google Chat: alert card to sales team]
    C --> G[(Google Sheet: Leads)]
    G --> H[Looker Studio live dashboard]
    I[GitHub Actions cron] --> J[SEO competitor audit -> reports/]
```

```
Lead -> doPost() -> validate + dedupe -> Gemini (score, tier, pitch)
     -> Doc from template -> PDF -> Gmail -> Chat alert -> Sheet row -> Looker Studio
```

## Repo layout

```
agency-ai-growth-engine/
├── .github/workflows/daily-seo-competitor-audit.yml   # free scheduled GitHub Action agent
├── agents/
│   ├── lead-qualifier-agent/
│   │   ├── system-prompt.md        # version-controlled persona + scoring rubric
│   │   ├── apps-script.js          # the whole pipeline (Web App)
│   │   └── appsscript.json         # manifest: scopes + web app settings
│   ├── content-repurposer-agent/
│   │   ├── brand-voice-guidelines.md
│   │   └── agent.py                # Python + Gemini REST API
│   └── seo-audit-agent/            # what the GitHub Action runs
│       ├── audit.py
│       └── competitors.txt
├── templates/
│   ├── n8n-whatsapp-lead-flow.json     # self-hosted n8n workflow (WhatsApp -> lead engine)
│   └── proposal-template-mapping.json  # Docs {{placeholder}} schema
├── dashboards/looker-studio-schema.md  # data dictionary + report layout
├── reports/                        # daily audit output (committed by the Action)
└── README.md
```

## Setup (about 20 minutes)

### 1. Get a Gemini API key
Create one in [Google AI Studio](https://aistudio.google.com/). Keep it out of the repo.

### 2. Create the Apps Script project
1. Go to [script.google.com](https://script.google.com), create a project, and paste in
   `agents/lead-qualifier-agent/apps-script.js`.
2. Project Settings -> tick **Show "appsscript.json" manifest file** and paste in `appsscript.json`
   (change `timeZone` if needed).
   Or use [clasp](https://github.com/google/clasp): `clasp create --type standalone` in that folder, then `clasp push`.
3. **Project Settings -> Script Properties**, add:

| Property | Required | Example / purpose |
|---|---|---|
| `GEMINI_API_KEY` | yes | Your key |
| `WEBHOOK_SECRET` | yes | Long random string; callers must send `?secret=...` |
| `CHAT_WEBHOOK_URL` | for alerts | Chat space -> Apps & integrations -> Webhooks |
| `AGENCY_NAME` | recommended | `Acme Growth Studio` |
| `SENDER_NAME` | recommended | `Priya from Acme` |
| `SALES_EMAIL` | optional | cc'd on every proposal, used as reply-to |
| `PROMPT_URL` | optional | Raw URL of `system-prompt.md` in your repo, so prompt changes ship via PR |
| `GITHUB_TOKEN` | if repo is private | Fine-grained, read-only, contents |
| `GEMINI_MODEL` | optional | Defaults to `gemini-3.8-flash` |
| `MIN_SCORE_FOR_PROPOSAL` / `MIN_SCORE_FOR_ALERT` | optional | Default 40 / 40 |
| `OUTPUT_FOLDER_ID` | optional | Drive folder for generated proposals |

4. In the editor, run **`setup`** (creates the Leads sheet) and **`setupTemplate`** (creates the proposal
   Doc template). Approve the permission prompts. Both write their IDs into Script Properties.
5. Run **`testLead`**. You should get a proposal email, a Chat card, and a new sheet row.
6. **Deploy -> New deployment -> Web app**, execute as *Me*, access *Anyone*. Copy the `/exec` URL.

### 3. Send a lead
```bash
curl -L -X POST "https://script.google.com/macros/s/XXXX/exec?secret=YOUR_SECRET" \
  -H "Content-Type: application/json" \
  -d '{"name":"Sam Rao","email":"sam@brightfit.example","company":"BrightFit",
       "budget":"$4,000/month","source":"website-form",
       "message":"We run 6 gyms and want more trial sign-ups before January."}'
```
Point your website form (or n8n, see below) at the same URL.

### 4. Looker Studio
Connect the Leads sheet and follow `dashboards/looker-studio-schema.md`.

### 5. GitHub Action (SEO audit)
Edit `agents/seo-audit-agent/competitors.txt`, add the optional `GEMINI_API_KEY` repo secret, and run the
workflow once from the Actions tab. Reports land in `reports/`.

### 6. WhatsApp via n8n (optional)
Import `templates/n8n-whatsapp-lead-flow.json` into a self-hosted n8n. Set `APPS_SCRIPT_WEBAPP_URL`,
`WEBHOOK_SECRET`, `WHATSAPP_PHONE_NUMBER_ID`. Meta's webhook setup also needs a GET verification
endpoint (add a second Webhook node that echoes `hub.challenge`). WhatsApp leads have no email, so the
engine logs and alerts sales but skips the auto-email for those.

### 7. Content repurposer
```bash
pip install -r requirements.txt
export GEMINI_API_KEY=...
python agents/content-repurposer-agent/agent.py --source my-blog-post.md --out out/
```

## Design decisions (good interview material)

- **Prompts are code.** `system-prompt.md` lives in Git, is reviewed in PRs, and is fetched at runtime.
- **Never trust the model.** Gemini returns structured JSON; the code clamps the score and re-derives
  the tier. A failed qualification becomes a `REVIEW` alert to a human, never an auto-sent proposal.
- **Prompt-injection aware.** Lead text is wrapped as untrusted data and the prompt says so.
- **Spreadsheet formula injection blocked** on every cell written.
- **Idempotent-ish.** Same email within 24 hours is ignored, so double form submits do not double-send.
- **Failure isolation.** Each stage (Doc, Gmail, Chat, Sheet) catches its own errors and logs them to the
  `error` column, so the Looker Studio health scorecard shows problems.
- **Webhook secret** on the endpoint; secrets only in Script Properties / GitHub Secrets.

## Honest limits (say these before they ask)

- **"Near-zero", not zero.** Gemini has a free tier with rate limits, and paid usage is cheap per lead, but
  check current pricing. Apps Script has daily quotas (Gmail recipients, URL fetches, runtime); consumer
  accounts are much tighter than Workspace. Fine for tens to low hundreds of leads a day, not thousands.
- **Web App URL is "Anyone" access**, protected by the shared secret in the query string. Good for a
  small agency, but rotate the secret if leaked. For stricter needs, put a Cloud Function in front.
- **Auto-emailing AI-written pitches** is a policy decision. Raise `MIN_SCORE_FOR_PROPOSAL`, or switch
  `GmailApp.sendEmail` to `GmailApp.createDraft` for a human-in-the-loop version.
- **Looker Studio refresh** on the Sheets connector is not instant; "live" means minutes.
- Lead data is personal data. Check your obligations (GDPR, India's DPDP Act, etc.) before going live.
