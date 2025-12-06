"""
CSV Processor Handler
=====================
Lambda function triggered by S3 uploads to process user CSV files.
Parses CSV data, validates records, and stores them in PostgreSQL.
"""

import json
import csv
import io
import os
import uuid
import logging
import requests
from typing import List, Dict, Any
from urllib.parse import unquote_plus

from ..services.s3_service import download_file_content
from ..services.db_service import (
    bulk_insert_users,
    create_processing_log,
    update_processing_log
)

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# n8n webhook URL for triggering the matching workflow
N8N_WEBHOOK_URL = os.environ.get('N8N_WEBHOOK_URL', '')
N8N_WEBHOOK_SECRET = os.environ.get('N8N_WEBHOOK_SECRET', '')


def handler(event, context):
    """
    Lambda handler for processing uploaded CSV files.
    
    Triggered by S3 ObjectCreated events on the uploads/ prefix.
    
    Process:
        1. Extract S3 bucket and key from event
        2. Download CSV content
        3. Parse and validate CSV rows
        4. Batch insert valid users into database
        5. Trigger n8n matching workflow via webhook
    
    Returns:
        Processing result summary
    """
    logger.info(f"Received S3 event: {json.dumps(event)}")
    
    # Extract S3 event details
    try:
        record = event['Records'][0]
        bucket = record['s3']['bucket']['name']
        key = unquote_plus(record['s3']['object']['key'])
    except (KeyError, IndexError) as e:
        logger.error(f"Invalid S3 event structure: {e}")
        return {'statusCode': 400, 'body': 'Invalid event structure'}
    
    # Generate batch ID for tracking
    batch_id = str(uuid.uuid4())
    logger.info(f"Processing file: s3://{bucket}/{key}, batch_id: {batch_id}")
    
    # Create processing log entry
    try:
        create_processing_log(batch_id, key)
    except Exception as e:
        logger.warning(f"Failed to create processing log: {e}")
    
    try:
        # Download file content from S3
        content = download_file_content(bucket, key)
        
        # Parse CSV
        users, errors = parse_csv(content)
        
        total_rows = len(users) + len(errors)
        logger.info(f"Parsed {len(users)} valid users, {len(errors)} errors")
        
        if not users:
            update_processing_log(
                batch_id=batch_id,
                total_rows=total_rows,
                successful_rows=0,
                failed_rows=len(errors),
                status='completed',
                error_message='No valid users found in CSV'
            )
            return {
                'statusCode': 200,
                'body': json.dumps({
                    'message': 'No valid users found',
                    'errors': errors[:10]  # Return first 10 errors
                })
            }
        
        # Bulk insert users into database
        result = bulk_insert_users(users, batch_id)
        
        # Update processing log
        update_processing_log(
            batch_id=batch_id,
            total_rows=total_rows,
            successful_rows=result['inserted'] + result.get('updated', 0),
            failed_rows=len(errors),
            status='completed'
        )
        
        # Trigger n8n matching workflow
        webhook_result = trigger_matching_workflow(batch_id, len(users))
        
        response = {
            'statusCode': 200,
            'body': json.dumps({
                'message': 'CSV processed successfully',
                'batch_id': batch_id,
                'total_rows': total_rows,
                'inserted': result['inserted'],
                'updated': result.get('updated', 0),
                'failed': len(errors),
                'webhook_triggered': webhook_result
            })
        }
        
        logger.info(f"Processing complete: {response['body']}")
        return response
        
    except Exception as e:
        logger.error(f"Processing failed: {e}", exc_info=True)
        
        # Update processing log with error
        try:
            update_processing_log(
                batch_id=batch_id,
                total_rows=0,
                successful_rows=0,
                failed_rows=0,
                status='failed',
                error_message=str(e)
            )
        except Exception:
            pass
        
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': 'Processing failed',
                'message': str(e)
            })
        }


