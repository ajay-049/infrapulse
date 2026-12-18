cd ~/infrapulse

cat <<'README_EOF' > README.md
# InfraPulse — 3-Tier System Health & Service Monitoring Dashboard

**Live Production:** [https://status.pdfora.com](https://status.pdfora.com)

A production-oriented DevOps & DevSecOps project featuring a containerized 3-tier monitoring application deployed on AWS EC2 using Terraform (IaC), Dual CI/CD Pipelines (Jenkins + GitHub Actions), an automated 5-gate DevSecOps security pipeline (Trivy, Bandit SAST, CycloneDX SBOM), Host Nginx Reverse Proxy with Let's Encrypt SSL, and Prometheus `/metrics` exposure.

## Architecture

```text
Developer (git push)
       │
       ▼
GitHub Repository (ajay-049/infrapulse)
       │
       ├──► DevSecOps Workflow (.github/workflows/devsecops.yml)
       │       [Trivy fs/IaC → Bandit SAST → Hardened Build → Trivy Image → CycloneDX SBOM]
       │
       ├──► Jenkins Declarative Pipeline (GitHub Webhook Auto-Trigger) ──┐
       └──► GitHub Actions Workflow (ci.yml, Manual Dispatch) ───────────┼──► Docker Hub
                                                                         │
Terraform (AWS ap-south-1, IMDSv2, Encrypted EBS, admin_cidr SSH)        │
       └──► EC2 t3.micro (Ubuntu 24.04 LTS + 2GB Swap) ◄─────────────────┘
                                     │
                                     ▼
                        Host Nginx (HTTPS :443 / SSL)
                                     │  proxy_pass [http://127.0.0.1:8080](http://127.0.0.1:8080)
                                     ▼
               Frontend Container (nginx:alpine, non-root USER nginx :8080)
                  ├──► Static Dashboard (HTML/CSS/JS)
                  └──► /api/*, /health, /metrics
                            └──► Backend Container (FastAPI :8000, non-root appuser)
                                   ├──► /metrics (Prometheus exposition format)
                                   └──► Database Container (MySQL 8.0, mysql_data)
```

- **Frontend:** HTML5/CSS/JS Dashboard served via hardened `nginx:alpine` running as non-root `USER nginx` on unprivileged port `8080`, acting as a reverse proxy for `/api/`, `/health`, and `/metrics`.
- **Backend:** Python FastAPI (`0.168.1`) & Uvicorn (`0.57.0`) with `psutil` (live CPU, RAM, Disk, Uptime), `pymysql`, `requests` (`2.34.2`, live URL pinging with 3s timeout), `cryptography` (`51.0.1`), and `prometheus-client` (`/metrics`).
- **Database:** MySQL 8.0 with persistent Docker volume (`mysql_data`) and healthchecks.
- **Infrastructure as Code:** Terraform (`terraform/main.tf`) provisioning AWS EC2 (`t3.micro`, `ap-south-1`, Ubuntu 24.04 LTS), SSH Key Pair, Security Group (SSH restricted via `var.admin_cidr`, public `80`/`443`), **IMDSv2** (`http_tokens = "required"`), **encrypted root EBS volume**, and automated Docker/Nginx/Certbot bootstrap (`user_data`).
- **CI/CD Pipelines:**
  - **Jenkins (`Jenkinsfile`):** Declarative pipeline triggered via GitHub Webhooks to build multi-tagged images (`:latest` & `:jenkins-<BUILD_NUMBER>`), push to Docker Hub, and deploy over SSH to EC2.
  - **GitHub Actions (`.github/workflows/ci.yml`):** Automated Docker build, push, and SSH deployment workflow (`workflow_dispatch`).
  - **DevSecOps Security Pipeline (`.github/workflows/devsecops.yml`):** Automated security gates triggered on `push` to `devsecops` and `pull_request` to `main`.
- **Security & Networking:** Loopback container port binding (`127.0.0.1:8080`), Host Nginx reverse proxy, Let's Encrypt TLS/SSL via Certbot, non-root containers with native `HEALTHCHECK`s, and runtime image stripping (`pip`, `setuptools`, `wheel`, and `ensurepip` removed from backend runtime).

## DevSecOps Pipeline (`.github/workflows/devsecops.yml`)

Every push to `devsecops` or pull request targeting `main` runs **5 sequential security gates**:

1. **Gate 1 — Trivy Filesystem, Secret & IaC Scan (`fs`):** Scans `vuln,secret,misconfig` across dependencies, Dockerfiles, and Terraform; fails (`exit-code: 1`) on `HIGH`/`CRITICAL` findings.
2. **Gate 2 — Bandit Python SAST:** Runs `bandit -r backend/ -ll` to catch medium/high static security issues in Python application code.
3. **Gate 3 — Hardened Container Builds:** Builds `infrapulse-backend:scan` and `infrapulse-frontend:scan` via Buildx with `push: false`, `provenance: false`, and `sbom: false` (avoids inheriting stale upstream attestation manifests).
4. **Gate 4 — Trivy Container Image Scan:** Scans both built images with `ignore-unfixed: true` and `exit-code: 1` for fixable `HIGH`/`CRITICAL` CVEs.
5. **Gate 5 — CycloneDX SBOM Generation & Archival:** Generates `sbom-backend.json` and `sbom-frontend.json` in CycloneDX format and uploads them as the `infrapulse-sbom-reports` GitHub Actions artifact (30-day retention).

### Security Remediation Summary (Before vs. After)

| Layer | Initial Scan Findings | Remediation Applied | Verified Result |
| :--- | :--- | :--- | :--- |
| **Python Dependencies (SCA)** | `requirements.txt`: **7 CVEs** (`cryptography 43.0.1` ×5, `requests 2.32.3` ×2); image scan: **5 HIGH** (`starlette 0.38.6` ×3, `jaraco.context 5.3.0`, `wheel 0.45.1`) | Upgraded `cryptography` → `51.0.1`, `requests` → `2.34.2`, `fastapi` → `0.168.1` (`starlette 1.10.0`), `uvicorn` → `0.57.0` | `0` vulnerabilities |
| **Dockerfiles & Runtime** | Backend: `DS-0026` (missing `HEALTHCHECK`); Frontend: `DS-0002` (HIGH, root user) & `DS-0026` (LOW) | Switched Nginx to `USER nginx` on port `8080` (`/tmp/nginx.pid`), added `HEALTHCHECK` (`wget` / Python `urllib.request`), stripped `pip`/`setuptools`/`wheel`/`ensurepip` from backend runtime | `0` misconfigurations |
| **Base OS Images** | Backend (`debian 13.8`): **56 HIGH**; Frontend (`alpine 3.24.4`): **3 HIGH** (`busybox`, `busybox-binsh`, `ssl_client` — `CVE-2026-140044`) | Added `apt-get upgrade -y` (backend) and `apk upgrade --no-cache` (frontend); gated builds with `--ignore-unfixed` for unpatched upstream OS packages | `0` fixable `HIGH`/`CRITICAL` CVEs |
| **Terraform IaC (`terraform/main.tf`)** | **5 findings**: `AWS-0104` (CRITICAL), `AWS-0028` (HIGH), `AWS-0107` (HIGH), `AWS-0131` (HIGH), `AWS-0124` (LOW) | Enforced IMDSv2 (`http_tokens = "required"`), encrypted root EBS, parameterized SSH via `var.admin_cidr`, added egress description, documented `AWS-0104` / `AVD-AWS-0104` in `.trivyignore` | `0` actionable misconfigurations |
| **SAST (`backend/main.py`)** | Ubuntu host `bandit 1.7.10` crashed on Python `3.14.4` (`ast.Str` removed) | Ran Bandit inside a `python:3.11-slim` container locally (`:ro` mount) and automated in CI | `0` issues (`149` LOC, `0` skipped) |
| **SBOM & Secrets** | No software inventory; `0` secrets leaked | Generated CycloneDX SBOMs (`~233 KB` backend, `~136 KB` frontend); excluded `sbom-*.json` via `.gitignore` and archived in CI artifacts | Fresh SBOMs archived per run; `0` secrets |

### Triage & Hardening Notes

- **Accepted Risk (`.trivyignore`):** `AWS-0104` / `AVD-AWS-0104` (unrestricted outbound egress) is documented and accepted because InfraPulse pings arbitrary user-defined HTTP/HTTPS endpoints and pulls container images from Docker Hub.
- **Unfixed OS Packages (`--ignore-unfixed`):** Prevents CI pipelines from blocking on upstream distro packages that do not yet have a published patch while still failing builds on every fixable `HIGH`/`CRITICAL` CVE.
- **Clean SBOM Attestations:** Passing `--provenance=false --sbom=false` during `docker build` prevents Trivy from flagging stale metadata inherited from the upstream `python:3.11-slim` attestation manifest (e.g., `setuptools 70.3.0` / `CVE-2025-47273`), and fresh CycloneDX SBOMs are generated directly by Trivy.
- **Future Hardening (Optional):** Restrict CORS `allow_origins=["*"]` in `backend/main.py` to `https://status.pdfora.com`, remove the default `DB_PASSWORD` fallback in `get_db()`, and optionally add **SonarQube Cloud** for broader code-quality/coverage gates alongside Trivy.

## Repository Structure

```text
infrapulse/
├── .github/workflows/
│   ├── ci.yml                      # GitHub Actions build, push & EC2 deploy (manual)
│   └── devsecops.yml               # Automated 5-gate Trivy, Bandit & SBOM pipeline
├── backend/                        # FastAPI API, requirements.txt & hardened Dockerfile
├── docs/
│   └── AWS_EC2_DEPLOYMENT_NOTES.md # EC2 setup, docker-compose.prod.yml template, Nginx & SSL runbook
├── frontend/                       # Web UI, nginx.conf (:8080) & non-root Dockerfile
├── monitoring/                     # Monitoring directory
├── terraform/                      # Hardened AWS EC2, Security Group & Key Pair IaC
├── .gitignore                      # Ignores secrets, tfstate, .pem & sbom-*.json
├── .trivyignore                    # Documented risk acceptance (AWS-0104)
├── docker-compose.yml              # Local development stack (port 8080:8080)
└── Jenkinsfile                     # Declarative Jenkins CI/CD pipeline
```

> **Note:** `docker-compose.prod.yml` and the Host Nginx site config live directly on the EC2 instance (not committed in the repo root). Reconstructed templates and full setup commands are documented in [`docs/AWS_EC2_DEPLOYMENT_NOTES.md`](docs/AWS_EC2_DEPLOYMENT_NOTES.md).

## Roadmap

- [x] **Phase 1:** 3-Tier Application (Frontend + FastAPI Backend + MySQL)
- [x] **Phase 2:** Hardened Dockerfiles (Layer Caching, Non-root Users, `HEALTHCHECK`s, Stripped Runtime) & Docker Compose
- [x] **Phase 3:** Hardened AWS EC2 Provisioning with Terraform (IMDSv2, Encrypted EBS, Restricted SSH)
- [x] **Phase 4:** Dual CI/CD Pipelines (GitHub Actions & Jenkins Webhook Auto-Deploy)
- [x] **Phase 5:** Production Deployment (`status.pdfora.com`) with Host Nginx Reverse Proxy & Let's Encrypt SSL
- [x] **Phase 6:** Automated DevSecOps Pipeline (Trivy fs/IaC/Image, Bandit SAST & CycloneDX SBOM)

## Run Locally

```bash
git clone [https://github.com/ajay-049/infrapulse.git](https://github.com/ajay-049/infrapulse.git)
cd infrapulse
docker compose up -d --build
# Open http://localhost:8080
```

## Run DevSecOps Scans Locally (WSL2 / Linux)

```bash
# 1. Filesystem, secrets, dependency & Terraform IaC scan
trivy fs --scanners vuln,secret,misconfig .

# 2. Containerized Python SAST (avoids host Python version drift)
docker run --rm -v "$(pwd)/backend:/src:ro" python:3.11-slim \
  bash -c "pip install -q bandit && bandit -r /src -ll"

# 3. Build hardened images (no stale upstream attestation) & enforce image gate
docker build --provenance=false --sbom=false -t infrapulse-backend:devsecops ./backend
docker build --provenance=false --sbom=false -t infrapulse-frontend:devsecops ./frontend
trivy image --ignore-unfixed --exit-code 1 --severity HIGH,CRITICAL infrapulse-backend:devsecops
trivy image --ignore-unfixed --exit-code 1 --severity HIGH,CRITICAL infrapulse-frontend:devsecops

# 4. Generate CycloneDX SBOMs (ignored by Git via .gitignore)
trivy image --format cyclonedx --output sbom-backend.json infrapulse-backend:devsecops
trivy image --format cyclonedx --output sbom-frontend.json infrapulse-frontend:devsecops
```

## Provision & Deploy (Production)

See [`docs/AWS_EC2_DEPLOYMENT_NOTES.md`](docs/AWS_EC2_DEPLOYMENT_NOTES.md) for the complete EC2 swap, `.env`, `docker-compose.prod.yml`, Host Nginx, and Certbot SSL runbook.

```bash
# 1. Provision AWS Infrastructure (pass your real public IP for SSH)
cd terraform
terraform init
terraform apply -var="admin_cidr=<YOUR_PUBLIC_IP>/32"

# 2. Automated Deployment
# Push to `main` (Jenkins Webhook) or trigger `.github/workflows/ci.yml`
# via workflow_dispatch to build, push to Docker Hub, and deploy over SSH.
```

> **Important (Non-Root Frontend Port):** Because the hardened frontend container runs as `USER nginx` on internal port `8080`, ensure `docker-compose.prod.yml` on EC2 maps `"127.0.0.1:8080:8080"` (instead of `127.0.0.1:8080:80`) before deploying the latest image.

## AWS Cost Cleanup

```bash
cd terraform
terraform destroy
```
README_EOF

git add README.md && \
git commit -m "docs: update README with DevSecOps pipeline, hardening summary, and EC2 notes" && \
git push origin "$(git branch --show-current)"