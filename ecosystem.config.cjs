module.exports = {
  apps: [
    {
      name: "flow-backend",
      cwd: "./backend_apis",
      script: "cmd",
      args: "/c python -m uvicorn app.main:app --host 127.0.0.1 --port 8000",
      interpreter: "none",
      windowsHide: false,
      autorestart: true,
      max_restarts: 10,
      env: {
        PYTHONUNBUFFERED: "1"
      }
    },
    {
      name: "flow-frontend",
      cwd: "./frontend",
      script: "cmd",
      args: "/c npm run dev -- --host 0.0.0.0 --port 5173",
      interpreter: "none",
      windowsHide: false,
      autorestart: true,
      max_restarts: 10,
      env: {
        NODE_ENV: "development"
      }
    }
  ]
};
