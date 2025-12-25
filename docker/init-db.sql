-- Policy-to-Rules Generator - Database Initialization
-- This script runs when PostgreSQL container starts for the first time

-- Enable pgvector extension for vector similarity search
CREATE EXTENSION IF NOT EXISTS vector;

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE policy_rules_db TO postgres;

-- Log success
DO $$
BEGIN
    RAISE NOTICE 'Database initialized with pgvector extension';
END $$;

