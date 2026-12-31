# Dedicated KMS Customer Managed Key per tenant to enforce cryptographic boundary
resource "aws_kms_key" "tenant_key" {
  for_each                = toset(var.tenant_ids)
  description             = "Dedicated cryptographic boundary KMS key for ${each.key} telemetry"
  deletion_window_in_days = 30
  enable_key_rotation     = true

  tags = {
    Name        = "fcs-kms-${each.key}-${var.environment}"
    TenantId    = each.key
    Environment = var.environment
    ManagedBy   = "OpenTofu"
  }
}

resource "aws_kms_alias" "tenant_key_alias" {
  for_each      = toset(var.tenant_ids)
  name          = "alias/fcs-${each.key}-${var.environment}"
  target_key_id = aws_kms_key.tenant_key[each.key].key_id
}

variable "tenant_ids" {
  description = "List of simulated tenant IDs to establish cryptographic KMS boundaries for"
  type        = list(string)
  default     = [
    "tenant-isp-alpha",
    "tenant-isp-beta",
    "tenant-isp-gamma",
    "tenant-isp-delta",
    "tenant-isp-epsilon",
    "tenant-isp-zeta",
    "tenant-isp-eta",
  ]
}

variable "environment" {
  description = "Environment identifier"
  type        = string
  default     = "dev"
}

output "tenant_kms_key_arns" {
  description = "Map of tenant_id to dedicated KMS Key ARN"
  value       = { for k, v in aws_kms_key.tenant_key : k => v.arn }
}

output "tenant_key_aliases" {
  description = "Map of tenant_id to KMS Key Alias name"
  value       = { for k, v in aws_kms_alias.tenant_key_alias : k => v.name }
}
