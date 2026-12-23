from pathlib import Path
from bs4 import BeautifulSoup
import re

SUPPORTED_EXTS = [".pdf", ".docx", ".txt", ".md",".html"]
DATA_DIR = "data/raw/NVDA"
documents = []
def load_documents():
    """Read every supported file in DATA_DIR into LlamaIndex Documents."""
    data_dir = Path(DATA_DIR)
    files = [
        f for f in data_dir.rglob("*")
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTS and not f.name.startswith(".")
    ]
    if not files:
        raise FileNotFoundError(
            f"No supported files found in '{data_dir.resolve()}'. "
            f"Add {', '.join(SUPPORTED_EXTS)} files and run from the project root."
        )

    print(f"\n📂 Found {len(files)} file(s) in {DATA_DIR}/:")
    for f in files:
        print(f"   - {f.name}")
        print(f"     - {f.stat().st_size / 1024:.2f} KB")
        with open(f, "r", encoding="utf-8", errors="ignore") as file:
            content = file.read()
            documents.append({
                "title": f.stem,
                "content": content,
                "extension": f.suffix.lower()
            })
    return documents

def parse_documents(documents):
    """Parse documents into a list of dictionaries with 'title' and 'content'."""
    parsed_docs = []
    for doc in documents:
        title = doc.get("title", "Untitled")
        content = doc.get("content", "")
        if doc.get("extension") == ".html":
            # Use BeautifulSoup to extract text from HTML
            soup = BeautifulSoup(content, "html.parser")
            for tag in soup(["script", "style", "head", "title", "meta", "noscript", "[document]"]):
                tag.decompose()
            for hidden in soup.find_all(attrs={"hidden": True}):
                hidden.decompose()
            for hidden in soup.find_all(style=re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)):
                hidden.decompose()
            content = soup.get_text(separator="\n",strip=True)
            parsed_docs.append({"title": title, "content": content})
            print(f"Parsed document: {title} ({len(content)} characters)")
            print(f"Content preview: {content[:100]}...\n")
    return parsed_docs
		
if __name__ == "__main__":
     documents = load_documents()
     parser = parse_documents(documents)