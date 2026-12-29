import http from "k6/http";
import { check, sleep } from "k6";

// Test obciążeniowy pod demonstrację HPA dla social-feed-service
// Uruchomienie: k6 run tests/load/feed-load-test.js
export const options = {
  stages: [
    { duration: "20s", target: 20 },
    { duration: "40s", target: 80 },
    { duration: "30s", target: 120 },
    { duration: "20s", target: 0 },
  ],
  thresholds: {
    http_req_duration: ["p(95)<500"],
    http_req_failed: ["rate<0.02"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://localhost";

export default function () {
  const res = http.get(`${BASE_URL}/api/v1/feed?scope=all&type=all&limit=20`);
  check(res, {
    "status is 200": (r) => r.status === 200,
  });
  sleep(0.2);
}
