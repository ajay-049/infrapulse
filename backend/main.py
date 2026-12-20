import os
import time
import psutil
import pymysql
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from prometheus_client import Gauge, generate_latest, CONTENT_TYPE_LATEST

app = FastAPI(title="InfraPulse API")

# Allow frontend (Nginx) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Prometheus Metrics
CPU_GAUGE = Gauge("infrapulse_cpu_percent", "Current CPU usage percentage")
RAM_GAUGE = Gauge("infrapulse_ram_percent", "Current RAM usage percentage")
DISK_GAUGE = Gauge("infrapulse_disk_percent", "Current Disk usage percentage")

# Database helper (reads config from environment variables)
DB_PASSWORD = os.environ.get("DB_PASSWORD")
if not DB_PASSWORD:
    raise RuntimeError("DB_PASSWORD environment variable is required")

def get_db():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "db"),
        user=os.getenv("DB_USER", "infrapulse"),
        password=DB_PASSWORD,
        database=os.getenv("DB_NAME", "infrapulse"),
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )

def init_db():
    for _ in range(10):
        try:
            conn = get_db()
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS services (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        url VARCHAR(255) NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS incidents (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        title VARCHAR(200) NOT NULL,
                        severity VARCHAR(50) DEFAULT 'High',
                        status VARCHAR(50) DEFAULT 'Open',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
            conn.close()
            print("Database initialized successfully.")
            return
        except Exception as e:
            print(f"Waiting for MySQL... ({e})")
            time.sleep(3)

@app.on_event("startup")
def startup_event():
    init_db()

# Request Models
class ServiceCreate(BaseModel):
    name: str
    url: str

class IncidentCreate(BaseModel):
    title: str
    severity: str = "High"

# 1. Health Check
@app.get("/health")
def health():
    return {"status": "healthy", "hostname": os.uname().nodename}

# 2. Live System Health
@app.get("/api/system")
def system_health():
    cpu = psutil.cpu_percent(interval=0.2)
    ram = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    uptime_seconds = int(time.time() - psutil.boot_time())

    CPU_GAUGE.set(cpu)
    RAM_GAUGE.set(ram.percent)
    DISK_GAUGE.set(disk.percent)

    return {
        "hostname": os.uname().nodename,
        "cpu_percent": cpu,
        "ram_percent": ram.percent,
        "ram_used_gb": round(ram.used / (1024**3), 2),
        "ram_total_gb": round(ram.total / (1024**3), 2),
        "disk_percent": disk.percent,
        "uptime_hours": round(uptime_seconds / 3600, 1),
    }

# 3. Services Monitor (List + Live Ping)
@app.get("/api/services")
def list_services():
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id, name, url FROM services ORDER BY id DESC")
        rows = cur.fetchall()
    conn.close()

    results = []
    for svc in rows:
        status = "DOWN"
        latency_ms = None
        try:
            start = time.time()
            resp = requests.get(svc["url"], timeout=3)
            latency_ms = round((time.time() - start) * 1000)
            status = "UP" if resp.status_code < 400 else f"ERR ({resp.status_code})"
        except Exception:
            status = "DOWN"
        results.append({**svc, "status": status, "latency_ms": latency_ms})
    return results

@app.post("/api/services")
def add_service(svc: ServiceCreate):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("INSERT INTO services (name, url) VALUES (%s, %s)", (svc.name, svc.url))
    conn.close()
    return {"message": "Service added"}

@app.delete("/api/services/{svc_id}")
def delete_service(svc_id: int):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM services WHERE id = %s", (svc_id,))
    conn.close()
    return {"message": "Service deleted"}

# 4. Incident Tracker
@app.get("/api/incidents")
def list_incidents():
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id, title, severity, status, created_at FROM incidents ORDER BY id DESC")
        rows = cur.fetchall()
    conn.close()
    return rows

@app.post("/api/incidents")
def create_incident(inc: IncidentCreate):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("INSERT INTO incidents (title, severity) VALUES (%s, %s)", (inc.title, inc.severity))
    conn.close()
    return {"message": "Incident logged"}

@app.patch("/api/incidents/{inc_id}/resolve")
def resolve_incident(inc_id: int):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("UPDATE incidents SET status = 'Resolved' WHERE id = %s", (inc_id,))
    conn.close()
    return {"message": "Incident resolved"}

# 5. Prometheus Metrics Endpoint
@app.get("/metrics")
def metrics():
    CPU_GAUGE.set(psutil.cpu_percent(interval=0.1))
    RAM_GAUGE.set(psutil.virtual_memory().percent)
    DISK_GAUGE.set(psutil.disk_usage("/").percent)
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)