def parse_csv(content: str) -> tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    """
    Parse CSV content and validate each row.
    
    Expected columns: user_id, email, monthly_income, credit_score, employment_status, age
    
    Returns:
        Tuple of (valid_users, errors)
    """
    valid_users = []
    errors = []
    
    # Use StringIO to treat string content as a file
    csv_file = io.StringIO(content)
    reader = csv.DictReader(csv_file)
    
    # Required columns
    required_columns = {'user_id', 'email', 'monthly_income', 'credit_score', 'employment_status', 'age'}
    
    # Check if all required columns are present
    if reader.fieldnames:
        # Normalize column names (lowercase, strip whitespace)
        normalized_columns = {col.strip().lower() for col in reader.fieldnames}
        missing_columns = required_columns - normalized_columns
        
        if missing_columns:
            errors.append({
                'row': 0,
                'error': f'Missing required columns: {", ".join(missing_columns)}'
            })
            return [], errors
    
    for row_num, row in enumerate(reader, start=2):  # Start at 2 (1 is header)
        try:
            # Normalize keys
            normalized_row = {k.strip().lower(): v.strip() if v else '' for k, v in row.items()}
            
            # Validate and transform user data
            user = validate_user_row(normalized_row, row_num)
            if user:
                valid_users.append(user)
                
        except ValueError as e:
            errors.append({
                'row': row_num,
                'error': str(e),
                'data': row
            })
    
    return valid_users, errors


def validate_user_row(row: Dict[str, str], row_num: int) -> Dict[str, Any]:
    """
    Validate and transform a single CSV row.
    
    Raises:
        ValueError: If validation fails
    
    Returns:
        Validated user dictionary
    """
    user_id = row.get('user_id', '').strip()
    if not user_id:
        raise ValueError(f"Row {row_num}: user_id is required")
    
    email = row.get('email', '').strip()
    if not email or '@' not in email:
        raise ValueError(f"Row {row_num}: Invalid email address")
    
    # Parse numeric fields with validation
    try:
        monthly_income = float(row.get('monthly_income', 0) or 0)
        if monthly_income < 0:
            raise ValueError(f"Row {row_num}: monthly_income cannot be negative")
    except (ValueError, TypeError):
        raise ValueError(f"Row {row_num}: Invalid monthly_income value")
    
    try:
        credit_score = int(row.get('credit_score', 0) or 0)
        if not (0 <= credit_score <= 900):
            raise ValueError(f"Row {row_num}: credit_score must be between 0 and 900")
    except (ValueError, TypeError):
        raise ValueError(f"Row {row_num}: Invalid credit_score value")
    
    employment_status = row.get('employment_status', '').strip().lower()
    valid_statuses = {'salaried', 'self-employed', 'unemployed', 'retired', 'student'}
    if employment_status and employment_status not in valid_statuses:
        # Normalize common variations
        if employment_status in ['self employed', 'selfemployed']:
            employment_status = 'self-employed'
        elif employment_status not in valid_statuses:
            employment_status = 'other'
    
    try:
        age = int(row.get('age', 0) or 0)
        if not (0 <= age <= 150):
            raise ValueError(f"Row {row_num}: Invalid age value")
    except (ValueError, TypeError):
        raise ValueError(f"Row {row_num}: Invalid age value")
    
    return {
        'user_id': user_id,
        'email': email,
        'monthly_income': monthly_income,
        'credit_score': credit_score,
        'employment_status': employment_status,
        'age': age
    }


def trigger_matching_workflow(batch_id: str, user_count: int) -> bool:
    """
    Trigger the n8n matching workflow via webhook.
    
    Args:
        batch_id: The batch ID of processed users
        user_count: Number of users processed
    
    Returns:
        True if webhook was triggered successfully
    """
    if not N8N_WEBHOOK_URL:
        logger.warning("N8N_WEBHOOK_URL not configured, skipping webhook trigger")
        return False
    
    try:
        payload = {
            'event': 'csv_processed',
            'batch_id': batch_id,
            'user_count': user_count,
            'timestamp': str(uuid.uuid4())  # For idempotency
        }
        
        headers = {
            'Content-Type': 'application/json'
        }
        
        # Add webhook secret if configured
        if N8N_WEBHOOK_SECRET:
            headers['X-Webhook-Secret'] = N8N_WEBHOOK_SECRET
        
        response = requests.post(
            N8N_WEBHOOK_URL,
            json=payload,
            headers=headers,
            timeout=10
        )
        
        if response.status_code == 200:
            logger.info(f"Successfully triggered n8n webhook for batch {batch_id}")
            return True
        else:
            logger.warning(f"Webhook returned status {response.status_code}: {response.text}")
            return False
            
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to trigger n8n webhook: {e}")
        return False
