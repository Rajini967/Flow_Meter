# Frontend - Flow & Chiller UI

This folder contains the client application used to interact with the backend APIs for:

- Report downloads
- Daily consumption dashboards
- Device presets management
- System settings management

## Technology Stack

- React `18.2.0`
- TypeScript `5.6.0`
- Vite `6.4.1`
- React Router DOM `6.30.3`
- Sonner (toast notifications) `2.0.7`
- Build plugin: `@vitejs/plugin-react-swc`

## Runtime Requirements

- Node.js LTS (`18+` recommended)
- npm (bundled with Node.js)

## Setup

```powershell
cd frontend
npm install
```

## Environment Variables

Create `frontend/.env.local` when needed:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

- If not set, the app assumes backend at `http://127.0.0.1:8000`.
- Restart dev server after env changes.

## Available Commands

```powershell
npm run dev
npm run build
npm run preview
npm run lint
```

Command notes:
- `npm run dev`: start development server (default port `5173`)
- `npm run build`: create production build
- `npm run preview`: preview production build locally
- `npm run lint`: placeholder script (`no lint configured`)

## Development Run

```powershell
cd frontend
npm run dev
```

Open: `http://localhost:5173`

## Run Frontend with PM2 (Windows)

From project root (`flow-and-chiller`):

```powershell
cd "D:\FM\Flow meter\flow-and-chiller"
pm2 start ecosystem.config.cjs --only flow-frontend
pm2 save
pm2 status
```

Useful frontend PM2 commands:

```powershell
pm2 logs flow-frontend
pm2 restart flow-frontend
pm2 stop flow-frontend
pm2 delete flow-frontend
```

To expose dev server in LAN:

```powershell
npm run dev -- --host 0.0.0.0
```

Then access from another machine using:
`http://<your-local-ip>:5173`

## Application Routes

- `/download`: download telemetry/report files
- `/daily`: daily consumption table and export
- `/presets`: create/manage device presets
- `/settings`: manage system settings (optionally PIN-protected by backend)
- `/`: redirects to `/download`

## Key Source Files

- `src/App.tsx`: router setup and route definitions
- `src/components/Layout.tsx`: sidebar and app shell
- `src/api.ts`: API service layer and shared types
- `src/pages/DownloadPage.tsx`: report download workflows
- `src/pages/DailyConsumptionPage.tsx`: daily report UI
- `src/pages/PresetsPage.tsx`: presets CRUD UI
- `src/pages/SettingsPage.tsx`: settings + PIN flow UI
- `src/styles.css`: global styling

## Backend Dependency

This frontend depends on the backend in `backend_apis/`:

- Backend must be reachable at `VITE_API_BASE_URL`
- CORS must allow frontend origin in deployed environments

## Troubleshooting

### API calls failing

- Confirm backend is running and reachable.
- Validate `VITE_API_BASE_URL` value.
- Restart frontend server after changing env.

### Settings page asks for PIN

- This is expected when backend has `SETTINGS_PIN` configured.
- PIN verification endpoint: `POST /settings/verify-pin`.

