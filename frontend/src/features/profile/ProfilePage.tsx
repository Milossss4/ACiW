import React, { useEffect, useState } from "react";
import { UserCheck, UserPlus } from "lucide-react";
import { apiClient } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { PaginatedResponse, UserProfile } from "../../types";

export const ProfilePage: React.FC = () => {
  const { authenticated, login } = useAuth();
  const [me, setMe] = useState<UserProfile | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [bio, setBio] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");
  const [saved, setSaved] = useState(false);

  const [query, setQuery] = useState("");
  const [users, setUsers] = useState<UserProfile[]>([]);

  const loadProfile = async () => {
    const resp = await apiClient.get<UserProfile>("/users/me");
    setMe(resp.data);
    setDisplayName(resp.data.display_name);
    setBio(resp.data.bio || "");
    setAvatarUrl(resp.data.avatar_url || "");
  };

  const searchUsers = async (q = query) => {
    const resp = await apiClient.get<PaginatedResponse<UserProfile>>("/users", {
      params: { q: q || undefined, limit: 20 },
    });
    setUsers(resp.data.items);
  };

  useEffect(() => {
    if (authenticated) {
      loadProfile().catch(console.error);
      searchUsers("").catch(console.error);
    }
  }, [authenticated]);

  if (!authenticated) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-10 text-center">
        <h1 className="text-xl font-bold">Twój Profil</h1>
        <p className="mt-2 text-sm text-slate-400">Zaloguj się, aby edytować profil i obserwować innych.</p>
        <button
          onClick={login}
          className="mt-4 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950"
        >
          Zaloguj
        </button>
      </div>
    );
  }

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    const resp = await apiClient.patch<UserProfile>("/users/me", {
      display_name: displayName,
      bio: bio || null,
      avatar_url: avatarUrl || null,
    });
    setMe(resp.data);
    setSaved(true);
    setTimeout(() => setSaved(false), 3000);
  };

  const toggleFollow = async (u: UserProfile) => {
    if (u.is_followed_by_me) {
      await apiClient.delete(`/users/${u.id}/follow`);
    } else {
      await apiClient.post(`/users/${u.id}/follow`);
    }
    await Promise.all([loadProfile(), searchUsers()]);
  };

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <form onSubmit={saveProfile} className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            {me?.avatar_url ? (
              <img
                src={me.avatar_url}
                alt={me.display_name}
                className="h-12 w-12 rounded-full border border-slate-700 object-cover"
              />
            ) : (
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-emerald-500/20 text-lg font-bold text-emerald-300">
                {(me?.display_name || "U").slice(0, 1).toUpperCase()}
              </div>
            )}
            <div>
              <h1 className="text-xl font-bold">{me?.display_name ?? "Profil"}</h1>
              <p className="text-xs text-slate-400">@{me?.username}</p>
            </div>
          </div>
          <div className="flex gap-4 text-center text-xs">
            <div>
              <div className="text-base font-bold text-white">{me?.followers_count ?? 0}</div>
              <div className="text-slate-400">Obserwujący</div>
            </div>
            <div>
              <div className="text-base font-bold text-white">{me?.following_count ?? 0}</div>
              <div className="text-slate-400">Obserwowani</div>
            </div>
          </div>
        </div>

        <div>
          <label className="block text-xs text-slate-400">Nazwa wyświetlana</label>
          <input
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400">URL avatara</label>
          <input
            value={avatarUrl}
            onChange={(e) => setAvatarUrl(e.target.value)}
            placeholder="https://..."
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400">Bio</label>
          <textarea
            value={bio}
            onChange={(e) => setBio(e.target.value)}
            rows={3}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
        >
          Zapisz profil
        </button>
        {saved && <span className="ml-3 text-xs text-emerald-400">Zapisano zmiany!</span>}
      </form>

      <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="text-lg font-bold">Znajdź trenujących</h2>
        <div className="flex gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Szukaj po nazwie..."
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          />
          <button
            onClick={() => searchUsers(query)}
            className="rounded-lg bg-slate-700 px-4 py-2 text-sm hover:bg-slate-600"
          >
            Szukaj
          </button>
        </div>

        <div className="space-y-2">
          {users
            .filter((u) => u.id !== me?.id)
            .map((u) => (
              <div
                key={u.id}
                className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2.5"
              >
                <div className="flex items-center gap-2.5">
                  {u.avatar_url ? (
                    <img
                      src={u.avatar_url}
                      alt={u.display_name}
                      className="h-8 w-8 rounded-full border border-slate-700 object-cover"
                    />
                  ) : (
                    <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-800 text-xs font-bold text-slate-300">
                      {u.display_name.slice(0, 1).toUpperCase()}
                    </div>
                  )}
                  <div>
                    <div className="text-sm font-semibold">{u.display_name}</div>
                    <div className="text-xs text-slate-400">
                      @{u.username} • {u.followers_count} obserwujących
                    </div>
                  </div>
                </div>
                <button
                  onClick={() => toggleFollow(u)}
                  className={`flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-semibold ${
                    u.is_followed_by_me
                      ? "border border-slate-700 text-slate-300 hover:bg-slate-800"
                      : "bg-emerald-500 text-slate-950 hover:bg-emerald-400"
                  }`}
                >
                  {u.is_followed_by_me ? (
                    <>
                      <UserCheck className="h-3.5 w-3.5" /> Obserwujesz
                    </>
                  ) : (
                    <>
                      <UserPlus className="h-3.5 w-3.5" /> Obserwuj
                    </>
                  )}
                </button>
              </div>
            ))}
        </div>
      </div>
    </div>
  );
};
