"""
Database Service
================
High-level database operations for the Loan Eligibility Engine.
Provides CRUD operations for users, loan_products, and matches.
"""

import logging
from typing import List, Dict, Any, Optional
from psycopg2.extras import execute_values, RealDictCursor
from ..utils.db_connection import get_db_connection, get_db_cursor

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


# =============================================================================
# USER OPERATIONS
# =============================================================================

def bulk_insert_users(users: List[Dict[str, Any]], batch_id: str) -> Dict[str, int]:
    """
    Bulk insert users from CSV data into the database.
    Uses ON CONFLICT to handle duplicates gracefully.
    
    Args:
        users: List of user dictionaries with keys matching CSV columns
        batch_id: Unique identifier for this upload batch
    
    Returns:
        Dictionary with 'inserted' and 'skipped' counts
    """
    if not users:
        return {'inserted': 0, 'skipped': 0}
    
    query = """
        INSERT INTO users (user_id, email, monthly_income, credit_score, employment_status, age, batch_id)
        VALUES %s
        ON CONFLICT (user_id) DO UPDATE SET
            email = EXCLUDED.email,
            monthly_income = EXCLUDED.monthly_income,
            credit_score = EXCLUDED.credit_score,
            employment_status = EXCLUDED.employment_status,
            age = EXCLUDED.age,
            batch_id = EXCLUDED.batch_id,
            updated_at = CURRENT_TIMESTAMP
        RETURNING (xmax = 0) AS inserted
    """
    
    # Prepare data tuples
    data = [
        (
            user.get('user_id'),
            user.get('email'),
            user.get('monthly_income'),
            user.get('credit_score'),
            user.get('employment_status'),
            user.get('age'),
            batch_id
        )
        for user in users
    ]
    
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            results = execute_values(cur, query, data, fetch=True)
            inserted = sum(1 for r in results if r[0])
            updated = len(results) - inserted
            
    logger.info(f"Bulk insert complete: {inserted} inserted, {updated} updated")
    return {'inserted': inserted, 'updated': updated}


def get_users_by_batch(batch_id: str) -> List[Dict[str, Any]]:
    """
    Fetch all users from a specific upload batch.
    """
    query = """
        SELECT id, user_id, email, monthly_income, credit_score, employment_status, age
        FROM users
        WHERE batch_id = %s
    """
    
    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, (batch_id,))
            return [dict(row) for row in cur.fetchall()]


def get_all_users() -> List[Dict[str, Any]]:
    """
    Fetch all users from the database.
    """
    query = """
        SELECT id, user_id, email, monthly_income, credit_score, employment_status, age
        FROM users
        ORDER BY created_at DESC
    """
    
    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query)
            return [dict(row) for row in cur.fetchall()]


# =============================================================================
# LOAN PRODUCT OPERATIONS
# =============================================================================

def get_active_loan_products() -> List[Dict[str, Any]]:
    """
    Fetch all active loan products from the database.
    """
    query = """
        SELECT id, product_name, provider, interest_rate_min, interest_rate_max,
               min_credit_score, max_credit_score, min_income, max_income,
               min_age, max_age, employment_types, special_conditions, source_url
        FROM loan_products
        WHERE is_active = TRUE
        ORDER BY interest_rate_min ASC
    """
    
    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query)
            return [dict(row) for row in cur.fetchall()]


def upsert_loan_product(product: Dict[str, Any]) -> int:
    """
    Insert or update a loan product.
    
    Returns:
        The ID of the inserted/updated product
    """
    query = """
        INSERT INTO loan_products (
            product_name, provider, interest_rate_min, interest_rate_max,
            min_credit_score, max_credit_score, min_income, max_income,
            min_age, max_age, employment_types, special_conditions, source_url, scraped_at
        ) VALUES (
            %(product_name)s, %(provider)s, %(interest_rate_min)s, %(interest_rate_max)s,
            %(min_credit_score)s, %(max_credit_score)s, %(min_income)s, %(max_income)s,
            %(min_age)s, %(max_age)s, %(employment_types)s, %(special_conditions)s,
            %(source_url)s, CURRENT_TIMESTAMP
        )
        ON CONFLICT (product_name, provider) DO UPDATE SET
            interest_rate_min = EXCLUDED.interest_rate_min,
            interest_rate_max = EXCLUDED.interest_rate_max,
            min_credit_score = EXCLUDED.min_credit_score,
            max_credit_score = EXCLUDED.max_credit_score,
            min_income = EXCLUDED.min_income,
            max_income = EXCLUDED.max_income,
            min_age = EXCLUDED.min_age,
            max_age = EXCLUDED.max_age,
            employment_types = EXCLUDED.employment_types,
            special_conditions = EXCLUDED.special_conditions,
            source_url = EXCLUDED.source_url,
            scraped_at = CURRENT_TIMESTAMP,
            updated_at = CURRENT_TIMESTAMP
        RETURNING id
    """
    
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, product)
            return cur.fetchone()[0]


