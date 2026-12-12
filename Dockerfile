FROM python:3.11-slim
WORKDIR /work
COPY src ./src
ENV PYTHONPATH=/work/src PYTHONDONTWRITEBYTECODE=1 FLOWGUARD_DB=/var/lib/flowguard/ledger.db
EXPOSE 8080
CMD ["python3", "-m", "flowguard", "serve", "--host", "0.0.0.0"]
