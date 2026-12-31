terraform {
  required_version = ">= 1.9"
  required_providers {
    aws     = { source = "hashicorp/aws", version = "~> 6.0" }
    archive = { source = "hashicorp/archive", version = "~> 2.7" }
  }
}

locals {
  on_aws     = var.aws_profile != ""
  emulator   = local.on_aws ? null : "http://localhost:4566"
  region     = local.on_aws ? "us-east-2" : "us-east-1"
  account    = data.aws_caller_identity.current.account_id
  agencies   = toset(["dmv", "ssa", "studentaid", "va"])
  chat_model = "qwen.qwen3-32b-v1:0"
  domain_arn = aws_opensearch_domain.pages.arn
  search_url = "${local.on_aws ? "https" : "http"}://${aws_opensearch_domain.pages.endpoint}"
  # The API's own execution_arn has no account in it, because the provider is told not
  # to look the account up.
  api_arn = "arn:aws:execute-api:${local.region}:${local.account}:${aws_api_gateway_rest_api.main.id}"

  ingest_timeout = 60

  # The emulator has no model that makes vectors, so there they come from a model server.
  embedding = local.on_aws ? {
    EMBED_MODEL = "amazon.titan-embed-text-v2:0"
    VECTOR_SIZE = "1024"
    } : {
    EMBED_MODEL = "nomic-embed-text"
    EMBED_URL   = var.embed_url
    VECTOR_SIZE = "768"
  }
  embed_statements = local.on_aws ? [{
    Effect   = "Allow"
    Action   = "bedrock:InvokeModel"
    Resource = "arn:aws:bedrock:${local.region}::foundation-model/amazon.titan-embed-text-v2:0"
  }] : []

  environment = {
    ingest = merge(local.embedding, {
      BUCKET     = aws_s3_bucket.pages.id
      SEARCH_URL = local.search_url
    })
    answer = merge(local.embedding, {
      SEARCH_URL           = local.search_url
      CHAT_MODEL           = local.chat_model
      PROMPT               = "quote-after"
      LIMITS_TABLE         = aws_dynamodb_table.limits.name
      QUESTIONS_PER_MINUTE = var.questions_per_minute
      QUESTIONS_PER_DAY    = var.questions_per_day
    }, local.on_aws ? {} : { XRAY_DAEMON = "xray:2000" })
  }

  statements = {
    ingest = [
      {
        Effect   = "Allow"
        Action   = "s3:GetObject"
        Resource = "${aws_s3_bucket.pages.arn}/*"
      },
      {
        # Without this, reading a deleted page is refused instead of reported as missing.
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = aws_s3_bucket.pages.arn
      },
      {
        Effect   = "Allow"
        Action   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
        Resource = aws_sqs_queue.ingest.arn
      },
      {
        Effect   = "Allow"
        Action   = ["es:ESHttpPut", "es:ESHttpPost"]
        Resource = "${local.domain_arn}/*"
      },
    ]
    answer = [
      {
        Effect   = "Allow"
        Action   = "es:ESHttpPost"
        Resource = "${local.domain_arn}/passages/_search"
      },
      {
        Effect = "Allow"
        Action = "bedrock:InvokeModel"
        Resource = [
          "arn:aws:bedrock:${local.region}::foundation-model/${local.chat_model}",
          # What the emulator checks instead of the model.
          "arn:aws:bedrock:${local.region}:${local.account}:project/default",
        ]
      },
      {
        Effect   = "Allow"
        Action   = "dynamodb:UpdateItem"
        Resource = aws_dynamodb_table.limits.arn
      },
      {
        # X-Ray has no resource to name here.
        Effect   = "Allow"
        Action   = ["xray:PutTraceSegments", "xray:PutTelemetryRecords"]
        Resource = "*"
      },
    ]
  }
}

variable "aws_profile" {
  description = "AWS CLI profile to deploy with. Empty deploys to the local emulator."
  type        = string
  default     = ""
}

