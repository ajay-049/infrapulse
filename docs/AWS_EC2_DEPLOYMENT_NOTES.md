# InfraPulse — AWS EC2 Production Deployment & Live Website Notes

Runbook documenting the AWS EC2 server setup, `docker-compose.prod.yml` stack, Host Nginx reverse proxy, and Let's Encrypt SSL/TLS configuration used to serve InfraPulse at `https://status.pdfora.com`.

> **Note:** Production config snippets below use environment variable references / placeholders (`.env`) rather than live credentials so that Trivy secret scanning stays clean and no secrets are committed to Git.

---

## 1. Architecture Overview

```text
Internet (HTTPS :443)
        │
        ▼
AWS Security Group (22 = admin_cidr only, 80/443 = public)
        │
        ▼
EC2 t3.micro (Ubuntu 24.04 LTS, ap-south-1, 2GB Swap, IMDSv2, Encrypted EBS)
        │
        ▼
Host Nginx Reverse Proxy (/etc/nginx/sites-available/infrapulse) + Let's Encrypt SSL
        │  proxy_pass [http://127.0.0.1:8080](http://127.0.0.1:8080)
        ▼
Frontend Container (nginx:alpine, non-root USER nginx, internal :8080)
   ├── /          → Static Dashboard (HTML/CSS/JS)
   ├── /api/*     → Backend Container (FastAPI :8000)
   ├── /health    → Backend Health Endpoint (:8000/health)
   └── /metrics   → Prometheus Metrics (:8000/metrics)
                          │
                          ▼
               Database Container (MySQL 8.0, persistent volume: mysql_data)
```

---

## 2. Provision AWS Infrastructure (From WSL2)

```bash
cd ~/infrapulse/terraform
terraform init
terraform apply -var="admin_cidr=<YOUR_PUBLIC_IP>/32"
```

What `terraform/main.tf` provisions:
- Latest Ubuntu 24.04 LTS AMI (`ap-south-1`)
- `aws_key_pair.infrapulse_key` using `~/.ssh/id_ed25519.pub`
- `aws_security_group.infrapulse_sg` (SSH restricted to `var.admin_cidr`, HTTP `80` and HTTPS `443` open to `0.0.0.0/0`, outbound egress allowed for monitoring and image pulls)
- `aws_instance.infrapulse_server` (`t3.micro`) with IMDSv2 (`http_tokens = "required"`), encrypted root EBS volume, and `user_data` installing `docker.io`, `docker-compose-v2`, `nginx`, `certbot`, and `python3-certbot-nginx`
- Output: `ec2_public_ip`

---

## 3. SSH into EC2 & Add 2GB Swap File (`t3.micro` Stability)

Because `t3.micro` has 1 GB RAM, adding a 2 GB swap file prevents Out-Of-Memory (OOM) issues when running MySQL 8.0 + FastAPI + Nginx together.

```bash
ssh -i ~/.ssh/id_ed25519 ubuntu@<EC2_PUBLIC_IP>

# Create and enable a 2GB swap file
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile

# Persist swap across reboots
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Verify swap and Docker installation
free -h
docker --version
docker compose version
```

---

## 4. Production App Directory, `.env`, and `docker-compose.prod.yml` (On EC2)

Create `~/infrapulse` on the EC2 server and keep credentials in a `.env` file (`chmod 600`).

```bash
mkdir -p ~/infrapulse
cd ~/infrapulse

cat <<'ENV_EOF' > .env
DOCKERHUB_USERNAME=<YOUR_DOCKERHUB_USERNAME>
MYSQL_ROOT_PASSWORD=<STRONG_ROOT_PASSWORD>
MYSQL_DATABASE=infrapulse
MYSQL_USER=infrapulse
MYSQL_PASSWORD=<STRONG_DB_PASSWORD>
ENV_EOF
chmod 600 .env
```

Create `docker-compose.prod.yml` *(reconstructed template matching the production layout)*:

> **Important Port Change (DevSecOps Branch):**
> - **Before `devsecops` merge (legacy root Nginx container):** `"127.0.0.1:8080:80"`
> - **After `devsecops` merge (hardened non-root Nginx container):** `"127.0.0.1:8080:8080"`

