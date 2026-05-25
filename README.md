# Breathe ESG — Data Ingestion & Review Platform

Django REST + React prototype for ingesting, normalizing, and reviewing emissions activity data from three enterprise source types.

## Stack
- **Backend:** Django 5, Django REST Framework, pandas
- **Frontend:** React 18, Vite, Tailwind CSS
- **Database:** SQLite (dev) / PostgreSQL (production)
- **Deployment:** Render

## Local Setup

### Backend
```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# Mac/Linux:
source venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser  # optional, for /admin
python manage.py shell -c "
from ingestion.models import Tenant
Tenant.objects.get_or_create(name='Acme Corp', slug='acme')
"
python manage.py runserver
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` to `http://localhost:8000`.

## Uploading Sample Data

1. Create a tenant via the Django admin or shell (see above)
2. Go to **Upload Data** in the UI
3. Select the tenant and source type, upload the matching file from `sample_data/`:
   - `sap_fuel_procurement.csv` → SAP Fuel & Procurement
   - `utility_electricity.csv` → Utility Electricity
   - `concur_travel.csv` → Corporate Travel
4. Go to **Review** to see parsed records, flags, and approve/reject

## API Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/tenants/` | List tenants |
| POST | `/api/tenants/` | Create tenant |
| GET | `/api/batches/` | List batches |
| POST | `/api/batches/upload/` | Upload file |
| GET | `/api/records/` | List records (filterable) |
| POST | `/api/records/{id}/review/` | Approve / reject / flag |
| POST | `/api/records/bulk_review/` | Bulk approve/reject |
| GET | `/api/dashboard/` | Summary statistics |

## Deployment (Render)

1. Push to GitHub
2. Create a new Blueprint in Render using `render.yaml`
3. Render will create backend + frontend services + PostgreSQL database
4. Set env vars as shown in `backend/.env.example`

## Documents
- [MODEL.md](MODEL.md) — Data model rationale
- [DECISIONS.md](DECISIONS.md) — Format choices and tradeoffs
- [TRADEOFFS.md](TRADEOFFS.md) — Three things not built and why
- [SOURCES.md](SOURCES.md) — Real-world format research per source
