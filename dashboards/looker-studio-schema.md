# Looker Studio Data Dictionary

**Data source:** Google Sheets connector, spreadsheet `agency-ai-growth-engine: Leads`, tab `Leads`
("Use first row as headers" on). Set the data freshness to 15 minutes (the shortest the Sheets
connector refreshes on its own) or press **Refresh data** for a live demo.

## Fields (one row per lead, written by `logLead_()`)

| Field | Type | Description |
|---|---|---|
| `timestamp` | Date & Time | When the lead was processed. Set the type to *Date Hour* or *Date* in Looker. |
| `lead_id` | Text | Unique ID, `L` + UTC timestamp + 2 digits. |
| `source` | Text | Intake channel: `website-form`, `whatsapp`, `manual-test`, ... |
| `name`, `email`, `company`, `phone` | Text | Contact details as submitted. |
| `message` | Text | Original enquiry. |
| `budget` | Text | Budget as the lead wrote it. |
| `score` | Number | Gemini score 0 to 100, clamped in code. |
| `tier` | Text | `HOT` (70+), `WARM` (40 to 69), `COLD` (<40), `REVIEW` (qualification failed). |
| `summary` | Text | Two-sentence analyst summary. |
| `recommended_services` | Text | Services, separated by `; `. |
| `proposal_url` | URL | Link to the generated Google Doc. |
| `email_status` | Text | `sent`, `failed`, `skipped`. |
| `chat_status` | Text | `sent`, `failed`, `skipped`. |
| `error` | Text | Pipeline errors, separated by ` | `. Empty means a clean run. |
| `gemini_model` | Text | Model that scored the lead. |

## Calculated fields to add in Looker Studio

| Name | Formula |
|---|---|
| `is_hot` | `CASE WHEN tier = "HOT" THEN 1 ELSE 0 END` |
| `proposal_sent` | `CASE WHEN email_status = "sent" THEN 1 ELSE 0 END` |
| `clean_run` | `CASE WHEN error = "" OR error IS NULL THEN 1 ELSE 0 END` |
| `day` | `DATETIME_TRUNC(timestamp, DAY)` |

## Suggested report layout

1. **Scorecards:** Leads (COUNT `lead_id`), Avg score (AVG `score`), Hot leads (SUM `is_hot`), Proposals sent (SUM `proposal_sent`).
2. **Time series:** leads per `day`, broken down by `tier`.
3. **Bar chart:** leads and average score by `source`.
4. **Donut:** share of leads by `tier`.
5. **Table:** latest 20 leads with `name`, `company`, `score`, `tier`, `proposal_url` (sorted by `timestamp` desc).
6. **Health scorecard:** % clean runs (AVG `clean_run`). A drop here means an API key or quota problem.

## Notes
- Lead text starting with `=`, `+`, `-` or `@` is prefixed with `'` before it is written, so a malicious
  form entry cannot become a spreadsheet formula.
- The sheet contains personal data. Share the report and the sheet only with the people who need them.
