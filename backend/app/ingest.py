import os
from pathlib import Path
from langchain_community.document_loaders import PyPDFDirectoryLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma


def run_ingestion():
    # app/ingest.py -> parent is app/, parent.parent is the root directory
    ROOT_DIR = Path(__file__).resolve().parent.parent
    DATA_DIR = ROOT_DIR / "data"  # Root 'data' folder containing PDFs
    VECTOR_DB_DIR = ROOT_DIR / "chroma_db"  # Root 'chroma_db' folder

    print(f"Looking for PDFs in: {DATA_DIR}")
    if not DATA_DIR.exists():
        print(f"Error: Data directory not found at {DATA_DIR}")
        return

    # Load all PDF files from the root data folder
    loader = PyPDFDirectoryLoader(str(DATA_DIR))
    documents = loader.load()

    if not documents:
        print("No documents found in the data folder.")
        return

    # Split documents into smaller text chunks
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    docs = text_splitter.split_documents(documents)

    # Initialize HuggingFace embeddings and store chunks in ChromaDB
    embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

    vector_store = Chroma.from_documents(
        documents=docs,
        embedding=embeddings,
        persist_directory=str(VECTOR_DB_DIR)
    )
    print(f"Successfully ingested {len(docs)} chunks into ChromaDB at {VECTOR_DB_DIR}")


if __name__ == "__main__":
    run_ingestion()