# InfraPulse — 3-Tier System Health & Service Monitoring Dashboard

A production-oriented DevOps project featuring a 3-tier monitoring application containerized with Docker and deployed using CI/CD, Infrastructure as Code (Terraform), Nginx + SSL, and Prometheus + Grafana.

## Architecture
- **Frontend:** HTML5/CSS/JS Dashboard served via `nginx:alpine` acting as a Reverse Proxy (`/api/` → Backend).
- **Backend:** Python FastAPI with `psutil` (live CPU, RAM, Disk, Uptime), `pymysql`, `requests` (live URL pinging), and `prometheus-client` (`/metrics`).
- **Database:** MySQL 8.0 with persistent Docker volumes (`mysql_data`) and healthchecks.

## Roadmap
- [x] **Phase 1:** 3-Tier Application (Frontend + FastAPI Backend + MySQL)
- [x] **Phase 2:** Production Dockerfiles (Layer Caching, Non-root User) & Docker Compose
- [ ] **Phase 3:** GitHub Actions CI/CD (Auto-build & Push to Docker Hub)
- [ ] **Phase 4:** AWS EC2 Provisioning with Terraform
- [ ] **Phase 5:** Production Deployment with Nginx Reverse Proxy & Let's Encrypt SSL
- [ ] **Phase 6:** Observability with Prometheus & Grafana

## Run Locally
```bash
git clone [https://github.com/](https://github.com/)<your-username>/infrapulse.git
cd infrapulse
docker compose up -d --build
# Open http://localhost:8080



