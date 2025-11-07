# app/schemas/summary.py
from pydantic import BaseModel, ConfigDict, Field

class SummaryOut(BaseModel):
    id: str
    title: str
    model: str
    tokens: int = Field(ge=0)
    # 컨트롤러들에서 str(...)로 내려주고 있으니 일단 str 유지
    # (원하면 datetime으로 바꾸고 컨트롤러 캐스팅 제거 가능)
    created_at: str

    # Pydantic v2 권장 설정
    model_config = ConfigDict(from_attributes=True)


class SummariesPage(BaseModel):
    items: list[SummaryOut]
    page: int = Field(ge=1)
    size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)
