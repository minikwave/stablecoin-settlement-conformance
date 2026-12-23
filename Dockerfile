FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8080
COPY settlement_evidence/ ./settlement_evidence/
COPY fixtures/ ./fixtures/
USER 65532:65532
EXPOSE 8080
CMD ["python","-m","settlement_evidence.demo"]
