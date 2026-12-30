# CloudWatch Log Group for Security Audit & Ingestion Trails
resource "aws_cloudwatch_log_group" "security_audit_log_group" {
  name              = "/fcs/security/audit-trail-${var.environment}"
  retention_in_days = var.retention_days
  kms_key_id        = var.kms_key_arn

  tags = {
    Environment = var.environment
    Service     = "SecurityLogging"
    ManagedBy   = "OpenTofu"
  }
}

resource "aws_cloudwatch_log_group" "collector_application_logs" {
  name              = "/fcs/services/telemetry-collector-${var.environment}"
  retention_in_days = 30
  kms_key_id        = var.kms_key_arn

  tags = {
    Environment = var.environment
    Service     = "CollectorApp"
  }
}

variable "environment" {
  description = "Environment identifier"
  type        = string
  default     = "dev"
}

variable "retention_days" {
  description = "Log retention period in days"
  type        = number
  default     = 365
}

variable "kms_key_arn" {
  description = "KMS Key ARN for log encryption"
  type        = string
  default     = null
}

output "security_audit_log_group_arn" {
  description = "ARN of the security audit log group"
  value       = aws_cloudwatch_log_group.security_audit_log_group.arn
}

output "collector_log_group_arn" {
  description = "ARN of the collector application log group"
  value       = aws_cloudwatch_log_group.collector_application_logs.arn
}
