
import json
import hashlib
import re
import sys
from pathlib import Path

from langchain_core.documents import Document

from langchain_text_splitters import (
    RecursiveCharacterTextSplitter,
    Language
)

if __package__ in (None, ""):
    project_root = str(Path(__file__).resolve().parents[4])
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

from backend.src.github_rag.utils.project_paths import REPOSITORIES_DIR


# =====================================================
# 1. CONFIGURATION
# =====================================================

INPUT_FILE = REPOSITORIES_DIR / "Benarjeechowdary_Cat-dog-classification.json"

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150


# =====================================================
# 2. LOAD REPOSITORY JSON
# =====================================================

def load_repository_data(file_path):

    if not file_path.exists():
        raise FileNotFoundError(
            f"Repository JSON not found: {file_path}"
        )

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    print("Repository JSON loaded successfully")

    return data


# =====================================================
# 3. CONVERT FILES INTO LANGCHAIN DOCUMENTS
# =====================================================

def create_documents(data):

    metadata = data["metadata"]

    repository_name = metadata["name"]
    language = metadata["language"]

    documents = []

    for file in data["documents"]:

        content = file.get("content", "")

        if not isinstance(content, str) or not content.strip():
            continue

        file_path = file["path"]

        document = Document(
            page_content=content,
            metadata={
                "repository": repository_name,
                "owner": metadata["owner"],
                "language": language,
                "file_path": file_path,
                "file_sha": file["sha"],
                "file_size": file["size"],
                "file_extension": Path(file_path).suffix.lower(),
                 "repository_url": metadata.get("html_url"),
    "branch": metadata.get("default_branch", "main")

            }
        )

        documents.append(document)

    print(f"Documents created: {len(documents)}")

    return documents


# =====================================================
# 4. SELECT SPLITTER BASED ON FILE TYPE
# =====================================================

def get_splitter(file_path):

    extension = Path(file_path).suffix.lower()

    language_splitters = {
        ".py": Language.PYTHON,
        ".js": Language.JS,
        ".jsx": Language.JS,
        ".ts": Language.TS,
        ".tsx": Language.TS,
        ".html": Language.HTML,
        ".md": Language.MARKDOWN,
        ".mdx": Language.MARKDOWN
    }

    language = language_splitters.get(extension)

    if language:

        return RecursiveCharacterTextSplitter.from_language(
            language=language,
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            add_start_index=True
        )

    return RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        add_start_index=True
    )


# =====================================================
# 5. EXTRACT FUNCTION AND CLASS NAMES
# =====================================================

def extract_code_symbols(content, extension):

    if extension != ".py":
        return []

    pattern = r"^\s*(?:async\s+)?(?:def|class)\s+(\w+)"

    return re.findall(
        pattern,
        content,
        re.MULTILINE
    )


# =====================================================
# 6. SPLIT DOCUMENTS INTO CHUNKS
# =====================================================

def chunk_documents(documents):

    all_chunks = []

    for document in documents:

        file_path = document.metadata["file_path"]

        extension = document.metadata["file_extension"]

        splitter = get_splitter(file_path)

        chunks = splitter.split_documents([document])

        for index, chunk in enumerate(chunks):

            chunk.metadata["chunk_index"] = index

            # Unique chunk identifier
            chunk_id = hashlib.sha256(
                f"{file_path}_{index}_{document.metadata['file_sha']}".encode()
            ).hexdigest()

            chunk.metadata["chunk_id"] = chunk_id

            # Line number information
            start_index = chunk.metadata.get("start_index")

            if start_index is not None:
                start_line = (
                    document.page_content[:start_index].count("\n") + 1
                )
                end_index = start_index + len(chunk.page_content)

                end_line = (
                    document.page_content[:end_index].count("\n") + 1
                )

                

                chunk.metadata["start_line"] = start_line
                chunk.metadata["end_line"] = end_line

            # Python function and class names
            chunk.metadata["symbols"] = ", ".join(
                extract_code_symbols(
                    chunk.page_content,
                    extension
                )
            )

            all_chunks.append(chunk)

        print(
            f"{file_path}: {len(chunks)} chunks created"
        )

    print(f"\nTotal chunks created: {len(all_chunks)}")

    return all_chunks


# =====================================================
# 7. EXECUTION
# =====================================================

def main():

    repository_data = load_repository_data(INPUT_FILE)

    documents = create_documents(repository_data)

    chunks = chunk_documents(documents)

    print("\n========== SAMPLE CHUNKS ==========")

    for index, chunk in enumerate(chunks[:5]):

        print(f"\nChunk {index + 1}")

        print("File:", chunk.metadata["file_path"])

        print("Chunk Index:", chunk.metadata["chunk_index"])

        print("Chunk ID:", chunk.metadata["chunk_id"])

        print("Lines:",
              chunk.metadata.get("start_line"),
              "-",
              chunk.metadata.get("end_line"))

        print("Symbols:", chunk.metadata["symbols"])

        print("Content:")
        print(chunk.page_content)

        print("-" * 60)

    return chunks


if __name__ == "__main__":

    chunks = main()
