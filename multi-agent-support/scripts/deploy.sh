#!/bin/bash
set -e

REGION="us-east-1"
FUNCTION_NAME="multi-agent-support"
ROLE_NAME="lambda-bedrock-role"
TABLE_NAME="agent-conversations"
BUCKET_NAME="agentspro-support-frontend-$(aws sts get-caller-identity --query Account --output text)"

echo "=== Multi-Agent Support — Deploy ==="

# 1. Create DynamoDB table
echo "[1/6] Creating DynamoDB table..."
aws dynamodb create-table \
    --table-name $TABLE_NAME \
    --attribute-definitions AttributeName=session_id,AttributeType=S \
    --key-schema AttributeName=session_id,KeyType=HASH \
    --billing-mode PAY_PER_REQUEST \
    --region $REGION 2>/dev/null || echo "Table already exists"

# Enable TTL
aws dynamodb update-time-to-live \
    --table-name $TABLE_NAME \
    --time-to-live-specification Enabled=true,AttributeName=ttl \
    --region $REGION 2>/dev/null || true

# 2. Attach DynamoDB policy to Lambda role
echo "[2/6] Updating IAM role..."
aws iam attach-role-policy \
    --role-name $ROLE_NAME \
    --policy-arn arn:aws:iam::aws:policy/AmazonDynamoDBFullAccess 2>/dev/null || true

# 3. Package Lambda
echo "[3/6] Packaging Lambda function..."
cd "$(dirname "$0")/../backend"
rm -rf package agent.zip
pip install -r requirements.txt -t package/ --quiet 2>/dev/null
cp -r agents package/
cp -r rag package/
cp lambda_function.py package/
cd package && zip -r ../agent.zip . -q && cd ..
rm -rf package
echo "    Package size: $(du -h agent.zip | cut -f1)"

# 4. Deploy Lambda
echo "[4/6] Deploying Lambda..."
ROLE_ARN=$(aws iam get-role --role-name $ROLE_NAME --query Role.Arn --output text)

# Try to update, or create if doesn't exist
if aws lambda get-function --function-name $FUNCTION_NAME --region $REGION 2>/dev/null; then
    aws lambda update-function-code \
        --function-name $FUNCTION_NAME \
        --zip-file fileb://agent.zip \
        --region $REGION > /dev/null
else
    aws lambda create-function \
        --function-name $FUNCTION_NAME \
        --zip-file fileb://agent.zip \
        --handler lambda_function.lambda_handler \
        --runtime python3.12 \
        --role $ROLE_ARN \
        --timeout 120 \
        --memory-size 512 \
        --environment "Variables={HISTORY_TABLE=$TABLE_NAME}" \
        --region $REGION > /dev/null
fi

# Wait for Lambda to be active
echo "    Waiting for Lambda to be active..."
aws lambda wait function-active-v2 --function-name $FUNCTION_NAME --region $REGION

# 5. Create API Gateway (Lambda Function URL for simplicity)
echo "[5/6] Creating API endpoint..."
# Use Lambda Function URL (free, simpler than API Gateway)
FUNC_URL=$(aws lambda get-function-url-config --function-name $FUNCTION_NAME --region $REGION --query FunctionUrl --output text 2>/dev/null || echo "")

if [ -z "$FUNC_URL" ] || [ "$FUNC_URL" = "None" ]; then
    aws lambda add-permission \
        --function-name $FUNCTION_NAME \
        --statement-id FunctionURLAllowPublicAccess \
        --action lambda:InvokeFunctionUrl \
        --principal "*" \
        --function-url-auth-type NONE \
        --region $REGION > /dev/null 2>/dev/null || true

    FUNC_URL=$(aws lambda create-function-url-config \
        --function-name $FUNCTION_NAME \
        --auth-type NONE \
        --cors '{"AllowOrigins":["*"],"AllowMethods":["POST"],"AllowHeaders":["content-type"]}' \
        --region $REGION \
        --query FunctionUrl --output text)
fi

echo "    API URL: $FUNC_URL"

# 6. Deploy frontend to S3
echo "[6/6] Deploying frontend..."
aws s3 mb s3://$BUCKET_NAME --region $REGION 2>/dev/null || true

# Disable block public access
aws s3api put-public-access-block \
    --bucket $BUCKET_NAME \
    --public-access-block-configuration "BlockPublicAcls=false,IgnorePublicAcls=false,BlockPublicPolicy=false,RestrictPublicBuckets=false" 2>/dev/null || true

# Set bucket policy for public read
aws s3api put-bucket-policy --bucket $BUCKET_NAME --policy "{
    \"Version\": \"2012-10-17\",
    \"Statement\": [{
        \"Sid\": \"PublicReadGetObject\",
        \"Effect\": \"Allow\",
        \"Principal\": \"*\",
        \"Action\": \"s3:GetObject\",
        \"Resource\": \"arn:aws:s3:::$BUCKET_NAME/*\"
    }]
}" 2>/dev/null || true

# Enable static website hosting
aws s3 website s3://$BUCKET_NAME --index-document index.html --region $REGION

# Update API_URL in app.js and upload
cd "$(dirname "$0")/../frontend"
# Remove trailing slash from URL
CLEAN_URL=$(echo "$FUNC_URL" | sed 's:/*$::')
sed "s|const API_URL = window.API_URL || '';|const API_URL = '${CLEAN_URL}';|" app.js > app_deploy.js

aws s3 cp index.html s3://$BUCKET_NAME/ --content-type "text/html" --region $REGION
aws s3 cp styles.css s3://$BUCKET_NAME/ --content-type "text/css" --region $REGION
aws s3 cp app_deploy.js s3://$BUCKET_NAME/app.js --content-type "application/javascript" --region $REGION
rm app_deploy.js

WEBSITE_URL="http://$BUCKET_NAME.s3-website-$REGION.amazonaws.com"

echo ""
echo "=========================================="
echo "  ✅ Deploy complete!"
echo "=========================================="
echo ""
echo "  🌐 Frontend: $WEBSITE_URL"
echo "  🔗 API:      $FUNC_URL"
echo ""
echo "=========================================="
