FROM ghcr.io/home-assistant/base:3.24

RUN apk add --no-cache python3

COPY app.py /app/app.py
COPY run.sh /app/run.sh
RUN chmod a+x /app/run.sh

CMD [ "/app/run.sh" ]
