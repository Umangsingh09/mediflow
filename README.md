# MediFlow

MediFlow is a production-quality healthcare queue management system for the Queue Cure '26 hackathon.

## What is included
- Django 5 + DRF API for patient queue operations
- Django Channels WebSocket feed for live queue updates
- Next.js 15 + TypeScript + Tailwind dashboard for receptionist and patient waiting room
- Zustand store and Axios service layer
- Supabase/PostgreSQL configuration with SQLite fallback for local development

## Core API
- POST /api/patients/
- GET /api/patients/list/
- POST /api/call-next/
- GET /api/current-token/
- GET /api/queue-status/
- POST /api/settings/

## WebSocket
- ws://127.0.0.1:8000/ws/queue/

## Socket event flow
```mermaid
flowchart LR
  A[Receptionist adds patient] --> B[DRF POST /api/patients/]
  B --> C[Django model updates]
  C --> D[Channels group broadcast]
  D --> E[Patient waiting room + receptionist dashboard]
  F[Receptionist clicks Call Next] --> G[POST /api/call-next/]
  G --> C
  C --> D
```

## Architecture overview
1. Frontend: Next.js dashboard consumes REST and WebSocket APIs.
2. Backend: Django + DRF handles CRUD and queue logic.
3. Live layer: Channels group broadcast updates all connected clients in real time.
4. Data layer: Patient, QueueSettings and CurrentQueue models are ready for Supabase/PostgreSQL deployment.

## Run locally
Backend
1. cd backend
2. python manage.py migrate
3. python manage.py runserver

Frontend
1. cd frontend
2. npm install
3. npm run dev

## Production notes
- Set DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT in backend/.env for Supabase.
- Set NEXT_PUBLIC_API_URL for the frontend deployment URL.
