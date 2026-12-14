# Chat-with-Repo

RepoTalk ingests public GitHub repositories and lets authenticated users ask
questions grounded in the indexed source files.

## Run the backend

Configure `DATABASE_URL`, `JWT_SECRET_KEY` (at least 32 characters),
`GITHUB_TOKEN`, and `GROQ_API_KEY` in the environment or the backend
configuration file. Initialize the PostgreSQL tables, then start the app:

```powershell
python -m backend.database.init_db
uvicorn backend.api.main:app --reload
```

Create an account and log in at `/register` and `/login`. In the workspace,
submit a URL of the form `https://github.com/owner/repository`. The ingestion
request completes after indexing; the app then confirms completion and enables
questions for that repository.

Repository metadata and ingestion progress are stored in `repositories` and
`ingestion_jobs`. A successful ingestion creates or reuses its
`conversations` row. User and assistant turns, including source links, are
stored in `messages`. Each repository has its own vector index, and repository
and conversation endpoints are scoped to the signed-in user.