variable "embed_url" {
  description = "Model server that turns text into vectors."
  type        = string
  default     = "http://host.docker.internal:11434"
}

variable "questions_per_minute" {
  description = "How many questions each user can ask in a minute."
  type        = number
  default     = 10
}

variable "questions_per_day" {
  description = "How many questions everyone together can ask in a day."
  type        = number
  default     = 1000
}

variable "vercel_team" {
  description = "Vercel team whose docurag project may ask questions. Empty allows none."
  type        = string
  default     = ""
}

# Without a profile the keys and endpoints are fixed dummies, so an apply can only
# reach the emulator, whatever credentials the shell happens to hold.
provider "aws" {
  region                      = local.region
  profile                     = local.on_aws ? var.aws_profile : null
  access_key                  = local.on_aws ? null : "test"
  secret_key                  = local.on_aws ? null : "test"
  s3_use_path_style           = !local.on_aws
  skip_credentials_validation = !local.on_aws
  skip_metadata_api_check     = true
  skip_requesting_account_id  = !local.on_aws

  endpoints {
    apigateway = local.emulator
    dynamodb   = local.emulator
    iam        = local.emulator
    cloudwatch = local.emulator
    lambda     = local.emulator
    logs       = local.emulator
    opensearch = local.emulator
    s3         = local.emulator
    sns        = local.emulator
    sqs        = local.emulator
    sts        = local.emulator
  }
}

data "aws_caller_identity" "current" {}

# Pages: a bucket whose changes are queued for the ingest function.

resource "aws_s3_bucket" "pages" {
  # Bucket names are shared by every AWS customer, so there it carries the account.
  bucket        = local.on_aws ? "docurag-pages-${local.account}" : "docurag-pages"
  force_destroy = true
}

resource "aws_sqs_queue" "dead" {
  name                      = "docurag-ingest-dead"
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue" "ingest" {
  name = "docurag-ingest"
  # Six times the function timeout, the ratio AWS recommends, so a slow batch is not
  # handed to a second worker while the first is still running.
  visibility_timeout_seconds = 6 * local.ingest_timeout
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dead.arn
    maxReceiveCount     = 3
  })
}

resource "aws_sqs_queue_policy" "ingest" {
  queue_url = aws_sqs_queue.ingest.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "s3.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = aws_sqs_queue.ingest.arn
      Condition = { ArnEquals = { "aws:SourceArn" = aws_s3_bucket.pages.arn } }
    }]
  })
}

resource "aws_s3_bucket_notification" "pages" {
  bucket = aws_s3_bucket.pages.id
  queue {
    queue_arn     = aws_sqs_queue.ingest.arn
    events        = ["s3:ObjectCreated:*", "s3:ObjectRemoved:*"]
    filter_suffix = ".txt"
  }
  depends_on = [aws_sqs_queue_policy.ingest]
}

resource "aws_opensearch_domain" "pages" {
  domain_name    = "docurag"
  engine_version = "OpenSearch_3.5"

  cluster_config {
    instance_type  = "m7g.medium.search"
    instance_count = 1
  }
  ebs_options {
    ebs_enabled = true
    volume_size = 10
    volume_type = "gp3"
  }

  # The emulated domain only speaks plain HTTP.
  dynamic "domain_endpoint_options" {
    for_each = local.on_aws ? [1] : []
    content {
      enforce_https       = true
      tls_security_policy = "Policy-Min-TLS-1-2-PFS-2023-10"
    }
  }
  dynamic "encrypt_at_rest" {
    for_each = local.on_aws ? [1] : []
    content {
      enabled = true
    }
  }
  dynamic "node_to_node_encryption" {
    for_each = local.on_aws ? [1] : []
    content {
      enabled = true
    }
  }
}

resource "aws_dynamodb_table" "limits" {
  name         = "docurag-limits"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "user"
  range_key    = "minute"

  attribute {
    name = "user"
    type = "S"
  }
  attribute {
    name = "minute"
    type = "N"
  }
  ttl {
    attribute_name = "expires"
    enabled        = true
  }
}

