FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY webapp/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY webapp/ /app/
COPY templates/ /app/templates/
COPY static/ /app/static/

COPY alembic.ini /app/alembic.ini
COPY alembic /app/alembic

EXPOSE 5000
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:5000", "app:app"]
