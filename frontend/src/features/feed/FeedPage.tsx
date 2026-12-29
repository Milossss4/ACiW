import React, { useCallback, useEffect, useState } from "react";
import { Copy, Heart, MessageCircle, Send, Trophy } from "lucide-react";
import { apiClient } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { FeedComment, FeedPost, PaginatedResponse } from "../../types";

export const FeedPage: React.FC = () => {
  const { authenticated, login } = useAuth();
  const [scope, setScope] = useState<"all" | "following">("all");
  const [type, setType] = useState<"all" | "plan" | "workout">("all");
  const [posts, setPosts] = useState<FeedPost[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const [openComments, setOpenComments] = useState<Record<string, FeedComment[]>>({});
  const [commentDrafts, setCommentDrafts] = useState<Record<string, string>>({});

  const loadFeed = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const resp = await apiClient.get<PaginatedResponse<FeedPost>>("/feed", {
        params: { scope, type, limit: 30 },
      });
      setPosts(resp.data.items);
    } catch (err) {
      setError("Nie udało się pobrać walla. Sprawdź połączenie z API Gateway.");
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [scope, type]);

  useEffect(() => {
    loadFeed();
  }, [loadFeed]);

  const toggleLike = async (post: FeedPost) => {
    if (!authenticated) return login();
    try {
      const resp = post.is_liked_by_me
        ? await apiClient.delete(`/feed/posts/${post.id}/like`)
        : await apiClient.post(`/feed/posts/${post.id}/like`);
      setPosts((prev) =>
        prev.map((p) =>
          p.id === post.id
            ? { ...p, is_liked_by_me: resp.data.liked, likes_count: resp.data.likes_count }
            : p
        )
      );
    } catch (err) {
      console.error(err);
    }
  };

  const toggleComments = async (postId: string) => {
    if (openComments[postId]) {
      const next = { ...openComments };
      delete next[postId];
      setOpenComments(next);
      return;
    }
    const resp = await apiClient.get<FeedComment[]>(`/feed/posts/${postId}/comments`);
    setOpenComments((prev) => ({ ...prev, [postId]: resp.data }));
  };

  const submitComment = async (postId: string) => {
    if (!authenticated) return login();
    const content = (commentDrafts[postId] || "").trim();
    if (!content) return;
    const resp = await apiClient.post<FeedComment>(`/feed/posts/${postId}/comments`, { content });
    setOpenComments((prev) => ({
      ...prev,
      [postId]: [...(prev[postId] || []), resp.data],
    }));
    setCommentDrafts((prev) => ({ ...prev, [postId]: "" }));
    setPosts((prev) =>
      prev.map((p) => (p.id === postId ? { ...p, comments_count: p.comments_count + 1 } : p))
    );
  };

  const clonePlan = async (planId: string) => {
    if (!authenticated) return login();
    try {
      await apiClient.post(`/plans/${planId}/clone`);
      setStatusMsg("Plan został sklonowany na Twoje konto! Znajdziesz go w zakładce Plany.");
      setTimeout(() => setStatusMsg(null), 4000);
    } catch {
      setError("Nie udało się sklonować planu.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Społeczność (Wall)</h1>
          <p className="text-sm text-slate-400">
            Publiczne plany treningowe i podsumowania ukończonych treningów
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <div className="flex rounded-lg border border-slate-800 bg-slate-900 p-1 text-sm">
            <button
              onClick={() => setScope("all")}
              className={`rounded-md px-3 py-1 ${
                scope === "all" ? "bg-emerald-500 text-slate-950 font-semibold" : "text-slate-300"
              }`}
            >
              Wszystkie
            </button>
            <button
              onClick={() => (authenticated ? setScope("following") : login())}
              className={`rounded-md px-3 py-1 ${
                scope === "following"
                  ? "bg-emerald-500 text-slate-950 font-semibold"
                  : "text-slate-300"
              }`}
            >
              Obserwowani
            </button>
          </div>

          <div className="flex rounded-lg border border-slate-800 bg-slate-900 p-1 text-sm">
            {(
              [
                ["all", "Wszystko"],
                ["plan", "Plany"],
                ["workout", "Treningi"],
              ] as const
            ).map(([val, label]) => (
              <button
                key={val}
                onClick={() => setType(val)}
                className={`rounded-md px-3 py-1 ${
                  type === val ? "bg-slate-700 text-white font-medium" : "text-slate-400"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-300">
          {statusMsg}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="py-12 text-center text-slate-400">Ładowanie aktywności...</div>
      ) : posts.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-10 text-center text-slate-400">
          Brak postów dla wybranych filtrów. Opublikuj pierwszy plan lub trening!
        </div>
      ) : (
        <div className="space-y-4">
          {posts.map((post) => {
            const payload = post.payload as Record<string, any>;
            return (
              <article
                key={post.id}
                className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-sm"
              >
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2 text-sm">
                      {post.author.avatar_url ? (
                        <img
                          src={post.author.avatar_url}
                          alt={post.author.display_name}
                          className="h-7 w-7 rounded-full border border-slate-700 object-cover"
                        />
                      ) : (
                        <div className="flex h-7 w-7 items-center justify-center rounded-full bg-emerald-500/20 text-xs font-bold text-emerald-300">
                          {post.author.display_name.slice(0, 1).toUpperCase()}
                        </div>
                      )}
                      <span className="font-semibold text-white">{post.author.display_name}</span>
                      <span className="text-slate-400">@{post.author.username}</span>
                      <span className="text-slate-600">•</span>
                      <span className="text-xs text-slate-400">
                        {new Date(post.published_at).toLocaleString("pl-PL")}
                      </span>
                    </div>
                    <h2 className="mt-1 text-lg font-bold text-white">{post.title}</h2>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                      post.post_type === "WORKOUT_PLAN"
                        ? "bg-indigo-500/20 text-indigo-300"
                        : "bg-emerald-500/20 text-emerald-300"
                    }`}
                  >
                    {post.post_type === "WORKOUT_PLAN" ? "Plan treningowy" : "Ukończony trening"}
                  </span>
                </div>

                {post.caption && <p className="mt-2 text-sm text-slate-300">{post.caption}</p>}

                {post.post_type === "WORKOUT_PLAN" ? (
                  <div className="mt-4 rounded-lg border border-slate-800 bg-slate-950/60 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                      <div className="flex gap-4 text-slate-300">
                        <span>Dni treningowe: <strong>{payload.days_count ?? 0}</strong></span>
                        {payload.difficulty && (
                          <span>Poziom: <strong className="capitalize">{payload.difficulty}</strong></span>
                        )}
                        <span>Sklonowań: <strong>{payload.clone_count ?? 0}</strong></span>
                      </div>
                      <button
                        onClick={() => clonePlan(post.source_id)}
                        className="flex items-center gap-1.5 rounded-lg bg-indigo-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-400"
                      >
                        <Copy className="h-3.5 w-3.5" />
                        Klonuj plan
                      </button>
                    </div>
                    {Array.isArray(payload.days) && payload.days.length > 0 && (
                      <div className="mt-3 grid gap-2 sm:grid-cols-3">
                        {payload.days.map((d: any) => (
                          <div
                            key={d.day_order}
                            className="rounded-md border border-slate-800 bg-slate-900 px-3 py-2 text-xs"
                          >
                            <div className="font-semibold text-slate-200">
                              Dzień {d.day_order}: {d.name}
                            </div>
                            <div className="text-slate-400">{d.exercises_count} ćwiczeń</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="mt-4 space-y-3 rounded-lg border border-slate-800 bg-slate-950/60 p-4">
                    <div className="grid grid-cols-2 gap-3 text-center sm:grid-cols-4">
                      <div className="rounded-md bg-slate-900 p-2">
                        <div className="text-xs text-slate-400">Objętość</div>
                        <div className="font-bold text-emerald-400">
                          {payload.total_volume_kg ?? 0} kg
                        </div>
                      </div>
                      <div className="rounded-md bg-slate-900 p-2">
                        <div className="text-xs text-slate-400">Serie</div>
                        <div className="font-bold text-white">{payload.total_sets ?? 0}</div>
                      </div>
                      <div className="rounded-md bg-slate-900 p-2">
                        <div className="text-xs text-slate-400">Czas</div>
                        <div className="font-bold text-white">
                          {Math.max(1, Math.round((payload.duration_seconds ?? 0) / 60))} min
                        </div>
                      </div>
                      <div className="rounded-md bg-slate-900 p-2">
                        <div className="text-xs text-slate-400">Nowe PR</div>
                        <div className="flex items-center justify-center gap-1 font-bold text-amber-400">
                          <Trophy className="h-4 w-4" />
                          {payload.pr_count ?? 0}
                        </div>
                      </div>
                    </div>
                    {Array.isArray(payload.prs) && payload.prs.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {payload.prs.map((pr: any, idx: number) => (
                          <span
                            key={idx}
                            className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs text-amber-300"
                          >
                            <Trophy className="h-3 w-3" />
                            {pr.exercise_name}: {pr.weight_kg}kg×{pr.reps} ({pr.record_type})
                          </span>
                        ))}
                      </div>
                    )}
                    {Array.isArray(payload.exercises) && payload.exercises.length > 0 && (
                      <div className="space-y-1.5 border-t border-slate-800 pt-2 text-xs">
                        {payload.exercises.map((ex: any, idx: number) => (
                          <div key={idx} className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-medium text-slate-200">{ex.exercise_name}</span>
                            <span className="text-slate-400">
                              {Array.isArray(ex.sets)
                                ? ex.sets
                                    .map((s: any) => `${s.weight_kg}kg×${s.reps}${s.is_pr ? " ★" : ""}`)
                                    .join("  •  ")
                                : ""}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                <div className="mt-4 flex items-center gap-4 border-t border-slate-800 pt-3 text-sm">
                  <button
                    onClick={() => toggleLike(post)}
                    className={`flex items-center gap-1.5 transition ${
                      post.is_liked_by_me ? "text-rose-400" : "text-slate-400 hover:text-white"
                    }`}
                  >
                    <Heart className={`h-4 w-4 ${post.is_liked_by_me ? "fill-current" : ""}`} />
                    {post.likes_count}
                  </button>
                  <button
                    onClick={() => toggleComments(post.id)}
                    className="flex items-center gap-1.5 text-slate-400 hover:text-white"
                  >
                    <MessageCircle className="h-4 w-4" />
                    {post.comments_count}
                  </button>
                </div>

                {openComments[post.id] && (
                  <div className="mt-3 space-y-3 border-t border-slate-800 pt-3">
                    {openComments[post.id].map((c) => (
                      <div key={c.id} className="rounded-lg bg-slate-950/60 px-3 py-2 text-sm">
                        <span className="font-semibold text-slate-200">{c.author.display_name}</span>{" "}
                        <span className="text-slate-300">{c.content}</span>
                      </div>
                    ))}
                    <div className="flex gap-2">
                      <input
                        value={commentDrafts[post.id] || ""}
                        onChange={(e) =>
                          setCommentDrafts((prev) => ({ ...prev, [post.id]: e.target.value }))
                        }
                        placeholder="Napisz komentarz..."
                        className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
                      />
                      <button
                        onClick={() => submitComment(post.id)}
                        className="flex items-center gap-1 rounded-lg bg-emerald-500 px-3 py-1.5 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
                      >
                        <Send className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
};
