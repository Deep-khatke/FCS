resource "aws_kinesis_stream" "telemetry_stream" {
  name             = "${var.stream_name}-${var.environment}"
  shard_count      = var.shard_count
  retention_period = var.retention_period_hours

  shard_level_metrics = [
    "IncomingBytes",
    "IncomingRecords",
    "OutgoingBytes",
    "OutgoingRecords",
    "WriteProvisionedThroughputExceeded",
    "ReadProvisionedThroughputExceeded"
  ]

  # Enforce encryption at rest
  encryption_type = "KMS"
  kms_key_id      = var.kms_key_arn != null ? var.kms_key_arn : "alias/aws/kinesis"

  tags = {
    Name        = "${var.stream_name}-${var.environment}"
    Environment = var.environment
    ManagedBy   = "OpenTofu"
  }
}

variable "stream_name" {
  description = "Name of the Kinesis data stream"
  type        = string
  default     = "fcs-telemetry-stream"
}

variable "environment" {
  description = "Environment identifier"
  type        = string
  default     = "dev"
}

variable "shard_count" {
  description = "Number of shards for data streaming"
  type        = number
  default     = 2
}

variable "retention_period_hours" {
  description = "Data record retention period in hours"
  type        = number
  default     = 24
}

variable "kms_key_arn" {
  description = "KMS Key ARN for Kinesis server-side encryption"
  type        = string
  default     = null
}

output "stream_name" {
  description = "Name of the Kinesis telemetry stream"
  value       = aws_kinesis_stream.telemetry_stream.name
}

output "stream_arn" {
  description = "ARN of the Kinesis telemetry stream"
  value       = aws_kinesis_stream.telemetry_stream.arn
}
