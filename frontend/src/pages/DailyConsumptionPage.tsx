import React, { useEffect, useMemo, useState } from "react";
import {
  API_BASE_URL,
  DailyConsumptionRow,
  DevicePreset,
  fetchDailyConsumption,
  fetchDevicePresets
} from "../api";

function formatTime(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  // Show actual sample time as HH:MM:SS in IST (Asia/Kolkata)
  return d.toLocaleTimeString("en-IN", {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    timeZone: "Asia/Kolkata"
  });
}

function formatNumber(v?: number | null): string {
  if (v === null || v === undefined) return "";
  return v.toFixed(2);
}

function formatStatus(r: DailyConsumptionRow): string {
  const hText = r.h_used !== null && r.h_used !== undefined ? ` (H=${r.h_used})` : "";
  if (r.missing) return `Missing${hText}`;
  if (r.reset_detected) return `Reset${hText}`;
  return `OK${hText}`;
}

export const DailyConsumptionPage: React.FC = () => {
  const today = useMemo(() => {
    const d = new Date();
    const yyyy = d.getFullYear();
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const dd = String(d.getDate()).padStart(2, "0");
    return `${yyyy}-${mm}-${dd}`;
  }, []);

  const [rows, setRows] = useState<DailyConsumptionRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [presets, setPresets] = useState<DevicePreset[]>([]);
  const [downloadPresetId, setDownloadPresetId] = useState<number | "">("");
  const [downloadDeviceIds, setDownloadDeviceIds] = useState<string>("");
  const [rangeStart, setRangeStart] = useState<string>(() => `${today}T00:00:00`);
  const [rangeEnd, setRangeEnd] = useState<string>(() => `${today}T23:59:59`);
  const [windowStartLocal, setWindowStartLocal] = useState<string>(() => {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    const yyyy = d.getFullYear();
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const dd = String(d.getDate()).padStart(2, "0");
    const hh = String(d.getHours()).padStart(2, "0");
    const mi = String(d.getMinutes()).padStart(2, "0");
    const ss = String(d.getSeconds()).padStart(2, "0");
    return `${yyyy}-${mm}-${dd}T${hh}:${mi}:${ss}`;
  });
  const [windowEndLocal, setWindowEndLocal] = useState<string>(() => {
    const d = new Date();
    d.setHours(23, 59, 59, 0);
    const yyyy = d.getFullYear();
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const dd = String(d.getDate()).padStart(2, "0");
    const hh = String(d.getHours()).padStart(2, "0");
    const mi = String(d.getMinutes()).padStart(2, "0");
    const ss = String(d.getSeconds()).padStart(2, "0");
    return `${yyyy}-${mm}-${dd}T${hh}:${mi}:${ss}`;
  });
  const [dlStatus, setDlStatus] = useState<string | null>(null);
  const [dlError, setDlError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);

  const loadData = async () => {
    try {
      setLoading(true);
      // Convert local datetime window to ISO UTC strings for the backend.
      const startIso =
        windowStartLocal && !Number.isNaN(Date.parse(windowStartLocal))
          ? new Date(windowStartLocal).toISOString()
          : undefined;
      const endIso =
        windowEndLocal && !Number.isNaN(Date.parse(windowEndLocal))
          ? new Date(windowEndLocal).toISOString()
          : undefined;

      const baseDate =
        windowStartLocal?.slice(0, 10) || today;

      const data = await fetchDailyConsumption({
        date: baseDate,
        preset_id: undefined,
        device_ids: undefined,
        start_iso: startIso,
        end_iso: endIso
      });
      setRows(data);
      setError(null);
    } catch (e: any) {
      setError(e.message || String(e));
    } finally {
      setLoading(false);
    }
  };

  // Automatically load today's daily consumption for all configured devices
  // once when the page is opened.
  useEffect(() => {
    void loadData();
  }, [today, windowStartLocal, windowEndLocal]);

  useEffect(() => {
    (async () => {
      try {
        const list = await fetchDevicePresets();
        setPresets(list);
      } catch {
        // optional
      }
    })();
  }, []);

  const applyDownloadPreset = (presetId: number | "") => {
    setDownloadPresetId(presetId);
    if (!presetId) {
      setDownloadDeviceIds("");
      return;
    }
    const preset = presets.find(p => p.id === presetId);
    if (!preset) return;
    setDownloadDeviceIds(preset.device_ids.join(","));
  };

  const selectedPresetName =
    "All devices";

  const onDownloadCsv = async () => {
    setDlError(null);
    setDlStatus(null);
    try {
      setDownloading(true);
      const topStartIso =
        rangeStart && !Number.isNaN(Date.parse(rangeStart))
          ? new Date(rangeStart).toISOString()
          : undefined;
      const topEndIso =
        rangeEnd && !Number.isNaN(Date.parse(rangeEnd))
          ? new Date(rangeEnd).toISOString()
          : undefined;
      if (!topStartIso || !topEndIso) {
        setDlError("Please select a valid top date range.");
        return;
      }

      const fetchedRows = await fetchDailyConsumption({
        date: rangeStart.slice(0, 10),
        preset_id: downloadPresetId === "" ? undefined : downloadPresetId,
        device_ids: downloadDeviceIds.trim() || undefined,
        start_iso: topStartIso,
        end_iso: topEndIso
      });
      if (fetchedRows.length === 0) {
        setDlError("No data available for the selected top date range.");
        return;
      }

      const csvEscape = (value: string): string => {
        if (value.includes(",") || value.includes("\"") || value.includes("\n")) {
          return `"${value.replace(/"/g, "\"\"")}"`;
        }
        return value;
      };

      const header = [
        "meter",
        "label",
        "start_date",
        "start_time",
        "start_value",
        "end_date",
        "end_time",
        "end_value",
        "daily",
        "status"
      ];

      const lines = [header.join(",")];
      const selectedStartDate = rangeStart.slice(0, 10);
      const selectedEndDate = rangeEnd.slice(0, 10);
      for (const r of fetchedRows) {
        const line = [
          r.device_name ?? "",
          r.device_label ?? "",
          selectedStartDate,
          formatTime(r.start_ts_iso),
          formatNumber(r.start_value),
          selectedEndDate,
          formatTime(r.end_ts_iso),
          formatNumber(r.end_value),
          formatNumber(r.daily_consumption),
          formatStatus(r)
        ].map(v => csvEscape(v ?? ""));
        lines.push(line.join(","));
      }

      const csvText = `${lines.join("\n")}\n`;
      const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
      const filename = `consumption_${rangeStart.slice(0, 19).replace("T", "_").replace(/:/g, "-")}_to_${rangeEnd.slice(0, 19).replace("T", "_").replace(/:/g, "-")}.csv`;
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      setDlStatus(`Download started (${filename}).`);
    } catch (e: any) {
      setDlError(e.message || String(e));
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="page">
      <h2>Consumption data</h2>
      <section className="card" style={{ maxWidth: 960, marginBottom: "1.5rem" }}>
        <h3>Download consumption reports (CSV)</h3>
        <div className="form-grid" style={{ gridTemplateColumns: "1fr 1.3fr" }}>
          <div>
            <label>
              Date range
              <div className="inline">
                <input
                  type="datetime-local"
                  step={1}
                  value={rangeStart}
                  onChange={e => setRangeStart(e.target.value)}
                />
                <span>to</span>
                <input
                  type="datetime-local"
                  step={1}
                  value={rangeEnd}
                  onChange={e => setRangeEnd(e.target.value)}
                />
              </div>
            </label>
          </div>
          <div>
            <label>
              Preset (optional)
              <select
                value={downloadPresetId}
                onChange={e =>
                  applyDownloadPreset(
                    e.target.value === "" ? "" : Number(e.target.value)
                  )
                }
              >
                <option value="">All devices (from Settings)</option>
                {presets.map(p => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Device IDs (optional, comma separated UUIDs)
              <input
                value={downloadDeviceIds}
                onChange={e => setDownloadDeviceIds(e.target.value)}
                placeholder="0f32...,43cd..."
              />
            </label>
          </div>
        </div>
        <div className="form-footer" style={{ paddingTop: 0 }}>
          <button type="button" onClick={onDownloadCsv} disabled={downloading}>
            {downloading ? "Preparing CSV…" : "Download CSV"}
          </button>
          {dlStatus && <div className="message info">{dlStatus}</div>}
          {dlError && <div className="message error">{dlError}</div>}
        </div>
      </section>

      <section className="card" style={{ maxWidth: 960 }}>
        <h3>Consumption data ({selectedPresetName})</h3>
        <div className="form-grid" style={{ gridTemplateColumns: "1.2fr 1.2fr auto" }}>
          <label>
            From (local time)
            <input
              type="datetime-local"
              step={1}
              value={windowStartLocal}
              onChange={e => setWindowStartLocal(e.target.value)}
            />
          </label>
          <label>
            To (local time)
            <input
              type="datetime-local"
              step={1}
              value={windowEndLocal}
              onChange={e => setWindowEndLocal(e.target.value)}
            />
          </label>
          <div style={{ alignSelf: "flex-end" }}>
            <button type="button" onClick={loadData} disabled={loading}>
              {loading ? "Loading…" : "Apply window"}
            </button>
          </div>
        </div>
        <p style={{ marginBottom: "1rem", color: "#64748b" }}>
          Showing consumption for {selectedPresetName.toLowerCase()} between the selected
          start and end times. Times in the table are actual sample times in IST.
        </p>

        {loading && <div className="message info">Loading daily consumption…</div>}
        {error && <div className="message error">{error}</div>}

        {!loading && !error && rows.length === 0 && (
          <div>No results yet. Check Settings &gt; ThingsBoard download device IDs.</div>
        )}

        {!loading && !error && rows.length > 0 && (
          <table className="table">
            <thead>
              <tr>
                <th>Meter</th>
                <th>Label</th>
                <th>Start date</th>
                <th>Start time</th>
                <th>Start value</th>
                <th>End date</th>
                <th>End time</th>
                <th>End value</th>
                <th>Daily</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.device_id}>
                  <td>{r.device_name}</td>
                  <td>{r.device_label || "-"}</td>
                  <td>{r.date}</td>
                  <td>{formatTime(r.start_ts_iso)}</td>
                  <td>{formatNumber(r.start_value)}</td>
                  <td>{windowEndLocal.slice(0, 10)}</td>
                  <td>{formatTime(r.end_ts_iso)}</td>
                  <td>{formatNumber(r.end_value)}</td>
                  <td>{formatNumber(r.daily_consumption)}</td>
                  <td>{formatStatus(r)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
};

