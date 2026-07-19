# Operational Acceptance Gate

This document outlines the strict operational criteria for the NBE Navigator deployment.

## Canonical URLs
- **Production API**: https://api.navigator.nbe.gov.et
- **Production Frontend**: https://navigator.nbe.gov.et
- **Staging API**: https://api.staging.navigator.nbe.gov.et
- **Staging Frontend**: https://staging.navigator.nbe.gov.et

## Environment Contract
Production deployments require the following strictly validated variables:
### Backend
- `DATABASE_URL`
- `OPENAI_API_KEY`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`

### Frontend
- `VITE_API_URL`
- `VITE_SUPABASE_URL`
- `VITE_SUPABASE_ANON_KEY`

## Local Commands
- **Run Backend**: `cd backend && source venv/bin/activate && python src/manage.py runserver`
- **Run Frontend**: `cd frontend && npm run dev`
- **Run Unit Tests**: `cd backend && DATABASE_URL=sqlite:///test.db python src/manage.py test`

## 50-Question Acceptance
The 50-question catalogue represents the exact user expectations for the AI routing capabilities.
- **Command**: `cd backend && python src/manage.py run_acceptance`
- **Thresholds**: 
  - Route Correctness: 100%
  - Source Presence: 100% for scoped documents
  - Answer Quality: Must align with the expected facts or summaries without hallucination.
