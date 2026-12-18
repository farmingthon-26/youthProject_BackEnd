FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY main.py .
COPY app ./app

# 비root 사용자로 실행
RUN useradd --system --no-create-home appuser
USER appuser

ENV PORT=8000
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os,urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/health', timeout=3).status == 200 else 1)"

# - 0.0.0.0 바인딩: 컨테이너 밖(Azure ingress)에서 접속 가능. Container Apps target port 는 PORT(기본 8000)와 맞춘다.
# - --proxy-headers: ingress 뒤에서 X-Forwarded-For 의 실제 클라이언트 IP 를 사용 (IP별 AI 호출 제한이 정상 동작)
# - API 키 등 설정은 이미지에 넣지 않고 실행 시 환경변수/Secrets 로 주입
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
