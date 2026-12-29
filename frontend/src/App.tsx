import React from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { BodyMetricsPage } from "./features/body-metrics/BodyMetricsPage";
import { FeedPage } from "./features/feed/FeedPage";
import { PlansPage } from "./features/plans/PlansPage";
import { ProfilePage } from "./features/profile/ProfilePage";
import { WorkoutLoggerPage } from "./features/workout-logger/WorkoutLoggerPage";

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Layout>
          <Routes>
            <Route path="/" element={<FeedPage />} />
            <Route path="/plans" element={<PlansPage />} />
            <Route path="/workout" element={<WorkoutLoggerPage />} />
            <Route path="/metrics" element={<BodyMetricsPage />} />
            <Route path="/profile" element={<ProfilePage />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </AuthProvider>
  );
};
