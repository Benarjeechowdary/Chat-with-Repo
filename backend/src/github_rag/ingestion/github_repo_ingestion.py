
import asyncio
import os
import json
import base64
import sys
import httpx

from pathlib import Path
from urllib.parse import quote, urlparse
from dotenv import load_dotenv

if __package__ in (None, ""):
    project_root = str(Path(__file__).resolve().parents[4])
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

from backend.src.github_rag.utils.project_paths import (
    CONFIG_ENV_PATH,
    REPOSITORIES_DIR,
)


# =====================================================
# 1. CONFIGURATION
# =====================================================

load_dotenv(CONFIG_ENV_PATH)

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

BASE_URL = "https://api.github.com"

HEADERS = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28"
}

OUTPUT_DIR = REPOSITORIES_DIR

MAX_FILE_SIZE = 200 * 1024  # 200 KB
MAX_FILES = 100

ALLOWED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx",
    ".java", ".go", ".rs", ".cpp", ".c",
    ".h", ".cs", ".php", ".rb",
    ".html", ".css", ".scss",
    ".md", ".mdx", ".json", ".yaml", ".yml",
    ".toml", ".ini", ".sql", ".sh"
}

IGNORED_DIRS = {
    ".git", "node_modules", "venv", ".venv",
    "__pycache__", "dist", "build",
    ".next", "coverage", "vendor",
    ".idea", ".vscode"
}

IGNORED_FILES = {
    ".env", ".env.local", ".env.production",
    "id_rsa", "id_ed25519",
    "credentials.json", "secrets.json"
}


# =====================================================
# 2. PARSE GITHUB REPOSITORY URL
# =====================================================

def parse_repo_url(repo_url):

    parsed = urlparse(repo_url)

    if (
        parsed.scheme != "https"
        or parsed.hostname != "github.com"
        or parsed.port is not None
    ):
        raise ValueError("Enter a valid HTTPS GitHub URL")

    parts = parsed.path.strip("/").split("/")

    if len(parts) != 2:
        raise ValueError(
            "Expected URL: https://github.com/owner/repository"
        )

    owner, repo = parts

    repo = repo.removesuffix(".git")

    if not owner or not repo:
        raise ValueError("Invalid repository URL")

    return owner, repo


# =====================================================
# 3. GITHUB API REQUEST
# =====================================================

async def github_get(url: str, client: httpx.AsyncClient):
    response = await client.get(url)

    if response.status_code == 403:
        remaining = response.headers.get(
            "X-RateLimit-Remaining"
        )

        if remaining == "0":
            raise RuntimeError(
                "GitHub API rate limit exceeded"
            )

        raise RuntimeError(
            "GitHub access forbidden. Check token permissions."
        )

    if response.status_code == 404:
        raise RuntimeError(
            "Repository or requested resource not found."
        )

    response.raise_for_status()

    return response.json()


# =====================================================
# 4. FETCH REPOSITORY METADATA
# =====================================================

async def get_repository_metadata(owner, repo, client: httpx.AsyncClient):

    url = f"{BASE_URL}/repos/{owner}/{repo}"

    data = await github_get(url, client)
    commit = await github_get(
        f"{BASE_URL}/repos/{owner}/{repo}/commits/"
        f"{quote(data['default_branch'], safe='')}",
        client,
    )

    return {
        "owner": data["owner"]["login"],
        "name": data["name"],
        "description": data.get("description"),
        "default_branch": data["default_branch"],
        "language": data.get("language"),
        "stars": data["stargazers_count"],
        "size_kb": data["size"],
        "html_url": data["html_url"],
        "updated_at": data["updated_at"],
        "commit_sha": commit["sha"],
        "github_metadata": data,
    }


# =====================================================
# 5. FETCH REPOSITORY FILE TREE
# =====================================================

async def get_repository_tree(owner, repo, branch, client: httpx.AsyncClient):

    url = (
        f"{BASE_URL}/repos/{owner}/{repo}"
        f"/git/trees/{branch}?recursive=1"
    )

    data = await github_get(url, client)

    if data.get("truncated"):
        raise RuntimeError(
            "Repository tree is truncated. "
            "Implement subtree traversal for this repository."
        )

    return data["tree"]


# =====================================================
# 6. FILTER ELIGIBLE SOURCE FILES
# =====================================================

def should_download(file):

    if file["type"] != "blob":
        return False

    path = file["path"]
    filename = path.split("/")[-1]

    if filename in IGNORED_FILES:
        return False

    if filename.startswith(".env."):
        return False

    if file.get("size", 0) > MAX_FILE_SIZE:
        return False

    path_parts = path.split("/")

    if any(part in IGNORED_DIRS for part in path_parts):
        return False

    extension = Path(filename).suffix.lower()

    return extension in ALLOWED_EXTENSIONS