# =============================================================================
# MATCH OPERATIONS
# =============================================================================

def insert_match(user_id: int, loan_product_id: int, score: float = 100.0, 
                 reason: str = None, matched_by: str = 'rule') -> Optional[int]:
    """
    Insert a new match record.
    
    Returns:
        The ID of the inserted match, or None if duplicate
    """
    query = """
        INSERT INTO matches (user_id, loan_product_id, match_score, match_reason, matched_by)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (user_id, loan_product_id) DO NOTHING
        RETURNING id
    """
    
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (user_id, loan_product_id, score, reason, matched_by))
            result = cur.fetchone()
            return result[0] if result else None


def bulk_insert_matches(matches: List[Dict[str, Any]]) -> int:
    """
    Bulk insert match records.
    
    Args:
        matches: List of dictionaries with user_id, loan_product_id, match_score, match_reason
    
    Returns:
        Number of matches inserted
    """
    if not matches:
        return 0
    
    query = """
        INSERT INTO matches (user_id, loan_product_id, match_score, match_reason, matched_by)
        VALUES %s
        ON CONFLICT (user_id, loan_product_id) DO NOTHING
    """
    
    data = [
        (
            m['user_id'],
            m['loan_product_id'],
            m.get('match_score', 100.0),
            m.get('match_reason'),
            m.get('matched_by', 'rule')
        )
        for m in matches
    ]
    
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            execute_values(cur, query, data)
            return cur.rowcount


def get_pending_notifications() -> List[Dict[str, Any]]:
    """
    Get all matches that haven't been notified yet, with user and product details.
    """
    query = """
        SELECT 
            m.id AS match_id,
            m.match_score,
            m.match_reason,
            u.user_id,
            u.email,
            u.monthly_income,
            u.credit_score,
            p.product_name,
            p.provider,
            p.interest_rate_min,
            p.interest_rate_max
        FROM matches m
        JOIN users u ON m.user_id = u.id
        JOIN loan_products p ON m.loan_product_id = p.id
        WHERE m.notification_sent = FALSE
        ORDER BY u.id, p.interest_rate_min ASC
    """
    
    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query)
            return [dict(row) for row in cur.fetchall()]


def mark_notifications_sent(match_ids: List[int]) -> int:
    """
    Mark multiple matches as notified.
    
    Returns:
        Number of records updated
    """
    if not match_ids:
        return 0
    
    query = """
        UPDATE matches
        SET notification_sent = TRUE, notification_sent_at = CURRENT_TIMESTAMP
        WHERE id = ANY(%s)
    """
    
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (match_ids,))
            return cur.rowcount


# =============================================================================
# PROCESSING LOG OPERATIONS
# =============================================================================

def create_processing_log(batch_id: str, s3_key: str) -> int:
    """
    Create a new processing log entry.
    """
    query = """
        INSERT INTO processing_logs (batch_id, s3_key, status)
        VALUES (%s, %s, 'processing')
        RETURNING id
    """
    
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (batch_id, s3_key))
            return cur.fetchone()[0]


def update_processing_log(batch_id: str, total_rows: int, successful_rows: int, 
                          failed_rows: int, status: str, error_message: str = None):
    """
    Update a processing log entry with results.
    """
    query = """
        UPDATE processing_logs
        SET total_rows = %s, successful_rows = %s, failed_rows = %s,
            status = %s, error_message = %s, completed_at = CURRENT_TIMESTAMP
        WHERE batch_id = %s
    """
    
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (total_rows, successful_rows, failed_rows, 
                               status, error_message, batch_id))
