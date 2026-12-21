FROM python:3.12-slim
ENV TZ=Asia/Seoul PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# 빌드 컨텍스트는 저장소 루트다 (docker-compose.prod.yml).
# 코드가 parents[3] / "data"로 저장소의 data/를 읽으므로 저장소 구조를 그대로 둔다.
WORKDIR /srv/yoyak/ai

# 의존성을 코드보다 먼저 설치한다: 코드만 바뀌면 이 레이어는 캐시를 쓴다
COPY ai/pyproject.toml ./
RUN python -c "import tomllib; deps = tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']; open('/tmp/requirements.txt', 'w').write('\n'.join(deps))" \
    && pip install --no-cache-dir -r /tmp/requirements.txt

# AI 서버가 읽는 data 파일만 넣는다
COPY data/load/normalize.py /srv/yoyak/data/load/normalize.py
COPY data/mapping/tables /srv/yoyak/data/mapping/tables
# #58 머지 후: COPY data/guardrail /srv/yoyak/data/guardrail

COPY ai/app ./app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
