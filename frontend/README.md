# RepoTalk landing page

This is the frontend for the GitHub repository Q&A project. Jinja HTML templates are in `templates/`; CSS and JavaScript are in `static/`. FastAPI serves the pages and static files.

## Run locally

From the repository root, start FastAPI:

```powershell
.\venv\Scripts\python.exe -m uvicorn backend.api.main:app --reload --port 8000
```

Open `http://localhost:8000/`. FastAPI's `url_for()` generates page, form-action, and static-asset URLs.

The login and signup forms send JSON to the existing `POST /login` and `POST /register` API endpoints. The API's CORS origins default to `http://localhost:5500` and `http://127.0.0.1:5500` for separately hosted development frontends.

Set the backend `FRONTEND_ORIGINS` environment variable to a comma-separated list of frontend origins when hosting the frontend separately. Use HTTPS for deployed frontend and backend origins.

Successful login sets a one-hour JWT in an HttpOnly cookie. The landing, login, registration, and static asset routes are public; other routes require a valid JWT and redirect unauthenticated browser requests to `/login`. Configure `JWT_SECRET_KEY` with a random value of at least 32 characters in the backend environment (or the ignored `backend/config.env` file). Set `JWT_COOKIE_SECURE=true` when serving over HTTPS.