# Functions, each with its own role that can reach only what it uses.

data "archive_file" "src" {
  type        = "zip"
  source_dir  = "${path.module}/build/package"
  output_path = "${path.module}/build/src.zip"
  excludes    = ["__pycache__"]
}

resource "aws_iam_role" "function" {
  for_each = local.environment
  name     = "docurag-${each.key}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_cloudwatch_log_group" "function" {
  for_each          = local.environment
  name              = "/aws/lambda/docurag-${each.key}"
  retention_in_days = 7
}

resource "aws_iam_role_policy" "function" {
  for_each = local.environment
  name     = "calls"
  role     = aws_iam_role.function[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(local.statements[each.key], local.embed_statements, [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.function[each.key].arn}:*"
    }])
  })
}

resource "aws_lambda_function" "function" {
  for_each         = local.environment
  function_name    = "docurag-${each.key}"
  role             = aws_iam_role.function[each.key].arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "${each.key}.handler"
  filename         = data.archive_file.src.output_path
  source_code_hash = data.archive_file.src.output_base64sha256
  memory_size      = 512
  # API Gateway gives up on an answer after 29 seconds.
  timeout = each.key == "ingest" ? local.ingest_timeout : 29

  environment {
    variables = each.value
  }

  tracing_config {
    mode = each.key == "answer" ? "Active" : "PassThrough"
  }

  depends_on = [aws_iam_role_policy.function]
}

resource "aws_lambda_event_source_mapping" "ingest" {
  event_source_arn        = aws_sqs_queue.ingest.arn
  function_name           = aws_lambda_function.function["ingest"].arn
  batch_size              = 5
  function_response_types = ["ReportBatchItemFailures"]
  scaling_config {
    maximum_concurrency = 2
  }
}

# The API. Each agency has a reader role, and IAM decides from the signed request
# whether that role may ask about the agency in the path. The web page's server on Vercel
# takes these roles with a short-lived token, so no AWS key is stored there.

resource "aws_iam_role" "reader" {
  for_each = local.agencies
  name     = "docurag-${each.key}-reader"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat([{
      Effect    = "Allow"
      Principal = { AWS = "arn:aws:iam::${local.account}:root" }
      Action    = "sts:AssumeRole"
      }], var.vercel_team == "" ? [] : [{
      Effect    = "Allow"
      Principal = { Federated = "arn:aws:iam::${local.account}:oidc-provider/oidc.vercel.com/${var.vercel_team}" }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = { StringEquals = {
        "oidc.vercel.com/${var.vercel_team}:aud" = "https://vercel.com/${var.vercel_team}"
        "oidc.vercel.com/${var.vercel_team}:sub" = "owner:${var.vercel_team}:project:docurag:environment:production"
      } }
    }])
  })
}

resource "aws_api_gateway_rest_api" "main" {
  name = "docurag"
}

resource "aws_api_gateway_rest_api_policy" "main" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [for agency in local.agencies : {
      Effect    = "Allow"
      Principal = { AWS = aws_iam_role.reader[agency].arn }
      Action    = "execute-api:Invoke"
      Resource  = "${local.api_arn}/live/POST/${agency}/answers"
    }]
  })
}

resource "aws_api_gateway_resource" "agency" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_rest_api.main.root_resource_id
  path_part   = "{agency}"
}

resource "aws_api_gateway_resource" "answers" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  parent_id   = aws_api_gateway_resource.agency.id
  path_part   = "answers"
}

resource "aws_api_gateway_method" "answers" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  resource_id   = aws_api_gateway_resource.answers.id
  http_method   = "POST"
  authorization = "AWS_IAM"
}

resource "aws_api_gateway_integration" "answers" {
  rest_api_id             = aws_api_gateway_rest_api.main.id
  resource_id             = aws_api_gateway_resource.answers.id
  http_method             = aws_api_gateway_method.answers.http_method
  type                    = "AWS_PROXY"
  integration_http_method = "POST"
  uri                     = aws_lambda_function.function["answer"].invoke_arn
}

