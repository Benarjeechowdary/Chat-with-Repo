
from langchain_huggingface import HuggingFaceEmbeddings

# Initialize embedding model once per Python process
embedding = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2",
    model_kwargs={"device": "cpu"},
    encode_kwargs={"normalize_embeddings": True}
)
