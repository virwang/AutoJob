FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home app && mkdir data && chown app data
COPY jobmatch jobmatch
COPY docs docs
USER app
EXPOSE 8001
# Keep the X-Forwarded headers from the tunnel; the app reads them when TRUST_PROXY=1.
CMD ["waitress-serve", "--listen=0.0.0.0:8001", "--no-clear-untrusted-proxy-headers", "--call", "jobmatch.app:create_app"]
