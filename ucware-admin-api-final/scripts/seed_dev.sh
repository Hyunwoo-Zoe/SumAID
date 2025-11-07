#!/usr/bin/env bash
set -euo pipefail

# --- 설정(필요시 수정) ---
BASE_URL="${BASE_URL:-http://localhost:8001}"
EMAIL="${EMAIL:-dev1@example.com}"
PASSWORD="${PASSWORD:-password1234}"
OWNER_ID=""           # 자동으로 채워짐
DOC_ID="${DOC_ID:-DOC_001}"
TITLE="${TITLE:-Sample PDF Summary}"
MODEL="${MODEL:-qwen3-30b}"
TOKENS="${TOKENS:-1234}"
STORAGE_ROOT="${STORAGE_ROOT:-./_dev_storage}"
WEBHOOK_SECRET="${WEBHOOK_SECRET:-dev-webhook-secret}"

# --- 0) 로컬 저장소에 더미 요약 파일 만들기 ---
KEY="user/__TEMP__/summaries/${DOC_ID}/main.md"
ABS="${STORAGE_ROOT}/user/__TEMP__/summaries/${DOC_ID}/main.md"

mkdir -p "$(dirname "${ABS}")"
cat > "${ABS}" <<'MD'
# Sample Summary (DEV)
- This is a development markdown summary.
- Replace with real output later.
MD
echo "[seed] wrote ${ABS}"

# --- 1) 회원가입/로그인 ---
echo "[seed] signup"
curl -sS -X POST "${BASE_URL}/auth/signup" \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"${EMAIL}\",\"password\":\"${PASSWORD}\"}" \
  | jq -r '.access_token' > /tmp/access.token || true

# 이메일 중복이면 signup 실패할 수 있으므로, login 재시도
if [ ! -s /tmp/access.token ]; then
  echo "[seed] login"
  curl -sS -X POST "${BASE_URL}/auth/login" \
    -H 'Content-Type: application/json' \
    -d "{\"email\":\"${EMAIL}\",\"password\":\"${PASSWORD}\"}" \
    | jq -r '.access_token' > /tmp/access.token
fi

TOKEN="$(cat /tmp/access.token)"
if [ -z "${TOKEN}" ] || [ "${TOKEN}" = "null" ]; then
  echo "!! failed to get access token" >&2
  exit 1
fi
echo "[seed] got token"

# --- 2) 내 정보 조회해서 OWNER_ID 확보 ---
OWNER_ID="$(curl -sS "${BASE_URL}/auth/me" -H "Authorization: Bearer ${TOKEN}" | jq -r '.id')"
echo "[seed] owner_id=${OWNER_ID}"

# 키에 실제 사용자 ID 반영(파일도 이동)
NEW_KEY="user/${OWNER_ID}/summaries/${DOC_ID}/main.md"
NEW_ABS="${STORAGE_ROOT}/user/${OWNER_ID}/summaries/${DOC_ID}/main.md"
mkdir -p "$(dirname "${NEW_ABS}")"
mv "${ABS}" "${NEW_ABS}"
KEY="${NEW_KEY}"
echo "[seed] moved markdown to ${NEW_ABS}"

# --- 3) 웹훅으로 요약 메타 업서트 ---
echo "[seed] webhook upsert"
curl -sS -X POST "${BASE_URL}/webhook/summary-created" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: ${WEBHOOK_SECRET}" \
  -d "{
    \"owner_id\":\"${OWNER_ID}\",
    \"source_doc_id\":\"${DOC_ID}\",
    \"title\":\"${TITLE}\",
    \"model\":\"${MODEL}\",
    \"tokens\":${TOKENS},
    \"file\":{
      \"path\":\"${KEY}\",
      \"format\":\"markdown\",
      \"size_bytes\":$(wc -c < \"${NEW_ABS}\" | tr -d ' '),
      \"checksum\":\"dev\"
    }
  }" | jq .

# --- 4) 내 요약 목록 확인 ---
echo "[seed] list my summaries"
curl -sS "${BASE_URL}/me/summaries?page=1&size=10" -H "Authorization: Bearer ${TOKEN}" | jq .

# --- 5) 다운로드 URL 발급(실제 다운로드는 프론트에서 하게 됨) ---
echo "[seed] download url"
SID="$(curl -sS "${BASE_URL}/me/summaries?page=1&size=1" -H "Authorization: Bearer ${TOKEN}" | jq -r '.items[0].id')"
curl -sS "${BASE_URL}/me/summaries/${SID}/download" -H "Authorization: Bearer ${TOKEN}" | jq .
