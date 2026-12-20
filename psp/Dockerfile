FROM ghcr.io/astral-sh/uv:python3.14-trixie-slim
WORKDIR /app
COPY . .
ENV PYTHONUNBUFFERED=1

# Created here so the volume belongs to the user who writes in it.
RUN mkdir /data && chown nobody /data
USER nobody

CMD ["python", "server.py"]
