import React, { useEffect, useState } from "react";
import { CheckCircle2, History, Plus, Trash2, Trophy, XCircle } from "lucide-react";
import { apiClient } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import {
  Exercise,
  ExerciseHistoryEntry,
  PaginatedResponse,
  WorkoutSession,
} from "../../types";

export const WorkoutLoggerPage: React.FC = () => {
  const { authenticated, login } = useAuth();
  const [active, setActive] = useState<WorkoutSession | null>(null);
  const [history, setHistory] = useState<WorkoutSession[]>([]);
  const [exercises, setExercises] = useState<Exercise[]>([]);
  const [freeTitle, setFreeTitle] = useState("Trening siłowy");

  const [setDrafts, setSetDrafts] = useState<
    Record<string, { weight: string; reps: string; notes: string }>
  >({});
  const [exHistory, setExHistory] = useState<Record<string, ExerciseHistoryEntry[]>>({});

  const [publishPublic, setPublishPublic] = useState(true);
  const [finishNotes, setFinishNotes] = useState("");
  const [summary, setSummary] = useState<WorkoutSession | null>(null);

  const loadAll = async () => {
    const [actResp, histResp, exResp] = await Promise.all([
      apiClient.get<WorkoutSession | null>("/workouts/sessions/active"),
      apiClient.get<PaginatedResponse<WorkoutSession>>("/workouts/sessions"),
      apiClient.get<Exercise[]>("/exercises"),
    ]);
    setActive(actResp.data);
    setHistory(histResp.data.items);
    setExercises(exResp.data);
  };

  useEffect(() => {
    if (authenticated) {
      loadAll().catch(console.error);
    }
  }, [authenticated]);

  if (!authenticated) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-10 text-center">
        <h1 className="text-xl font-bold">Dziennik Treningowy</h1>
        <p className="mt-2 text-sm text-slate-400">Zaloguj się, aby rejestrować swoje treningi i rekordy.</p>
        <button
          onClick={login}
          className="mt-4 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950"
        >
          Zaloguj
        </button>
      </div>
    );
  }

  const startFreeform = async () => {
    const resp = await apiClient.post<WorkoutSession>("/workouts/sessions", {
      title: freeTitle || "Trening dowolny",
      exercises: [],
    });
    setSummary(null);
    setActive(resp.data);
  };

  const addExercise = async (exerciseId: string) => {
    if (!active || !exerciseId) return;
    const ex = exercises.find((x) => x.id === exerciseId);
    if (!ex) return;
    await apiClient.post(`/workouts/sessions/${active.id}/exercises`, {
      exercise_id: ex.id,
      exercise_name: ex.name,
      muscle_group: ex.muscle_group,
    });
    await loadAll();
  };

  const addSet = async (sessionExerciseId: string) => {
    if (!active) return;
    const draft = setDrafts[sessionExerciseId] || { weight: "60", reps: "10", notes: "" };
    await apiClient.post(`/workouts/sessions/${active.id}/exercises/${sessionExerciseId}/sets`, {
      weight_kg: Number(draft.weight),
      reps: Number(draft.reps),
      set_type: "WORKING",
      notes: draft.notes?.trim() || null,
    });
    setSetDrafts((prev) => ({
      ...prev,
      [sessionExerciseId]: { ...draft, notes: "" },
    }));
    await loadAll();
  };

  const cancelWorkout = async () => {
    if (!active) return;
    await apiClient.post(`/workouts/sessions/${active.id}/cancel`);
    setActive(null);
    setFinishNotes("");
    await loadAll();
  };

  const deleteSet = async (setId: string) => {
    if (!active) return;
    await apiClient.delete(`/workouts/sessions/${active.id}/sets/${setId}`);
    await loadAll();
  };

  const toggleExerciseHistory = async (exerciseId: string) => {
    if (exHistory[exerciseId]) {
      const next = { ...exHistory };
      delete next[exerciseId];
      setExHistory(next);
      return;
    }
    const resp = await apiClient.get<ExerciseHistoryEntry[]>(
      `/workouts/exercises/${exerciseId}/history`
    );
    setExHistory((prev) => ({ ...prev, [exerciseId]: resp.data }));
  };

  const completeWorkout = async () => {
    if (!active) return;
    const resp = await apiClient.post<WorkoutSession>(`/workouts/sessions/${active.id}/complete`, {
      is_public: publishPublic,
      notes: finishNotes || null,
    });
    setSummary(resp.data);
    setActive(null);
    setFinishNotes("");
    await loadAll();
  };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Dziennik Treningowy</h1>

      {summary && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-5 space-y-2">
          <div className="flex items-center gap-2 font-bold text-emerald-300">
            <Trophy className="h-5 w-5" /> Trening ukończony: {summary.title}
          </div>
          <div className="flex flex-wrap gap-6 text-sm text-slate-200">
            <span>Objętość: <strong>{summary.total_volume_kg} kg</strong></span>
            <span>Serie robocze: <strong>{summary.total_sets}</strong></span>
            <span>Nowe rekordy (PR): <strong className="text-amber-300">{summary.pr_count}</strong></span>
            <span>Widoczność: <strong>{summary.is_public ? "Opublikowany na Wallu" : "Prywatny"}</strong></span>
          </div>
        </div>
      )}

      {!active ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
          <h2 className="text-lg font-semibold">Rozpocznij trening dowolny</h2>
          <p className="text-xs text-slate-400">
            Możesz też uruchomić trening bezpośrednio z wybranego dnia w zakładce Plany.
          </p>
          <div className="flex gap-3">
            <input
              value={freeTitle}
              onChange={(e) => setFreeTitle(e.target.value)}
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
            />
            <button
              onClick={startFreeform}
              className="rounded-lg bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
            >
              Rozpocznij sesję
            </button>
          </div>
        </div>
      ) : (
        <div className="space-y-5 rounded-xl border border-emerald-500/30 bg-slate-900 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-xs font-semibold uppercase tracking-wide text-emerald-400">
                Aktywna sesja
              </span>
              <h2 className="text-xl font-bold">{active.title}</h2>
            </div>
            <select
              defaultValue=""
              onChange={(e) => {
                addExercise(e.target.value);
                e.target.value = "";
              }}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
            >
              <option value="">+ Dodaj ćwiczenie...</option>
              {exercises.map((ex) => (
                <option key={ex.id} value={ex.id}>
                  [{ex.muscle_group}] {ex.name}
                </option>
              ))}
            </select>
          </div>

          {active.exercises.map((se) => {
            const draft = setDrafts[se.id] || { weight: "60", reps: "10", notes: "" };
            return (
              <div key={se.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold text-white">{se.exercise_name}</h3>
                  <button
                    onClick={() => toggleExerciseHistory(se.exercise_id)}
                    className="flex items-center gap-1 rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
                  >
                    <History className="h-3.5 w-3.5" /> Historia
                  </button>
                </div>

                {exHistory[se.exercise_id] && (
                  <div className="rounded-md bg-slate-900 p-3 text-xs text-slate-300 space-y-1">
                    {exHistory[se.exercise_id].length === 0 ? (
                      <span>Brak poprzednich sesji dla tego ćwiczenia.</span>
                    ) : (
                      exHistory[se.exercise_id].slice(0, 3).map((h) => (
                        <div key={h.session_id}>
                          <strong>{new Date(h.completed_at).toLocaleDateString("pl-PL")}:</strong>{" "}
                          {h.sets.map((s) => `${s.weight_kg}kg×${s.reps}`).join(", ")}
                        </div>
                      ))
                    )}
                  </div>
                )}

                <div className="space-y-1.5">
                  {se.sets.map((s) => (
                    <div
                      key={s.id}
                      className="flex items-center justify-between rounded bg-slate-900 px-3 py-1.5 text-sm"
                    >
                      <span>
                        Seria #{s.set_number}: <strong>{s.weight_kg} kg × {s.reps} powt.</strong>
                        {s.notes && <span className="ml-2 text-xs text-slate-400">({s.notes})</span>}
                      </span>
                      <button
                        onClick={() => deleteSet(s.id)}
                        className="text-slate-500 hover:text-rose-400"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <input
                    type="number"
                    step="0.5"
                    value={draft.weight}
                    onChange={(e) =>
                      setSetDrafts((prev) => ({
                        ...prev,
                        [se.id]: { ...draft, weight: e.target.value },
                      }))
                    }
                    placeholder="Ciężar (kg)"
                    className="w-28 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm"
                  />
                  <span className="text-xs text-slate-400">kg ×</span>
                  <input
                    type="number"
                    value={draft.reps}
                    onChange={(e) =>
                      setSetDrafts((prev) => ({
                        ...prev,
                        [se.id]: { ...draft, reps: e.target.value },
                      }))
                    }
                    placeholder="Powt."
                    className="w-24 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm"
                  />
                  <input
                    type="text"
                    value={draft.notes}
                    onChange={(e) =>
                      setSetDrafts((prev) => ({
                        ...prev,
                        [se.id]: { ...draft, notes: e.target.value },
                      }))
                    }
                    placeholder="Notatka (opcjonalnie)"
                    className="min-w-[160px] flex-1 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm"
                  />
                  <button
                    onClick={() => addSet(se.id)}
                    className="flex items-center gap-1 rounded-md bg-slate-700 px-3 py-1.5 text-sm font-medium hover:bg-slate-600"
                  >
                    <Plus className="h-4 w-4" /> Zapisz serię
                  </button>
                </div>
              </div>
            );
          })}

          <div className="space-y-3 border-t border-slate-800 pt-4">
            <textarea
              value={finishNotes}
              onChange={(e) => setFinishNotes(e.target.value)}
              placeholder="Opcjonalny komentarz do treningu..."
              rows={2}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="flex items-center gap-2 text-sm text-slate-300">
                <input
                  type="checkbox"
                  checked={publishPublic}
                  onChange={(e) => setPublishPublic(e.target.checked)}
                  className="h-4 w-4 accent-emerald-500"
                />
                Opublikuj podsumowanie na Wallu
              </label>
              <div className="flex items-center gap-2">
                <button
                  onClick={cancelWorkout}
                  className="flex items-center gap-1.5 rounded-lg border border-rose-500/40 px-4 py-2 text-sm text-rose-300 hover:bg-rose-500/15"
                >
                  <XCircle className="h-4 w-4" /> Anuluj trening
                </button>
                <button
                  onClick={completeWorkout}
                  className="flex items-center gap-1.5 rounded-lg bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
                >
                  <CheckCircle2 className="h-4 w-4" /> Zakończ trening
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Historia ukończonych treningów</h2>
        {history.length === 0 ? (
          <p className="text-sm text-slate-400">Brak ukończonych sesji.</p>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {history.map((s) => (
              <div key={s.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{s.title}</span>
                  <span className="text-xs text-slate-400">
                    {s.completed_at ? new Date(s.completed_at).toLocaleDateString("pl-PL") : ""}
                  </span>
                </div>
                <div className="mt-2 flex gap-4 text-xs text-slate-300">
                  <span>Objętość: <strong>{s.total_volume_kg} kg</strong></span>
                  <span>Serie: <strong>{s.total_sets}</strong></span>
                  <span>PR: <strong className="text-amber-400">{s.pr_count}</strong></span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
