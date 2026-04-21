#!/bin/bash
# Creates the Elasticsearch index with correct BM25 mapping
ES_URL=${ELASTICSEARCH_URL:-http://localhost:9200}
INDEX=${ES_INDEX_NAME:-rag_chunks}

curl -s -X PUT "$ES_URL/$INDEX" -H 'Content-Type: application/json' -d '{
  "settings": {
    "analysis": {"analyzer": {"default": {"type": "english"}}},
    "number_of_shards": 3,
    "number_of_replicas": 1
  },
  "mappings": {
    "properties": {
      "chunk_id":    {"type": "keyword"},
      "document_id": {"type": "keyword"},
      "text":        {"type": "text", "analyzer": "english"},
      "section":     {"type": "text"},
      "collection":  {"type": "keyword"},
      "tags":        {"type": "keyword"},
      "page_start":  {"type": "integer"},
      "page_end":    {"type": "integer"}
    }
  }
}' && echo "Elasticsearch index '$INDEX' created"
