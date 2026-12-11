FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py .
RUN mkdir -p /app/workspace
ENV MCP_WORKSPACE=/app/workspace
ENV PORT=8000
EXPOSE 8000
CMD ["python", "server.py"]
