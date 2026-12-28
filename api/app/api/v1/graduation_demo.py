"""가상 학생 목록과 고른 학생의 졸업 요건 진단 결과를 읽는 경로.

두 주소 모두 ?lang=ko|en|zh|hi를 받는다(빠지면 ko). 이름표·설명·결과 글만 그 언어로 바뀌고, id와 판정 값은 같다.
"""

from fastapi import APIRouter, Depends

from app.schemas.graduation_demo import DemoStudentsResponse, GraduationDemoResponse
from app.services.graduation_rules import get_demo_students, get_graduation_demo
from app.services.localize import LangQuery


router = APIRouter()


@router.get("/demo-students", response_model=DemoStudentsResponse)
async def read_demo_students(lang: LangQuery = "ko") -> DemoStudentsResponse:
    return await get_demo_students(lang)


@router.get("/graduation-demo", response_model=GraduationDemoResponse)
async def read_graduation_demo(
    result: GraduationDemoResponse = Depends(get_graduation_demo),
) -> GraduationDemoResponse:
    return result
