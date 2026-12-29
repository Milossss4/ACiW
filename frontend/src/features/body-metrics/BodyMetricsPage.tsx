import React, { useEffect, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Trash2 } from "lucide-react";
import { apiClient } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { BodyMeasurement, MetricTrends } from "../../types";

const CIRCUMFERENCE_OPTIONS = [
  { key: "waist_cm", label: "Pas (cm)" },
  { key: "chest_cm", label: "Klatka (cm)" },
  { key: "biceps_cm", label: "Biceps (cm)" },
  { key: "thigh_cm", label: "Udo (cm)" },
  { key: "calf_cm", label: "Łydka (cm)" },
] as const;

export const BodyMetricsPage: React.FC = () => {
  const { authenticated, login } = useAuth();
  const [range, setRange] = useState<"30d" | "90d" | "365d" | "all">("90d");
  const [secondaryMetric, setSecondaryMetric] =
    useState<(typeof CIRCUMFERENCE_OPTIONS)[number]["key"]>("waist_cm");
  const [trends, setTrends] = useState<MetricTrends | null>(null);

  const [measuredAt, setMeasuredAt] = useState(() => new Date().toISOString().slice(0, 10));
  const [weight, setWeight] = useState("");
  const [waist, setWaist] = useState("");
  const [chest, setChest] = useState("");
  const [biceps, setBiceps] = useState("");
  const [thigh, setThigh] = useState("");
  const [calf, setCalf] = useState("");

  const loadTrends = async (selectedRange = range) => {
    const resp = await apiClient.get<MetricTrends>("/body-metrics/trends", {
      params: { range: selectedRange },
    });
    setTrends(resp.data);
  };

  useEffect(() => {
    if (authenticated) {
      loadTrends(range).catch(console.error);
    }
  }, [authenticated, range]);

  if (!authenticated) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-10 text-center">
        <h1 className="text-xl font-bold">Dziennik Pomiarów Ciała</h1>
        <p className="mt-2 text-sm text-slate-400">Zaloguj się, aby śledzić wagę i obwody na wykresach.</p>
        <button
          onClick={login}
          className="mt-4 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950"
        >
          Zaloguj
        </button>
      </div>
    );
  }

  const submitMeasurement = async (e: React.FormEvent) => {
    e.preventDefault();
    const toNum = (v: string) => (v.trim() === "" ? null : Number(v));
    await apiClient.post("/body-metrics", {
      measured_at: measuredAt,
      weight_kg: toNum(weight),
      waist_cm: toNum(waist),
      chest_cm: toNum(chest),
      biceps_cm: toNum(biceps),
      thigh_cm: toNum(thigh),
      calf_cm: toNum(calf),
    });
    setWeight("");
    setWaist("");
    setChest("");
    setBiceps("");
    setThigh("");
    setCalf("");
    await loadTrends();
  };

  const deleteMeasurement = async (id: string) => {
    await apiClient.delete(`/body-metrics/${id}`);
    await loadTrends();
  };

  const points: BodyMeasurement[] = trends?.points ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Dziennik Pomiarów Ciała</h1>
          <p className="text-sm text-slate-400">Masa ciała i obwody wraz z wykresami trendów</p>
        </div>
        <div className="flex rounded-lg border border-slate-800 bg-slate-900 p-1 text-xs">
          {(["30d", "90d", "365d", "all"] as const).map((r) => (
            <button
              key={r}
              onClick={() => setRange(r)}
              className={`rounded px-3 py-1 ${
                range === r ? "bg-emerald-500 font-semibold text-slate-950" : "text-slate-300"
              }`}
            >
              {r === "all" ? "Wszystko" : r}
            </button>
          ))}
        </div>
      </div>

      <form
        onSubmit={submitMeasurement}
        className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-5 sm:grid-cols-4"
      >
        <input
          type="date"
          required
          value={measuredAt}
          onChange={(e) => setMeasuredAt(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        />
        <input
          type="number"
          step="0.1"
          placeholder="Waga (kg)"
          value={weight}
          onChange={(e) => setWeight(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        />
        <input
          type="number"
          step="0.1"
          placeholder="Pas (cm)"
          value={waist}
          onChange={(e) => setWaist(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        />
        <input
          type="number"
          step="0.1"
          placeholder="Klatka (cm)"
          value={chest}
          onChange={(e) => setChest(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        />
        <input
          type="number"
          step="0.1"
          placeholder="Biceps (cm)"
          value={biceps}
          onChange={(e) => setBiceps(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        />
        <input
          type="number"
          step="0.1"
          placeholder="Udo (cm)"
          value={thigh}
          onChange={(e) => setThigh(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        />
        <input
          type="number"
          step="0.1"
          placeholder="Łydka (cm)"
          value={calf}
          onChange={(e) => setCalf(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
        >
          Zapisz pomiar
        </button>
      </form>

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <h2 className="text-base font-semibold">Trend: Waga (kg) vs</h2>
            <select
              value={secondaryMetric}
              onChange={(e) => setSecondaryMetric(e.target.value as any)}
              className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-200"
            >
              {CIRCUMFERENCE_OPTIONS.map((opt) => (
                <option key={opt.key} value={opt.key}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex gap-4 text-xs text-slate-300">
            {trends?.weight_delta_kg != null && (
              <span>Zmiana wagi: <strong>{trends.weight_delta_kg > 0 ? "+" : ""}{trends.weight_delta_kg} kg</strong></span>
            )}
            {trends?.waist_delta_cm != null && (
              <span>Zmiana pasa: <strong>{trends.waist_delta_cm > 0 ? "+" : ""}{trends.waist_delta_cm} cm</strong></span>
            )}
          </div>
        </div>
        {points.length === 0 ? (
          <div className="py-10 text-center text-sm text-slate-400">
            Dodaj pomiary, aby wygenerować wykres trendów.
          </div>
        ) : (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={points}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="measured_at" stroke="#94a3b8" fontSize={12} />
                <YAxis yAxisId="left" stroke="#10b981" fontSize={12} />
                <YAxis yAxisId="right" orientation="right" stroke="#818cf8" fontSize={12} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#0f172a", border: "1px solid #334155" }}
                />
                <Legend />
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="weight_kg"
                  name="Waga (kg)"
                  stroke="#10b981"
                  strokeWidth={2}
                  connectNulls
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey={secondaryMetric}
                  name={
                    CIRCUMFERENCE_OPTIONS.find((o) => o.key === secondaryMetric)?.label ?? "Obwód (cm)"
                  }
                  stroke="#818cf8"
                  strokeWidth={2}
                  connectNulls
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/70">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Data</th>
              <th className="px-4 py-3">Waga</th>
              <th className="px-4 py-3">Pas</th>
              <th className="px-4 py-3">Klatka</th>
              <th className="px-4 py-3">Biceps</th>
              <th className="px-4 py-3">Udo</th>
              <th className="px-4 py-3">Łydka</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {[...points].reverse().map((m) => (
              <tr key={m.id} className="hover:bg-slate-800/40">
                <td className="px-4 py-2.5 font-medium">{m.measured_at}</td>
                <td className="px-4 py-2.5">{m.weight_kg ?? "—"}</td>
                <td className="px-4 py-2.5">{m.waist_cm ?? "—"}</td>
                <td className="px-4 py-2.5">{m.chest_cm ?? "—"}</td>
                <td className="px-4 py-2.5">{m.biceps_cm ?? "—"}</td>
                <td className="px-4 py-2.5">{m.thigh_cm ?? "—"}</td>
                <td className="px-4 py-2.5">{m.calf_cm ?? "—"}</td>
                <td className="px-4 py-2.5 text-right">
                  <button
                    onClick={() => deleteMeasurement(m.id)}
                    className="text-slate-500 hover:text-rose-400"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
