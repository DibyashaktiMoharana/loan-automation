import psycopg2
from dotenv import load_dotenv
import os

load_dotenv()

conn = psycopg2.connect(
    host=os.getenv('DB_HOST'),
    port=os.getenv('DB_PORT'),
    database=os.getenv('DB_NAME'),
    user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD')
)

cur = conn.cursor()

# Sample loan products
loan_products = [
    {
        'product_name': 'HDFC Personal Loan',
        'provider': 'HDFC Bank',
        'interest_rate_min': 10.5,
        'interest_rate_max': 15.0,
        'min_credit_score': 700,
        'max_credit_score': 900,
        'min_income': 25000,
        'max_income': 500000,
        'min_age': 21,
        'max_age': 60,
        'employment_types': ['salaried', 'self-employed'],
        'loan_amount_min': 50000,
        'loan_amount_max': 4000000,
        'special_conditions': 'Minimum 2 years work experience required',
        'source_url': 'https://www.hdfcbank.com/personal/loans/personal-loan'
    },
    {
        'product_name': 'ICICI Instant Personal Loan',
        'provider': 'ICICI Bank',
        'interest_rate_min': 10.75,
        'interest_rate_max': 19.0,
        'min_credit_score': 680,
        'max_credit_score': 900,
        'min_income': 20000,
        'max_income': 300000,
        'min_age': 23,
        'max_age': 58,
        'employment_types': ['salaried'],
        'loan_amount_min': 50000,
        'loan_amount_max': 2500000,
        'special_conditions': 'Salary account with ICICI preferred',
        'source_url': 'https://www.icicibank.com/personal-banking/loans/personal-loan'
    },
    {
        'product_name': 'SBI Xpress Credit',
        'provider': 'State Bank of India',
        'interest_rate_min': 11.0,
        'interest_rate_max': 14.0,
        'min_credit_score': 650,
        'max_credit_score': 900,
        'min_income': 15000,
        'max_income': 1000000,
        'min_age': 21,
        'max_age': 65,
        'employment_types': ['salaried', 'self-employed', 'retired'],
        'loan_amount_min': 25000,
        'loan_amount_max': 3500000,
        'special_conditions': 'No collateral required for loans up to 20 lakhs',
        'source_url': 'https://sbi.co.in/web/personal-banking/loans/personal-loans'
    },
    {
        'product_name': 'Axis Bank Personal Loan',
        'provider': 'Axis Bank',
        'interest_rate_min': 10.49,
        'interest_rate_max': 18.0,
        'min_credit_score': 720,
        'max_credit_score': 900,
        'min_income': 30000,
        'max_income': 500000,
        'min_age': 21,
        'max_age': 60,
        'employment_types': ['salaried'],
        'loan_amount_min': 100000,
        'loan_amount_max': 5000000,
        'special_conditions': 'Existing Axis Bank customers get preferential rates',
        'source_url': 'https://www.axisbank.com/retail/loans/personal-loan'
    },
    {
        'product_name': 'Bajaj Finserv Flexi Loan',
        'provider': 'Bajaj Finserv',
        'interest_rate_min': 11.0,
        'interest_rate_max': 16.0,
        'min_credit_score': 685,
        'max_credit_score': 900,
        'min_income': 25000,
        'max_income': 400000,
        'min_age': 24,
        'max_age': 58,
        'employment_types': ['salaried', 'self-employed'],
        'loan_amount_min': 100000,
        'loan_amount_max': 2500000,
        'special_conditions': 'Flexi facility allows withdrawal and repayment as needed',
        'source_url': 'https://www.bajajfinserv.in/personal-loan'
    }
]

# Insert loan products
for product in loan_products:
    cur.execute("""
        INSERT INTO loan_products 
        (product_name, provider, interest_rate_min, interest_rate_max, 
         min_credit_score, max_credit_score, min_income, max_income,
         min_age, max_age, employment_types, loan_amount_min, loan_amount_max,
         special_conditions, source_url, is_active, scraped_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, NOW())
        ON CONFLICT (product_name, provider) DO UPDATE SET
            interest_rate_min = EXCLUDED.interest_rate_min,
            interest_rate_max = EXCLUDED.interest_rate_max,
            updated_at = NOW()
    """, (
        product['product_name'],
        product['provider'],
        product['interest_rate_min'],
        product['interest_rate_max'],
        product['min_credit_score'],
        product['max_credit_score'],
        product['min_income'],
        product['max_income'],
        product['min_age'],
        product['max_age'],
        product['employment_types'],
        product['loan_amount_min'],
        product['loan_amount_max'],
        product['special_conditions'],
        product['source_url']
    ))

conn.commit()
print(f"✅ Inserted {len(loan_products)} loan products!")

# Verify
cur.execute("SELECT id, product_name, provider FROM loan_products")
for row in cur.fetchall():
    print(f"  - {row[0]}: {row[1]} ({row[2]})")

conn.close()
