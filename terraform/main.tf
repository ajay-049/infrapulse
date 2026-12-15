terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = "ap-south-1"
}

variable "admin_cidr" {
  description = "Admin IPv4 CIDR allowed to SSH into the EC2 instance"
  type        = string
  default     = "203.0.113.10/32"
}

# 1. Dynamically fetch latest Ubuntu 24.04 LTS AMI
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical (Official Ubuntu)

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}

# 2. Upload your WSL2 SSH public key to AWS
resource "aws_key_pair" "infrapulse_key" {
  key_name   = "infrapulse-key"
  public_key = file("~/.ssh/id_ed25519.pub")
}

# 3. Firewall (Security Group)
resource "aws_security_group" "infrapulse_sg" {
  name        = "infrapulse-sg"
  description = "Allow restricted SSH plus public HTTP and HTTPS for InfraPulse"

  ingress {
    description = "SSH from admin IP only"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.admin_cidr]
  }

  ingress {
    description = "HTTP"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "HTTPS"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "Allow outbound HTTPS/DNS for Docker Hub pulls and endpoint monitoring"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# 4. EC2 Instance with IMDSv2, encrypted root EBS, and auto-install script
resource "aws_instance" "infrapulse_server" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = "t3.micro"
  key_name               = aws_key_pair.infrapulse_key.key_name
  vpc_security_group_ids = [aws_security_group.infrapulse_sg.id]

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  root_block_device {
    encrypted = true
  }

  user_data = <<-EOT
              #!/bin/bash
              apt-get update -y
              apt-get install -y docker.io docker-compose-v2 nginx certbot python3-certbot-nginx
              systemctl enable --now docker
              usermod -aG docker ubuntu
              EOT

  tags = {
    Name = "InfraPulse-Prod"
  }
}

# 5. Print the EC2 Public IP after creation
output "ec2_public_ip" {
  value = aws_instance.infrapulse_server.public_ip
}
