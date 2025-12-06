"""
Generate Presigned URL Handler
==============================
Lambda function that generates presigned URLs for direct S3 uploads.
Exposed via API Gateway GET /upload-url
"""

import json
import logging
from ..services.s3_service import generate_presigned_url

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def handler(event, context):
    """
    Lambda handler for generating presigned upload URLs.
    
    Query Parameters:
        filename (required): Name of the file to upload
    
    Returns:
        200: JSON with uploadUrl, key, bucket
        400: Bad request (missing or invalid filename)
        500: Internal server error
    """
    logger.info(f"Received event: {json.dumps(event)}")
    
    # CORS headers for browser access
    headers = {
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Headers': 'Content-Type',
        'Access-Control-Allow-Methods': 'GET, OPTIONS',
        'Content-Type': 'application/json'
    }
    
    # Handle preflight OPTIONS request
    if event.get('httpMethod') == 'OPTIONS':
        return {
            'statusCode': 200,
            'headers': headers,
            'body': ''
        }
    
    try:
        # Extract filename from query parameters
        query_params = event.get('queryStringParameters') or {}
        filename = query_params.get('filename')
        
        if not filename:
            return {
                'statusCode': 400,
                'headers': headers,
                'body': json.dumps({
                    'error': 'Missing required parameter: filename',
                    'message': 'Please provide a filename query parameter'
                })
            }
        
        # Generate presigned URL
        result = generate_presigned_url(filename)
        
        logger.info(f"Generated presigned URL for file: {filename}")
        
        return {
            'statusCode': 200,
            'headers': headers,
            'body': json.dumps({
                'success': True,
                'data': result
            })
        }
        
    except ValueError as e:
        # Validation errors (e.g., non-CSV file)
        logger.warning(f"Validation error: {e}")
        return {
            'statusCode': 400,
            'headers': headers,
            'body': json.dumps({
                'error': 'Validation Error',
                'message': str(e)
            })
        }
        
    except Exception as e:
        # Unexpected errors
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return {
            'statusCode': 500,
            'headers': headers,
            'body': json.dumps({
                'error': 'Internal Server Error',
                'message': 'Failed to generate upload URL. Please try again.'
            })
        }
