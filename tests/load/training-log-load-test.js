import http from "k6/http";
import { check, sleep } from "k6";

// Test obciążeniowy pod demonstrację HPA dla training-log-service
// Wymaga tokena JWT z Keycloaka: k6 run -e TOKEN=<jwt> tests/load/training-log-load-test.js
export const options = {
  stages: [
    { duration: "15s", target: 15 },
    { duration: "45s", target: 60 },
    { duration: "15s", target: 0 },
  ],
  thresholds: {
    http_req_duration: ["p(95)<600"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://localhost";
const TOKEN = __ENV.TOKEN || "";

export default function () {
  const headers = TOKEN ? { Authorization: `Bearer ${TOKEN}` } : {};
  const url = TOKEN
    ? `${BASE_URL}/api/v1/workouts/sessions`
    : `${BASE_URL}/api/v1/plans/public`;
  const res = http.get(url, { headers });
  check(res, {
    "status is 200": (r) => r.status === 200,
  });
  sleep(0.3);
}
