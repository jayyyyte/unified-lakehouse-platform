FROM mosaic/jobs:1
COPY services/api /opt/mosaic/api
ENTRYPOINT ["python", "-m", "api"]
