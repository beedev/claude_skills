FROM python:3.14-slim
RUN useradd -r tester
COPY flow.py /flow.py
USER tester
HEALTHCHECK NONE
CMD ["python", "/flow.py"]
