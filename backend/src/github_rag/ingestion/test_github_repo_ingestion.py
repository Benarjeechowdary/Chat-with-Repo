import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from backend.src.github_rag.ingestion import github_repo_ingestion as ingestion


class FakeAsyncClient:
    def __init__(self, **_kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None


class GitHubRepositoryIngestionTests(unittest.IsolatedAsyncioTestCase):
    async def test_ingestion_downloads_files_concurrently_and_saves_result(self):
        metadata = {
            "owner": "owner",
            "name": "repository",
            "description": None,
            "default_branch": "main",
            "language": "Python",
            "stars": 1,
            "size_kb": 2,
            "html_url": "https://github.com/owner/repository",
            "updated_at": "2025-01-02T03:04:05Z",
            "commit_sha": "abc123",
            "github_metadata": {"id": 123},
        }
        tree = [
            {"type": "blob", "path": "src/one.py", "size": 10, "sha": "one"},
            {"type": "blob", "path": "README.md", "size": 20, "sha": "readme"},
        ]
        active_downloads = 0
        max_active_downloads = 0

        async def download(_owner, _repo, file, _client):
            nonlocal active_downloads, max_active_downloads
            active_downloads += 1
            max_active_downloads = max(max_active_downloads, active_downloads)
            await asyncio.sleep(0)
            active_downloads -= 1
            return {
                "path": file["path"],
                "sha": file["sha"],
                "size": file["size"],
                "content": f"content for {file['path']}",
            }

        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            with (
                patch.object(ingestion, "GITHUB_TOKEN", "test-token"),
                patch.object(ingestion, "OUTPUT_DIR", output_dir),
                patch.object(ingestion.httpx, "AsyncClient", FakeAsyncClient),
                patch.object(
                    ingestion,
                    "get_repository_metadata",
                    new_callable=AsyncMock,
                    return_value=metadata,
                ),
                patch.object(
                    ingestion,
                    "get_repository_tree",
                    new_callable=AsyncMock,
                    return_value=tree,
                ),
                patch.object(
                    ingestion,
                    "download_file",
                    new_callable=AsyncMock,
                    side_effect=download,
                ),
            ):
                result = await ingestion.ingest_repository(
                    "https://github.com/owner/repository"
                )

            self.assertEqual(result["downloaded_files"], 2)
            self.assertEqual(
                [document["path"] for document in result["documents"]],
                ["src/one.py", "README.md"],
            )
            self.assertEqual(max_active_downloads, 2)

            saved_path = output_dir / "owner_repository.json"
            self.assertTrue(saved_path.exists())
            self.assertEqual(
                json.loads(saved_path.read_text(encoding="utf-8")),
                result,
            )


if __name__ == "__main__":
    unittest.main()
