# Mandate demo — static site, no build step.
FROM python:3.12-slim
WORKDIR /app
COPY web/ /app/
EXPOSE 8080
CMD ["python3", "-m", "http.server", "8080", "--directory", "/app"]
