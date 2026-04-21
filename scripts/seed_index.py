"""Bulk-ingest a folder of PDFs via the API for local development."""
import httpx, os, sys, asyncio

API_URL = os.getenv("RAG_API_URL", "http://localhost:8000/api/v1")

async def seed(folder: str):
    pdf_files = [f for f in os.listdir(folder) if f.endswith(".pdf")]
    if not pdf_files:
        print(f"No PDFs found in {folder}")
        return
    print(f"Uploading {len(pdf_files)} PDFs...")
    async with httpx.AsyncClient(timeout=120) as client:
        for pdf in pdf_files:
            with open(os.path.join(folder, pdf), "rb") as f:
                resp = await client.post(f"{API_URL}/documents/upload",
                    files={"files": (pdf, f, "application/pdf")})
            print(f"  {pdf}: {resp.json()}")

if __name__ == "__main__":
    asyncio.run(seed(sys.argv[1] if len(sys.argv) > 1 else "./sample_pdfs"))
