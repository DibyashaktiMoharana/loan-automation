"""
S3 Service
==========
Utility functions for interacting with Amazon S3.
Handles presigned URL generation

 and file operations.
"""

import os
import uuid
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
import logging

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Get region
REGION = os.environ.get('AWS_REGION', 'ap-south-1')

# S3 Client with signature version for presigned URLs
# Use regional endpoint to avoid CORS issues
s3_client = boto3.client(
    's3',
    config=Config(
        signature_version='s3v4',
        s3={'addressing_style': 'virtual'}
    ),
    region_name=REGION,
    endpoint_url=f'https://s3.{REGION}.amazonaws.com'
)


def get_bucket_name() -> str:
    """Get the S3 bucket name from environment variables."""
    return os.environ.get('S3_BUCKET', 'loan-engine-uploads')


def generate_presigned_url(filename: str, expiration: int = 300) -> dict:
    """
    Generate a presigned URL for uploading a file to S3.
    
    Args:
        filename: Original filename (used for validation and key generation)
        expiration: URL expiration time in seconds (default: 5 minutes)
    
    Returns:
        Dictionary containing 'uploadUrl', 'key', and 'bucket'
    
    Raises:
        ValueError: If filename is invalid
        ClientError: If S3 operation fails
    """
    # Validate filename
    if not filename:
        raise ValueError("Filename is required")
    
    if not filename.lower().endswith('.csv'):
        raise ValueError("Only CSV files are allowed")
    
    # Sanitize filename
    safe_filename = "".join(c for c in filename if c.isalnum() or c in '._-')
    
    # Generate unique key with UUID prefix
    unique_id = str(uuid.uuid4())[:8]
    key = f"uploads/{unique_id}-{safe_filename}"
    
    bucket = get_bucket_name()
    
    try:
        # Generate presigned PUT URL
        presigned_url = s3_client.generate_presigned_url(
            'put_object',
            Params={
                'Bucket': bucket,
                'Key': key,
                'ContentType': 'text/csv'
            },
            ExpiresIn=expiration,
            HttpMethod='PUT'
        )
        
        logger.info(f"Generated presigned URL for key: {key}")
        
        return {
            'uploadUrl': presigned_url,
            'key': key,
            'bucket': bucket,
            'expiresIn': expiration
        }
        
    except ClientError as e:
        logger.error(f"Failed to generate presigned URL: {e}")
        raise


def download_file_content(bucket: str, key: str) -> str:
    """
    Download and return the content of a file from S3.
    
    Args:
        bucket: S3 bucket name
        key: Object key in the bucket
    
    Returns:
        File content as string
    """
    try:
        response = s3_client.get_object(Bucket=bucket, Key=key)
        content = response['Body'].read().decode('utf-8')
        logger.info(f"Downloaded file from s3://{bucket}/{key}")
        return content
        
    except ClientError as e:
        logger.error(f"Failed to download file from S3: {e}")
        raise


def delete_file(bucket: str, key: str) -> bool:
    """
    Delete a file from S3.
    
    Args:
        bucket: S3 bucket name
        key: Object key to delete
    
    Returns:
        True if successful
    """
    try:
        s3_client.delete_object(Bucket=bucket, Key=key)
        logger.info(f"Deleted file from s3://{bucket}/{key}")
        return True
        
    except ClientError as e:
        logger.error(f"Failed to delete file from S3: {e}")
        raise


def get_file_metadata(bucket: str, key: str) -> dict:
    """
    Get metadata about an S3 object.
    
    Returns:
        Dictionary with ContentLength, ContentType, LastModified
    """
    try:
        response = s3_client.head_object(Bucket=bucket, Key=key)
        return {
            'size': response['ContentLength'],
            'contentType': response['ContentType'],
            'lastModified': response['LastModified'].isoformat()
        }
        
    except ClientError as e:
        logger.error(f"Failed to get file metadata: {e}")
        raise
