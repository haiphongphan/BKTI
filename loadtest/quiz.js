// Load test BKTI. Chạy trong mạng Docker, gọi thẳng backend (TRUSTED_PROXY_HOPS=1),
// mỗi "sinh viên" có IP riêng qua X-Forwarded-For nên rate limit 5/phút/IP áp dụng như thật.
//
//   docker run --rm -i --network <project>_default -v "$PWD/loadtest:/loadtest" \
//     -e BASE_URL=http://backend:8000 grafana/k6 run /loadtest/quiz.js
import http from 'k6/http';
import { check } from 'k6';
import { Counter } from 'k6/metrics';

const BASE = __ENV.BASE_URL || 'http://backend:8000';
// Sinh viên mới mỗi giây ở đỉnh. k6 chỉ nhận số nguyên cho `target`, nên làm tròn
// (PEAK_RATE=5 từng làm PEAK/2 = 2.5 và k6 báo lỗi parsing).
const PEAK = Math.max(2, Math.round(Number(__ENV.PEAK_RATE || 100)));
const HALF = Math.round(PEAK / 2);

const studentOk = new Counter('student_quiz_completed');
const attackStatus = {
  201: new Counter('attack_201_accepted'),
  429: new Counter('attack_429_limited'),
  403: new Counter('attack_403_banned'),
};

export const options = {
  scenarios: {
    students: {
      executor: 'ramping-arrival-rate',
      exec: 'student',
      startRate: 5,
      timeUnit: '1s',
      preAllocatedVUs: 100,
      maxVUs: 1000,
      stages: [
        { target: HALF, duration: '30s' },
        { target: PEAK, duration: '60s' },
        { target: PEAK, duration: '30s' },
        { target: 0, duration: '10s' },
      ],
    },
    // Một IP duy nhất spam nộp bài, xoay phần giả trong X-Forwarded-For và X-Client-ID.
    attacker: {
      executor: 'constant-arrival-rate',
      exec: 'attacker',
      rate: 20,
      timeUnit: '1s',
      duration: '60s',
      startTime: '30s',
      preAllocatedVUs: 20,
      maxVUs: 100,
    },
  },
  thresholds: {
    // Chỉ tính người dùng bình thường; kẻ tấn công bị 429/403 là đúng ý.
    'http_req_duration{scenario:students}': ['p(95)<500'],
    'http_req_failed{scenario:students}': ['rate<0.01'],
    attack_201_accepted: ['count<=10'], // 5 request đầu qua, rồi bị chặn
  },
};

function pickAnswers(questions) {
  const answers = {};
  for (const q of questions) {
    answers[q.id] = String(q.answers[Math.floor(Math.random() * q.answers.length)].id);
  }
  return answers;
}

const JSON_HEADERS = { 'Content-Type': 'application/json' };

export function setup() {
  // Dựng sẵn một bài nộp hợp lệ cho kẻ tấn công.
  const res = http.get(`${BASE}/questions`);
  return { body: JSON.stringify({ answers: pickAnswers(res.json()) }) };
}

export function student() {
  // IP riêng cho mỗi lượt: VU và số lượt chạy của VU đó.
  const ip = `10.${(__VU >> 8) & 255}.${__VU & 255}.${(__ITER % 250) + 1}`;
  const headers = { ...JSON_HEADERS, 'X-Forwarded-For': `6.6.6.6, ${ip}` };
  const ok = http.expectedStatuses(200, 201);

  const q = http.get(`${BASE}/questions`, {
    headers, tags: { name: 'GET /questions' }, responseCallback: ok,
  });
  if (!check(q, { 'questions 200': (r) => r.status === 200 })) return;

  const body = JSON.stringify({ answers: pickAnswers(q.json()) });
  const s = http.post(`${BASE}/quiz/submit`, body, {
    headers, tags: { name: 'POST /quiz/submit' }, responseCallback: ok,
  });
  if (check(s, { 'submit 201': (r) => r.status === 201 })) studentOk.add(1);

  if (Math.random() < 0.3) {
    http.get(`${BASE}/quiz/ranking`, {
      headers, tags: { name: 'GET /quiz/ranking' }, responseCallback: ok,
    });
  }
}

export function attacker(data) {
  const headers = {
    ...JSON_HEADERS,
    'X-Forwarded-For': `10.99.${__ITER % 250}.${__VU}, 203.0.113.50`,
    'X-Client-ID': `fake-${__VU}-${__ITER}`,
  };
  const res = http.post(`${BASE}/quiz/submit`, data.body, {
    headers,
    tags: { name: 'ATTACK /quiz/submit' },
    responseCallback: http.expectedStatuses(201, 429, 403),
  });
  if (attackStatus[res.status]) attackStatus[res.status].add(1);
}
