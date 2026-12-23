# The demo page over the bundled corpus. No build step, no dependency, no outgoing connection.
FROM python:3.13-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8080

COPY settlement_evidence/ settlement_evidence/
COPY corpus/ corpus/

USER 65532:65532
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s CMD ["python", "-c", \
  "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/health', timeout=2)"]

CMD ["python", "-m", "settlement_evidence.demo"]
