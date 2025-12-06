"""
Database Connection Utility
===========================
Provides PostgreSQL connection management for Lambda functions.
Uses connection pooling pattern suitable for serverless environments.
"""

import os
import psycopg2
from psycopg2 import pool
from contextlib import contextmanager
import logging

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Global connection pool (reused across Lambda invocations)
_connection_pool = None


def get_db_config():
    """
    Retrieve database configuration from environment variables.
    """
    return {
        'host': os.environ.get('DB_HOST', 'localhost'),
        'port': os.environ.get('DB_PORT', '5432'),
        'database': os.environ.get('DB_NAME', 'loan_engine'),
        'user': os.environ.get('DB_USER', 'postgres'),
        'password': os.environ.get('DB_PASSWORD', ''),
    }


def get_connection_pool(min_conn=1, max_conn=5):
    """
    Get or create a connection pool.
    In Lambda, this pool persists across warm invocations.
    """
    global _connection_pool
    
    if _connection_pool is None:
        config = get_db_config()
        try:
            _connection_pool = psycopg2.pool.SimpleConnectionPool(
                min_conn,
                max_conn,
                **config
            )
            logger.info("Database connection pool created successfully")
        except Exception as e:
            logger.error(f"Failed to create connection pool: {e}")
            raise
    
    return _connection_pool


@contextmanager
def get_db_connection():
    """
    Context manager for database connections.
    Automatically returns connections to the pool after use.
    
    Usage:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM users")
    """
    pool = get_connection_pool()
    conn = None
    try:
        conn = pool.getconn()
        yield conn
        conn.commit()
    except Exception as e:
        if conn:
            conn.rollback()
        logger.error(f"Database error: {e}")
        raise
    finally:
        if conn:
            pool.putconn(conn)


@contextmanager
def get_db_cursor():
    """
    Context manager for database cursors with automatic connection handling.
    
    Usage:
        with get_db_cursor() as cur:
            cur.execute("SELECT * FROM users")
            results = cur.fetchall()
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            yield cur


def execute_query(query: str, params: tuple = None, fetch: bool = True):
    """
    Execute a single query and optionally fetch results.
    
    Args:
        query: SQL query string
        params: Query parameters (tuple)
        fetch: Whether to fetch and return results
    
    Returns:
        List of tuples if fetch=True, else None
    """
    with get_db_cursor() as cur:
        cur.execute(query, params)
        if fetch:
            return cur.fetchall()
        return None


def execute_many(query: str, data: list):
    """
    Execute a query with multiple sets of parameters (batch insert).
    
    Args:
        query: SQL query string with placeholders
        data: List of tuples containing parameter values
    """
    with get_db_cursor() as cur:
        cur.executemany(query, data)


def close_pool():
    """
    Close all connections in the pool.
    Call this during Lambda cleanup if needed.
    """
    global _connection_pool
    if _connection_pool:
        _connection_pool.closeall()
        _connection_pool = None
        logger.info("Database connection pool closed")
