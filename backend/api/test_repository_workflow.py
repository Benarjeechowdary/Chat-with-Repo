import os
import unittest
from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import AsyncMock, patch

os.environ.setdefault("JWT_SECRET_KEY", "test-only-signing-secret-with-32-chars")

import jwt
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.api import main
from backend.api.schemas import Project
from backend.database.database import get_db
from backend.database.models import Conversation, IngestionJob, Message, Repository


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalar_one(self):
        return self.value

    def scalars(self):
        return self

    def all(self):
        return self.value


class FakeDatabase:
    def __init__(self):
        self.repositories = []
        self.ingestion_jobs = []
        self.conversations = []
        self.messages = []

    async def execute(self, statement):
        model = statement.column_descriptions[0]["entity"]
        rows = {
            Repository: self.repositories,
            Conversation: self.conversations,
            Message: self.messages,
        }.get(model, [])
        if model is Repository:
            if statement._order_by_clauses:
                return FakeResult(rows)
            return FakeResult(rows[0] if rows else None)
        if model is Conversation:
            return FakeResult(rows[0] if rows else None)
        return FakeResult(rows)

    def add(self, instance):
        if getattr(instance, "id", None) is None:
            instance.id = uuid4()
        if getattr(instance, "created_at", None) is None:
            instance.created_at = datetime.now(timezone.utc)

        if isinstance(instance, Repository):
            self.repositories.append(instance)
        elif isinstance(instance, IngestionJob):
            self.ingestion_jobs.append(instance)
        elif isinstance(instance, Conversation):
            repository = next(
                item
                for item in self.repositories
                if item.id == instance.repository_id
            )
            repository.conversation = instance
            instance.repository = repository
            self.conversations.append(instance)
        elif isinstance(instance, Message):
            self.messages.append(instance)

    def add_all(self, instances):
        for instance in instances:
            self.add(instance)

    async def flush(self):
        pass

    async def commit(self):
        pass

    async def refresh(self, instance):
        if getattr(instance, "created_at", None) is None:
            instance.created_at = datetime.now(timezone.utc)

    async def rollback(self):
        pass

    async def delete(self, instance):
        if isinstance(instance, Repository):
            conversation_ids = {
                conversation.id
                for conversation in self.conversations
                if conversation.repository_id == instance.id
            }
            self.messages = [
                message
                for message in self.messages
                if message.conversation_id not in conversation_ids
            ]
            self.conversations = [
                conversation
                for conversation in self.conversations
                if conversation.repository_id != instance.id
            ]
            self.ingestion_jobs = [
                job
                for job in self.ingestion_jobs
                if job.repository_id != instance.id
            ]
            self.repositories.remove(instance)

    async def get(self, model, object_id):
        rows = {
            Repository: self.repositories,
            IngestionJob: self.ingestion_jobs,
        }[model]
        return next(instance for instance in rows if instance.id == object_id)

    def close(self):
        pass


class RepositoryWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.db = FakeDatabase()
        self.user_id = uuid4()

        async def override_get_db():
            yield self.db

        main.app.dependency_overrides[get_db] = override_get_db
        token = jwt.encode(
            {"sub": str(self.user_id)},
            main.JWT_SECRET_KEY,
            algorithm=main.JWT_ALGORITHM,
        )
        self.client.cookies.set(main.JWT_COOKIE_NAME, token)

    def tearDown(self):
        main.app.dependency_overrides.clear()

    def test_project_schema_accepts_only_github_repository_urls(self):
        project = Project(repo_url="https://github.com/owner/repository.git")
        self.assertIn("github.com/owner/repository.git", str(project.repo_url))

        invalid_urls = (
            "http://github.com/owner/repository",
            "https://github.com.example/owner/repository",
            "https://github.com/owner/repository/extra",
            "https://github.com/owner/repository?download=1",
        )
        for url in invalid_urls:
            with self.subTest(url=url):
                with self.assertRaises(ValidationError):
                    Project(repo_url=url)

    def test_ingestion_creates_records_and_enables_persisted_chat(self):
        repository_data = {
            "metadata": {
                "owner": "owner",
                "name": "repository",
                "html_url": "https://github.com/owner/repository",
                "description": "A test repository",
                "github_metadata": {"id": 123},
                "language": "Python",
                "stars": 12,
                "size_kb": 42,
                "updated_at": "2025-01-02T03:04:05Z",
                "default_branch": "main",
                "commit_sha": "abc123",
            },
            "downloaded_files": 3,
            "selected_files": 4,
        }
        sources = [{
            "file_path": "README.md",
            "start_line": 1,
            "end_line": 4,
            "chunk_index": 0,
            "github_url": "https://github.com/owner/repository/blob/main/README.md",
        }]

        with (
            patch(
                "backend.api.services.repository_chat.ingest_repository_content",
                new_callable=AsyncMock,
                return_value=(repository_data, 6),
            ),
            patch(
                "backend.api.services.repository_chat.answer_repository_question",
                new_callable=AsyncMock,
                return_value={"answer": "It is a test.", "sources": sources},
            ),
        ):
            ingestion_response = self.client.post(
                "/repo_ingest",
                json={"repo_url": "https://github.com/owner/repository"},
            )

            self.assertEqual(ingestion_response.status_code, 200)
            ingested = ingestion_response.json()
            repository_id = ingested["repository"]["id"]
            self.assertEqual(ingested["repository"]["status"], "ready")
            self.assertEqual(ingested["repository"]["total_files"], 3)
            self.assertEqual(ingested["repository"]["total_chunks"], 6)
            self.assertEqual(ingested["message"][:19], "Ingestion completed")
            self.assertEqual(self.db.repositories[0].github_metadata, {"id": 123})
            self.assertEqual(self.db.repositories[0].description, "A test repository")
            self.assertEqual(self.db.repositories[0].commit_sha, "abc123")
            self.assertEqual(self.db.repositories[0].stargazers_count, 12)
            self.assertEqual(self.db.ingestion_jobs[0].status, "completed")
            self.assertEqual(self.db.conversations[0].repository_id, self.db.repositories[0].id)

            repository_list = self.client.get("/repositories")
            self.assertEqual(repository_list.status_code, 200)
            self.assertEqual(
                repository_list.json()[0]["conversation_id"],
                str(self.db.conversations[0].id),
            )

            question_response = self.client.post(
                f"/repositories/{repository_id}/questions",
                json={"question": "What is this repository?"},
            )

        self.assertEqual(question_response.status_code, 200)
        chat_result = question_response.json()
        self.assertEqual(chat_result["user_message"]["content"], "What is this repository?")
        self.assertEqual(chat_result["assistant_message"]["content"], "It is a test.")
        self.assertEqual(chat_result["assistant_message"]["sources"], sources)
        self.assertEqual(
            [message.role for message in self.db.messages],
            ["user", "assistant"],
        )

        history_response = self.client.get(
            f"/repositories/{repository_id}/messages",
        )
        self.assertEqual(history_response.status_code, 200)
        self.assertEqual(
            [message["role"] for message in history_response.json()["messages"]],
            ["user", "assistant"],
        )

    def test_ingestion_failure_is_recorded_without_creating_a_conversation(self):
        with patch(
            "backend.api.services.repository_chat.ingest_repository_content",
            new_callable=AsyncMock,
            side_effect=ValueError("GitHub repository could not be read."),
        ):
            response = self.client.post(
                "/repo_ingest",
                json={"repo_url": "https://github.com/owner/repository"},
            )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.db.repositories[0].status, "failed")
        self.assertEqual(self.db.ingestion_jobs[0].status, "failed")
        self.assertIn("could not be read", self.db.ingestion_jobs[0].error_message)
        self.assertEqual(self.db.conversations, [])

    def test_delete_repository_removes_its_index_and_related_records(self):
        repository = Repository(
            id=uuid4(),
            user_id=self.user_id,
            repo_url="https://github.com/owner/repository",
            owner="owner",
            name="repository",
            status="ready",
        )
        self.db.add(repository)
        conversation = Conversation(
            id=uuid4(),
            user_id=self.user_id,
            repository_id=repository.id,
            title="Chat with owner/repository",
        )
        self.db.add(conversation)
        self.db.add(
            Message(
                conversation_id=conversation.id,
                role="user",
                content="How does this work?",
                sources=[],
            )
        )
        self.db.add(
            IngestionJob(repository_id=repository.id, status="completed")
        )

        with patch(
            "backend.api.services.repository_chat.delete_repository_index",
            new_callable=AsyncMock,
        ) as delete_index:
            response = self.client.delete(f"/repositories/{repository.id}")

        self.assertEqual(response.status_code, 204)
        delete_index.assert_awaited_once_with(repository.id)
        self.assertEqual(self.db.repositories, [])
        self.assertEqual(self.db.ingestion_jobs, [])
        self.assertEqual(self.db.conversations, [])
        self.assertEqual(self.db.messages, [])

    def test_delete_repository_rejects_missing_or_processing_repositories(self):
        missing_response = self.client.delete(f"/repositories/{uuid4()}")
        self.assertEqual(missing_response.status_code, 404)

        repository = Repository(
            id=uuid4(),
            user_id=self.user_id,
            repo_url="https://github.com/owner/repository",
            owner="owner",
            name="repository",
            status="processing",
        )
        self.db.add(repository)

        with patch(
            "backend.api.services.repository_chat.delete_repository_index",
            new_callable=AsyncMock,
        ) as delete_index:
            response = self.client.delete(f"/repositories/{repository.id}")

        self.assertEqual(response.status_code, 409)
        delete_index.assert_not_awaited()
        self.assertEqual(self.db.repositories, [repository])


if __name__ == "__main__":
    unittest.main()
