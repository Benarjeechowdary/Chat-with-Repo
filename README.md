# RepoTalk - Chat with a GitHub Repository

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![LangChain](https://img.shields.io/badge/LangChain-RAG-1C3C3C)](https://www.langchain.com/)
[![Groq](https://img.shields.io/badge/Groq-LLM-F55036)](https://groq.com/)

RepoTalk is a full-stack Retrieval-Augmented Generation (RAG) application that lets users have a source-backed conversation with any public GitHub repository.

Users create an account, submit a repository URL, and wait while RepoTalk downloads supported source files, splits them into searchable chunks, creates embeddings, and stores a repository-specific vector index. Once ingestion is complete, users can ask questions in plain English and receive answers generated only from the retrieved repository context, with links back to relevant source files.

## Table of Contents

- [Project Demo](#project-demo)
- [Key Features](#key-features)
- [How It Works](#how-it-works)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Repository Structure](#repository-structure)
- [Prerequisites](#prerequisites)
- [Configuration](#configuration)
- [Local Installation](#local-installation)
- [Database Setup](#database-setup)
- [Running the Application](#running-the-application)
- [Using RepoTalk](#using-repotalk)
- [API Overview](#api-overview)
- [Data and RAG Behavior](#data-and-rag-behavior)
- [Testing](#testing)
- [Security](#security)
- [Limitations](#limitations)
- [Future Enhancements](#future-enhancements)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

## Project Demo

### Demo Video

> [!IMPORTANT]
> Upload your recorded screen video to a `demo/` folder in this repository and name it `repotalk-demo.mp4`. The placeholder below will then open the local video.

**[Watch the RepoTalk project demo](demo/repotalk-demo.mp4)**

<!--
If you prefer a thumbnail, add a screenshot as demo/repotalk-demo-thumbnail.png and use:
<p align="center">
  <a href="demo/repotalk-demo.mp4">
    <img src="demo/repotalk-demo-thumbnail.png"
         alt="Watch the RepoTalk project demo"
         width="800">
  </a>
</p>
-->

The demo should show account registration, login, repository ingestion, repository selection, a natural-language question, the generated answer, and source links.

## Key Features

- **Repository ingestion** - Fetches public repository metadata and supported source files through the GitHub API.
- **Code-aware indexing** - Splits repository documents into chunks and stores each repository in a separate Chroma collection.
- **Semantic retrieval** - Uses `sentence-transformers/all-MiniLM-L6-v2` embeddings for vector similarity search.
- **Keyword retrieval** - Adds BM25-based lexical retrieval for exact names, terms, and implementation details.
- **Hybrid search** - Combines semantic and keyword retrieval using an ensemble retriever.
- **Cross-document reranking** - Reranks the strongest retrieved passages before answer generation.
- **Source attribution** - Returns source file paths and GitHub links for generated answers.
- **Conversation history** - Stores user questions and assistant answers in PostgreSQL.
- **Per-user repositories** - Repository and conversation endpoints are restricted to the authenticated user.
- **Repository management** - Lists, re-ingests, and deletes repositories and their vector indexes.
- **Authentication** - Uses Argon2 password hashing and short-lived, HTTP-only JWT cookies.
- **Responsive interface** - Provides landing, login, registration, and repository chat pages.

## How It Works

1. A user registers or logs in.
2. The user submits a public repository URL in the form `https://github.com/owner/repository`.
3. RepoTalk validates the URL and repository metadata.
4. The GitHub API is used to retrieve the repository tree and supported text files.
5. Eligible files are cleaned and split into overlapping document chunks.
6. Chunks are embedded with `all-MiniLM-L6-v2` and stored in a repository-specific Chroma collection.
7. Repository metadata and ingestion status are saved to PostgreSQL.
8. The user asks a question.
9. RepoTalk combines vector and BM25 keyword retrieval, reranks the results, and sends the top context to Groq.
10. The answer and source links are stored and displayed in the chat.

## Technology Stack

| Area | Technology |
|---|---|
| Backend | Python, FastAPI |
| Frontend | HTML, CSS, Vanilla JavaScript |
| Authentication | PyJWT, Argon2 |
| Database | PostgreSQL, SQLAlchemy async, psycopg |
| RAG framework | LangChain |
| Embeddings | Hugging Face `sentence-transformers/all-MiniLM-L6-v2` |
| Vector database | Chroma |
| Hybrid retrieval | Ensemble vector/BM25 retrieval |
| Reranking | Cross-document reranker |
| Answer generation | Groq with `openai/gpt-oss-20B` |
| GitHub integration | GitHub REST API |

## System Architecture

```mermaid
flowchart LR
    User[User Browser] --> UI[Jinja Frontend]
    UI --> API[FastAPI]
    API --> Auth[JWT / Argon2]
    API --> PG[(PostgreSQL)]
    API --> GitHub[GitHub REST API]
    GitHub --> Ingest[Document Ingestion]
    Ingest --> Chunks[Text Chunking]
    Chunks --> Embed[Hugging Face Embeddings]
    Embed --> Chroma[(Chroma Vector Store)]
    UI -->|Question| API
    API --> Hybrid[Vector + BM25 Retrieval]
    Chroma --> Hybrid
    Hybrid --> Rerank[Reranking]
    Rerank --> Groq[Groq LLM]
    Groq --> Answer[Answer + Sources]
    Answer --> PG
    Answer --> UI
```

## Repository Structure

```text
Chat-with-Repo/
├── backend/
│   ├── api/
│   │   ├── main.py                    # FastAPI routes and middleware
│   │   ├── schemas.py                 # Request and response models
│   │   ├── password.py                # Password hashing and verification
│   │   └── services/
│   │       └── repository_chat.py     # Ingestion and question orchestration
│   ├── database/
│   │   ├── database.py                # Async PostgreSQL connection
│   │   ├── init_db.py                 # Database table initialization
│   │   └── models.py                  # SQLAlchemy models
│   └── src/github_rag/
│       ├── embeddings/                # Embedding model configuration
│       ├── generation/                # RAG prompt and Groq answer chain
│       ├── ingestion/                 # GitHub download and document processing
│       ├── retrieval/                 # Hybrid retrieval and reranking
│       ├── utils/                     # Project paths and shared utilities
│       └── vectorstore/               # Chroma vector-store configuration
├── frontend/
│   ├── static/
│   │   ├── app.js                     # Frontend API interactions
│   │   └── styles.css                 # Shared application styles
│   └── templates/
│       ├── index.html
│       ├── login.html
│       ├── signup.html
│       └── chat.html
├── tests/
│   ├── eval_dataset.json
│   ├── eval_results*.json
│   └── evaluate_rag.py
└── README.md
```

Generated runtime data is stored outside source-controlled directories:

- `chroma_db/` - Chroma vector collections
- `data/repositories/` - Downloaded repository files
- `chunks.pkl` - Chunk data used by project tooling

## Prerequisites

Install the following:

- Python 3.12 or a compatible recent Python 3 release
- PostgreSQL
- A Groq API key
- A GitHub personal access token
- Git

A virtual environment is strongly recommended.

## Configuration

The application loads environment variables from `backend/config.env`. This file is intentionally ignored by Git.

Create `backend/config.env` with:

```dotenv
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE_NAME
JWT_SECRET_KEY=replace-with-a-random-secret-of-at-least-32-characters
GITHUB_TOKEN=github_personal_access_token
GROQ_API_KEY=groq_api_key
JWT_COOKIE_SECURE=false
FRONTEND_ORIGINS=http://localhost:8000,http://127.0.0.1:8000
```

### Environment Variables

| Variable | Required | Purpose |
|---|---:|---|
| `DATABASE_URL` | Yes | PostgreSQL connection URL |
| `JWT_SECRET_KEY` | Yes | JWT signing key; must contain at least 32 characters |
| `GITHUB_TOKEN` | Recommended | Authenticates GitHub API requests and reduces unauthenticated rate-limit problems |
| `GROQ_API_KEY` | Yes | Authenticates Groq answer-generation requests |
| `JWT_COOKIE_SECURE` | No | Set to `true` when the application is served over HTTPS |
| `FRONTEND_ORIGINS` | No | Comma-separated CORS origins for separately hosted frontend development |

Never commit real API keys, database passwords, or JWT secrets.

## Local Installation

Clone the repository:

```powershell
git clone https://github.com/Benarjeechowdary/Chat-with-Repo.git
cd Chat-with-Repo
```

Create and activate a virtual environment:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

Install backend dependencies:

```powershell
python -m pip install --upgrade pip
python -m pip install -r backend\requirements.txt
```

Create `backend/config.env` using the configuration example above.

## Database Setup

Create an empty PostgreSQL database, set `DATABASE_URL` in `backend/config.env`, and initialize the tables:

```powershell
python -m backend.database.init_db
```

The initializer creates the SQLAlchemy tables and ensures the repository metadata columns exist.

## Running the Application

Start the FastAPI development server from the repository root:

```powershell
.\venv\Scripts\python.exe -m uvicorn backend.api.main:app --reload --port 8000
```

Open:

- Application: `http://localhost:8000/`
- Login: `http://localhost:8000/login`
- Registration: `http://localhost:8000/register`
- Swagger API documentation: `http://localhost:8000/docs`
- ReDoc API documentation: `http://localhost:8000/redoc`

Stop the server with `Ctrl+C`.

## Using RepoTalk

1. Open `/register` and create an account with a valid email and password.
2. Log in through `/login`.
3. Enter a public repository URL such as `https://github.com/owner/repository`.
4. Wait for ingestion to finish. Large or unsupported repositories may take longer or fail.
5. Select the repository from the workspace list.
6. Ask a question about implementation, architecture, dependencies, configuration, or specific files.
7. Review the generated answer and follow the source-file links when present.
8. Delete a repository from the workspace to remove its PostgreSQL record and Chroma collection.

Example questions:

- "What is the purpose of this project?"
- "How does the application start?"
- "Which database does the project use?"
- "Explain the authentication flow."
- "How does the hybrid retriever combine search results?"
- "Where is repository ingestion implemented?"

## API Overview

| Method | Route | Authentication | Purpose |
|---|---|---|---|
| `GET` | `/` | Public | Landing page |
| `GET` | `/login` | Public | Login page |
| `GET` | `/register` | Public | Registration page |
| `POST` | `/register` | Public | Create an account |
| `POST` | `/login` | Public | Authenticate and set the JWT cookie |
| `POST` | `/logout` | Public | Clear the JWT cookie |
| `GET` | `/chat` | Required | Repository chat page |
| `GET` | `/repositories` | Required | List repositories owned by the current user |
| `POST` | `/repo_ingest` | Required | Ingest a public GitHub repository |
| `GET` | `/repositories/{repository_id}/messages` | Required | Load conversation history |
| `POST` | `/repositories/{repository_id}/questions` | Required | Ask a repository question |
| `DELETE` | `/repositories/{repository_id}` | Required | Delete repository data and vector index |

## Data and RAG Behavior

### PostgreSQL Data Model

- `users` stores account email addresses and Argon2 password hashes.
- `repositories` stores repository metadata, ingestion status, file count, and chunk count.
- `ingestion_jobs` stores ingestion progress and error details.
- `conversations` links one repository to one chat conversation.
- `messages` stores questions, answers, timestamps, and source metadata.

### Repository Scope

Each ingestion is assigned a unique Chroma collection named `github_repo_<repository_id>`. Repository, conversation, message, and deletion operations are scoped to the authenticated user.

### File Filtering

The ingestion pipeline can process supported source, configuration, documentation, and markup files. It ignores:

- Files larger than 200 KB
- Repositories beyond the configured 100-file limit
- `.git`, `node_modules`, `venv`, `__pycache__`, build, coverage, vendor, and IDE directories
- Environment files and named credential/private-key files

Supported extensions include Python, JavaScript, TypeScript, Java, Go, Rust, C/C++, C#, PHP, Ruby, HTML, CSS, Markdown, JSON, YAML, TOML, SQL, and Shell.

### Grounded Answering

RepoTalk uses a strict prompt that instructs the model to answer only from retrieved repository context and identify unavailable information. Answers are reranked and attributed to source documents, but retrieval remains a probabilistic process; always verify important implementation details in the linked files.

## Testing

Run the repository test modules with Python's unittest discovery:

```powershell
python -m unittest discover -s backend -p "test*.py"
```

The project also contains RAG evaluation data and tooling under `tests/`:

```powershell
python tests\evaluate_rag.py
```

Run the smallest relevant test set while changing a focused module, and run the complete discovery command for broad verification.

## Security

- Passwords are hashed with Argon2; plaintext passwords are not stored.
- Login tokens are stored in HTTP-only JWT cookies.
- JWTs expire after one hour.
- The JWT cookie uses `samesite=lax`.
- Set `JWT_COOKIE_SECURE=true` in production over HTTPS.
- Repository and conversation queries are constrained by the authenticated user ID.
- Environment secrets are excluded from Git through `.gitignore`.
- GitHub API and environment files are treated with ingestion filtering safeguards.

## Limitations

- Only public HTTPS GitHub repositories are accepted.
- Private repositories require compatible GitHub token permissions and repository access, but the product flow is primarily designed for public repositories.
- The GitHub repository tree API can return a truncated tree for very large repositories.
- Ingestion is capped at 100 eligible files and 200 KB per file.
- Answers depend on the quality and completeness of retrieved chunks.
- The vector index and downloaded repository data are stored locally or on the server filesystem.
- No automated deployment configuration or container setup is included.
- No license is currently specified for the repository.

## Future Enhancements

- Stream generated answers to the browser in real time
- Add private-repository authentication
- Support incremental repository updates and re-indexing
- Add branch and commit selection
- Add paginated or streamed conversation history
- Add Docker Compose for the app and PostgreSQL
- Add automated CI/CD and deployment documentation
- Improve reranking and citation line links
- Add repository-wide test coverage and RAG quality dashboards

## Troubleshooting

### `DATABASE_URL is missing from environment variables`

Confirm that `backend/config.env` exists and that `DATABASE_URL` is set. PostgreSQL URLs must use the PostgreSQL/psycopg format.

### JWT configuration error

Set `JWT_SECRET_KEY` to a random string with at least 32 characters. Restart the server after changing it.

### `GROQ_API_KEY` or model errors

Confirm that `GROQ_API_KEY` is valid and that the configured Groq account can access `openai/gpt-oss-20B`.

### GitHub rate-limit or access errors

Set a valid `GITHUB_TOKEN`, verify repository spelling, and confirm that the repository is public.

### Repository ingestion fails

Check that the URL is exactly `https://github.com/owner/repository`, that the repository contains supported text files, and that no configured ingestion limit is exceeded.

### Login works locally but cookies fail over deployment

Use HTTPS and set `JWT_COOKIE_SECURE=true`. Also set `FRONTEND_ORIGINS` to the exact deployed frontend origin.

## Contributing

Contributions are welcome.

1. Fork the repository.
2. Create a feature branch:

   ```powershell
   git switch -c feature/your-feature-name
   ```

3. Make a focused, tested change.
4. Run the relevant tests.
5. Open a pull request with a clear description and verification steps.

For bugs, include the repository URL format, relevant logs, operating system, Python version, and steps to reproduce.

## License

No license has been declared for this repository. Add a `LICENSE` file before applying a specific open-source license or making the project available for public reuse.