resource "aws_api_gateway_deployment" "main" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  # A policy change only takes effect in a new deployment.
  triggers = {
    policy = aws_api_gateway_rest_api_policy.main.policy
  }
  lifecycle {
    create_before_destroy = true
  }
  depends_on = [aws_api_gateway_integration.answers]
}

resource "aws_api_gateway_stage" "live" {
  rest_api_id   = aws_api_gateway_rest_api.main.id
  deployment_id = aws_api_gateway_deployment.main.id
  stage_name    = "live"
}

# A ceiling for everyone together. The limit for each user is in the function.
resource "aws_api_gateway_method_settings" "all" {
  rest_api_id = aws_api_gateway_rest_api.main.id
  stage_name  = aws_api_gateway_stage.live.stage_name
  method_path = "*/*"
  settings {
    throttling_rate_limit  = 20
    throttling_burst_limit = 40
  }
}

resource "aws_lambda_permission" "api" {
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.function["answer"].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${local.api_arn}/live/POST/*/answers"
}

# Alarms. Each one notifies the alarms topic when it fires and when it clears.

resource "aws_sns_topic" "alarms" {
  name = "docurag-alarms"
}

resource "aws_cloudwatch_log_metric_filter" "failed" {
  name           = "failed-answers"
  log_group_name = aws_cloudwatch_log_group.function["answer"].name
  pattern        = "{ $.outcome = \"failed\" }"
  metric_transformation {
    namespace = "DocuRAG"
    name      = "FailedAnswers"
    value     = "1"
  }
}

resource "aws_cloudwatch_log_metric_filter" "milliseconds" {
  name           = "answer-milliseconds"
  log_group_name = aws_cloudwatch_log_group.function["answer"].name
  pattern        = "{ $.milliseconds = * }"
  metric_transformation {
    namespace = "DocuRAG"
    name      = "AnswerMilliseconds"
    value     = "$.milliseconds"
    unit      = "Milliseconds"
  }
}

locals {
  alarms = {
    failed-answers = {
      description = "The model, the search or the limit table is not responding."
      namespace   = "DocuRAG"
      metric      = "FailedAnswers"
      statistic   = "Sum"
      threshold   = 2
      dimensions  = {}
    }
    ingest-backlog = {
      description = "Changed pages are waiting too long to be indexed."
      namespace   = "AWS/SQS"
      metric      = "ApproximateNumberOfMessagesVisible"
      statistic   = "Maximum"
      threshold   = 1000
      dimensions  = { QueueName = aws_sqs_queue.ingest.name }
    }
    ingest-dead-letters = {
      description = "A page failed to index three times and needs a person."
      namespace   = "AWS/SQS"
      metric      = "ApproximateNumberOfMessagesVisible"
      statistic   = "Maximum"
      threshold   = 0
      dimensions  = { QueueName = aws_sqs_queue.dead.name }
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "main" {
  for_each            = local.alarms
  alarm_name          = "docurag-${each.key}"
  alarm_description   = each.value.description
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  dimensions          = each.value.dimensions
  statistic           = each.value.statistic
  period              = 60
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = each.value.threshold
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
  ok_actions          = [aws_sns_topic.alarms.arn]
}

resource "aws_cloudwatch_metric_alarm" "slow_answers" {
  alarm_name          = "docurag-slow-answers"
  alarm_description   = "One answer in twenty takes longer than 15 seconds."
  namespace           = "DocuRAG"
  metric_name         = "AnswerMilliseconds"
  extended_statistic  = "p95"
  period              = 60
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = 15000
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
  ok_actions          = [aws_sns_topic.alarms.arn]
}

output "api_url" {
  value = "${local.on_aws ? "https://${aws_api_gateway_rest_api.main.id}.execute-api.${local.region}.amazonaws.com" : "http://localhost:4566/execute-api/${aws_api_gateway_rest_api.main.id}"}/live"
}
