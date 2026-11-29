FROM python:3.12-slim

RUN pip install --no-cache-dir requests \
    && useradd --system --uid 10001 guide \
    && mkdir /data \
    && chown guide /data

COPY guide.py /app/guide.py

ENV CACHE_FILE=/data/epg.xml
EXPOSE 8080/tcp
USER guide

CMD ["python", "-u", "/app/guide.py"]
