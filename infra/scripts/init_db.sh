#!/bin/bash
# Runs on PostgreSQL container startup — enables pgvector extension
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
  CREATE EXTENSION IF NOT EXISTS vector;
  CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
EOSQL
echo "PostgreSQL initialized with pgvector"
