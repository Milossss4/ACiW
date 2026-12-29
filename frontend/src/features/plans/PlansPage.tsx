import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Globe, Lock, Pencil, Play, Plus, Trash2 } from "lucide-react";
import { apiClient } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { Exercise, PlanDay, WorkoutPlan } from "../../types";

export const PlansPage: React.FC = () => {
  const { authenticated, login } = useAuth();
  const navigate = useNavigate();

  const [plans, setPlans] = useState<WorkoutPlan[]>([]);
  const [exercises, setExercises] = useState<Exercise[]>([]);
  const [showBuilder, setShowBuilder] = useState(false);
  const [editingPlanId, setEditingPlanId] = useState<string | null>(null);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [difficulty, setDifficulty] = useState<"beginner" | "intermediate" | "advanced">("intermediate");
  const [visibility, setVisibility] = useState<"PRIVATE" | "PUBLIC">("PUBLIC");
  const [days, setDays] = useState<PlanDay[]>([{ day_order: 1, name: "Dzień 1 (Push)", exercises: [] }]);

  const [customExName, setCustomExName] = useState("");
  const [customExMuscle, setCustomExMuscle] = useState("chest");

  const loadData = async () => {
    const [pResp, eResp] = await Promise.all([
      apiClient.get<WorkoutPlan[]>("/plans"),
      apiClient.get<Exercise[]>("/exercises"),
    ]);
    setPlans(pResp.data);
    setExercises(eResp.data);
  };

  useEffect(() => {
    if (authenticated) {
      loadData().catch(console.error);
    }
  }, [authenticated]);

  if (!authenticated) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-10 text-center">
        <h1 className="text-xl font-bold">Kreator Planów Treningowych</h1>
        <p className="mt-2 text-sm text-slate-400">Zaloguj się, aby tworzyć i zarządzać planami.</p>
        <button
          onClick={login}
          className="mt-4 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950"
        >
          Zaloguj przez Keycloak
        </button>
      </div>
    );
  }

  const addDay = () => {
    setDays((prev) => [
      ...prev,
      { day_order: prev.length + 1, name: `Dzień ${prev.length + 1}`, exercises: [] },
    ]);
  };

  const addExerciseToDay = (dayIdx: number, exerciseId: string) => {
    if (!exerciseId) return;
    setDays((prev) =>
      prev.map((d, idx) =>
        idx === dayIdx
          ? {
              ...d,
              exercises: [
                ...d.exercises,
                {
                  exercise_id: exerciseId,
                  exercise_order: d.exercises.length + 1,
                  target_sets: 3,
                  target_reps_min: 8,
                  target_reps_max: 12,
                  rest_seconds: 90,
                },
              ],
            }
          : d
      )
    );
  };

  const createCustomExercise = async () => {
    if (!customExName.trim()) return;
    const resp = await apiClient.post<Exercise>("/exercises", {
      name: customExName,
      muscle_group: customExMuscle,
    });
    setExercises((prev) => [...prev, resp.data]);
    setCustomExName("");
  };

  const resetBuilder = () => {
    setEditingPlanId(null);
    setTitle("");
    setDescription("");
    setDifficulty("intermediate");
    setVisibility("PUBLIC");
    setDays([{ day_order: 1, name: "Dzień 1 (Push)", exercises: [] }]);
    setShowBuilder(false);
  };

  const startEditPlan = (plan: WorkoutPlan) => {
    setEditingPlanId(plan.id);
    setTitle(plan.title);
    setDescription(plan.description || "");
    setDifficulty(plan.difficulty || "intermediate");
    setVisibility(plan.visibility);
    setDays(
      plan.days.map((d) => ({
        day_order: d.day_order,
        name: d.name,
        notes: d.notes,
        exercises: d.exercises.map((ex) => ({
          exercise_id: ex.exercise_id,
          exercise_order: ex.exercise_order,
          target_sets: ex.target_sets,
          target_reps_min: ex.target_reps_min,
          target_reps_max: ex.target_reps_max,
          rest_seconds: ex.rest_seconds ?? 90,
          notes: ex.notes,
        })),
      }))
    );
    setShowBuilder(true);
  };

  const savePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    const body = {
      title,
      description: description || null,
      difficulty,
      visibility,
      days,
    };
    if (editingPlanId) {
      await apiClient.put(`/plans/${editingPlanId}`, body);
    } else {
      await apiClient.post("/plans", body);
    }
    resetBuilder();
    await loadData();
  };

  const toggleVisibility = async (plan: WorkoutPlan) => {
    const next = plan.visibility === "PUBLIC" ? "PRIVATE" : "PUBLIC";
    await apiClient.patch(`/plans/${plan.id}/visibility`, { visibility: next });
    await loadData();
  };

  const deletePlan = async (planId: string) => {
    await apiClient.delete(`/plans/${planId}`);
    await loadData();
  };

  const startFromDay = async (plan: WorkoutPlan, day: PlanDay) => {
    await apiClient.post("/workouts/sessions", {
      title: `${plan.title} — ${day.name}`,
      plan_id: plan.id,
      plan_day_id: day.id,
      exercises: day.exercises.map((ex, i) => ({
        exercise_id: ex.exercise_id,
        exercise_name: ex.exercise_name || "Ćwiczenie",
        muscle_group: ex.muscle_group || null,
        exercise_order: i + 1,
      })),
    });
    navigate("/workout");
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Moje Plany Treningowe</h1>
          <p className="text-sm text-slate-400">Twórz wielodniowe plany, publikuj na wallu i startuj treningi</p>
        </div>
        <button
          onClick={() => (showBuilder ? resetBuilder() : setShowBuilder(true))}
          className="flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
        >
          <Plus className="h-4 w-4" />
          {showBuilder ? "Zamknij kreator" : "Nowy plan"}
        </button>
      </div>

      {showBuilder && (
        <form onSubmit={savePlan} className="space-y-5 rounded-xl border border-slate-800 bg-slate-900 p-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs text-slate-400">Nazwa planu</label>
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="np. Push / Pull / Legs"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-400">Poziom</label>
                <select
                  value={difficulty}
                  onChange={(e) => setDifficulty(e.target.value as any)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  <option value="beginner">Początkujący</option>
                  <option value="intermediate">Średniozaawansowany</option>
                  <option value="advanced">Zaawansowany</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400">Widoczność</label>
                <select
                  value={visibility}
                  onChange={(e) => setVisibility(e.target.value as any)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  <option value="PUBLIC">Publiczny (na Wall)</option>
                  <option value="PRIVATE">Prywatny</option>
                </select>
              </div>
            </div>
          </div>

          <div>
            <label className="block text-xs text-slate-400">Opis (opcjonalnie)</label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
            <div className="text-xs font-semibold text-slate-300">Dodaj własne ćwiczenie do słownika</div>
            <div className="mt-2 flex flex-wrap gap-2">
              <input
                value={customExName}
                onChange={(e) => setCustomExName(e.target.value)}
                placeholder="Nazwa ćwiczenia"
                className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm"
              />
              <select
                value={customExMuscle}
                onChange={(e) => setCustomExMuscle(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm"
              >
                <option value="chest">Klatka</option>
                <option value="back">Plecy</option>
                <option value="legs">Nogi</option>
                <option value="shoulders">Barki</option>
                <option value="biceps">Biceps</option>
                <option value="triceps">Triceps</option>
                <option value="core">Brzuch</option>
              </select>
              <button
                type="button"
                onClick={createCustomExercise}
                className="rounded-lg bg-slate-700 px-3 py-1.5 text-sm hover:bg-slate-600"
              >
                Dodaj do słownika
              </button>
            </div>
          </div>

          <div className="space-y-4">
            {days.map((day, dIdx) => (
              <div key={dIdx} className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 space-y-3">
                <input
                  value={day.name}
                  onChange={(e) =>
                    setDays((prev) =>
                      prev.map((d, i) => (i === dIdx ? { ...d, name: e.target.value } : d))
                    )
                  }
                  className="w-full rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm font-semibold"
                />

                {day.exercises.map((pe, eIdx) => {
                  const exObj = exercises.find((x) => x.id === pe.exercise_id);
                  return (
                    <div
                      key={eIdx}
                      className="flex flex-wrap items-center gap-2 rounded-md bg-slate-900 px-3 py-2 text-xs"
                    >
                      <span className="flex-1 font-medium text-slate-200">{exObj?.name ?? pe.exercise_id}</span>
                      <label>
                        Serie:
                        <input
                          type="number"
                          min={1}
                          value={pe.target_sets}
                          onChange={(e) =>
                            setDays((prev) =>
                              prev.map((d, i) =>
                                i === dIdx
                                  ? {
                                      ...d,
                                      exercises: d.exercises.map((x, j) =>
                                        j === eIdx ? { ...x, target_sets: Number(e.target.value) } : x
                                      ),
                                    }
                                  : d
                              )
                            )
                          }
                          className="ml-1 w-14 rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5"
                        />
                      </label>
                      <label>
                        Powt.:
                        <input
                          type="number"
                          min={1}
                          value={pe.target_reps_min}
                          onChange={(e) =>
                            setDays((prev) =>
                              prev.map((d, i) =>
                                i === dIdx
                                  ? {
                                      ...d,
                                      exercises: d.exercises.map((x, j) =>
                                        j === eIdx ? { ...x, target_reps_min: Number(e.target.value) } : x
                                      ),
                                    }
                                  : d
                              )
                            )
                          }
                          className="ml-1 w-12 rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5"
                        />
                        -
                        <input
                          type="number"
                          min={1}
                          value={pe.target_reps_max}
                          onChange={(e) =>
                            setDays((prev) =>
                              prev.map((d, i) =>
                                i === dIdx
                                  ? {
                                      ...d,
                                      exercises: d.exercises.map((x, j) =>
                                        j === eIdx ? { ...x, target_reps_max: Number(e.target.value) } : x
                                      ),
                                    }
                                  : d
                              )
                            )
                          }
                          className="ml-1 w-12 rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5"
                        />
                      </label>
                    </div>
                  );
                })}

                <select
                  defaultValue=""
                  onChange={(e) => {
                    addExerciseToDay(dIdx, e.target.value);
                    e.target.value = "";
                  }}
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-300"
                >
                  <option value="">+ Dodaj ćwiczenie do dnia...</option>
                  {exercises.map((ex) => (
                    <option key={ex.id} value={ex.id}>
                      [{ex.muscle_group}] {ex.name}
                    </option>
                  ))}
                </select>
              </div>
            ))}
            <button
              type="button"
              onClick={addDay}
              className="rounded-lg border border-dashed border-slate-700 px-3 py-2 text-xs text-slate-300 hover:border-emerald-500"
            >
              + Dodaj kolejny dzień treningowy
            </button>
          </div>

          <div className="flex gap-2">
            <button
              type="submit"
              className="rounded-lg bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
            >
              {editingPlanId ? "Zapisz zmiany" : "Zapisz plan"}
            </button>
            {editingPlanId && (
              <button
                type="button"
                onClick={resetBuilder}
                className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
              >
                Anuluj edycję
              </button>
            )}
          </div>
        </form>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {plans.map((plan) => (
          <div key={plan.id} className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="text-lg font-bold text-white">{plan.title}</h2>
                {plan.description && <p className="text-xs text-slate-400">{plan.description}</p>}
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => toggleVisibility(plan)}
                  className="flex items-center gap-1 rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
                >
                  {plan.visibility === "PUBLIC" ? (
                    <>
                      <Globe className="h-3.5 w-3.5 text-emerald-400" /> Publiczny
                    </>
                  ) : (
                    <>
                      <Lock className="h-3.5 w-3.5 text-slate-400" /> Prywatny
                    </>
                  )}
                </button>
                <button
                  onClick={() => startEditPlan(plan)}
                  title="Edytuj plan"
                  className="rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                >
                  <Pencil className="h-4 w-4" />
                </button>
                <button
                  onClick={() => deletePlan(plan.id)}
                  title="Usuń plan"
                  className="rounded-md p-1.5 text-slate-400 hover:bg-rose-500/20 hover:text-rose-400"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="space-y-2">
              {plan.days.map((day) => (
                <div
                  key={day.id}
                  className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2"
                >
                  <div>
                    <div className="text-sm font-semibold">{day.name}</div>
                    <div className="text-xs text-slate-400">
                      {day.exercises.map((e) => `${e.exercise_name} (${e.target_sets}x${e.target_reps_min}-${e.target_reps_max})`).join(" • ") || "Brak ćwiczeń"}
                    </div>
                  </div>
                  <button
                    onClick={() => startFromDay(plan, day)}
                    className="flex items-center gap-1 rounded-md bg-emerald-500/20 px-2.5 py-1 text-xs font-semibold text-emerald-300 hover:bg-emerald-500 hover:text-slate-950"
                  >
                    <Play className="h-3.5 w-3.5" /> Start
                  </button>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
