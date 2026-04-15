import React, { useEffect, useState } from "react";
import { toast } from "sonner";
import {
  AutoDownloadConfig,
  fetchAutoDownloadConfig,
  runAutoDownloadTest,
  saveAutoDownloadConfig
} from "../api";

const EMAIL_RE = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;

function validateEmails(input: string): string | null {
  const emails = input
    .split(",")
    .map(x => x.trim())
    .filter(Boolean);
  const invalid = emails.filter(email => !EMAIL_RE.test(email));
  if (invalid.length > 0) {
    return `Invalid email(s): ${invalid.join(", ")}`;
  }
  return null;
}

export const AutoDownloadConfigPage: React.FC = () => {
  const [config, setConfig] = useState<AutoDownloadConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testRunning, setTestRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    try {
      setLoading(true);
      const cfg = await fetchAutoDownloadConfig();
      setConfig(cfg);
      setError(null);
    } catch (e: any) {
      setError(e.message || String(e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const update = (patch: Partial<AutoDownloadConfig>) => {
    if (!config) return;
    setConfig({ ...config, ...patch });
  };

  const onSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!config) return;
    if (!config.download_path.trim()) {
      toast.error("Download path is required.");
      return;
    }
    if (config.interval_type === "custom" && (!config.custom_interval || config.custom_interval <= 0)) {
      toast.error("Custom interval must be a positive number of hours.");
      return;
    }
    if (config.email_enabled) {
      const emailError = validateEmails(config.email_list);
      if (emailError) {
        toast.error(emailError);
        return;
      }
      if (!config.email_list.trim()) {
        toast.error("Provide at least one email when email sending is enabled.");
        return;
      }
    }
    try {
      setSaving(true);
      const saved = await saveAutoDownloadConfig(config);
      setConfig(saved);
      toast.success("Auto download configuration saved.");
      await loadAll();
    } catch (e: any) {
      toast.error(e.message || String(e));
    } finally {
      setSaving(false);
    }
  };

  const onTestRun = async () => {
    try {
      setTestRunning(true);
      const result = await runAutoDownloadTest();
      toast.success(`${result.message}${result.file_path ? ` File: ${result.file_path}` : ""}`);
      await loadAll();
    } catch (e: any) {
      toast.error(e.message || String(e));
    } finally {
      setTestRunning(false);
    }
  };

  if (loading) return <div>Loading auto download configuration…</div>;
  if (error || !config) return <div className="message error">{error || "Failed to load."}</div>;

  return (
    <div className="page">
      <h2>Auto Download Configuration (Scheduled Reports)</h2>
      <form className="form-grid" onSubmit={onSave}>
        <section className="card">
          <h3>Scheduler Settings</h3>
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={config.is_enabled}
              onChange={e => update({ is_enabled: e.target.checked })}
            />
            Enable Auto Download
          </label>

          <label>
            Time Interval
            <select
              value={config.interval_type}
              onChange={e =>
                update({
                  interval_type: e.target.value as AutoDownloadConfig["interval_type"]
                })
              }
            >
              <option value="6h">Every 6 hours</option>
              <option value="8h">Every 8 hours</option>
              <option value="12h">Every 12 hours</option>
              <option value="24h">Every 24 hours (Daily)</option>
              <option value="custom">Custom Interval</option>
            </select>
          </label>

          {config.interval_type === "custom" && (
            <label>
              Custom Interval (hours)
              <input
                type="number"
                min={1}
                value={config.custom_interval ?? ""}
                onChange={e =>
                  update({
                    custom_interval: e.target.value ? Number(e.target.value) : null
                  })
                }
              />
            </label>
          )}

          <label>
            Schedule Time Selection
            <input
              type="time"
              value={config.scheduled_time}
              onChange={e => update({ scheduled_time: e.target.value })}
            />
          </label>

          <label>
            Report Type
            <select value={config.report_type} onChange={() => null}>
              <option value="daily_consumption">Daily Consumption</option>
            </select>
          </label>

          <label>
            Download Location Path
            <input
              value={config.download_path}
              onChange={e => update({ download_path: e.target.value })}
              placeholder="C:\\Reports\\FlowMeter"
            />
          </label>
        </section>

        <section className="card">
          <h3>Email Configuration</h3>
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={config.email_enabled}
              onChange={e => update({ email_enabled: e.target.checked })}
            />
            Enable Email Sending
          </label>

          <label>
            Send generated Excel report to these email IDs
            <input
              value={config.email_list}
              onChange={e => update({ email_list: e.target.value })}
              placeholder="a@example.com, b@example.com"
            />
          </label>
        </section>

        <div className="form-footer">
          <button type="submit" disabled={saving}>
            {saving ? "Saving…" : "Save Configuration"}
          </button>
          <button type="button" onClick={onTestRun} disabled={testRunning}>
            {testRunning ? "Running…" : "Test Run"}
          </button>
        </div>
      </form>
    </div>
  );
};
