FROM apache/spark:3.5.0
USER root
RUN apt-get update && apt-get install -y --no-install-recommends python3-pip && rm -rf /var/lib/apt/lists/*
RUN pip3 install --no-cache-dir psycopg2-binary==2.9.9 clickhouse-driver==0.2.9
WORKDIR /opt/risk
COPY etl.py .
ENV PYTHONUNBUFFERED=1
CMD ["/opt/spark/bin/spark-submit","--master","local[2]","--driver-memory","768m","--conf","spark.ui.enabled=false","etl.py"]
