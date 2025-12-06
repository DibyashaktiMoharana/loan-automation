# Loan Eligibility Engine

An automated loan matching system that processes user CSV uploads, matches users with suitable loan products using AI, and sends email notifications. Built with AWS Lambda, RDS PostgreSQL, n8n workflows, and AWS SES.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              LOAN ELIGIBILITY ENGINE                           │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                 │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────────┐    ┌─────────────┐ │
│  │  Frontend   │───▶│  API Gateway │───▶│ Lambda: Presign │───▶│   S3 Bucket │ │
│  │  (HTML/JS)  │    │              │    │     URL         │    │ (CSV Upload)│ │
│  └─────────────┘    └─────────────┘    └─────────────────┘    └──────┬──────┘ │
│                                                                       │        │
│                                           S3 Event Trigger ◀──────────┘        │
│                                                   │                            │
│                                                   ▼                            │
│                     ┌─────────────────────────────────────────┐                │
│                     │      Lambda: CSV Processor              │                │
│                     │  - Parse CSV                            │                │
│                     │  - Store users in RDS                   │                │
│                     │  - Trigger n8n webhook                  │                │
│                     └───────────────────┬─────────────────────┘                │
│                                         │                                      │
│                                         ▼                                      │
│  ┌─────────────────────────────────────────────────────────────────────────┐   │
│  │                       n8n Workflows (Hosted on Render)                 │   │
│  │  ┌────────────────┐  ┌────────────────┐  ┌────────────────────────┐   │   │
│  │  │ Workflow A:    │  │ Workflow B:    │  │ Workflow C:            │   │   │
│  │  │ Loan Discovery │  │ User-Loan      │  │ Email Notification     │   │   │
│  │  │ (Web Scraper)  │  │ Matching       │  │ (AWS SES via HTTP)     │   │   │
│  │  └────────────────┘  └────────────────┘  └────────────────────────┘   │   │
│  └─────────────────────────────────────────────────────────────────────────┘   │
│                                         │                                      │
│                     ┌───────────────────┴───────────────────┐                  │
│                     │         RDS PostgreSQL               │                  │
│                     │  Tables: users, loan_products,       │                  │
│                     │          matches, processing_logs    │                  │
│                     └───────────────────────────────────────┘                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

## Prerequisites

- **AWS Account** with Free Tier access
  - **IAM Permissions**: Ensure your IAM user has `AdministratorAccess` or full permissions for S3, Lambda, RDS, IAM, and API Gateway.
