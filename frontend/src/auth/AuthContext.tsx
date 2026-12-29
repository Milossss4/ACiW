import Keycloak from "keycloak-js";
import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import { setTokenProvider } from "../api/client";

interface AuthContextValue {
  initialized: boolean;
  authenticated: boolean;
  username: string | null;
  userId: string | null;
  login: () => void;
  register: () => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue>({
  initialized: false,
  authenticated: false,
  username: null,
  userId: null,
  login: () => {},
  register: () => {},
  logout: () => {},
});

const keycloakUrl = import.meta.env.VITE_KEYCLOAK_URL || `${window.location.origin}/auth`;
const keycloakRealm = import.meta.env.VITE_KEYCLOAK_REALM || "workout-platform";
const keycloakClientId = import.meta.env.VITE_KEYCLOAK_CLIENT_ID || "workout-frontend";

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const kcRef = useRef<Keycloak | null>(null);
  const [initialized, setInitialized] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);
  const [username, setUsername] = useState<string | null>(null);
  const [userId, setUserId] = useState<string | null>(null);

  useEffect(() => {
    if (kcRef.current) return;
    const kc = new Keycloak({
      url: keycloakUrl,
      realm: keycloakRealm,
      clientId: keycloakClientId,
    });
    kcRef.current = kc;

    setTokenProvider(async () => {
      if (!kc.authenticated) return undefined;
      try {
        await kc.updateToken(30);
      } catch {
        return kc.token;
      }
      return kc.token;
    });

    kc.init({
      onLoad: "check-sso",
      pkceMethod: "S256",
      checkLoginIframe: false,
    })
      .then((auth) => {
        setAuthenticated(auth);
        setUsername(kc.tokenParsed?.preferred_username ?? null);
        setUserId(kc.tokenParsed?.sub ?? null);
      })
      .catch((err) => {
        console.warn("Keycloak init skipped/failed (running unauthenticated):", err);
      })
      .finally(() => setInitialized(true));
  }, []);

  const login = () => kcRef.current?.login();
  const register = () => kcRef.current?.register();
  const logout = () => kcRef.current?.logout({ redirectUri: window.location.origin });

  return (
    <AuthContext.Provider
      value={{ initialized, authenticated, username, userId, login, register, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
