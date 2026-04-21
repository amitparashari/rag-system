"""Latency and recall benchmarks."""
import httpx, time, asyncio

API_URL = "http://localhost:8000/api/v1"
QUERIES = [{"query": "What was the total revenue?", "expected": "annual"}]

async def run():
    async with httpx.AsyncClient(timeout=60) as client:
        latencies, hits = [], 0
        for q in QUERIES:
            t0 = time.time()
            r = await client.post(f"{API_URL}/query", json={"query": q["query"]})
            latencies.append((time.time()-t0)*1000)
            cites = [c["document_title"] for c in r.json().get("citations",[])]
            if any(q["expected"] in c for c in cites): hits += 1
        print(f"Recall: {hits}/{len(QUERIES)}")
        print(f"Avg latency: {sum(latencies)/len(latencies):.0f}ms")

if __name__ == "__main__":
    asyncio.run(run())
