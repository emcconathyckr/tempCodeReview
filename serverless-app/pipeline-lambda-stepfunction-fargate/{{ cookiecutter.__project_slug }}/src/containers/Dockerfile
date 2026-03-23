# use this template to create docker file for your Fargate container image

FROM python:3.11-slim

WORKDIR /app

COPY fargate_python_script.py .
# COPY cloudwatch.py .
COPY requirements.txt .

RUN pip install --upgrade pip && \
    pip install -r requirements.txt

ENTRYPOINT ["python", "fargate_python_script.py"]

