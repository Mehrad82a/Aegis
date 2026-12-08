-- ============================================================================
-- AEGIS FinTech Core Ledger — PostgreSQL 16 Initialization Script
-- Strictly pure .sql (No .sh scripts to prevent Windows CRLF container crashes)
-- ============================================================================

-- Enable UUID generation functions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Enable trigram indexing for fast partial text lookups
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- Ensure timezone is strictly UTC for all financial timestamps & ledger postings
ALTER DATABASE aegis_db SET timezone TO 'UTC';

