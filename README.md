# VulnTrack - Security Incident & Vulnerability Tracker

3-tier cloud-native app for the DevOps final assignment (CLO-5).

| Tier | Tech | Folder |
|------|------|--------|
| Frontend | HTML/CSS/JS served by Nginx (reverse-proxies `/api`) | `frontend/` |
| Backend / API | Python Flask + Gunicorn, token login, CRUD, stats | `backend/` |
| Database | PostgreSQL 15 | `db/` |

Demo login: **admin / admin123**

## Modules
| Module | What it does |
|--------|--------------|
| Login | Token-based authentication (signed, expiring tokens) |
| Dashboard | KPI cards, SVG donut + bar charts, recent activity feed |
| Incidents | Create, edit (dialog), assign, delete with confirmation, search, filter, pagination |
| Assets | Asset inventory (type, criticality, owner) with open-incident counts |
| Team | Security team members, roles, workload (open incidents each) |
| Activity Log | Automatic audit trail of every change in the system |
| Reports | Resolution rate, incidents per asset, CSV export |

REST API: 20+ endpoints under `/api` (auth, incidents, assets, team, activity, stats, reports).
Database: 4 related tables (`incidents`, `assets`, `team_members`, `activity_log`) with a foreign key.

```
Browser -> Nginx (frontend) --/api--> Flask (backend) --> PostgreSQL (db, volume)
```

## 1. Run with Docker Compose (Section A)
```
docker compose up -d --build
docker compose ps
```
(If you ran an older version before: `docker compose down -v` first so the new schema is created.)
Open http://localhost:8080

## 2. Run tests (Section D)
```
pip install -r tests/requirements.txt
pytest tests/test_api.py -v                # 15 API tests
pytest tests/test_selenium.py -v          # 13 UI tests, headless
HEADLESS=0 pytest tests/test_selenium.py -v   # watch the browser (good for the viva)
```
Screenshots of each Selenium step are saved in `tests/screenshots/`.

## 3. CI/CD (Section B)
Push this repo to GitHub, then add two repository secrets
(Settings -> Secrets and variables -> Actions):
- `DOCKERHUB_USERNAME`
- `DOCKERHUB_TOKEN`  (Docker Hub -> Account settings -> Personal access tokens)

Pipeline file: `.github/workflows/ci-cd.yml`
Stages: Build -> Test (API + Selenium) -> Build & push images -> Deploy to Kubernetes.

## 4. Kubernetes on Docker (Section C)
Docker Desktop -> Settings -> Kubernetes -> Enable (or use kind/minikube).
```
docker compose down
# replace the placeholder with YOUR Docker Hub username (images must be pushed first)
sed -i "s|DOCKERHUB_USER|yourusername|g" k8s/*.yaml        # Mac/Linux/Git-Bash
kubectl apply -f k8s/
kubectl get pods -n vulntrack
kubectl get svc -n vulntrack
```
Open http://localhost:30080
(minikube: `minikube service frontend -n vulntrack --url`)

Push images manually the first time:
```
docker login
docker compose build
docker compose push
```
