# app/security/passwords.py
"""
비밀번호 해시/검증 유틸
- bcrypt 라운드(코스트)는 settings에서 제어
- 기존 약한 코스트 해시를 점진적으로 재해시할 수 있도록 needs_rehash 제공
"""
from __future__ import annotations
import bcrypt
from app.config.settings import settings

def hash_password(plain: str) -> str:
    """
    bcrypt 해시 생성.
    - 라운드(코스트)는 settings.bcrypt_rounds 사용 (예: dev=12, prod=13~14)
    """
    rounds = getattr(settings, "bcrypt_rounds", 12)
    salt = bcrypt.gensalt(rounds=rounds)
    return bcrypt.hashpw(plain.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """
    bcrypt 검증. 입력/저장 포맷 문제 시 False 반환.
    """
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def needs_rehash(hashed: str) -> bool:
    """
    저장된 해시의 cost(라운드)가 현재 정책(settings.bcrypt_rounds)보다 낮으면 True.
    - bcrypt 해시 포맷: $2b$<cost>$...
    """
    try:
        parts = hashed.split("$")
        # ['', '2b', '12', 'salt....'] 형태
        cost_str = parts[2]
        current_cost = int(cost_str)
        target = getattr(settings, "bcrypt_rounds", 12)
        return current_cost < target
    except Exception:
        # 형식이 이상하면 재해시 대상으로 취급
        return True


def rehash_if_needed(plain: str, hashed: str) -> tuple[bool, str | None]:
    """
    로그인 시 호출해 점진적으로 강화할 때 사용.
    - 반환: (changed, new_hash)
      * changed=True면 new_hash를 DB에 저장하면 됨.
    """
    if needs_rehash(hashed):
        return True, hash_password(plain)
    return False, None