# =====================================================
# 7. DOWNLOAD FILE CONTENT
# =====================================================


async def download_file(owner, repo, file, client: httpx.AsyncClient):

    url = (
        f"{BASE_URL}/repos/{owner}/{repo}"
        f"/git/blobs/{file['sha']}"
    )

    data = await github_get(url, client)

    encoding = data.get("encoding")

    if encoding != "base64":
        raise ValueError(
            f"Unexpected encoding for {file['path']}: {encoding}"
        )

    # Remove newlines, spaces and other whitespace
    encoded_content = "".join(
        data["content"].split()
    )

    # Decode Base64
    content = base64.b64decode(
        encoded_content,
        validate=True
    )

    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return None

    return {
        "path": file["path"],
        "sha": file["sha"],
        "size": file["size"],
        "content": text
    }



# =====================================================
# 8. COMPLETE REPOSITORY INGESTION
# =====================================================

async def ingest_repository(repo_url):
    if not GITHUB_TOKEN:
        raise RuntimeError("GITHUB_TOKEN not found in config.env")

    owner, repo = parse_repo_url(repo_url)

    print("\n========== REPOSITORY INGESTION ==========")

    print(f"\nRepository: {owner}/{repo}")

    # Step 1: Metadata

    print("\n[1/4] Fetching repository metadata...")

    async with httpx.AsyncClient(
        headers=HEADERS,
        timeout=httpx.Timeout(30.0),
        limits=httpx.Limits(
            max_connections=8,
            max_keepalive_connections=8,
        ),
    ) as client:
        metadata = await get_repository_metadata(owner, repo, client)

        print("Name:", metadata["name"])
        print("Description:", metadata["description"])
        print("Default branch:", metadata["default_branch"])
        print("Language:", metadata["language"])
        print("Stars:", metadata["stars"])

        # Step 2: Repository tree

        print("\n[2/4] Fetching repository tree...")

        tree = await get_repository_tree(
            owner,
            repo,
            metadata["default_branch"],
            client,
        )

        print("Total tree entries:", len(tree))

        # Step 3: File filtering

        print("\n[3/4] Filtering source files...")

        eligible_files = [
            file for file in tree
            if should_download(file)
        ]

        total_eligible = len(eligible_files)

        print("Eligible files:", total_eligible)

        if total_eligible > MAX_FILES:
            print(
                f"Limiting download to {MAX_FILES} files "
                f"for this initial version."
            )

        selected_files = eligible_files[:MAX_FILES]

        # Step 4: Download files concurrently

        print("\n[4/4] Downloading source files...")

        semaphore = asyncio.Semaphore(8)

        async def fetch_file(index, file):
            async with semaphore:
                try:
                    document = await download_file(
                        owner,
                        repo,
                        file,
                        client,
                    )

                    if document and document["content"].strip():
                        return index, document, None
                    return index, None, None

                except (
                    httpx.HTTPError,
                    ValueError,
                    RuntimeError,
                ) as error:
                    return index, None, str(error)

        fetched_files = await asyncio.gather(
            *(
                fetch_file(index, file)
                for index, file in enumerate(selected_files, start=1)
            )
        )

    documents = []
    failed_files = []

    for index, file in enumerate(
        selected_files,
        start=1
    ):
        _, document, error = fetched_files[index - 1]
        if document:
            documents.append(document)
            print(
                f"[{index}/{len(selected_files)}] "
                f"Downloaded: {file['path']}"
            )
        elif error:
            failed_files.append({
                "path": file["path"],
                "error": error,
            })

            print(
                f"Failed: {file['path']} - {error}"
            )

    # Step 5: Build result

    result = {
        "metadata": metadata,
        "total_tree_entries": len(tree),
        "total_eligible_files": total_eligible,
        "selected_files": len(selected_files),
        "downloaded_files": len(documents),
        "failed_files": failed_files,
        "documents": documents
    }

    # Step 6: Save repository data

    output_path = (
        OUTPUT_DIR / f"{owner}_{repo}.json"
    )

    def save_result():
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as file:
            json.dump(result, file, indent=2, ensure_ascii=False)

    await asyncio.to_thread(save_result)

    # Final summary

    print("\n========== INGESTION COMPLETE ==========")

    print("Repository:", metadata["name"])
    print("Eligible files:", total_eligible)
    print("Downloaded files:", len(documents))
    print("Failed files:", len(failed_files))
    print("Saved at:", output_path)

    return result


# =====================================================
# 9. EXECUTION
# =====================================================

if __name__ == "__main__":

    async def main():
        repository_url = await asyncio.to_thread(
            input,
            "Enter GitHub repository URL: ",
        )

        try:
            await ingest_repository(repository_url.strip())
        except Exception as error:
            print("\nINGESTION FAILED:", error)

    asyncio.run(main())
