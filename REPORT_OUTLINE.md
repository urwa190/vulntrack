# Report outline (paste into Word, add screenshots under each heading)

Cover page: Course (DevOps for Cloud Computing, CSC418), Assignment title, Name, Reg. No., Section, Instructor.

1. Project introduction
   - VulnTrack: security incident and vulnerability tracker. Why it was chosen.
   - Modules: Login, Dashboard, Incidents, Assets, Team, Activity Log, Reports (CSV export). 4 DB tables, 20+ REST endpoints.
   - SCREENSHOT: one per module (Dashboard, Incidents, Assets, Team, Activity Log, Reports)
   - Architecture diagram: Browser -> Nginx frontend -> Flask API -> PostgreSQL.
   - Tools: Docker, Docker Compose, GitHub Actions, Kubernetes, Selenium.

2. Section A - Containerization
   - Explain the 3 Dockerfiles (frontend / backend / db), one paragraph each.
   - Explain docker-compose.yml: 3 services, network `vulntrack-net`, volume `pgdata`, healthcheck, depends_on.
   - SCREENSHOT: `docker compose ps` (3 containers running)
   - SCREENSHOT: app in browser (login page + dashboard)
   - SCREENSHOT: `docker volume ls` and `docker network ls` (optional, impressive)

3. Section B - CI/CD (GitHub Actions)
   - Explain the 4 jobs: build, test, push-images, deploy. Trigger: push + pull_request.
   - SCREENSHOT: Actions run with all stages green
   - SCREENSHOT: Docker Hub repositories showing the 3 pushed images
   - SCREENSHOT: Secrets page (names only) - optional

4. Section C - Kubernetes
   - Explain manifests: Namespace, Secret, PVC, Deployments (replicas), Services (ClusterIP vs NodePort), probes.
   - SCREENSHOT: `kubectl get pods -n vulntrack` (all Running)
   - SCREENSHOT: `kubectl get svc -n vulntrack`
   - SCREENSHOT: app at http://localhost:30080 (add an incident to prove frontend -> backend -> DB)
   - SCREENSHOT: `kubectl logs deploy/backend -n vulntrack` (optional)

5. Section D - Selenium testing
   - Table of the 13 test cases (login, navigation, add incident + toast, search/filter, assets, team, audit log, reports, edit dialog, delete confirmation, cleanup): id, description, expected result, status (Pass).
   - Include the code (tests/test_selenium.py).
   - SCREENSHOT: terminal `pytest -v` all passed
   - SCREENSHOT: files from tests/screenshots/

6. Conclusion and challenges faced.

Submission: put everything in one folder, zip it, and NAME THE ZIP with your Reg. No. (e.g. FA22-BSE-123.zip).
Viva: 23 December 2026.
