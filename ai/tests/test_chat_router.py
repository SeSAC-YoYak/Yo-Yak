"""CHT-06 POST /ai/v1/chat. 서버 간 인증·multipart 입력·공통 응답·503 처리를 확인한다."""

import json
from typing import Any

from fastapi.testclient import TestClient

from app.clients.tool_calling import ToolTurn
from app.core.config import get_settings
from app.graph.deps import ChatDeps
from app.main import create_app
from app.routers.chat import get_chat_service
from app.schemas.chat import Topic
from app.services.chat_service import ChatService
from tests.chat_fake import (
    BrokenSearcher,
    SlowSearcher,
    make_deps,
    make_request,
    make_symptom_deps,
)
from tests.conftest import TEST_INTERNAL_KEY, make_settings
from tests.test_chat_agent import FakeAgentModel, choose

HEADERS = {"X-Internal-Api-Key": TEST_INTERNAL_KEY}
# 모델이 '○○정'(make_request의 먹는 약) 설명서를 찾기로 한 응답
CHOOSE_SEARCH = choose(
    "search_drug_info",
    json.dumps(
        {
            "drugs": [{"name": "○○정", "is_product_name": True}],
            "query": "무슨 약이야",
            "section": "효능",
        }
    ),
)


class SpyService(ChatService):
    def __init__(self, deps: ChatDeps, **kwargs: Any) -> None:
        super().__init__(deps=deps, **kwargs)
        self.has_image_calls: list[bool] = []

    async def reply(self, request, has_image=False):  # type: ignore[override]
        self.has_image_calls.append(has_image)
        return await super().reply(request, has_image=has_image)


def make_client(service: ChatService) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_settings(
        internal_api_key=TEST_INTERNAL_KEY
    )
    app.dependency_overrides[get_chat_service] = lambda: service
    return TestClient(app, raise_server_exceptions=False)


def payload_of(topic: Topic, content: str) -> str:
    return make_request(topic, content).model_dump_json(by_alias=True)


def symptom_service(**kwargs: Any) -> SpyService:
    model = FakeAgentModel(
        choose("find_symptom_ingredients"),
        ToolTurn(text="아세트아미노펜 성분이 든 일반의약품"),
    )
    return SpyService(make_symptom_deps(agent_model=model), **kwargs)


def test_requires_internal_key() -> None:
    client = make_client(symptom_service())
    response = client.post(
        "/ai/v1/chat", data={"payload": payload_of(Topic.SYMPTOM, "머리 아파")}
    )

    assert response.status_code == 401
    assert response.json()["errorCode"] == "INTERNAL_KEY_INVALID"


def test_returns_common_response_in_camel_case() -> None:
    client = make_client(symptom_service())
    response = client.post(
        "/ai/v1/chat",
        data={"payload": payload_of(Topic.SYMPTOM, "머리 아파")},
        headers=HEADERS,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "답변했어요."
    assert "errorCode" not in body
    data = body["data"]
    assert data["maskedContent"] == "머리 아파"
    assert data["intent"] == "SYMPTOM_INQUIRY"
    assert data["responseType"] == "ANSWER"
    assert data["sources"][0]["sourceName"] == "식약처 의약품개요정보(e약은요)"
    assert data["actionCard"] is None


def test_invalid_payload_is_400_invalid_input() -> None:
    client = make_client(symptom_service())
    too_long = json.loads(payload_of(Topic.SYMPTOM, "머리 아파"))
    too_long["content"] = "가" * 501

    for bad in ["{not json", json.dumps(too_long)]:
        response = client.post("/ai/v1/chat", data={"payload": bad}, headers=HEADERS)
        assert response.status_code == 400
        assert response.json()["errorCode"] == "INVALID_INPUT"
        assert "가가가" not in response.text


def test_image_switches_to_image_timeout() -> None:
    service = symptom_service()
    client = make_client(service)
    response = client.post(
        "/ai/v1/chat",
        data={"payload": payload_of(Topic.COMBINATION, "이 약이랑 같이 먹어도 돼?")},
        files={"image": ("box.png", b"\x89PNG fake", "image/png")},
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert service.has_image_calls == [True]


def test_timeout_is_503_ai_unavailable() -> None:
    deps = make_deps(
        agent_model=FakeAgentModel(CHOOSE_SEARCH),
        document_searcher=SlowSearcher(),
    )
    client = make_client(ChatService(deps=deps, timeout_seconds=0.05))
    response = client.post(
        "/ai/v1/chat",
        data={"payload": payload_of(Topic.OTHER, "○○정은 무슨 약이야?")},
        headers=HEADERS,
    )

    assert response.status_code == 503
    assert response.json() == {
        "success": False,
        "data": None,
        "message": "잠시 후 다시 시도해 주세요.",
        "errorCode": "AI_UNAVAILABLE",
    }


def test_dependency_failure_is_503_ai_unavailable() -> None:
    deps = make_deps(
        agent_model=FakeAgentModel(CHOOSE_SEARCH),
        document_searcher=BrokenSearcher(),
    )
    client = make_client(ChatService(deps=deps))
    response = client.post(
        "/ai/v1/chat",
        data={"payload": payload_of(Topic.OTHER, "○○정은 무슨 약이야?")},
        headers=HEADERS,
    )

    assert response.status_code == 503
    assert response.json()["errorCode"] == "AI_UNAVAILABLE"
