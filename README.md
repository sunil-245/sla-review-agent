# SLA Review app

## Run
    pip install -r requirements.txt
    streamlit run app.py

Leaders only open the link. Nobody uploads anything.

## Monthly refresh (report owner)
Save each month's export into the `data` folder, named by month, e.g. `SLA_2026-11.xlsx`.
To use another folder (such as a synced SharePoint or network folder), set SLA_DATA_DIR to its path.
The page picks up new files the next time it is opened or refreshed.
The folder starts with made-up sample data: delete it before adding real files.

## Host it once
On an internal server, run:

    streamlit run app.py --server.address 0.0.0.0 --server.port 8501

Share `http://<server-name>:8501` with leadership. Ask IT to keep it running and put it behind company sign-in.

## Excel layout
Sheet name `Tickets`, one row per ticket. One file per month.

Required: Portfolio, Ticket Number, Application CI, Opened Date, SLA Breached (Yes/No), Elapsed Hours
Recommended: Team, Opened Time, Priority, SLA Target Hours, State, Breach Reason

## Rules used
- "Last 6 months" means the last 6 complete calendar months, by Opened Date.
- The SLA Breached column decides a miss. Elapsed hours are only cross-checked.
- Rows with a blank flag or date are excluded and reported on screen.

## Optional AI
    export LLM_API_KEY=...
    export LLM_BASE_URL=...   # any OpenAI-compatible endpoint
    export LLM_MODEL=...
(Windows PowerShell: `$env:LLM_API_KEY="..."`)

Only summary tables (portfolio and team names, counts) and your question are sent.
Use a provider your organisation has approved. Do not type patient or member details into the question.


## Access
The app itself has no login. Do not expose it outside the company network.