```bash
cat <<'COMPOSE_EOF' > docker-compose.prod.yml
services:
  db:
    image: mysql:8.0
    container_name: infrapulse-db
    restart: unless-stopped
    environment:
      MYSQL_ROOT_PASSWORD: ${MYSQL_ROOT_PASSWORD}
      MYSQL_DATABASE: ${MYSQL_DATABASE}
      MYSQL_USER: ${MYSQL_USER}
      MYSQL_PASSWORD: ${MYSQL_PASSWORD} volumes: - mysql_data:/var/lib/mysql networks: - infrapulse-net healthcheck: test: ["CMD-SHELL", "mysqladmin ping -h localhost -u root -p$$MYSQL_ROOT_PASSWORD"]
      interval: 5s
      timeout: 5s
      retries: 10

  backend:
    image: ${DOCKERHUB_USERNAME}/infrapulse-backend:latest
    container_name: infrapulse-backend
    restart: unless-stopped
    environment:
      DB_HOST: db
      DB_USER: ${MYSQL_USER}
      DB_PASSWORD: ${MYSQL_PASSWORD}
      DB_NAME: ${MYSQL_DATABASE}
    depends_on:
      db:
        condition: service_healthy
    networks:
      - infrapulse-net

  frontend:
    image: ${DOCKERHUB_USERNAME}/infrapulse-frontend:latest
    container_name: infrapulse-frontend
    restart: unless-stopped
    ports:
      - "127.0.0.1:8080:8080"
    depends_on:
      - backend
    networks:
      - infrapulse-net

volumes:
  mysql_data:

networks:
  infrapulse-net:
    driver: bridge
COMPOSE_EOF
```

Pull and start the stack:

```bash
cd ~/infrapulse
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
docker ps
curl -I [http://127.0.0.1:8080](http://127.0.0.1:8080)
```

Binding the frontend port strictly to `127.0.0.1:8080` prevents direct public access to the container—all external requests must pass through Host Nginx on port `443`.

---

## 5. DNS Configuration (Domain Registrar / DNS Provider)

Add an **A Record** pointing your subdomain to the EC2 public IP:

| Type | Name / Host | Value | TTL |
| :--- | :--- | :--- | :--- |
| `A` | `status` | `<EC2_PUBLIC_IP>` | Default / Auto |

Verify DNS propagation from WSL2 or EC2 before running Certbot:

```bash
nslookup status.pdfora.com
```

---

## 6. Host Nginx Reverse Proxy Setup (On EC2)

Create `/etc/nginx/sites-available/infrapulse`:

```bash
sudo tee /etc/nginx/sites-available/infrapulse > /dev/null <<'NGINX_EOF'
server {
    listen 80;
    server_name status.pdfora.com;

    location / {
        proxy_pass [http://127.0.0.1:8080](http://127.0.0.1:8080);
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
NGINX_EOF

sudo ln -sf /etc/nginx/sites-available/infrapulse /etc/nginx/sites-enabled/infrapulse
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx
```

---

## 7. Enable HTTPS / SSL with Let's Encrypt (Certbot on EC2)

```bash
sudo certbot --nginx -d status.pdfora.com
```

Certbot automatically obtains the TLS certificate, updates `/etc/nginx/sites-available/infrapulse` with `listen 443 ssl`, redirects HTTP (`80`) to HTTPS (`443`), and schedules auto-renewal.

Verify certificate renewal (dry run):

```bash
sudo certbot renew --dry-run
```

---

## 8. CI/CD Deployment Commands (Automated via SSH)

Both GitHub Actions (`.github/workflows/ci.yml`, manual `workflow_dispatch`) and the Jenkins Declarative Pipeline (`Jenkinsfile`, webhook-triggered) deploy updates to EC2 using:

```bash
cd ~/infrapulse
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
docker image prune -f
```

Required GitHub Actions Secrets (for `ci.yml`):
- `DOCKERHUB_USERNAME`
- `DOCKERHUB_TOKEN`
- `EC2_HOST`
- `EC2_USER` (`ubuntu`)
- `EC2_SSH_KEY` (private SSH key matching `infrapulse-key`)

---

## 9. Verification, Useful Debugging & Cost Cleanup

### Quick Health Checks
```bash
# On EC2
docker compose -f ~/infrapulse/docker-compose.prod.yml ps
docker logs --tail=50 infrapulse-backend
docker logs --tail=50 infrapulse-frontend
sudo systemctl status nginx
curl -s [http://127.0.0.1:8080/health](http://127.0.0.1:8080/health)

# From anywhere
curl -I [https://status.pdfora.com](https://status.pdfora.com)
```

### Before Deploying `devsecops` Branch Changes to EC2
1. Update `docker-compose.prod.yml` frontend port mapping on EC2 from `127.0.0.1:8080:80` to `127.0.0.1:8080:8080` (because Nginx now runs as non-root `USER nginx` on port `8080`).
2. Pass your real public IP via `-var="admin_cidr=<YOUR_PUBLIC_IP>/32"` whenever running `terraform apply`.

### Destroy AWS Infrastructure (Avoid Idle Billing)
```bash
cd ~/infrapulse/terraform
terraform destroy
```
