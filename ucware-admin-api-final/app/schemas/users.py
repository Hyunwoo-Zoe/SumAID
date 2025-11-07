# app/schemas/users.py
from pydantic import BaseModel, EmailStr, ConfigDict

class UserOut(BaseModel):
    id: str
    email: EmailStr
    role: str       # Role이 str 기반 Enum이라 자동으로 값('user'/'admin') 들어옴
    status: str     # 동일
    created_at: str

    model_config = ConfigDict(from_attributes=True)
