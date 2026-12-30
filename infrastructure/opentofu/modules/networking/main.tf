resource "aws_vpc" "fcs_vpc" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = {
    Name        = "fcs-telemetry-vpc-${var.environment}"
    Environment = var.environment
    ManagedBy   = "OpenTofu"
    Project     = "FederatedCyberShield"
  }
}

resource "aws_subnet" "public" {
  count             = length(var.public_subnet_cidrs)
  vpc_id            = aws_vpc.fcs_vpc.id
  cidr_block        = var.public_subnet_cidrs[count.index]
  availability_zone = var.availability_zones[count.index]

  # Critical security setting: Do not assign public IPs automatically to instances
  map_public_ip_on_launch = false

  tags = {
    Name        = "fcs-public-subnet-${count.index}-${var.environment}"
    Environment = var.environment
    Tier        = "Ingress"
  }
}

resource "aws_subnet" "private" {
  count             = length(var.private_subnet_cidrs)
  vpc_id            = aws_vpc.fcs_vpc.id
  cidr_block        = var.private_subnet_cidrs[count.index]
  availability_zone = var.availability_zones[count.index]

  map_public_ip_on_launch = false

  tags = {
    Name        = "fcs-private-collector-subnet-${count.index}-${var.environment}"
    Environment = var.environment
    Tier        = "Processing"
  }
}

# Ingress Security Group: Bounded UDP port 2055 strictly to registered ISP subnets
resource "aws_security_group" "telemetry_ingress" {
  name        = "fcs-telemetry-ingress-sg-${var.environment}"
  description = "Allows UDP NetFlow/IPFIX from registered ISP CIDRs only; strictly no SSH or administrative ingress"
  vpc_id      = aws_vpc.fcs_vpc.id

  ingress {
    description = "IPFIX UDP telemetry from authorized rural ISP gateways"
    from_port   = 2055
    to_port     = 2055
    protocol    = "udp"
    cidr_blocks = var.allowed_isp_cidrs
  }

  egress {
    description = "Outbound egress restricted to VPC private endpoints"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = [var.vpc_cidr]
  }

  tags = {
    Name        = "fcs-telemetry-ingress-sg-${var.environment}"
    Environment = var.environment
    Policy      = "LeastPrivilege"
  }
}

variable "vpc_cidr" {
  description = "CIDR block for the FCS ingestion VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "environment" {
  description = "Deployment environment name (dev, staging, prod)"
  type        = string
  default     = "dev"
}

variable "availability_zones" {
  description = "List of availability zones for multi-AZ resilience"
  type        = list(string)
  default     = ["ap-south-1a", "ap-south-1b"]
}

variable "private_subnet_cidrs" {
  description = "CIDR blocks for private collector subnets"
  type        = list(string)
  default     = ["10.0.1.0/24", "10.0.2.0/24"]
}

variable "public_subnet_cidrs" {
  description = "CIDR blocks for public NLB ingress subnets"
  type        = list(string)
  default     = ["10.0.101.0/24", "10.0.102.0/24"]
}

variable "allowed_isp_cidrs" {
  description = "Authorized rural ISP egress IP ranges allowed to stream UDP telemetry"
  type        = list(string)
  default     = ["10.100.0.0/16"]
}

output "vpc_id" {
  description = "ID of the FCS Ingestion VPC"
  value       = aws_vpc.fcs_vpc.id
}

output "vpc_cidr" {
  description = "CIDR block of the VPC"
  value       = aws_vpc.fcs_vpc.cidr_block
}

output "private_subnet_ids" {
  description = "IDs of the private collector subnets"
  value       = aws_subnet.private[*].id
}

output "public_subnet_ids" {
  description = "IDs of the public NLB subnets"
  value       = aws_subnet.public[*].id
}

output "telemetry_ingress_sg_id" {
  description = "ID of the telemetry ingress security group"
  value       = aws_security_group.telemetry_ingress.id
}
