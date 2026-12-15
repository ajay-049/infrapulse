# InfraPulse — 3-Tier System Health & Service Monitoring Dashboard

**Live Production:** [https://status.pdfora.com](https://status.pdfora.com)

A production-oriented DevOps project featuring a containerized 3-tier monitoring application deployed on AWS EC2 using Terraform (IaC), Dual CI/CD Pipelines (Jenkins + GitHub Actions), Host Nginx Reverse Proxy with Let's Encrypt SSL, and Prometheus metrics exposure.

## Architecture

```text
Developer (git push)
       │
       ▼
GitHub Repository (ajay-049/infrapulse)
       │
       ├──► Jenkins Declarative Pipeline (GitHub Webhook Auto-Trigger) ──┐
       └──► GitHub Actions Workflow (Manual Dispatch) ───────────────────┼──► Docker Hub
                                                                         │
Terraform (AWS ap-south-1) ──► EC2 t3.micro (Ubuntu + 2GB Swap) ◄────────┘
                                     │
                                     ▼
                        Host Nginx (HTTPS :443 / SSL)
                                     │
                                     ▼
                    Frontend Container (nginx:alpine :8080)
                       ├──► Static Dashboard (HTML/CSS/JS)
                       └──► /api/* ──► Backend Container (FastAPI :8000)
                                              ├──► /metrics (Prometheus)
                                              └──► Database Container (MySQL 8.0)
```

- **Frontend:** HTML5/CSS/JS Dashboard served via `nginx:alpine` acting as a Reverse Proxy (`/api/` → Backend).
- **Backend:** Python FastAPI with `psutil` (live CPU, RAM, Disk, Uptime), `pymysql`, `requests` (live URL pinging), and `prometheus-client` (`/metrics`).
- **Database:** MySQL 8.0 with persistent Docker volumes (`mysql_data`) and healthchecks.
- **Infrastructure as Code:** Terraform (`terraform/main.tf`) provisioning AWS EC2 (`ap-south-1`), Security Groups, SSH Key Pair, and automated Docker bootstrap (`user_data`).
- **CI/CD Pipelines:**
  - **Jenkins (`Jenkinsfile`):** Declarative pipeline triggered automatically via GitHub Webhooks to build multi-tagged images (`:latest` & `:jenkins-<BUILD_NUMBER>`), push to Docker Hub, and deploy over SSH to EC2.
  - **GitHub Actions (`.github/workflows/ci.yml`):** Automated Docker build, push, and SSH deployment workflow (`workflow_dispatch`).
- **Security & Networking:** Loopback container port binding (`127.0.0.1:8080`), Host Nginx reverse proxy, and Let's Encrypt TLS/SSL via Certbot.

## Repository Structure

```text
infrapulse/
├── backend/                  # FastAPI REST API, live metrics & /metrics endpoint
├── frontend/                 # Web UI & internal Nginx reverse proxy config
├── terraform/                # AWS EC2, Security Group & Key Pair provisioning
├── .github/workflows/ci.yml  # GitHub Actions CI/CD workflow
├── docker-compose.yml        # Local development stack
├── docker-compose.prod.yml   # Production stack pulling Docker Hub images
└── Jenkinsfile               # Declarative Jenkins CI/CD pipeline
```

## Roadmap

- [x] **Phase 1:** 3-Tier Application (Frontend + FastAPI Backend + MySQL)
- [x] **Phase 2:** Production Dockerfiles (Layer Caching, Non-root User) & Docker Compose
- [x] **Phase 3:** AWS EC2 Provisioning with Terraform
- [x] **Phase 4:** Dual CI/CD Pipelines (GitHub Actions & Jenkins Webhook Auto-Deploy)
- [x] **Phase 5:** Production Deployment (`status.pdfora.com`) with Host Nginx Reverse Proxy & Let's Encrypt SSL
- [x] **Phase 6:** Observability with Prometheus & Grafana

## Run Locally

```bash
git clone [https://github.com/ajay-049/infrapulse.git](https://github.com/ajay-049/infrapulse.git)
cd infrapulse
docker compose up -d --build
# Open http://localhost:8080
```

## Provision & Deploy (Production)

```bash
# 1. Provision AWS Infrastructure
cd terraform
terraform init
terraform apply

# 2. Automated Deployment
# Any push to `main` triggers the Jenkins Webhook pipeline to build,
# push to Docker Hub, and update containers on EC2 via docker-compose.prod.yml.
```