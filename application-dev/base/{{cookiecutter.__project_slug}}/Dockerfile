# Build stage - TODO: this should come from our ECR Base image
FROM public.ecr.aws/docker/library/python:{{cookiecutter.__project_python_version}}-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Runtime stage - includes dependencies from previous build
FROM public.ecr.aws/docker/library/python:{{cookiecutter.__project_python_version}}-slim

WORKDIR /code

# Create a non-root user for security (No accessing as root user in image)
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Copy only the installed dependencies from the builder stage
COPY --from=builder /root/.local /home/appuser/.local
COPY ./src ./src

ENV PATH=/home/appuser/.local/bin:$PATH \
    PYTHONPATH=/code/src

USER appuser

# Execute the script
CMD ["python", "-m", "src/lambda_handler.py", "scripts/json/event.json"]