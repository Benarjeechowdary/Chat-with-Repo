import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from backend.api.services import repository_chat


class RepositoryChatAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_delete_repository_index_deletes_only_its_collection(self):
        repository_id = uuid4()
        vectorstore = MagicMock()
        get_vectorstore = MagicMock(return_value=vectorstore)

        with patch.object(
            repository_chat,
            "_load_vectorstore_dependency",
            return_value=get_vectorstore,
        ):
            await repository_chat.delete_repository_index(repository_id)

        get_vectorstore.assert_called_once_with(
            repository_chat.collection_name_for_repository(repository_id)
        )
        vectorstore.delete_collection.assert_called_once_with()

    async def test_ingestion_awaits_github_and_vector_store_operations(self):
        repository_data = {"metadata": {}, "documents": []}
        ingest_repository = AsyncMock(return_value=repository_data)
        create_documents = MagicMock(return_value=["document"])
        chunk_documents = MagicMock(return_value=["chunk"])
        vectorstore = MagicMock()
        vectorstore.delete_collection = MagicMock()
        vectorstore.aadd_documents = AsyncMock(return_value=["chunk-id"])

        with patch.object(
            repository_chat,
            "_load_ingestion_dependencies",
            return_value=(
                ingest_repository,
                create_documents,
                chunk_documents,
                MagicMock(return_value=vectorstore),
            ),
        ):
            result = await repository_chat.ingest_repository_content(
                "https://github.com/owner/repository",
                "test_collection",
            )

        self.assertEqual(result, (repository_data, 1))
        ingest_repository.assert_awaited_once_with(
            "https://github.com/owner/repository"
        )
        vectorstore.delete_collection.assert_called_once_with()
        vectorstore.aadd_documents.assert_awaited_once_with(["chunk"])

    async def test_answer_awaits_retrieval_and_generation(self):
        repository_id = uuid4()
        vectorstore = MagicMock()
        vectorstore.get.return_value = {
            "documents": ["repository content"],
            "metadatas": [{"file_path": "README.md"}],
        }
        retriever = MagicMock()
        answer = {"answer": "A supported answer.", "sources": []}
        get_hybrid_retriever = AsyncMock(return_value=retriever)
        answer_question = AsyncMock(return_value=answer)

        with patch.object(
            repository_chat,
            "_load_answer_dependencies",
            return_value=(
                answer_question,
                get_hybrid_retriever,
                MagicMock(return_value=vectorstore),
            ),
        ):
            result = await repository_chat.answer_repository_question(
                repository_id,
                "What does this repository do?",
            )

        self.assertEqual(result, answer)
        get_hybrid_retriever.assert_awaited_once()
        answer_question.assert_awaited_once_with(
            "What does this repository do?",
            retriever=retriever,
        )


if __name__ == "__main__":
    unittest.main()
