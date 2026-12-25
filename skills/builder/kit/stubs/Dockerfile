# The stand-ins of the outside services: building and testing only, never part of a release.
# One container per service: command: ["payments.json"]
FROM python:3.13-slim
WORKDIR /stubs
COPY . .
USER nobody
ENV HOST=0.0.0.0 PORT=8080
ENTRYPOINT ["python3", "server.py"]
