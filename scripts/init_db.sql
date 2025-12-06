-- =============================================================================
-- Loan Eligibility Engine - Database Initialization Script
-- =============================================================================
-- Run this script against your PostgreSQL database (Amazon RDS or local)
-- to create the required schema for the application.
-- =============================================================================

-- Enable UUID extension (optional, for future use)
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =============================================================================
-- TABLE: users
-- Stores user data ingested from CSV uploads
-- =============================================================================
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(255) NOT NULL,
    monthly_income DECIMAL(12,2),
    credit_score INTEGER,
    employment_status VARCHAR(50),  -- 'salaried', 'self-employed', 'unemployed', 'retired'
    age INTEGER,
    batch_id VARCHAR(100),          -- To track which CSV upload this user came from
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for fast filtering during matching
CREATE INDEX IF NOT EXISTS idx_users_credit_score ON users(credit_score);
CREATE INDEX IF NOT EXISTS idx_users_income ON users(monthly_income);
CREATE INDEX IF NOT EXISTS idx_users_employment ON users(employment_status);
CREATE INDEX IF NOT EXISTS idx_users_age ON users(age);
CREATE INDEX IF NOT EXISTS idx_users_batch ON users(batch_id);

-- =============================================================================
-- TABLE: loan_products
-- Stores loan product information scraped from financial websites
-- =============================================================================
CREATE TABLE IF NOT EXISTS loan_products (
    id SERIAL PRIMARY KEY,
    product_name VARCHAR(255) NOT NULL,
    provider VARCHAR(255) NOT NULL,
    interest_rate_min DECIMAL(5,2),
    interest_rate_max DECIMAL(5,2),
    min_credit_score INTEGER DEFAULT 0,
    max_credit_score INTEGER DEFAULT 900,
    min_income DECIMAL(12,2) DEFAULT 0,
    max_income DECIMAL(12,2) DEFAULT 999999999,
    min_age INTEGER DEFAULT 18,
    max_age INTEGER DEFAULT 100,
    employment_types TEXT[],        -- Array: ['salaried', 'self-employed']
    loan_amount_min DECIMAL(15,2),
    loan_amount_max DECIMAL(15,2),
    special_conditions TEXT,        -- Free-text for AI analysis
    source_url VARCHAR(500),
    is_active BOOLEAN DEFAULT TRUE,
    scraped_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(product_name, provider)
);

-- Index for active products lookup
CREATE INDEX IF NOT EXISTS idx_loan_products_active ON loan_products(is_active);

-- =============================================================================
-- TABLE: matches
-- Stores successful user-loan product matches
-- =============================================================================
CREATE TABLE IF NOT EXISTS matches (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    loan_product_id INTEGER NOT NULL REFERENCES loan_products(id) ON DELETE CASCADE,
    match_score DECIMAL(5,2) DEFAULT 100.00,  -- Confidence score (0-100)
    match_reason TEXT,                         -- AI-generated explanation or rule matched
    matched_by VARCHAR(50) DEFAULT 'rule',     -- 'rule', 'ai', 'manual'
    notification_sent BOOLEAN DEFAULT FALSE,
    notification_sent_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, loan_product_id)
);

-- Indexes for notification workflow
CREATE INDEX IF NOT EXISTS idx_matches_notification ON matches(notification_sent);
CREATE INDEX IF NOT EXISTS idx_matches_user ON matches(user_id);
CREATE INDEX IF NOT EXISTS idx_matches_product ON matches(loan_product_id);

-- =============================================================================
-- TABLE: processing_logs
-- Tracks CSV processing history for debugging and auditing
-- =============================================================================
CREATE TABLE IF NOT EXISTS processing_logs (
    id SERIAL PRIMARY KEY,
    batch_id VARCHAR(100) UNIQUE NOT NULL,
    s3_key VARCHAR(500) NOT NULL,
    total_rows INTEGER DEFAULT 0,
    successful_rows INTEGER DEFAULT 0,
    failed_rows INTEGER DEFAULT 0,
    status VARCHAR(50) DEFAULT 'processing',  -- 'processing', 'completed', 'failed'
    error_message TEXT,
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP
);

-- =============================================================================
-- SAMPLE DATA: Loan Products (for testing)
-- Uncomment and run this section to add sample data
-- =============================================================================
/*
INSERT INTO loan_products (product_name, provider, interest_rate_min, interest_rate_max, min_credit_score, min_income, max_income, min_age, max_age, employment_types, special_conditions, source_url)
VALUES 
    ('Personal Loan Basic', 'ABC Bank', 10.99, 15.99, 650, 25000, 999999999, 21, 65, ARRAY['salaried', 'self-employed'], NULL, 'https://example.com/abc-personal'),
    ('Premium Credit Line', 'XYZ Finance', 8.99, 12.99, 720, 50000, 999999999, 25, 60, ARRAY['salaried'], 'Must have 2+ years at current employer', 'https://example.com/xyz-premium'),
    ('Quick Cash Loan', 'FastMoney', 14.99, 24.99, 580, 15000, 75000, 18, 70, ARRAY['salaried', 'self-employed', 'retired'], NULL, 'https://example.com/fastmoney'),
    ('Executive Loan', 'Elite Bank', 7.49, 9.99, 750, 100000, 999999999, 30, 55, ARRAY['salaried'], 'Must be in management position', 'https://example.com/elite-exec');
*/

-- =============================================================================
-- FUNCTION: Update timestamp trigger
-- Automatically updates the updated_at column on row modification
-- =============================================================================
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Apply trigger to users table
DROP TRIGGER IF EXISTS update_users_updated_at ON users;
CREATE TRIGGER update_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Apply trigger to loan_products table
DROP TRIGGER IF EXISTS update_loan_products_updated_at ON loan_products;
CREATE TRIGGER update_loan_products_updated_at
    BEFORE UPDATE ON loan_products
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- =============================================================================
-- VERIFICATION: Check tables were created
-- =============================================================================
SELECT 'Database initialization complete!' AS status;
SELECT table_name FROM information_schema.tables WHERE table_schema = 'public';