- **Docker Desktop** (for local n8n testing)
- **Node.js 18+** and npm
- **Python 3.9+**
- **Serverless Framework** (`npm install -g serverless`)
- **AWS CLI** ([Download](https://aws.amazon.com/cli/))
- **Git**

> **VPN Warning**: If you are using a VPN, you may encounter connection timeouts when connecting to RDS or deploying to AWS. Disable VPN if you face connectivity issues.

---

## Setup Guide

### Step 1: Clone & Install Dependencies

```bash
cd loan-eligibility-engine/backend
npm install
pip install -r requirements.txt
```

### Step 2: AWS CLI Configuration

```bash
aws configure
# Enter:
# - AWS Access Key ID
# - AWS Secret Access Key  
# - Default region: ap-south-1
# - Default output format: json
```

### Step 3: RDS PostgreSQL Setup

1. **Create RDS Instance** (AWS Console -> RDS -> Create Database):
   - Engine: **PostgreSQL 15+**
   - Template: **Free Tier**
   - DB identifier: `loan-engine-db`
   - Master username: `postgres`
   - Enable **Public access: Yes**

2. **Configure Security Group**:
   - Add inbound rule: PostgreSQL (5432) from `0.0.0.0/0`

3. **Disable SSL Enforcement** (required for n8n connection):
   ```bash
   # Create parameter group
   aws rds create-db-parameter-group \
     --db-parameter-group-name loan-engine-params \
     --db-parameter-group-family postgres17 \
     --description "Custom parameters for loan engine"

   # Disable forced SSL
   aws rds modify-db-parameter-group \
     --db-parameter-group-name loan-engine-params \
     --parameters "ParameterName=rds.force_ssl,ParameterValue=0,ApplyMethod=pending-reboot"

   # Apply to database and reboot
   aws rds modify-db-instance \
     --db-instance-identifier loan-engine-db \
     --db-parameter-group-name loan-engine-params \
     --apply-immediately

   aws rds reboot-db-instance --db-instance-identifier loan-engine-db
   ```

4. **Initialize Database Schema**:
   ```bash
   cd backend
   python init_schema.py
   ```

### Step 4: AWS SES Configuration

1. **Verify Email Addresses** (required for sandbox mode):
   ```bash
   aws ses verify-email-identity --email-address your-sender@email.com --region ap-south-1
   aws ses verify-email-identity --email-address recipient@email.com --region ap-south-1
   ```
   > **IMPORTANT**: In SES sandbox mode, you can ONLY send to verified emails!

2. **Check Verification Status**:
   ```bash
   aws ses list-identities --region ap-south-1
   ```

### Step 5: Deploy Lambda Backend

```bash
cd backend

# Configure environment
cp .env.example .env
# Edit .env with your RDS credentials

# Deploy
serverless deploy --stage dev
```

### Step 6: Dependency Management (Python)

**Standard Dependencies**:
Add pure Python packages to `backend/requirements.txt`. These are automatically handled by Serverless.

**Binary Dependencies (e.g., psycopg2, numpy)**:
AWS Lambda runs on Amazon Linux, so Windows/Mac binaries won't work. We use a **Lambda Layer** for these.

**To Rebuild the Layer (if you deleted `backend/layer/`):**
```bash
cd backend
mkdir -p layer/python
pip install psycopg2-binary \
  --target layer/python \
  --platform manylinux2014_x86_64 \
  --only-binary=:all: \
  --python-version 3.9
```

### Step 7: Configure S3 CORS

```bash
aws s3api put-bucket-cors \
  --bucket YOUR-BUCKET-NAME \
  --cors-configuration '{
    "CORSRules": [{
      "AllowedHeaders": ["*"],
      "AllowedMethods": ["GET","PUT","POST","HEAD","DELETE"],
      "AllowedOrigins": ["*"],
      "ExposeHeaders": ["ETag"],
      "MaxAgeSeconds": 3000
    }]
  }' \
  --region ap-south-1
```

### Step 8: Frontend Configuration

1. **Get API Gateway URL**: After `serverless deploy`, copy the endpoint URL (e.g., `https://xyz.execute-api.ap-south-1.amazonaws.com/dev`).
2. **Update Frontend Code**:
   Open `frontend/index.html` and update the `API_BASE_URL` constant:
   ```javascript
   // frontend/index.html line 307
   const API_BASE_URL = "https://your-api-id.execute-api.ap-south-1.amazonaws.com/dev";
   ```

### Step 9: n8n Deployment (Render.com)

1. Create account at **https://render.com**
2. New -> Web Service -> Deploy existing image
3. Image: `docker.n8n.io/n8nio/n8n`
4. Environment Variables:
   - `N8N_HOST`: `0.0.0.0`
   - `N8N_PORT`: `5678`
   - `N8N_ENCRYPTION_KEY`: `your-32-char-secret`
5. Port: `5678`

### Step 10: n8n Workflow Configuration

1. **Create Credentials** in n8n:
   - **PostgreSQL**: Host, Port, Database, User, Password
   - **AWS (IAM)**: Access Key, Secret Key, Region
   - **Google Gemini API**: API Key

2. **Import Workflows** from `n8n/workflows/`:
   - `Workflow A - Loan Product Discovery.json`
   - `Workflow B - User-Loan Matching.json`
   - `Workflow C - User Notification.json`

3. **Activate all workflows**

> **Note on Webhooks**: n8n uses different URLs for testing vs production.
> - **Test**: `https://your-n8n.onrender.com/webhook-test/...` (requires UI to be open)
> - **Production**: `https://your-n8n.onrender.com/webhook/...` (runs automatically)
> - Ensure your Lambda uses the **Production** URL.

---

## Known Bugs & Solutions

### Bug 1: RDS SSL Connection Failure

**Problem**: Connection fails with `no pg_hba.conf entry for host` or SSL certificate errors.

**Root Cause**: RDS has `rds.force_ssl=1` by default, but local tools may not have proper SSL certificates.

**Solution**:
```bash
# Create custom parameter group and disable forced SSL
aws rds create-db-parameter-group \
  --db-parameter-group-name loan-engine-params \
  --db-parameter-group-family postgres17 \
  --description "Custom parameters"

aws rds modify-db-parameter-group \
  --db-parameter-group-name loan-engine-params \
  --parameters "ParameterName=rds.force_ssl,ParameterValue=0,ApplyMethod=pending-reboot"

aws rds modify-db-instance \
  --db-instance-identifier loan-engine-db \
  --db-parameter-group-name loan-engine-params \
  --apply-immediately

aws rds reboot-db-instance --db-instance-identifier loan-engine-db
```

---

### Bug 2: Lambda psycopg2 Import Error

**Problem**: Lambda fails with `AttributeError: module 'os' has no attribute 'add_dll_directory'`

**Root Cause**: psycopg2 was installed on Windows but Lambda runs on Linux. Windows binaries don't work on Lambda.

**Solution**:
1. Create a Lambda layer with Linux-compiled psycopg2:
   ```bash
   pip install psycopg2-binary \
     --target layer/python \
     --platform manylinux2014_x86_64 \
     --only-binary=:all: \
     --python-version 3.9
   ```

2. Add layer to `serverless.yml`:
   ```yaml
   layers:
     psycopg2Layer:
       path: layer
       compatibleRuntimes:
         - python3.9
   
   functions:
     csvProcessor:
       layers:
         - !Ref Psycopg2LayerLambdaLayer
   ```

---

### Bug 3: n8n AWS SES Node Whitespace Error

**Problem**: SES node fails with `Local address contains control or whitespace` even with correct email.

**Root Cause**: This is a **bug in n8n's AWS SES node** that introduces hidden characters in the From Email field.

**Solution**: Replace the AWS SES node with an **HTTP Request** node calling SES API directly:

**HTTP Request Node Configuration**:
- **Method**: `POST`
- **URL**: `https://email.ap-south-1.amazonaws.com`
- **Authentication**: Predefined Credential Type -> AWS
- **Send Body**: ON
- **Body Content Type**: `Form Urlencoded`
- **Body Parameters**:
  | Name | Value |
  |------|-------|
  | `Action` | `SendEmail` |
  | `Source` | `your-verified-email@gmail.com` |
  | `Destination.ToAddresses.member.1` | `{{ $json.email }}` |
  | `Message.Subject.Data` | `{{ $json.subject }}` |
  | `Message.Body.Text.Data` | `{{ $json.body }}` |

---

### Bug 4: AWS SES Sandbox Mode - Emails Not Delivered

**Problem**: Emails sent successfully (MessageId returned) but recipient never receives them.

**Root Cause**: SES sandbox mode only delivers to **verified email addresses**.

**Solution**:
1. Verify ALL recipient emails:
   ```bash
   aws ses verify-email-identity --email-address recipient@email.com --region ap-south-1
   ```

2. Click verification link in email

3. For production, request SES production access from AWS Console

**Check SES Quota**:
```bash
aws ses get-send-quota --region ap-south-1
# Max24HourSend: 200, MaxSendRate: 1/sec (sandbox limits)
```

---

### Bug 5: S3 CORS Preflight Failure

**Problem**: Frontend upload fails with CORS error, even with CORS configured.

**Root Cause**: 
1. S3 presigned URL missing region in endpoint
2. CORS preflight cached by browser

**Solution**:
1. Fix S3 client to use regional endpoint:
   ```python
   s3_client = boto3.client(
       's3',
       region_name=os.environ.get('AWS_REGION', 'ap-south-1'),
       config=boto3.session.Config(s3={'addressing_style': 'path'})
   )
   ```

2. Add GitHub Pages origin to S3 CORS:
   ```json
   {
     "CORSRules": [{
       "AllowedOrigins": ["https://yourusername.github.io", "*"],
       "AllowedMethods": ["GET", "PUT", "POST", "HEAD"],
       "AllowedHeaders": ["*"],
       "MaxAgeSeconds": 3000
     }]
   }
   ```

3. Hard refresh browser: `Ctrl+Shift+R`

---

### Bug 6: Workflow B Stage 1 Returns Empty

**Problem**: "Stage 1: Rule-Based Pre-Filter" outputs 0 items, Stage 2 never runs.

**Root Cause**: Dual-input Code node can't access both data sources when connected incorrectly.

**Solution**:
1. Add a **Merge** node (mode: "Append") between database queries and Stage 1
2. Connect:

```mermaid
graph TD
    A[Webhook] --> B[Get Users from Batch]
    A --> C[Get Active Loan Products]
    B --> D[Merge]
    C --> D
    D --> E[Stage 1]
```

3. Update Stage 1 code to separate merged data:
   ```javascript
   const allData = $input.all().map(item => item.json);
   const users = allData.filter(item => item.user_id && item.email);
   const products = allData.filter(item => item.product_name);
   ```

---

### Bug 7: Gemini API Header Auth Configuration

**Problem**: HTTP Request node for Gemini API fails with authentication error.

**Root Cause**: Incorrect credential type or API key format.

**Solution**: 
1. Create **Header Auth** credential:
   - **Name**: `x-goog-api-key`
   - **Value**: `AIzaSy...` (your Gemini API key)

2. In HTTP Request node:
   - **Authentication**: Predefined Credential Type -> Header Auth

Alternatively, use native **Google Gemini Chat Model** node if available.

---

### Bug 8: Mark as Notified Query Column Mismatch

**Problem**: UPDATE query fails because column name `match_id` doesn't exist.

**Root Cause**: SELECT query aliases `id` as `match_id`, but actual column is `id`.

**Solution**:
```sql
-- Wrong
UPDATE matches SET notification_sent = TRUE WHERE match_id IN (...)

-- Correct
UPDATE matches SET notification_sent = TRUE WHERE id IN (...)
```

---

### Bug 9: Loan Product Discovery Blocked by Anti-Bot

**Problem**: `Workflow A` fails at "Fetch Bankrate" node with `403 Forbidden` or CAPTCHA challenge.

**Root Cause**: Financial websites like Bankrate and NerdWallet have strong anti-bot protections (Cloudflare/Akamai) that block automated requests from data center IPs (like Render).

**Status**: **UNSOLVED**.

**Workaround (Manual)**:
- Manually download the HTML page from the browser.
- Use a "Read Binary File" node in n8n (local) to process it.
- OR: Use a paid residential proxy service (e.g., Bright Data, Smartproxy) to bypass IP blocks.

---

## Project Structure

```
loan-eligibility-engine/
├── backend/
│   ├── src/
│   │   ├── handlers/
│   │   │   ├── generate_presigned_url.py
│   │   │   └── csv_processor.py
│   │   ├── services/
│   │   │   ├── db_service.py
│   │   │   └── s3_service.py
│   │   └── utils/
│   │       └── db_connection.py
│   ├── layer/                    # Lambda layer for psycopg2
│   ├── serverless.yml
│   ├── requirements.txt
│   └── .env.example
├── n8n/
│   ├── docker-compose.yml
│   ├── .env.example
│   └── workflows/
│       ├── Workflow A - Loan Product Discovery.json
│       ├── Workflow B - User-Loan Matching.json
│       └── Workflow C - User Notification.json
├── frontend/
│   └── index.html
├── scripts/
│   └── init_db.sql
└── test_data/
    └── sample_users.csv
```

---

## Testing the Full Flow

1. **Seed Loan Products**:
   ```bash
   cd backend
   python seed_loan_products.py
   ```

2. **Open Frontend** (or deploy to GitHub Pages)

3. **Upload Test CSV**:
   ```csv
   user_id,email,monthly_income,credit_score,employment_status,age
   USR001,verified@email.com,75000,720,salaried,28
   ```

4. **Monitor Lambda Logs**:
   ```bash
   aws logs tail /aws/lambda/loan-eligibility-engine-dev-csvProcessor --since 5m
   ```

5. **Check n8n Executions** at your Render URL

6. **Check Email Inbox** (and spam folder)

---

## Environment Variables

### Backend (.env)
```env
DB_HOST=loan-engine-db.xxxxx.ap-south-1.rds.amazonaws.com
DB_PORT=5432
DB_NAME=postgres
DB_USER=postgres
DB_PASSWORD=your-password
N8N_WEBHOOK_URL=https://your-n8n.onrender.com/webhook/match-users
AWS_REGION=ap-south-1
```

### n8n (Render)
```env
N8N_HOST=0.0.0.0
N8N_PORT=5678
N8N_PROTOCOL=https
N8N_ENCRYPTION_KEY=your-32-character-secret-key
```

---

## Workflow Summary

| Workflow | Purpose | Trigger |
|----------|---------|---------|
| **A - Discovery** | Scrape loan products from bank websites | Scheduled (daily) |
| **B - Matching** | Match users with loan products using 3-stage filtering | Webhook from Lambda |
| **C - Notification** | Send email notifications via AWS SES | Called by Workflow B |

### 3-Stage Matching Pipeline
1. **Stage 1**: SQL pre-filter (credit score, income, age, employment type)
2. **Stage 2**: JavaScript logic filter (complex business rules)
3. **Stage 3**: AI evaluation via Gemini API (for special conditions)

### Notification Logic
- **Wait Node**: Workflow C includes a 2-second wait between emails to respect AWS SES sandbox rate limits (1 email/sec).

---

## Support

For issues, check the [Known Bugs](#-known-bugs--solutions) section first. Most problems have documented solutions based on actual debugging during development.
